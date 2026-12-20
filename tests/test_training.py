"""Stage 4 contracts: server-side answers, schedules, evidence, plans and compatibility."""
import asyncio
import json
import sqlite3
import time
from pathlib import Path
from unittest.mock import patch
import chess
import pytest
from src import db,personal,training,review,coach_agent

FEN='7k/p4Q2/6K1/8/8/8/8/8 b - - 0 1'
PERSONAL_PGN='[SetUp "1"]\n[FEN "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1"]\n\n1. Qg8+ Kxg8 1/2-1/2'


@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'training.db'))
    db.init_db();personal.migrate();db.ensure_learner('local')
    with db.db() as c:
        for n,rating in enumerate((700,800,900,1000,1100,1500)):
            c.execute('INSERT INTO puzzle VALUES(?,?,?,?,?,?,?,?,?)',(f'mate{n}',FEN,'a7a6 f7g7',rating,50,90,100,'mate mateIn1',''))
            for theme in ('mate','mateIn1'):c.execute('INSERT INTO puzzle_theme VALUES(?,?)',(f'mate{n}',theme))
        board=chess.Board();board.push_uci('e2e4')
        c.execute('INSERT INTO puzzle VALUES(?,?,?,?,?,?,?,?,?)',('long',board.fen(),'e7e5 g1f3 b8c6 f1c4',900,50,90,100,'pin',''))
        c.execute('INSERT INTO puzzle_theme VALUES(?,?)',('long','pin'))
    yield


@pytest.fixture
def client(store,monkeypatch,tmp_path):
    monkeypatch.setenv('CHESS_COACH_LOG_DIR',str(tmp_path/'logs'))
    from src.app import app
    from src import coach
    coach.init()
    from fastapi.testclient import TestClient
    with TestClient(app) as client:yield client


def action(sid,uci='f7g7',request_id='one',lid='local'):
    return training.session_action(lid,sid,request_id,'move',uci)


def config(**kwargs):
    return {'goal':'练习一步杀','daily_count':2,'days':2,'themes':['mateIn1'],'rating_min':400,'rating_max':1600,**kwargs}


def personal_fixture():
    a=review.analyze_pgn(PERSONAL_PGN,'white',engine_depth=0)
    a['engine']['used']=True
    a['moves'][0].update(best={'uci':'f7g7','san':'Qg7#','pv_uci':['f7g7']},loss=1000,tag='blunder',cp_before=9990,cp_after=0)
    a['findings']=[{'ply':1,'kp_id':'k03','motif':'missed_mate','title':'错过一步杀','severity':95}]
    rid=db.save_review('local',{'headers':a['headers']},PERSONAL_PGN,'white',10,a)
    imported=personal.import_games('local',PERSONAL_PGN,'white',review_id=rid,analysis=a)
    return rid,imported,a


def test_additive_migration_backup_preserves_old_data(store):
    backup=Path(db.DB_PATH+'.before-training-v1.bak')
    assert backup.exists()
    with sqlite3.connect(backup) as c:
        assert c.execute("SELECT name FROM sqlite_master WHERE name='personal_game'").fetchone()
        assert not c.execute("SELECT name FROM sqlite_master WHERE name='training_schema'").fetchone()
    training.migrate()
    assert db.one('SELECT COUNT(*) n FROM training_schema')['n']==1
    assert db.one('SELECT COUNT(*) n FROM puzzle')['n']==7


def test_correct_session_idempotence_and_spaced_repetition(store):
    sid=training.start_session('local','lichess:mate0')['id']
    r=action(sid)
    assert r['correct'] and r['solved'] and r['ms']>=0
    assert action(sid)==r
    with pytest.raises(ValueError):action(sid,uci='g6f6')
    assert db.one('SELECT COUNT(*) n FROM attempt')['n']==1
    schedule=training.reviews('local')[0]
    assert schedule['streak']==1 and schedule['interval_days']==1
    sid2=training.start_session('local','lichess:mate0')['id'];action(sid2)
    assert training.reviews('local')[0]['interval_days']==2
    assert len(training.history('local'))==2


def test_wrong_then_solve_is_not_unassisted(store):
    sid=training.start_session('local','lichess:mate0')['id']
    r=action(sid,uci='g6f6')
    assert r['status']=='active' and not r['move_correct']
    r=action(sid,request_id='two')
    assert r['solved'] and not r['correct'] and r['errors']==1 and 'missed_mate' in r['error_types']
    assert training.reviews('local')[0]['lapses']==1
    assert training.reviews('local')[0]['interval_days']==pytest.approx(10/1440)


def test_hint_retries_count_once_and_do_not_credit_plan(store):
    training.apply_plan('local',config(),0)
    sid=training.start_session('local','lichess:mate0')['id']
    first=training.session_action('local',sid,'hint-one','hint')
    assert training.session_action('local',sid,'hint-one','hint')==first
    result=action(sid)
    assert result['hints']==1 and not result['correct'] and 'hint_used' in result['error_types']
    assert training.plan('local')['progress']['completed']==0


