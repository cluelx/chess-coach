"""Offline fault contracts; not a substitute for real CodeBuddy/UI acceptance."""
import asyncio
import pytest
from src import academy_plans as plans, academy_works as works, coach_curate as curate, coach_context as cc, coach_aux as aux
from src import db,personal,learning_system as ls

@pytest.fixture(autouse=True)
def sandbox(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'repair.db'));db.init_db();personal.migrate();db.ensure_learner('local')

def test_negations_never_grant_plan_writes():
    assert aux.rule('不要制定学习计划，只解释这步为什么要出马',{}).intent=='position'
    assert aux.draft_denied('学习计划先不要修改','plan')
    assert not aux.draft_denied('不要联网，请制定学习计划','plan')

def test_semantic_answer_not_lexically_replaced(monkeypatch):
    async def fake(*args):
        return aux.Intent(intent='answer',deliverable='解释已有安排',rewritten='解释排课理由'),{'status':'ok'}
    monkeypatch.setattr(aux,'call',fake)
    value,_=asyncio.run(aux.interpret('为什么学习计划这样排？',{}, {},[],None,aux.ModelSettings()))
    assert value.intent=='answer'

def test_curator_abstains_and_ignores_unknown_id(monkeypatch):
    candidates=[dict(kind='article',id='good',title='典型伦敦体系兵形',summary='伦敦体系封闭中心的子力发展'),
                dict(kind='opening',id='line',title='线路'),dict(kind='web',id='noise',title='配件促销')]
    async def fake(cfg,prompt,body,schema,opts):
        assert 'tools' not in body and len(body['candidates'])==3
        return schema.model_validate({'choices':[dict(id=i,group='兵形',reason='展示中央兵链') for i in ('good','forged','line')]}),{'status':'ok'}
    monkeypatch.setattr(aux,'call',fake)
    scores,_=asyncio.run(curate.finalize(candidates,'学习伦敦体系',{},aux.ModelSettings(),{}))
    assert list(scores)==['good']
    rows=curate.pick(candidates,'配件促销',scores,intent='resources',original='学习伦敦体系')
    assert {r['id'] for r in rows if r['tier']=='priority'}=={'good'}
    assert next(r for r in rows if r['id']=='line')['tier']=='line'

def test_resource_identity_including_old_web_and_tutorial_anchor():
    url='https://m.bilibili.com/video/BV1Se411D7QD?p=2&tracker=discard';r=ls.resource('local','web','伦敦体系',url)
    assert r['kind']=='video' and r['id']==ls.resource('local','video','标题不决定身份',url)['id']
    assert cc.source_key(r)==cc.source_key({'kind':'tutorial','id':'t','source_url':url})
    assert cc.source_key({**r,'start_s':10})!=cc.source_key(r)

def test_course_has_teaching_not_only_moves():
    piece=dict(title='开局先争中心',text='只列棋步',san='e4 d5')
    with pytest.raises(ValueError,match='objective'):works.check_lesson(works.Proposal(kind='lesson',title='测试',parts=[piece]))
    piece.update(text='白兵推进到中心，为轻子开通路线。黑方立即用后兵挑战中心，白方现在需要比较交换与保持张力。',objective='辨别中心兵争夺的两种处理',activity='分别走出交换和推进，指出哪方获得新的发展节奏。',check='交换引出黑后，白方可以出马同时攻击后。推进则保留黑后的原位。')
    works.check_lesson(works.Proposal(kind='lesson',title='示例',parts=[piece]))
    with pytest.raises(ValueError,match='重复'):works.check_lesson(works.Proposal(kind='lesson',title='示例',parts=[piece,piece]))
    piece['san']='e4 e4'
    with pytest.raises(works.HTTPException):works.propose('local',works.Proposal(kind='lesson',title='非法例子',parts=[piece]))

