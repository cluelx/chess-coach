import unittest,json,tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
from src.parser_tool import parse_video
class ParserAdapterTests(unittest.IsolatedAsyncioTestCase):
 async def test_reject_invalid_artifact(self):
  with self.assertRaises(ValueError):await parse_video('../wrong',lambda *a,**k:None)
 async def test_incomplete_media_rejected_before_process(self):
  with tempfile.TemporaryDirectory(dir='.tmp') as tmp:
   folder=Path(tmp)/('a'*24);folder.mkdir();(folder/'media.json').write_text(json.dumps({'media_completeness':{'status':'unknown'}}))
   with patch('src.parser_tool.CACHE',Path(tmp)):
    with self.assertRaisesRegex(ValueError,'完整性'):await parse_video('a'*24,lambda *a,**k:None)
 async def test_tampered_video_rejected(self):
  with tempfile.TemporaryDirectory(dir='.tmp') as tmp:
   folder=Path(tmp)/('a'*24);folder.mkdir();(folder/'video.mp4').write_bytes(b'changed')
   (folder/'media.json').write_text(json.dumps({'media_completeness':{'status':'duration_verified'},'file':'video.mp4','sha256':'wrong'}))
   with patch('src.parser_tool.CACHE',Path(tmp)):
    with self.assertRaisesRegex(ValueError,'指纹'):await parse_video('a'*24,lambda *a,**k:None)