def test_three_errors_fail_once_and_preserve_move_history(store):
    sid=training.start_session('local','lichess:mate0')['id']
    for n in range(3):r=action(sid,'g6f6',str(n))
    assert r['status']=='failed' and r['errors']==3
    assert action(sid,request_id='after-finish')['status']=='failed'
    assert db.one('SELECT COUNT(*) n FROM attempt')['n']==1
    assert db.one('SELECT COUNT(*) n FROM training_answer')['n']==3


def test_server_checks_solution_and_plays_only_opponent_reply(store):
    sid=training.start_session('local','lichess:long')['id']
    first=action(sid,'g1f3')
    assert first['move_correct'] and first['cursor']==2 and first['opponent_uci']=='b8c6'
    result=action(sid,'f1c4','two')
    assert result['correct'] and result['status']=='completed'
    with pytest.raises(ValueError):action(sid,lid='someone-else')


def test_abandon_does_not_create_failure_or_fake_attempt(store):
    sid=training.start_session('local','lichess:mate0')['id']
    r=training.session_action('local',sid,'close','abandon')
    assert r['status']=='abandoned' and not r['attempt_id']
    assert db.one('SELECT COUNT(*) n FROM attempt')['n']==0
    assert not training.reviews('local')


def test_personal_mate_task_legal_alternative_and_ownership(store):
    rid,_,a=personal_fixture()
    assert training.refresh_personal('local')==1
    assert training.refresh_personal('local')==1
    rec=training.recommendations('local',mode='personal',review_id=rid)
    assert len(rec['items'])==1 and rec['items'][0]['rating'] is None
    key=rec['items'][0]['training_key']
    assert rec['items'][0]['origin']['review_id']==rid
    with pytest.raises(ValueError):training.exercise('other',key)
    sid=training.start_session('local',key)['id']
    assert action(sid,'f7f8')['correct'] # A different legal mate-in-one is accepted.
    assert not training.recommendations('local',mode='personal',rating_min=400,rating_max=1000)['items']
    personal.remove_review('local',rid)
    with pytest.raises(ValueError):training.exercise('local',key)


def test_unverified_or_non_mating_positions_not_converted(store):
    rid,imported,a=personal_fixture();a['engine']['used']=False
    personal.import_games('local',PERSONAL_PGN,'white',analysis=a)
    assert training.refresh_personal('local')==0


def test_recommendation_strict_filters_and_due_priority(store):
    rec=training.recommendations('local',themes=['pin'],rating_min=850,rating_max=950)
    assert [p['id'] for p in rec['items']]==['long']
    assert not training.recommendations('local',themes=['pin'],rating_min=1200,rating_max=1400)['items']
    with pytest.raises(ValueError):training.recommendations('local',themes=['invented'])
    sid=training.start_session('local','lichess:mate0')['id']
    for n in range(3):action(sid,'g6f6',str(n))
    with db.db() as c:c.execute('UPDATE training_review SET due_at=0')
    assert training.recommendations('local',mode='due')['items'][0]['id']=='mate0'
    training.set_review_state('local','lichess:mate0','archived')
    assert not training.recommendations('local',mode='due')['items']
    training.set_review_state('local','lichess:mate0','learning')
    assert training.recommendations('local',mode='wrong')['items']


def test_plan_progress_unique_items_and_confirmed_revisions(store):
    p=training.apply_plan('local',config(),0)
    task=p['tasks'][0]
    for key in ('lichess:mate0','lichess:mate0','lichess:mate1'):
        sid=training.start_session('local',key)['id'];action(sid)
    p=training.plan('local')
    assert p['progress']['completed']==2 and p['tasks'][0]['status']=='completed'
    assert training.summary('local')['attempts']==3
    suggestion=training.proposal('local',daily_count=3)
    assert training.plan('local')['revision']==1 and suggestion['requires_confirmation']
    training.apply_plan('local',suggestion['config'],1)
    assert db.one('SELECT COUNT(*) n FROM training_plan')['n']==2
    assert training.plan('local')['progress']['completed']==2
    assert training.plan('local')['progress']['carried_completed']==2
    with pytest.raises(ValueError):training.apply_plan('local',config(),1)


def test_repeated_one_puzzle_does_not_raise_difficulty(store):
    for n in range(6):action(training.start_session('local','lichess:mate0')['id'])
    assert training.recommendations('local')['practice_adjustment']==0
    for n in range(1,5):action(training.start_session('local','lichess:mate'+str(n))['id'])
    assert training.recommendations('local')['practice_adjustment']==100


