"""Synthetic browser acceptance service; never use this launcher with personal data."""
import asyncio
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
target=Path(os.environ['CHESS_COACH_DB_PATH']).resolve()
expected=Path(__file__).resolve().parents[1]/'.tmp'/'phase5-browser'
if not target.is_relative_to(expected.resolve()):raise RuntimeError('Synthetic service requires its isolated test directory')
import codebuddy_agent_sdk as sdk


async def fake_query(**kwargs):
    prompt=json.loads(kwargs['prompt']);options=kwargs['options']
    if 'personal-coach' not in options.mcp_servers:
        from src import coach_aux
        message=prompt.get('original') or prompt.get('content','样本课程')
        if 'original' in prompt:
            result=coach_aux.rule(message,prompt.get('page',{})).model_dump()
            result['title']='浏览器验收样本'
        else:result={'title':'浏览器验收样本'}
        yield sdk.AssistantMessage(content=[],model='deepseek-v4.1-flash')
        yield sdk.ResultMessage('success',2,1,False,1,'fixture',structured_output=result)
        return
    tools=options.mcp_servers['personal-coach']['server'].tools
    if '慢速' in prompt['message']:await asyncio.sleep(3)
    await tools['get_user_profile'].handler({})
    await tools['get_user_opening_summary'].handler({})
    result=await tools['search_local_knowledge'].handler({'query':'牵制','limit':2})
    if 'organize_materials' in tools:
        data=json.loads(result['content'][0]['text'])
        refs=[item['resource_id'] for item in data.get('items',[]) if item.get('resource_id')]
        if refs:await tools['organize_materials'].handler({'items':[{'ref':ref,'topic':'战术基础','tier':'priority',
            'reason':'本次教学已核对牵制主题'} for ref in refs]})
    if '计划' in prompt['message']:await tools['propose_plan_update'].handler({'goal':'合成计划草案'})
    if options.tools:
        await options.hooks['PreToolUse'][0].hooks[0]({'tool_name':'WebSearch','tool_input':{'query':'chess fixture'}},None,{})
        await options.hooks['PostToolUse'][0].hooks[0]({'tool_name':'WebSearch','tool_response':{'url':'https://www.bilibili.com/video/BV1234567890'}},None,{})
    yield sdk.StreamEvent(uuid='fixture',session_id='fixture',event={'delta':{'type':'text_delta','text':'测试'}})
    yield sdk.AssistantMessage(content=[sdk.TextBlock(text='合成浏览器验收回答：已读取真实本地工具结果，样本不足不判断最弱开局。')],model='deepseek-v4.1-flash')


if '--live' not in sys.argv:sdk.query=fake_query
from src.app import app
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=int(os.environ.get('COACH_PHASE5_PORT','8773')))