def test_append_retains_original_id_and_history_and_is_idempotent():
    def task(key,goal):return dict(key=key,goal=goal,day=1,minutes=10)
    a=plans.make_draft('local','旧计划',[task('course:0','熟悉棋盘')],0);plans.adopt(a['id'],plans.Confirm(confirmed=True))
    b=plans.make_draft('local','新计划',[task('course:8','练习应将')],1)
    take=plans.adopt(b['id'],plans.Confirm(confirmed=True,merge=True))
    view=plans.overview('local');assert view['active']['tasks'][0]['id']==a['tasks'][0]['id']
    assert [t['day'] for t in view['active']['tasks']]==[1,2]
    assert plans.adopt(b['id'],plans.Confirm(confirmed=True,merge=True))=={'active':take['active'],'reused':True}
    assert plans.version(a['id'])['tasks']==a['tasks']

def test_enough_checks_distinct_topic_evidence_not_raw_count():
    items=[{'kind':'article','title':'伦敦体系进阶','id':str(i)} for i in range(6)]
    assert curate.enough(items,'伦敦体系',(), 'resources')
    assert not curate.enough(items*10,'西西里防御',(), 'resources')
    assert not curate.enough(items,'伦敦体系',(), 'video')


def test_lesson_finalizer_persists_only_valid_structured_teaching(monkeypatch):
    payload=dict(title='斯堪的纳维亚：带节奏出子',parts=[dict(title='交换并发展',objective='指出白方出马的两个作用',text='黑后过早来到棋盘中央。白马从后翼出动既控制中心又攻击后，逼对手花一拍移动同一枚棋子。',san='e4 d5 exd5 Qxd5 Nc3',activity='回放到黑后吃兵，请先猜白棋下一着。',check='白走 Nc3，同时发展并攻击 d5 的黑后。')])
    async def fake(cfg,prompt,body,schema,opts):
        assert cfg.assistant_model==cfg.coach_model and 'saved_evidence' in body
        return schema.model_validate(payload),{'status':'ok','actual_model':'test-double'}
    monkeypatch.setattr(aux,'call',fake)
    def invoke():return asyncio.run(works.compose_lesson('local','请教我斯堪的纳维亚防御',[],aux.ModelSettings(assistant_enabled=False),{}))
    valid,meta=invoke();assert valid and valid['parts'][0]['san'].endswith('Nc3')
    payload['parts'][0]['san']='e4 e4'
    invalid,meta=invoke();assert invalid is None and meta['status']=='rejected_quality'
    assert len(works.works()['items'])==1


def test_starting_board_is_not_evidence_of_position_intent(monkeypatch):
    prompt='我想学习如何识别对方没有保护的棋子，请教我。'
    async def fake(*args):return aux.Intent(intent='position',deliverable='分析棋盘',rewritten=prompt),{'status':'ok'}
    monkeypatch.setattr(aux,'call',fake);ctx={'fen':'starting fixture'}
    assert aux.rule(prompt,ctx).intent=='lesson'
    result,_=asyncio.run(aux.interpret(prompt,ctx,{},[],None,aux.ModelSettings()))
    assert result.intent=='lesson' and aux.rule('你好',ctx).intent=='answer'


def test_follow_up_only_new_separate_from_retaining_prior_selections():
    assert curate.continuation('在已有的之外再找几部，避免重复。')=='new_only'
    assert curate.continuation('继续找一些，保留以前推荐的版本。')=='append'
    assert curate.continuation('第二个不错，其他换一批。')=='replace'


def test_impossible_queen_line_in_actual_scandinavian_example_rejected():
    p=works.Part(title='中心争夺',text='黑 Qa5 退到安全格并保留对 d4 的压力。',san='e4 d5 exd5 Qxd5 Nc3 Qa5 d4')
    with pytest.raises(ValueError,match='Qa5'):works.verify_geometry(p)
    works.verify_geometry(p.model_copy(update={'text':'黑 Qa5 攻击 c3 马，后仍可能被骚扰。'}))

