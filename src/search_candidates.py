"""Trace candidate URLs strictly from successful WebSearch tool results."""
import json,re,hashlib
from .video_intake import canonical_url

class SearchCandidates:
    def __init__(self):self.calls={};self.items={};self.search_seen=False
    def observe(self,event):
        for block in event.get('content',[]) if isinstance(event.get('content'),list) else []:
            if block.get('name')=='WebSearch':
                self.search_seen=True;self.calls[block['id']]=block.get('input',{})
            call=block.get('tool_use_id')
            if call not in self.calls or block.get('is_error'):continue
            text=json.dumps(block.get('content'),ensure_ascii=False)
            for raw in re.findall(r'https://(?:www\.)?(?:bilibili\.com/video/BV[0-9A-Za-z]+/?(?:\?[^\s"<>\\)]*)?|(?:youtube\.com/watch\?[^\s"<>\\)]*|youtu\.be/[^\s"<>\\)]*))',text):
                try:url=canonical_url(raw)
                except ValueError:continue
                if url in self.items:
                    self.items[url].setdefault('search_call_ids',[]).append(call)
                    continue
                self.items[url]={'candidate_id':hashlib.sha256(url.encode()).hexdigest()[:16],'url':url,'search_call_id':call,'query':self.calls[call].get('query'),'source':'WebSearch'}
    def bind(self,source,user_message):
        if not isinstance(source,str) or not source.strip():raise ValueError('source不能为空')
        if source in user_message:return {'source':'user_input','input':source}
        if source.startswith(('https://','http://')):
            url=canonical_url(source)
            return self.items.get(url, {'source':'conversation_or_agent','url':url})
        return {'source':'conversation_or_agent','input':source}
