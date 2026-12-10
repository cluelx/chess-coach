import unittest,json
from src.agent_trace import build_trace
class TraceTests(unittest.TestCase):
 def test_order_and_truthful_unknowns(self):
  run={'id':'abc','message':'hi','started':1,'status':'completed','duration_s':3,'prompt':'prompt','events':[
   {'type':'sdk','time':2,'event_class':'AssistantMessage','payload':{'model':'m','content':[{'text':'hello'},{'id':'sdk1','name':'tool','input':{'a':1}}]}},
   {'type':'tool_started','time':3,'call_id':'app1','tool':'tool','arguments':{'a':1}},
   {'type':'tool_completed','time':4,'call_id':'app1','duration_s':.2,'result':{'x':2}},
   {'type':'sdk','time':5,'event_class':'ResultMessage','payload':{'result':'done','usage':{'input_tokens':5},'duration_ms':1000,'stop_reason':'stop'}}]}
  spans=build_trace(run);self.assertEqual([s['kind'] for s in spans],['task','agent_request','llm_response','tool','agent_result'])
  self.assertIsNone(spans[2]['usage']);self.assertEqual(spans[3]['latency_ms'],200);self.assertEqual(spans[3]['parent_span_id'],spans[1]['span_id']);self.assertEqual(spans[-1]['usage']['input_tokens'],5)
  for item in spans: self.assertEqual(json.loads(json.dumps(item))['trace_id'],'abc')
 def test_incomplete_tool(self):
  spans=build_trace({'id':'x','started':1,'status':'failed','events':[{'type':'tool_started','time':2,'call_id':'1','tool':'x'}]})
  self.assertEqual(spans[-1]['status'],'interrupted')
if __name__=='__main__':unittest.main()