def test_opening_fact_sheet_and_nonexistent_pawn():
    notes=works.board_notes('1. e4 d5 2. exd5 Qxd5 3. Nc3 Qa5')
    assert notes[3]['san']=='Qxd5' and notes[3]['captured']=='P' and 'd5' not in notes[3]['black_pawns']
    assert 'd5:q' in notes[4]['attacked_enemy_pieces']
    p=works.Part(title='交换后的中心',text='白马出动。此时d5兵弱且难守。',san='e4 d5 exd5 Qxd5 Nc3 Qa5')
    with pytest.raises(ValueError,match='d5'):works.verify_geometry(p)

def test_intro_shortlist_keeps_real_overflow_for_followups_and_honors_explicit_count():
    items=[dict(id=str(i),kind='video',title='伦敦体系入门 '+str(i),url='https://example.org/'+str(i),summary='国际象棋') for i in range(8)]
    short=curate.pick(items,'',{},intent='video',original='找些伦敦体系入门视频')
    assert len([r for r in short if r['tier']=='priority'])==3
    assert len([r for r in short if r['tier']=='candidate'])==5
    explicit=curate.pick(items,'',{},intent='video',original='找六部伦敦体系入门视频')
    assert len([r for r in explicit if r['tier']=='priority'])==6

def test_instructional_examples_are_legal_and_distinguish_loose_from_free():
    import chess
    examples=[]
    for q in ['我想学习伦敦体系','请教我斯堪的纳维亚防御','如何发现没有保护的棋子']:
        found=works.instructor_examples(q);assert len(found)==2
        for item in found:
            board=chess.Board(item.get('fen') or chess.STARTING_FEN);assert board.is_valid()
            for move in item['san'].split():board.push_san(move)
            assert board.is_valid()
        examples.extend(found)
    loose,protected=examples[-2:]
    for item,guard in [(loose,False),(protected,True)]:
        board=chess.Board(item['fen'])
        assert bool(board.attackers(chess.BLACK,chess.D5))==guard and board.is_attacked_by(chess.WHITE,chess.D5)
    assert works.instructor_examples('如何练成双象杀王')==[]

def test_chinese_daily_time_and_duration_in_natural_plans():
    assert plans.stated_duration('我想每晚花二十分钟，用一星期把基础打牢。')==(7,20)
    assert plans.stated_duration('七天每天20分钟练题')==(7,20)
    assert plans.stated_duration('两周，每天十五分钟')==(14,15)
    assert plans.stated_duration('拟一份入门计划')==(None,None)

def test_plan_writer_never_accepts_unknown_material_and_drafts_once(monkeypatch):
    monkeypatch.setattr(plans,'overview',lambda lid:{'revision':3})
    monkeypatch.setattr(plans,'catalog',lambda lid:[dict(key='course:8',kind='course',title='应将课')])
    monkeypatch.setattr(plans.ls,'preferences',lambda lid:{'answers':{'minutes_per_day':20}})
    saved=[]
    def make(lid,title,rows,revision):
        assert revision==3 and rows[0]['key']=='course:8'
        saved.append(rows);return {'id':'draft','tasks':rows}
    monkeypatch.setattr(plans,'make_draft',make)
    calls=[]
    async def model(cfg,prompt,body,schema,opts):
        calls.append(list(body))
        pos=9 if len(calls)==1 else 0
        return schema(title='应将实练计划',tasks=[dict(day=1,material=pos,minutes=20,goal='回放应将位置并指出解将方式')]),{'status':'ok','actual_model':'test-double'}
    monkeypatch.setattr(aux,'call',model)
    result,meta=asyncio.run(plans.compose_plan('fixture','给我1天每天20分钟的课程计划',aux.ModelSettings(),{}))
    assert result['id']=='draft' and len(saved)==1 and len(calls)==2 and meta['correction_count']==1

