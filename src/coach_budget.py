"""Per-request deterministic tool admission; independent of SDK internals."""
import json
import time
import asyncio
import os


class BudgetExceeded(Exception):
    pass


class QueryRejected(Exception):
    """Reject one redundant query while preserving the agent's recovery path."""
    pass


class ToolBudget:
    def __init__(self, *, max_calls=16, max_repeats=2, max_empty=3,
                 max_bytes=120000, seconds=110):
        def configured(key,default,low,high):
            try:return max(low,min(high,int(os.environ.get('CHESS_COACH_'+key,default))))
            except (ValueError,TypeError):return default
        self.max_calls=configured('MAX_TOOL_CALLS',max_calls,1,100)
        self.max_repeats=configured('MAX_QUERY_REPEATS',max_repeats,1,10)
        self.max_empty=configured('MAX_EMPTY_RESULTS',max_empty,1,20)
        self.max_bytes=configured('MAX_RESULT_BYTES',max_bytes,1,2000000)
        self.deadline = time.monotonic() + configured('RETRIEVAL_SECONDS',seconds,1,600)
        self.calls = self.bytes = self.empty = 0
        self.empty_total = self.failures = 0
        self.seen = {}
        self.reason = None
        self.finish_requested=False
        self.stop = asyncio.Event()
        self.results = []
        self.query_rejections=0

    def before(self, name, args):
        normalized={k:(' '.join(v.split()).casefold() if k in ('query','opening','mistake') and isinstance(v,str) else v) for k,v in args.items()}
        key = json.dumps([name, normalized], sort_keys=True, ensure_ascii=False)
        reason = ("time_limit" if time.monotonic() >= self.deadline else
                  "tool_limit" if self.calls >= self.max_calls else
                  "result_size_limit" if self.bytes >= self.max_bytes else None)
        if reason:
            self.reason = reason
            self.stop.set()
            raise BudgetExceeded(reason)
        self.calls += 1
        if self.seen.get(key,0)>=self.max_repeats:
            self.query_rejections+=1
            raise QueryRejected('repeat_query')
        self.seen[key] = self.seen.get(key, 0) + 1

    def guidance(self):
        if self.finish_requested:
            return {'state':'finish','message':'用户要求立即停止检索，利用已有证据整理回答。'}
        if self.empty>=self.max_empty:
            return {'state':'change_strategy','message':'本轮连续检索为空；这不是任务失败。先检查实际数据覆盖、放宽一个筛选、换中英文同义词或转查其他来源。仅本地模式不得联网；所有来源不足时解释限制并完成回答。'}
        if self.calls>=self.max_calls-3:
            return {'state':'summarize_soon','message':'工具预算接近上限，请优先整理已有证据并回答。'}
        return None

    def after(self, result,empty=None):
        self.bytes += len(json.dumps(result, ensure_ascii=False).encode("utf-8"))
        empty = empty if empty is not None else isinstance(result, dict) and (result.get("status") == "no_match" or
                (result.get('status') in (None,'ok') and isinstance(result.get("items"), list) and not result["items"]))
        self.empty = self.empty + 1 if empty else 0
        if empty:self.empty_total += 1

    def remember(self,name,result):
        if isinstance(result,dict):
            self.results.append({'tool':name,'status':result.get('status','ok'),
                'total':result.get('total'),'returned':result.get('returned'),
                'resource_ids':[r.get('id') for r in result.get('resources',[]) if isinstance(r,dict)]+[
                    r['resource_id'] for r in result.get('items',[]) if isinstance(r,dict) and r.get('resource_id')],
                'evidence_ids':[r.get('id') or r.get('position_id') for r in result.get('items',[])[:5] if isinstance(r,dict)]})

    def conclusion(self):
        return ('本轮检索已停止（'+str(self.reason or 'execution_limit')+'）。已完成的工具结果和资源卡片已保留。'
                '\n\n'+ '\n'.join('- '+r['tool']+'：'+str(r['status'])+
                 ('，匹配 '+str(r['total'])+' 项' if r['total'] is not None else '')+
                 ('，证据 '+', '.join(str(x) for x in r['evidence_ids'] if x) if any(r['evidence_ids']) else '') for r in self.results[-8:])+
                '\n\n当前证据不足以补充未经验证的结论；可以缩小范围后继续询问。')

    def snapshot(self):
        return {"tool_calls": self.calls, "result_bytes": self.bytes,
                "consecutive_empty": self.empty, "stop_reason": self.reason,
                'empty_results':self.empty_total,'tool_failures':self.failures,
                'query_rejections':self.query_rejections,'recovery':self.guidance(),
                'repeated_calls':sum(max(0,n-1) for n in self.seen.values()),
                'limits':{'calls':self.max_calls,'repeats':self.max_repeats,'empty':self.max_empty,'bytes':self.max_bytes}}


def validate_arguments(value,schema):
    kind=schema.get('type')
    valid={'object':isinstance(value,dict),'string':isinstance(value,str),
           'integer':type(value)is int,'number':type(value) in (int,float),
           'array':isinstance(value,list),'boolean':type(value)is bool}
    if kind and not valid.get(kind,True):raise ValueError('工具参数类型不合法')
    if 'enum' in schema and value not in schema['enum']:raise ValueError('工具参数不在允许范围')
    if kind=='object':
        properties=schema.get('properties',{})
        if any(k not in value for k in schema.get('required',[])):raise ValueError('缺少必要工具参数')
        if schema.get('additionalProperties') is False and set(value)-set(properties):raise ValueError('存在未知工具参数')
        for key,item in value.items():
            if key in properties:validate_arguments(item,properties[key])
    if kind in ('integer','number'):
        if value<schema.get('minimum',value) or value>schema.get('maximum',value):raise ValueError('数值参数超出范围')
    if kind in ('string','array'):
        if len(value)>schema.get('maxLength' if kind=='string' else 'maxItems',len(value)):raise ValueError('工具参数过长')
    if kind=='array' and schema.get('items'):
        for item in value:validate_arguments(item,schema['items'])
