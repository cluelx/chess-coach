"""Recommend usable evidence, keep the rest available without quietly adopting it."""
from __future__ import annotations

import re
from . import coach_context as cc


def continuation(question):
    if re.search(r'替换|换掉|换一批|都换|不要上次|不重复.{0,8}上[一轮次]',question):return 'replace'
    if re.search(r'再找|再来|补查|继续.{0,6}(?:搜|找|推荐)|更多.{0,6}(?:视频|资源)|\bmore\b',question,re.I):return 'append'
    return None


def infer_group(row):
    data=str(row.get('title') or '')+' '+str(row.get('summary') or '')
    for pattern,topic in ((r'基础|入门|新手|原理|概览|intro|basics','基础'),
                         (r'主要|主线|变化|变例|套路|计谋|line|variation','主要变化'),
                         (r'残局|中局|兵形|结构|典型|endgame|middlegame|structure','典型局面'),
                         (r'大师|实战|棋局|复盘|game|match','实战')):
        if re.search(pattern,data,re.I):return topic
    return '拓展资料'


def pick(rows,text,ratings,*,intent,aliases=(),original='',prior=()):
    ranked=cc.select_resources(rows,text,ratings)
    if intent not in ('resources','video','lesson','plan','research'):return ranked
    limit=10
    m=re.search(r'(?:找|推荐|给|选|留|保留).{0,15}?([1-9]|10)\s*(?:个|条|项|部|份)',original)
    if m:limit=min(10,int(m[1]))
    only_video=intent=='video'
    groups={};picked=[];remaining=[];prior=set(prior)
    for row in ranked:
        if only_video and row['kind'] not in ('video','tutorial'):continue
        if only_video and not (row.get('url') or row.get('source_url') or row.get('local_url')):continue
        tier=row.get('tier')
        if tier=='line' and not only_video:
            remaining.append(row)
            continue
        trusted=bool(row.get('id') in prior or tier in ('priority','extra','mentioned')
            or row.get('source')=='user_input' or only_video and aliases and cc.relevant_video(row,aliases))
        title=row.get('title','').strip()
        vague=not title or title.casefold()==(row.get('platform') or '').casefold()
        if not trusted or vague:
            remaining.append({**row,'tier':'candidate'})
            continue
        topic=row.get('topic') or infer_group(row)
        level=row.get('level')
        if not level and topic=='基础':
            level='入门（按标题/简介判断）'
        reason=row.get('reason') or ('可用于'+topic+'，依据为标题和已有摘要；观看前可核对。' if topic!='拓展资料'
             else '与本轮题目相关；先打开出处判断是否适合。')
        score=(int(row.get('id') not in prior),tier not in ('priority','extra'),not bool(row.get('fetch_status')),len(picked))
        annotated={**row,'topic':topic,'reason':reason,'level':level,'tier':'priority'}
        groups.setdefault(topic,[]).append((score,annotated))
        picked.append(annotated)
    # Diversify tags but retain explicitly kept resources at the head. Never add weak matches just to fill a quota.
    result=sorted((x for x in picked if x.get('id') in prior),key=lambda x:next(i for i,r in enumerate(picked) if r is x))[:limit]
    used={r['id'] for r in result}
    buckets=[sorted(g,key=lambda x:x[0]) for g in groups.values()]
    while len(result)<limit and any(buckets):
        for bucket in buckets:
            while bucket and bucket[0][1]['id'] in used:bucket.pop(0)
            if bucket and len(result)<limit:
                row=bucket.pop(0)[1];result.append(row);used.add(row['id'])
    overflow=[{**r,'tier':'candidate'} for r in picked if r['id'] not in used]
    return result+remaining+overflow