@pytest.mark.parametrize('text',[
    '我想每晚花二十分钟，用一星期把基础打牢。能不能把看课、练题和下一盘棋搭配起来，给我一份能直接用的安排？',
    '我每天能学半小时，请你给我排一份时间表。',
    '每周三次训练，把这几门课排进一周计划。',
])
def test_schedule_request_survives_missing_or_off_topic_auxiliary(monkeypatch,text):
    for wrong in (None,aux.Intent(intent='answer',deliverable='简述安排',rewritten='简要回答')):
        async def called(*args):return wrong,{'status':'timeout' if wrong is None else 'ok'}
        monkeypatch.setattr(aux,'call',called)
        picked,_=asyncio.run(aux.interpret(text,{}, {},[],None,aux.ModelSettings()))
        assert picked.intent=='plan' and picked.rewritten==text

@pytest.mark.parametrize('text',['给我解释下原来的安排，不要重新安排','这个日程为什么这么排？','只说这步，不需要学习计划','帮我理解一下已有时间表','不用安排，推荐视频就好'])
def test_schedule_questions_never_imply_authorization(text):
    assert not aux.requests_schedule(text)

def test_historical_action_cards_use_persisted_receipts_not_current_revision():
    import json
    from src.coach_agent import current_card_states
    t=lambda key:dict(key=key,goal='按步观察',day=1,minutes=10)
    a=plans.make_draft('local','第一周',[t('course:0')],0)
    b0={'action':'propose_curriculum','ref':a['id']}
    def ctx(cmd):return [{'role':'assistant','context':json.dumps({'ui_proposals':[cmd]})}]
    def read(cmd):return json.loads(current_card_states('local',ctx(cmd))[0]['context'])['ui_proposals'][0]
    assert 'adopted_as' not in read(b0)
    plans.adopt(a['id'],plans.Confirm(confirmed=True))
    b=plans.make_draft('local','第二周',[t('course:8')],1)
    active=plans.adopt(b['id'],plans.Confirm(confirmed=True,merge=True))['active']
    assert read(b0)['adopted_as']==a['id']
    assert read(dict(b0,ref=b['id']))['adopted_as']==active!=b['id']
    wid='9'*32
    f={'action':'propose_work','kind':'lesson','ref':wid,'version':1}
    assert 'favorite_as' not in read(f)
    saved=ls.resource('local','course','课程',source_id=wid+':1')
    assert read(f)['favorite_as']==saved['id'] and 'favorite_as' not in read(dict(f,version=2))

def test_concrete_capture_timing_distinguishes_capture_from_recapture():
    part=works.Part(text='2.exd5后，原白e兵与黑d兵均已消失；随后黑后回吃。',title='对照教材',san='e4 d5 exd5 Qxd5 Nc3')
    with pytest.raises(ValueError,match='白e兵在d5'):works.verify_geometry(part)
    for body in ('2.exd5后，白e兵还在d5；2...Qxd5后，原白e兵和黑d兵都已消失。',
                 '2.exd5后，不是说白e兵和黑d兵都已消失；回吃尚未发生。'):
        works.verify_geometry(part.model_copy(update={'text':body}))
    tracks=works.exchange_timeline('e4 a6 e5 d5 exd6')
    assert tracks[-1]['captured_original_pawn']=='黑d兵' and tracks[-1]['remaining']['白e兵']=='d6'

def test_bishop_development_cannot_be_moved_after_own_pawn_blocks_it():
    p=works.Part(title='伦敦练习',text='白以d4、Nf3、e3稳住中心，再把c1象放到f4。',san='d4 Nf6 Nf3 g6 Bf4 Bg7 e3 d6')
    with pytest.raises(ValueError,match='Bf4 在 e3 之前'):works.verify_geometry(p)
    works.verify_geometry(p.model_copy(update={'text':'示范中先走Bf4，再走e3。白兵停在e3后，就会挡住从c1向f4的斜线。'}))

