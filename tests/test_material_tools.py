import unittest,asyncio
from unittest.mock import patch
from src.material_tools import acquire_materials
class ParallelTests(unittest.IsolatedAsyncioTestCase):
 async def test_parser_starts_before_transcript_finishes(self):
  entered=asyncio.Event()
  async def acquire(url,progress):
   progress('media_ready',id='artifact',media={})
   await asyncio.wait_for(entered.wait(),1)
   return {'id':'artifact','transcript':{}}
  async def parse(artifact,progress):entered.set();return {'nodes':1}
  with patch('src.material_tools.acquire_video',acquire),patch('src.material_tools.parse_video',parse):
   r=await acquire_materials('url',lambda *a,**k:None,lambda *a,**k:None)
  self.assertEqual(r['status'],'completed')
 async def test_subtitle_failure_preserves_parser_result(self):
  async def acquire(url,progress):progress('media_ready',id='artifact',media={});raise RuntimeError('ASR failed')
  async def parse(*a):return {'nodes':2}
  with patch('src.material_tools.acquire_video',acquire),patch('src.material_tools.parse_video',parse):r=await acquire_materials('url',lambda *a,**k:None,lambda *a,**k:None)
  self.assertEqual(r['status'],'partial');self.assertEqual(r['chess']['result']['nodes'],2)
