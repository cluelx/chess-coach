"""Build an honest replay from the SDK-visible event log and application tool traces."""
import hashlib
import json


def build_trace(run):
    trace_id=run['id']; spans=[]; call_spans={}; last_model=None
    def add(kind, parent, timestamp, **values):
        span={'trace_id':trace_id,'span_id':'s'+str(len(spans)+1),'parent_span_id':parent,'kind':kind,
              'timestamp':timestamp,'input':None,'output':None,'usage':None,'latency_ms':None,'status':'ok','error':None}
        span.update(values);spans.append(span);return span
    root=add('task',None,run.get('started'),input={'message':run.get('message'),'history':run.get('history')},status=run.get('status','unknown'),output={'content':run.get('output')},latency_ms=round(run['duration_s']*1000) if run.get('duration_s') is not None else None,error=run.get('error'))
    request=add('agent_request',root['span_id'],run.get('started'),model=(run.get('config') or {}).get('model'),prompt_version=(run.get('versions') or {}).get('prompt'),input={'system_prompt':run.get('system_prompt'),'prompt':run.get('prompt'),'config':run.get('config'),'tool_definitions':run.get('tool_definitions')},output=None,status=run.get('status','unknown'),note='应用提交给SDK的请求；SDK内部每次模型请求的完整消息不可见')
    for event in run.get('events',[]):
        typ=event.get('type'); ts=event.get('time')
        if typ=='sdk' and event.get('event_class')=='AssistantMessage':
            p=event.get('payload') or {}; content=p.get('content') or []
            calls=[{'id':b.get('id'),'name':b.get('name'),'arguments':b.get('input')} for b in content if isinstance(b,dict) and 'input' in b and 'name' in b]
            texts=[b.get('text') for b in content if isinstance(b,dict) and 'text' in b]
            thinking=[b.get('thinking') for b in content if isinstance(b,dict) and 'thinking' in b]
            last_model=add('llm_response',request['span_id'],ts,model=p.get('model'),output={'content':'\n'.join(texts),'tool_calls':calls,'thinking':thinking or None},status='error' if p.get('error') else 'ok',error=p.get('error'),note='SDK可见的模型响应；内部请求、单次耗时及用量未提供')
        elif typ=='tool_started':
            # Handler call IDs and SDK tool-use IDs are different; do not invent an exact parent.
            sp=add('tool',request['span_id'],ts,input={'name':event.get('tool'),'arguments':event.get('arguments')},status='running',call_id=event.get('call_id'),note='SDK未提供可可靠关联的工具调用ID，父级为Agent请求')
            call_spans[event.get('call_id')]=sp
        elif typ in ('tool_completed','tool_failed','tool_cancelled'):
            sp=call_spans.get(event.get('call_id'))
            if sp:
                sp.update(output={'result':event.get('result')} if typ=='tool_completed' else None,status={'tool_completed':'ok','tool_failed':'error','tool_cancelled':'cancelled'}[typ],error=event.get('error'),latency_ms=round(event['duration_s']*1000) if event.get('duration_s') is not None else None)
        elif typ=='sdk' and event.get('event_class')=='ResultMessage':
            p=event.get('payload') or {}
            add('agent_result',request['span_id'],ts,output={'content':p.get('result'),'structured_output':p.get('structured_output')},usage=p.get('usage'),latency_ms=p.get('duration_ms'),status='error' if p.get('is_error') else 'ok',error=p.get('errors'),finish_reason=p.get('stop_reason'),note='SDK汇总用量，不能作为某一次模型调用的用量')
    for sp in call_spans.values():
        if sp['status']=='running' and run.get('status') not in ('running',None): sp.update(status='interrupted',error='未收到工具完成事件')
    return spans