def test_api_and_legacy_contract(client):
    result=client.post('/api/attempt',json={'puzzle_id':'mate0','correct':False,'ms':500})
    assert result.status_code==200 and set(result.json())=={'ok','progress','stats'}
    assert training.history('local')[0]['status']=='legacy'
    assert client.post('/api/training/plan',json={'config':config(),'base_revision':0}).status_code==409
    assert client.post('/api/training/plan',json={'config':config(),'base_revision':0,'confirmed':True}).status_code==200
    s=client.post('/api/training/sessions',json={'puzzle_key':'lichess:mate0'}).json()
    result=client.post('/api/training/sessions/'+s['id']+'/move',json={'request_id':'one','uci':'f7g7'})
    assert result.status_code==200 and result.json()['correct'] and result.json()['stats']['attempts']==2
    assert client.get('/api/training/sessions/'+s['id']+'/history').json()['items']
    assert client.get('/api/coach-v1/profile').json()['training']['attempts']==2
    stats=training.summary('local')
    assert stats['legacy_attempts']==1 and stats['verified_attempts']==1 and stats['unassisted_correct']==1


def test_agent_training_tools_are_readonly_and_proposal_not_applied(store):
    commands=[]
    server,names=coach_agent.register_tools({'review_id':None},lambda *a,**k:None,commands.append,'local')
    handlers=server['server'].tools
    async def run():
        r=await handlers['get_training_plan'].handler({});assert not r.get('isError')
        r=await handlers['recommend_puzzles'].handler({'themes':['mateIn1'],'limit':2});assert not r.get('isError')
        data=json.loads(r['content'][0]['text'])
        for item in data['items']:
            assert 'solution' not in item and 'pre' not in item
            assert chess.Board(item['fen']).turn==chess.WHITE
            assert item['fen_scope']=='exercise_start_after_setup_move'
        r=await handlers['propose_plan_update'].handler({'goal':'练一步杀','daily_count':3});assert not r.get('isError')
    asyncio.run(run())
    assert commands[0]['action']=='propose_plan_update'
    assert db.one('SELECT COUNT(*) n FROM training_plan')['n']==0
    assert db.one('SELECT COUNT(*) n FROM training_proposal')['n']==0


def test_quit_after_error_preserves_wrong_queue(store):
    sid=training.start_session('local','lichess:mate0')['id']
    action(sid,'g6f6')
    result=training.session_action('local',sid,'close','abandon')
    assert result['status']=='failed' and 'abandoned' in result['error_types']
    assert training.reviews('local')[0]['lapses']==1
    assert training.summary('local')['attempts']==1


def test_completed_personal_not_immediately_recommended_in_mixed_mode(store):
    rid,_,_=personal_fixture();training.refresh_personal('local')
    key=training.recommendations('local',mode='personal')['items'][0]['training_key']
    action(training.start_session('local',key)['id'])
    assert all(p['training_key']!=key for p in training.recommendations('local')['items'])
    assert training.recommendations('local',mode='personal')['items'] # Explicit replay remains available.


def test_matured_reviews_return_when_due(store):
    for n in range(3):action(training.start_session('local','lichess:mate0')['id'])
    assert training.reviews('local')[0]['state']=='mastered'
    with db.db() as c:c.execute('UPDATE training_review SET due_at=0')
    assert training.recommendations('local',mode='due')['items'][0]['id']=='mate0'


def test_legal_alternative_mate_in_lichess_puzzle_is_not_marked_wrong(store):
    sid=training.start_session('local','lichess:mate0')['id']
    assert action(sid,'f7f8')['correct']


def test_session_transaction_rolls_back_if_attempt_write_fails(store):
    sid=training.start_session('local','lichess:mate0')['id']
    with patch.object(db,'insert_attempt',side_effect=sqlite3.OperationalError('simulated failure')):
        with pytest.raises(sqlite3.OperationalError):action(sid)
    assert db.one('SELECT status FROM training_session WHERE id=?',(sid,))['status']=='active'
    assert db.one('SELECT COUNT(*) n FROM training_answer')['n']==0
    assert action(sid)['correct']


def test_old_plan_history_retained_and_only_matching_proposal_applied(store):
    suggestion=training.reconcile('local','test')
    training.apply_plan('local',config(),0)
    old=db.one('SELECT status FROM training_proposal WHERE reason=?',('test',))
    assert old['status']=='superseded'
    assert db.one("SELECT COUNT(*) n FROM training_proposal WHERE reason='user_confirmed_plan' AND status='applied'")['n']==1


def test_daily_puzzle_rotates_without_a_plan(store,monkeypatch):
    from src.training_api import daily
    monkeypatch.setattr(training, 'today', lambda: '2026-12-31')
    first = daily()
    assert first['day'] == '2026-12-31'
    assert first['puzzle']['solution']
    assert daily() == first
    monkeypatch.setattr(training, 'today', lambda: '2027-01-01')
    assert daily()['puzzle']['id'] != first['puzzle']['id']