def test_research_confirmation_and_real_position_prevent_spurious_permission_questions(monkeypatch):
    phrase='请深入研究这局棋，区分棋盘事实与判断'
    ctx={'route':'analysis','fen':'rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2','confirmed_research_plan':'核对当前 PGN，仅限本地证据'}
    async def premature(*args):
        return aux.Intent(intent='research',deliverable='局面研究',rewritten=phrase,clarification='当前没有列出本地资料，是否仅依据给定局面继续？'),{'status':'ok'}
    monkeypatch.setattr(aux,'call',premature)
    async def run(context,ref):return (await aux.interpret(phrase,context,{},[],ref,aux.ModelSettings()))[0]
    assert not asyncio.run(run(ctx,None)).clarification
    assert asyncio.run(run({**ctx,'confirmed_research_plan':''},None)).clarification
    assert asyncio.run(run(ctx,{'missing':True})).clarification
    assert aux.source_context({},ctx,[])['confirmed_research_plan']==ctx['confirmed_research_plan']

def test_local_fallback_recognizes_scoped_day_change_but_not_a_prohibition():
    assert aux.rule('第二天只有十分钟，帮我只调整第二天，别重做其他六天。',{}).intent=='plan'
    assert not aux.requests_day_change('请不要修改第2天，它已经是10分钟了')

def test_evidence_refs_bind_initial_board_and_complete_moves_without_free_transcription():
    items=works.instructor_examples('如何识别没有保护的棋子')
    for idx,e in enumerate(items,1):e['example_ref']='E'+str(idx)
    make=lambda **kw:works.AuthoredPart(title='识别回吃',text='在吃子前标记双方攻击者，判断对方能用哪枚兵回吃',**kw)
    a,b=works.ground_examples([make(example_ref='E1'),make(example_ref='E2')],items)
    assert a.san=='exd5' and b.san=='Qxd5 exd5' and a.fen==items[0]['fen'] and b.fen==items[1]['fen']
    for p in (a,b):works.verify_geometry(p);assert 'example_ref' not in p.model_dump()
    for parts in ([make(example_ref='E9')],[make(example_ref='E1'),make(example_ref='E1')],[make(example_ref='E2',san='Qxd5 e5')],[make(example_ref='E1',fen=items[1]['fen'])]):
        with pytest.raises(ValueError):works.ground_examples(parts,items)
    # No references are needed for a newly authored unrelated course. Keep its actual authored moves.
    only,=works.ground_examples([make(san='e4 e5 Nf3')],[]);assert only.san=='e4 e5 Nf3'
    with pytest.raises(ValueError,match=r'第2半步 e4'):works.verify_geometry(only.model_copy(update={'san':'e4 e4'}))

def test_scoped_restriction_does_not_hide_plan_draft_tool():
    assert aux.may_draft_schedule('只动第二天，缩短到十分钟，不要重做其他六天。')
    assert not aux.may_draft_schedule('不要修改第二天，十分钟也不用调。')
    assert not aux.may_draft_schedule('请只解释原来的计划。')

@pytest.mark.parametrize('wording,expected',[
 ('帮我找些适合入门的伦敦体系视频，用途和推荐理由标清楚。','video'),
 ('推荐伦敦体系视频和文章，按用途分类。','resources'),
 ('帮我找几本书，不要视频。','resources'),
])
def test_explicit_video_request_restores_underspecified_aux_without_overriding_mixed_or_negative(monkeypatch,wording,expected):
    async def weak(*args):return aux.Intent(intent='resources',deliverable='推荐各类资料',rewritten='学习资料'),{'status':'ok'}
    monkeypatch.setattr(aux,'call',weak)
    got,_=asyncio.run(aux.interpret(wording,{}, {},[],None,aux.ModelSettings()))
    assert got.intent==expected

