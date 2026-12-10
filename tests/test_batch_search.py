import asyncio,json,unittest
from unittest.mock import patch
from src.sdk_tools import register_tools
from src.search_budget import SearchBudget
class BatchTests(unittest.IsolatedAsyncioTestCase):
 async def test_parallel_limit_and_dedup(self):
  active=0;peak=0;calls=0
  class P:
   returncode=0
   async def communicate(self):
    nonlocal active,peak,calls
    active+=1;peak=max(peak,active);calls+=1
    await asyncio.sleep(.02);active-=1
    return json.dumps({'status':'completed','decision':'uncertain'}).encode(),b''
  async def create(*a,**k):return P()
  server,_=register_tools(lambda *a,**k:None)
  tool=server['server'].tools['probe_chess_videos'].handler
  sources=['https://www.bilibili.com/video/BV'+str(i) for i in range(6)]
  with patch('asyncio.create_subprocess_exec',create):
   r=await tool({'sources':sources});await tool({'sources':[sources[0]+'/']})
   for batch in [range(6,12),range(12,13)]:
    end=await tool({'sources':['https://www.bilibili.com/video/BV'+str(i) for i in batch]})
  self.assertEqual(peak,3);self.assertEqual(calls,12)
  self.assertEqual(json.loads(r['content'][0]['text'])['budget']['remaining'],6)
  self.assertEqual(json.loads(end['content'][0]['text'])['results'][0]['status'],'failed')
 async def test_search_budget_and_keyword_changes(self):
  events=[];b=SearchBudget(lambda *a,**k:events.append(k))
  for q in ['西班牙','Ruy Lopez','西班牙开局 教学','布局讲解']:
   self.assertEqual(await b.before_tool({'tool_name':'WebSearch','tool_input':{'query':q}},None,{}),{})
  self.assertEqual((await b.before_tool({'tool_name':'WebSearch'},None,{}))['decision'],'block')
  self.assertEqual(len(b.queries),4)
