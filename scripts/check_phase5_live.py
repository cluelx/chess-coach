"""One real SDK request against a new synthetic database; no video processing."""
import asyncio
import json
import os
from pathlib import Path
import sys
import time
import dataclasses
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
sys.stdout.reconfigure(encoding='utf-8')
out=root/'.tmp'/'phase5-live';out.mkdir(parents=True,exist_ok=True)
os.environ['CHESS_COACH_DB_PATH']=str(out/('live-'+str(time.time_ns())+'.db'))
os.environ['CHESS_COACH_LOG_DIR']=str(out/'logs')
from src import db,personal,coach_agent
db.init_db();personal.migrate();db.ensure_learner('local')
from src.learning_adapters import initialize
initialize()


async def main():
    online='--online' in sys.argv
    recovery='--recovery' in sys.argv
    fallback='--fallback' in sys.argv
    if fallback:
        import codebuddy_agent_sdk as sdk
        original=sdk.query;rounds=0
        async def controlled_query(**kwargs):
            nonlocal rounds
            rounds+=1
            if rounds==1:
                kwargs['options']=dataclasses.replace(kwargs['options'],tools=[],allowed_tools=['mcp__personal-coach__search_local_knowledge'],
                    system_prompt='先只调用search_local_knowledge查询用户主题，然后如实报告本地结果。后续来源由应用执行层接续。')
            async for event in original(**kwargs):yield event
        sdk.query=controlled_query
    question='先用 search_local_knowledge 检索不存在的主题 QZX_EMPTY_729；即使无匹配也继续第二件事：用 search_opening_knowledge 查西西里防御的已有参考线路。请完成两个步骤，不要把第一次空结果当成任务失败，不要联网。' if recovery else '只使用在线教学资源。请调用 WebSearch 搜索 Lichess 官方战术练习入口，推荐一个真实链接，不用读取网页，不查本地知识和棋盘。' if online else '请调用 get_user_opening_summary 一次，告诉我实际用过哪些开局。若没有保存棋局就直说，不要枚举开局，不查询当前棋盘。'
    if fallback:question='请查一份王翼印度防御典型计划的教学资料，先查询本地知识，再补充适合的来源。'
    response=await coach_agent.ask(coach_agent.Ask(message=question,resource_scope='mixed' if fallback else 'online' if online else 'local'))
    events=[]
    async for line in response.body_iterator:events.append(json.loads(line))
    prefix='fallback-' if fallback else 'recovery-' if recovery else 'online-' if online else ''
    (out/(prefix+'events.json')).write_text(json.dumps(events,ensure_ascii=False,indent=2),encoding='utf8')
    result={'completed':any(e['type']=='done' for e in events),'tools':[e['event']['tool'] for e in events if e['type']=='diagnostic' and e['event'].get('type')=='tool_completed'],
            'errors':[e['error'] for e in events if e['type']=='error'],
            'answer':[e['text'] for e in events if e['type']=='answer']}
    result['resources']=[e['resource'] for e in events if e['type']=='resource']
    result['native_tools']=[e['event']['tool'] for e in events if e['type']=='diagnostic' and e['event'].get('type')=='native_tool_started']
    result['continuations']=sum(e['type']=='diagnostic' and e['event'].get('type')=='retrieval_continuation' for e in events)
    (out/(prefix+'result.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))
    expected=all(t in result['tools'] for t in ('search_local_knowledge','search_opening_knowledge')) if recovery else bool(result['resources']) if online else 'get_user_opening_summary' in result['tools']
    if fallback:expected=result['continuations']==1 and bool(result['resources'])
    if not result['completed'] or not expected:raise SystemExit(1)


if __name__=='__main__':asyncio.run(main())