def test_video_shortlist_numbers_and_chat_references_match_the_same_evidence(monkeypatch):
    import json
    from src import coach_research as cr
    r=lambda n,title,tier:dict(id=str(n),title=title,url='https://www.bilibili.com/video/BVfixture'+str(n),kind='video',topic='不同用途',reason='标题及简介与伦敦体系相符',tier=tier)
    ranked=[r(2,'先建立概念','priority'),r(1,'面对不同应手','priority'),r(3,'未核实的候选','candidate')]
    text=curate.video_digest(ranked,'local')
    assert '没有联网' in text and '1. [先建立概念]' in text and '2. [面对不同应手]' in text and '未核实的候选' not in text
    assert [p.get('recommendation_number') for p in ranked]==[1,2,None]
    monkeypatch.setattr(works.db,'query',lambda *args:[{'context':json.dumps(dict(resources=[ranked[1],ranked[2],ranked[0]]))}])
    assert cr.previous_reference('synthetic','第二个不错')['id']=='1'

def test_new_player_material_policy_preserves_prior_and_explicit_advanced_choices():
    mix=[{'key':'course:0','kind':'course'},{'key':'puzzle:a','kind':'puzzle','rating':550},{'key':'puzzle:b','kind':'puzzle','rating':1412}]
    new={'level':'从零开始'}
    assert [r['key'] for r in plans.beginner_materials(mix,new)]==['course:0','puzzle:a']
    assert plans.beginner_materials(mix,new,keep=['puzzle:b'])==mix
    assert plans.beginner_materials(mix,new,'我要挑战1400分战术题')==mix
    assert plans.beginner_materials(mix,{'level':'有棋谱，想系统复盘'})==mix

def test_local_intro_reads_real_bundled_chapters_without_optional_index():
    query='现在仅用本地资料介绍基础残局，不要联网。'
    rows=curate.built_in_readings(query)
    assert ['first-game:9','first-game:10','first-game:13']==[r['source_id'] for r in rows]
    assert [r['example'].split('：')[0] for r in rows]==['Qg7#','Qf7','b8=Q']
    assert all(r['local_url'].startswith('/#/first-game?section=') for r in rows)
    assert not curate.built_in_readings(query,{'chapters':[]})
    assert not curate.built_in_readings('仅找我的收藏，我的基础残局个人笔记')
    assert not curate.built_in_readings('讲菲利多车兵残局的高级细节')

def test_only_one_day_is_a_transactional_boundary_not_a_model_promise():
    q='第二天只有十分钟，帮我只调整第二天，别重做其他六天。'
    assert plans.editable_day(q)==2
    assert plans.editable_day('只把第十一天改成15分钟，其余不变')==11
    for s in ['只调整第2天至第4天','只调整第二和第三天','请重新制定一周计划','为什么选第二天？']:
        assert plans.editable_day(s) is None
    material=plans.catalog('local')[0]['key']
    original=plans.make_draft('local','初学周计划',[dict(day=n,key=material,minutes=20,goal='真实旧目标'+str(n)) for n in (1,2,3)],0)
    old=original['tasks'];rows=[dict(t,goal='模型误改，包括非目标日期',minutes=10) for t in old]
    newer=plans.make_draft('local','只改第二天',rows,original['revision'],edit_day=2)
    assert newer['tasks'][0]==old[0] and newer['tasks'][2]==old[2]
    assert newer['tasks'][1]['id']==old[1]['id'] and newer['tasks'][1]['minutes']==10
    # Compact patches work too. Moving an unrelated task under the edited day is forbidden.
    assert plans.scoped_day_rows(old,[rows[1]],2)[0][0] is old[0]
    with pytest.raises(ValueError,match='其他日期'):plans.scoped_day_rows(old,[dict(rows[0],day=2)],2)
    with pytest.raises(ValueError,match='具体任务'):plans.scoped_day_rows(old,[rows[0]],2)

