import io,json,unittest,subprocess,sys,os,tempfile
from pathlib import Path
from src.video_access import check_access,verify_duration
class AccessTests(unittest.TestCase):
 def test_paid_zero_pay_flag_still_rejected(self):
  class Y:
   def urlopen(self,url):return io.BytesIO(json.dumps({'code':0,'data':{'is_upower_exclusive':True,'rights':{'pay':0},'pages':[{'page':1,'duration':873}]}}).encode())
  with self.assertRaisesRegex(ValueError,'access_restricted'):check_access(Y(),'https://www.bilibili.com/video/BV123?p=1')
 def test_part_duration_used(self):
  class Y:
   def urlopen(self,url):return io.BytesIO(json.dumps({'code':0,'data':{'duration':900,'pages':[{'page':1,'duration':100},{'page':2,'duration':800}]}}).encode())
  self.assertEqual(check_access(Y(),'https://www.bilibili.com/video/BV123?p=2')['expected_duration_s'],800)
 def test_preview_rejected_before_transcription(self):
  with self.assertRaisesRegex(ValueError,'incomplete_media'):verify_duration(873,260.1)
  self.assertEqual(verify_duration(649,649.5)['status'],'duration_verified')
 def test_unknown_duration_rejected(self):
  for actual in (None,0,float('nan')):
   with self.assertRaises(ValueError):verify_duration(873,actual)
 def test_gbk_environment_cli_unicode_json(self):
  import cv2,numpy as np
  with tempfile.TemporaryDirectory(dir='.tmp',prefix='中文-') as folder:
   path=Path(folder)/'棋盘.avi';writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'MJPG'),10,(160,160))
   for _ in range(20):writer.write(np.full((160,160,3),128,dtype=np.uint8))
   writer.release()
   result=subprocess.run([sys.executable,'-m','src.probe_chess_video',str(path),'--samples','4'],capture_output=True,env={**os.environ,'PYTHONIOENCODING':'gbk','PYTHONUTF8':'0'},timeout=20)
   self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual(json.loads(result.stdout.decode('utf-8'))['status'],'completed')
