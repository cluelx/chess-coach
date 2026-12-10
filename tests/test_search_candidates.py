import unittest,json
from src.search_candidates import SearchCandidates
class CandidateTests(unittest.TestCase):
 def test_search_binding_and_reject_replacement(self):
  c=SearchCandidates();c.observe({'content':[{'name':'WebSearch','id':'s1','input':{'query':'London'}}]})
  c.observe({'content':[{'tool_use_id':'s1','content':[{'text':'[title](https://bilibili.com/video/BV123?p=2)'}]}]})
  b=c.bind('https://www.bilibili.com/video/BV123?p=2','找视频')
  self.assertEqual(b['search_call_id'],'s1')
  self.assertEqual(c.bind('https://www.bilibili.com/video/BV123?p=1','找视频')['source'],'conversation_or_agent')
  self.assertEqual(c.bind('D:/local.mp4','找视频')['source'],'conversation_or_agent')
  with self.assertRaises(ValueError):c.bind('https://localhost/private','找视频')
 def test_failed_search_does_not_create_candidate(self):
  c=SearchCandidates();c.observe({'content':[{'name':'WebSearch','id':'s','input':{}}]})
  c.observe({'content':[{'tool_use_id':'s','is_error':True,'content':'https://bilibili.com/video/BV123'}]})
  self.assertFalse(c.items)
 def test_user_provided_local_source(self):
  self.assertEqual(SearchCandidates().bind('D:/a.mp4','检测D:/a.mp4')['source'],'user_input')

class AtomicRunTests(unittest.TestCase):
    def test_windows_transient_replace_failure_retried(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from src.sdk_chat import write_run
        with tempfile.TemporaryDirectory(dir='.tmp') as folder:
            path=Path(folder)/'run.json';original=Path.replace;calls=[]
            def replace(source,target):
                calls.append(1)
                if len(calls)==1:raise PermissionError('reader sharing violation')
                return original(source,target)
            with patch.object(Path,'replace',replace):write_run(path,{'status':'completed'})
            self.assertEqual(json.loads(path.read_text())['status'],'completed')
            self.assertEqual(len(calls),2)

