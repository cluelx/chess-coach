"""Real three-turn SDK comparison. Synthetic context only."""
import sys
if sys.argv[1:]!=["--live"]:raise SystemExit("Pass --live to contact CodeBuddy.")
import asyncio,time
from codebuddy_agent_sdk import query,CodeBuddyAgentOptions,CodeBuddySDKClient,ResultMessage
from contextlib import aclosing
async def run(mode):
 t=time.monotonic()
 def opt(**kw):return CodeBuddyAgentOptions(model='deepseek-v4.1-flash',tools=[],setting_sources=[],permission_mode='dontAsk',system_prompt='只按问题回答，不用工具。',persist_session=mode=='resume',**kw)
 prompts=['请记住测试课程码 NL817，视角执白。只答收到。','只把视角纠正为执黑。仅答课程码和新视角。','现在只答课程码和纠正后的视角。']
 sid=None;history=''
 if mode=='client':
  c=CodeBuddySDKClient(options=opt());await c.connect()
 try:
  for p in prompts:
   if mode=='client':
    await c.query(p); stream=c.receive_response()
   else:stream=query(prompt=(history if mode=='app' else '')+p,options=opt(resume=sid if mode=='resume' else None))
   async with aclosing(stream):
    async for m in stream:
     if isinstance(m,ResultMessage):
      sid=m.session_id;history+=p+'\n'+str(m.result)+'\n'
      print(mode,round(time.monotonic()-t,1),str(m.result)[:60],flush=True)
 finally:
  if mode=='client':await c.disconnect()
async def main():
 for mode in ['app','resume','client']:
  try:await asyncio.wait_for(run(mode),75)
  except Exception as e:print(mode,type(e).__name__,str(e)[:100])
asyncio.run(main())
