"""Real Stockfish integration, cancellation, history and source-tree contracts."""
import threading
import time

import chess
import pytest

from src import db, engine, engine_service as service
from src.analysis_board import SessionIn, create_session, validate_tree


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', str(tmp_path / 'analysis.db'))
    monkeypatch.setattr(service, 'BUDGET_DIR', str(tmp_path / 'budget'))
    db.init_db()
    if not engine.available():
        pytest.skip('Stockfish binary not installed')


def wait_for(predicate, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate(): return
        time.sleep(.025)
    assert predicate(), 'integration deadline exceeded'


def test_real_engine_progress_cache_and_single_pv(isolated):
    updates = []
    result = service.analyse_position(chess.STARTING_FEN, depth=8, progress=updates.append)
    assert result['status'] == 'ok' and result['depth'] == 8
    assert len({u['depth'] for u in updates}) > 2
    assert all(u['multipv'] == 1 for u in updates)
    probe = chess.Board()
    for uci in result['pv_uci']: probe.push_uci(uci)
    cached = service.analyse_position(chess.STARTING_FEN, depth=8)
    assert cached['cache']['hit'] and cached['engine']['id']
    shallower = service.analyse_position(chess.STARTING_FEN, depth=5)
    assert shallower['cache']['hit'] and shallower['depth'] == 8


def test_real_stop_resume_and_two_clients(isolated):
    manager = service.RealtimeManager()
    first = manager.start(1, client_id='a', fen=chess.STARTING_FEN, target=30, multipv=4)
    search = manager.sessions[first['session_id']]
    wait_for(lambda: search.last_depth >= 5)
    assert search.latest['multipv'] == 1
    manager.stop(first['session_id'])
    search.thread.join(3)
    assert not search.thread.is_alive()
    assert search.state == 'cancelled'
    manager.resume(first['session_id'], target=8)
    search.thread.join(10)
    assert search.last_depth >= 8
    assert manager.start(1, client_id='a', fen=chess.STARTING_FEN, target=4)['status'] == 'stale'
    other = manager.start(1, client_id='b', fen=chess.STARTING_FEN, target=4)
    manager.sessions[other['session_id']].thread.join(10)
    assert manager.status(other['session_id'])['latest']['status'] == 'ok'


def test_realtime_preempts_batch_and_batch_resumes(isolated):
    batch = []
    thread = threading.Thread(target=lambda: batch.append(service.analyse_position(
        chess.STARTING_FEN, depth=15, priority='batch', use_cache=False)))
    thread.start()
    time.sleep(.25)
    realtime = service.RealtimeSearch(chess.STARTING_FEN, target=5)
    realtime.start()
    realtime.thread.join(8)
    assert not realtime.thread.is_alive() and realtime.latest['status'] == 'ok'
    thread.join(20)
    assert not thread.is_alive() and batch[0]['status'] == 'ok'


def test_complete_source_tree_and_exploration_are_separate():
    pgn = '[Event "Tree fixture"]\n\n1. e4 {keep} (1. d4 d5) e5 2. Nf3 *'
    source = create_session(SessionIn(type='pgn', pgn=pgn, selected_history=['d2d4', 'd7d5']))
    assert len(source['nodes']) == 6
    assert source['nodes'][source['selected_id']]['uci'] == 'd7d5'
    expanded = create_session(SessionIn(type='pgn', pgn=pgn, exploration_history=['e2e4','c7c5']))
    assert expanded['source']['hash'] == source['source']['hash']
    assert expanded['source']['pgn'] == pgn
    assert expanded['nodes'][expanded['selected_id']]['origin'] == 'user'
    validated = validate_tree(expanded)
    assert len(validated['nodes']) == 7
    bad = dict(expanded, nodes={**expanded['nodes']})
    bad['nodes']['root'] = {**bad['nodes']['root'], 'children':['root']}
    with pytest.raises(ValueError): validate_tree(bad)


def test_repetition_claim_is_available_not_automatic_terminal(isolated):
    history = ['g1f3','g8f6','f3g1','f6g8'] * 2
    result = service.analyse_position(initial=chess.STARTING_FEN, history=history, depth=4)
    assert result['draw_claim'] and not result['terminal']
    automatic = service.analyse_position(initial=chess.STARTING_FEN, history=history * 2, depth=4)
    assert automatic['terminal_kind'] == 'fivefold_repetition'


def test_saved_decode_cannot_search_and_retains_full_concepts(monkeypatch):
    from src import decode_saved
    def forbidden(*args, **kwargs): raise AssertionError('Decode attempted a search')
    monkeypatch.setattr(service, 'analyse_position', forbidden)
    monkeypatch.setattr(engine, '_get', forbidden)
    result = decode_saved.decode_path(chess.STARTING_FEN, ['e2e4','e7e5'], ['r','a','b'])
    assert result['searches'] == 0
    assert result['raw_concept_analysis']['evaluated'] == result['raw_concept_analysis']['expected'] == 30
    line = result['lines'][0]
    assert len(line['positions']) == 3
    assert len(line['positions'][1]['concept_observations']) == 60  # both colours
    assert line['positions'][1]['source_node_id'] == 'a'


def test_pgn_unknown_tokens_and_illegal_tree_moves_rejected():
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        create_session(SessionIn(type='pgn',pgn='1. e4 e9 e5 *'))
    tree = {'root_id':'r','nodes':{'r':{'fen':chess.STARTING_FEN,'children':['c']},
                                 'c':{'uci':'e2e5','children':[]}}}
    with pytest.raises(ValueError): validate_tree(tree)


def test_application_shutdown_stops_real_search(isolated):
    from fastapi.testclient import TestClient
    from src.app import app
    with TestClient(app) as client:
        started=client.post('/api/analysis-board/realtime/start',json={
            'client_id':'shutdown-fixture','request_id':1,'fen':chess.STARTING_FEN,'target':30}).json()
        search=service.REALTIME.sessions[started['session_id']]
        wait_for(lambda:search.last_depth>=4)
    assert not search.thread.is_alive()
