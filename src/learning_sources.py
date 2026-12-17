"""Extract only source-observed links, titles and snippets from native search output."""
import json
import re
from urllib.parse import urlsplit


def search_sources(response,limit=None):
    found={}
    def add(url,title=None,summary=None,metadata=None):
        if not isinstance(url,str):return
        url=url.rstrip(').,;]，。！？）')
        try:p=urlsplit(url)
        except ValueError:return
        if p.scheme not in ('http','https') or not p.hostname or p.username or p.password:return
        if re.search(r'\.(ico|png|jpe?g|gif|webp|svg|css|js|woff2?|mp4|mp3)$',p.path,re.I):return
        item={'url':url,'title':title[:300] if isinstance(title,str) and title else p.hostname,
              'summary':summary[:1000] if isinstance(summary,str) else ''}
        for key in ('author','duration','view_count','thumbnail'):
            value=(metadata or {}).get(key)
            if type(value) in (str,int,float):item[key]=str(value)[:500]
        if url not in found or title:found[url]={**found.get(url,{}),**item}
    def walk(value):
        if isinstance(value,dict):
            add(value.get('url') or value.get('link') or value.get('href'),value.get('title') or value.get('name'),value.get('snippet') or value.get('description'),value)
            for key,item in value.items():
                if key.casefold() not in ('icon','favicon','image','thumbnail','logo'):walk(item)
        elif isinstance(value,list):
            for item in value:walk(item)
        elif isinstance(value,str):
            if value.lstrip().startswith(('{','[')):
                try:walk(json.loads(value));return
                except (ValueError,TypeError):pass
            for title,url in re.findall(r'\[([^\]]+)\]\((https?://[^\s)]+)\)',value):add(url,title)
            for url in re.findall(r'https?://[^\s"<>\\]+',value):add(url)
    walk(response)
    return list(found.values())[:limit]
