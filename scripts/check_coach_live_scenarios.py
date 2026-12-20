"""Manually invoked live tests. Isolated SQLite snapshots. No service startup."""
from pathlib import Path
import sys,os,asyncio,time,json,tempfile,sqlite3
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
if len(sys.argv)!=3 or sys.argv[1]!='--personal-live':
 raise SystemExit('This sends personal context to the configured model. Usage: --personal-live eco|study|sim|archive|engine|course|scanner|trend|memory|delete|conflict|loss|bili|finish|cancel')
case=sys.argv[2]
q,p={
'archive':('从我收藏的“测试研究U15”里找回两篇材料及原来的学习建议，只查收藏，别联网。',''),
'conflict':('我更喜欢中文教程',''),

'finish':('只用本地找一些伦敦体系教材，整理来源。','只用本地，先查开局和本地视频，整理来源。'),
'cancel':('只用本地找一些西西里防御的教材','只用本地，检索教程。'),

'trend':('只用本地数据，我最近28天比前28天的表现有改善吗？看开中残局，区分样本多少。','只用本地数据，比较两组个人决策。'),
'scanner':('帮我找一些B站的斯堪的纳维亚防御视频。','查找本地教程，搜索 B 站视频，按主题整理'),

'memory':('请把长期记忆里「测试偏好U15」改为测试偏好U15，优先中文视频。只提案不直接保存。',''),
'delete':('请删除测试偏好U15这条记忆，等我确认。',''),
'sim':('找出与当前局面相同或相似的个人棋局，查找本地教程里相同的局面，给出时间点和依据。只用本地。','仅本地，查历史局面和跨教程相同局面'),
'engine':('请用 Stockfish 分析当前局面，给出可点击推演，说明评分视角。',''),
'course':('只用本地资料研究伦敦体系，给我一个包含教程、文章和棋谱的课程草案。','仅本地，查标准开局库和本地教程，知识文章。按知识点整理课程。'),

'eco':('介绍一下斯堪的纳维亚防御。',''),
'bili':('帮我找一些 B 站讲解伦敦体系的视频，按知识点整理。','查找已有 B 站教程\n搜索 B 站视频，按标题、简介和章节筛选\n去重并按知识点排序，说明推荐理由、来源和缺口'),
'loss':('只分析我最近输掉的10盘棋，找出共同问题。','按指定范围检查个人对局，说明分析覆盖、统计分母和典型局面，仅使用已保存分析'),
'study':('我想系统学习斯堪的纳维亚防御，帮我全面研究一下。','执黑使用\n参考棋力与开局经验，按知识点整理学习顺序\n查询标准开局库，列出主要变例与可点击棋谱\n检索本地教程与知识库，阅读相关正文\n联网搜索相关视频和网页，优先 B 站，阅读可访问正文\n去重并按知识点排序，说明推荐理由、来源和缺口')
}[case]
async def run():
 from src import coach_agent as a,db,learning_adapters as adapter
 adapter.initialize(root)
 assert Path(db.DB_PATH).parent==tmp
 from src import personal
 import chess
 if case in ('memory','delete'):personal.save_memory(db.local_learner_id(),'preference','测试偏好U15，优先英文视频')
 if case=='conflict':personal.save_memory(db.local_learner_id(),'preference','我更喜欢英文教程')
 if case=='archive':
  from src import learning_system as store
  items=[store.resource(db.local_learner_id(),'article',title,source_id='test'+str(i)) for i,title in enumerate(('中局计划练习','开局陷阱笔记'))]
  store.resource(db.local_learner_id(),'research','测试研究U15',source_id='example',content='先看中局计划，再看开局陷阱。',materials=items)
 board=chess.Board()
 for m in 'd2d4 d7d5 c1f4'.split():board.push_uci(m)
 context=a.Context(fen=board.fen()) if case in ('sim','engine') else a.Context()
 start=time.perf_counter()
 stream=await a.ask(a.Ask(message=q,context=context,interactive=True,research_plan=p,resource_scope='local' if case=='loss' else 'mixed'))
 events=[]
 async for line in stream.body_iterator:
  e=json.loads(line)
  events.append(e)
  if e['type']=='run':rid=e['run_id']
  d=e.get('event',{})
  if d.get('type')=='tool_completed' and (case=='cancel' or (case=='finish' and d.get('output',{}).get('items'))) and not any(x.get('type')=='teststop' for x in events):
   events.append(dict(type='teststop'))
   await (a.finish_search(rid) if case=='finish' else a.cancel(rid))
  if d.get('type') in ('tool_started','tool_failed'):print(d.get('tool'),str(d.get('error',''))[:120],flush=True)
  if e['type']=='error':print(str(e['error'])[:300])
 row=db.one('select status,result from coach_job where id=?',(rid,))
 r=json.loads(row['result'] or '{}')
 from src import learning_api as api
 for x in r.get('resources',[]):
  if x.get('merged') or x['kind']=='engine':
   tree=api.resource_board(x['id'])
   print('BOARD',x['kind'],len(tree['nodes']),len([n for n in tree['nodes'].values() if len(n['children'])>1]),flush=True)
 if case=='course' and r.get('resources'):
  cid=r['conversation_id']
  mid=db.one("select id from coach_message where conversation_id=? and role='assistant' order by created_at desc limit 1",(cid,))['id']
  rows=r['resources']
  ids=list({x['kind']:x['id'] for x in rows}.values())
  saved=api.save_research(api.SaveResearch(message_id=mid,title='真实测试',course=True,confirmed=True,ordered_ids=ids,lesson_numbers=[1]*len(ids)))
  print('LESSONS',[(x['kind'],x['lesson']) for x in api.resource(saved['id'])['materials']],flush=True)
  print('EXPECTED',[(x['source_id'],x['title'][:30]) for x in rows if x['kind']=='article'][:2],flush=True)
  follow=await a.ask(a.Ask(message='请仅用本地原文，解释上一次回答的第二篇文章，别推测。',interactive=True,conversation_id=cid,resource_scope='local'))
  async for line in follow.body_iterator:
   data=json.loads(line)
   if data['type']=='run':follow_id=data['run_id']
   if data.get('event',{}).get('type')=='tool_started':print('FOLLOW',data['event']['tool'],str(data['event']['input'])[:80],flush=True)
  rsp=db.one('select status,result from coach_job where id=?',(follow_id,))
  print('FOLLOW_RESULT',rsp['status'],str(json.loads(rsp['result'] or '{}').get('text'))[:180])
 print('UI', [x['action'] for x in r.get('ui_proposals',[])])
 print(case,row['status'],round(time.perf_counter()-start,1),len(r.get('resources',[])),str(r.get('text'))[:200])
 assert row['status']==('cancelled' if case=='cancel' else 'completed'),row['status']
 if case=='finish':assert r['answer_status']=='partial'
 elif case!='cancel':assert r['answer_status']=='complete'
 if case=='archive':assert len(r['resources'])==2
 if case in ('memory','delete','conflict'):assert any(x['action']=='propose_memory' for x in r['ui_proposals'])
 if case=='engine':assert any(x['kind']=='engine' for x in r['resources'])
 if case=='study':assert any(x.get('merged') for x in r['resources'])
 if case=='course':assert rsp['status']=='completed'
with tempfile.TemporaryDirectory(prefix='coach-live-') as folder:
 tmp=Path(folder)
 for name in ['chess_coach.db','tutorial-index-v1.sqlite3']:
  with sqlite3.connect((root/'data'/name).as_uri()+'?mode=ro',uri=True) as s,sqlite3.connect(tmp/name) as t:s.backup(t)
  s.close();t.close()
 os.environ['CHESS_COACH_DB_PATH']=str(tmp/'chess_coach.db')
 os.environ['CHESS_COACH_LOG_DIR']=str(tmp/'logs')
 asyncio.run(run())