def test_position_grounding_uses_displayed_ply_and_separates_defenders_from_empty_squares():
    import chess
    from src.coach_board_facts import board_facts,verify_occupancy
    b=chess.Board();uci=[]
    for san in ('e4','e5','Nf3'):
        m=b.parse_san(san);uci.append(m.uci());b.push(m)
    ctx={'fen':b.fen(),'history':uci+['b8c6'],'ply':3};facts=board_facts(ctx)['last_move']
    assert board_facts({**ctx,'ply':0,'history':uci,'route':'#/analysis'})['last_move']==facts
    assert 'last_move' not in board_facts({**ctx,'history':['b1a3'],'ply':1})
    assert facts['from']=='g1' and facts['from_now']=='空格'
    assert 'g1' in facts['empty_controlled'] and 'e5:黑兵' in facts['enemy_occupied'] and 'd2:白兵' in facts['friendly_occupied']
    original='白马 f3 攻击 **e5 黑兵**，并控制 d4、g5、h4；d2、e1、g1、h2 是己方棋子或兵，不属于可攻击的空格。'
    fixed,n=verify_occupancy(original,ctx);assert n==1 and 'g1为空格' in fixed and '不属于可攻击的空格' not in fixed and 'e5 黑兵' in fixed
    for text in ('假如改走 2.Bc4，f3、g1 都是白方棋子。','白马 f3 攻击 e5；d2、e1、h2 是己方棋子。'):
        assert verify_occupancy(text,ctx)==(text,0)
    assert 'last_move' not in board_facts({'fen':b.fen()})
    assert board_facts({'fen':chess.STARTING_FEN,'route':'#/agent','history':[]})=={}
    assert 'pieces' in board_facts({'fen':chess.STARTING_FEN,'route':'#/analysis','history':[]})


def test_actual_london_single_destination_claim_is_not_a_forced_move():
    import chess
    line=works.instructor_examples('伦敦体系')[0]['san']
    part=works.Part(title='马的位置',text='c3已经有兵，b1马只能走d2，不能跳进己兵所在的c3。',san=line,check='b1的白马唯一合法落点是d2。')
    with pytest.raises(ValueError,match='合法落点a3'):works.verify_geometry(part)
    safe=works.legal_choice_clauses(part,repair=True)
    assert all('也可合法走到a3' in t and '只能走' not in t for t in (safe.text,safe.check))
    works.verify_geometry(safe)
    assert '只能' in part.text # no mutation or rewrite of an adopted earlier version
    b=chess.Board()
    for word in line.split()[:10]:b.push_san(word)
    assert {m.uci() for m in b.legal_moves if m.from_square==chess.B1}=={'b1a3','b1d2'}
    # In this distinct position own pawns occupy a3 AND c3; d2 really is the only knight move.
    forced=part.model_copy(update={'fen':'7k/8/8/8/8/P1P5/8/1N4K1 w - - 0 1','san':'Nd2','text':'b1马只能走d2。'})
    assert works.legal_choice_clauses(forced,repair=True).text==forced.text
    hypothesis=part.model_copy(update={'text':'如果a3也被白兵堵住，b1马只能走d2。'})
    assert works.legal_choice_clauses(hypothesis,repair=True).text==hypothesis.text

def test_novice_video_order_starts_with_introduction_and_explicit_retained_item_wins():
    rows=[dict(id=str(i),kind='video',title=title,url='https://example.org/'+str(i),platform='演示来源') for i,title in
          enumerate(('伦敦体系 EP4 · 偏变','新手之友：伦敦体系','伦敦体系主线','伦敦体系实战示范'))]
    pick=lambda kept:[r for r in curate.pick(rows,'',{},intent='video',original='找伦敦体系入门视频',prior=kept) if r['tier']=='priority']
    assert pick(())[0]['id']=='1'
    assert pick(('0',))[0]['id']=='0'

def test_history_job_timing_is_preserved_without_inventing_zero():
    import json
    from src import coach_agent as ca
    ls.migrate()
    cid=ca.new_conversation()['id'];lid=db.local_learner_id()
    with db.db() as c:
        c.execute('INSERT INTO coach_job VALUES(?,?,?,?,?,?,?,?,?,?)',('elapsed',lid,'coach_agent','completed',json.dumps({'conversation_id':cid}),'{}','{}',None,100.25,112.75))
    seen=ca.conversation(cid)['jobs'][0]
    assert seen['updated_at']-seen['created_at']==12.5
