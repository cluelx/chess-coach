"""Per-run search budget enforced through the SDK PreToolUse hook."""
class SearchBudget:
    def __init__(self,record,limit=4):self.used=0;self.limit=limit;self.queries=[];self.record=record
    async def before_tool(self,data,tool_use_id,context):
        if data.get('tool_name')!='WebSearch':return {}
        query=(data.get('tool_input') or {}).get('query','')
        if self.used>=self.limit:
            self.record('search_budget',state='exhausted',used=self.used,limit=self.limit)
            return {'decision':'block','reason':'本轮联网搜索已达到4次上限，请根据已有候选与探测结果回答，说明搜索范围和未找到原因。'}
        self.used+=1;self.queries.append(query)
        self.record('search_budget',state='searching',used=self.used,limit=self.limit,query=query)
        return {}
