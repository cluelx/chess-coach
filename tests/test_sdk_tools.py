import json
import unittest
from src.sdk_tools import register_tools, TOOL_DEFINITIONS

class SDKToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_board_tool_validates_complete_tree_without_code_execution(self):
        events=[]
        server,names=register_tools(lambda kind,**data:events.append({'type':kind,**data}))
        handler=server['server'].tools['open_analysis_board'].handler
        good=await handler({'kind':'pgn','pgn':'1. e4 (1. d4 d5) e5 *'})
        self.assertFalse(good.get('isError'))
        bad=await handler({'kind':'pgn','pgn':'1. e4 e9 *'})
        self.assertTrue(bad.get('isError'))
        command=next(e['result'] for e in events if e['type']=='tool_completed')
        self.assertEqual(command['action'],'open_analysis_board')
        self.assertEqual(len(command['session']['nodes']),5)

    async def test_registration_execution_and_trace(self):
        events=[]
        server,names=register_tools(lambda kind,**data:events.append({'type':kind,**data}))
        self.assertEqual(names,['mcp__chess-coach__'+d['name'] for d in TOOL_DEFINITIONS])
        registered=server['server'].tools['parse_pgn_or_fen']
        result=await registered.handler({'content':'1. e4 e5 2. Nf3 Nc6'})
        self.assertEqual(len(json.loads(result['content'][0]['text'])['moves']),4)
        self.assertEqual([e['type'] for e in events],['tool_started','tool_completed'])
        self.assertEqual(events[0]['call_id'],events[1]['call_id'])
        self.assertIn('duration_s',events[1])
        self.assertEqual(registered.input_schema.properties,TOOL_DEFINITIONS[0]['input_schema']['properties'])
    async def test_error_is_returned_to_model_and_recorded(self):
        events=[]
        server,_=register_tools(lambda kind,**data:events.append({'type':kind,**data}))
        result=await server['server'].tools['parse_pgn_or_fen'].handler({'content':''})
        self.assertTrue(result['isError'])
        self.assertEqual(events[-1]['type'],'tool_failed')
        self.assertIn('error',events[-1])



class VideoAgentToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_video_tool_progress_result(self):
        from unittest.mock import patch
        from src import sdk_tools
        events=[]
        server,_=register_tools(lambda kind,**data:events.append({'type':kind,**data}))
        async def acquire(url,progress):
            progress('status',text='正在转写')
            return {'id':'fixture','media':{'board_verified':False},'transcript':{'segments':[{'id':'s0','start_s':0,'end_s':1,'text':'原文'}]},'cached':False,'artifacts':{}}
        with patch('src.video_tool.acquire_video',acquire):
            result=await server['server'].tools['acquire_video_transcript'].handler({'url':'https://www.bilibili.com/video/BV123'})
        self.assertEqual([x['type'] for x in events],['tool_started','tool_progress','tool_completed'])
        self.assertEqual(json.loads(result['content'][0]['text'])['transcript']['segments'][0]['text'],'原文')
        self.assertEqual(events[0]['call_id'],events[-1]['call_id'])

    async def test_video_tool_cancellation(self):
        import asyncio
        from unittest.mock import patch
        entered=asyncio.Event();cleaned=asyncio.Event();events=[]
        server,_=register_tools(lambda kind,**data:events.append({'type':kind,**data}))
        async def acquire(url,progress):
            try:
                entered.set()
                await asyncio.Event().wait()
            finally:cleaned.set()
        with patch('src.video_tool.acquire_video',acquire):
            task=asyncio.create_task(server['server'].tools['acquire_video_transcript'].handler({'url':'https://www.bilibili.com/video/BV123'}))
            await entered.wait();task.cancel()
            with self.assertRaises(asyncio.CancelledError):await task
        self.assertTrue(cleaned.is_set())
        self.assertEqual(events[-1]['type'],'tool_cancelled')

    async def test_invalid_url_returns_tool_error(self):
        events=[]
        server,_=register_tools(lambda kind,**data:events.append({'type':kind,**data}))
        result=await server['server'].tools['acquire_video_transcript'].handler({'url':'https://localhost/private'})
        self.assertTrue(result['isError'])
        self.assertEqual(events[-1]['type'],'tool_failed')

if __name__=='__main__':unittest.main()
