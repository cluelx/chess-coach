"""Request-local context, projections and tool policy. No model or database calls."""
import json
import re
from urllib.parse import urlsplit, parse_qs

LOCAL = {'search_local_knowledge','search_local_tutorials','search_opening_knowledge',
         'get_knowledge_record','get_learning_resource_coverage'}
COMMON = {'get_user_profile','search_memories','get_conversation_message','get_tool_result'}
GROUPS = [
    (r'开局|胜率|战绩|输棋|表现|弱点|统计', LOCAL | {'get_user_category_stats','get_user_opening_summary',
        'get_user_evidence','get_user_game','search_user_positions','open_analysis_board'}),
    (r'资料|教程|视频|知识|文章|教材|概念', LOCAL | {'propose_resource_task','propose_video_tutorial',
        'get_resource_learning_tasks','get_training_plan','open_analysis_board','get_user_evidence',
        'get_user_category_stats','recommend_puzzles','get_user_opening_summary'}),
    (r'训练|练习|战术题|计划|复习', LOCAL | {'recommend_puzzles','get_training_plan','propose_plan_update',
        'get_resource_learning_tasks','propose_resource_task','get_user_evidence','get_user_category_stats'}),
    (r'棋盘|局面|复盘|这步|变化|走法|引擎|棋谱|分析', {'get_current_position','analyze_position',
        'get_review_comparison','read_engine_result','decode_existing_variation','open_analysis_board',
        'locate_analysis_node','request_ui_operation','search_user_positions','get_user_game','get_user_evidence'}),
]


def explicit_preference(message):
    text=message.strip()
    if re.search(r'这次|本次|今天|临时|暂时|这轮|本轮|这周|最近|如果|[?？；;\n]|https?://',text):
        return None
    if re.search(r'不要记|别记|不要保存|不要存|别保存|不记住|不用记|不要再记|忘记|忘掉|删除',text):
        return None
    if re.fullmatch(r'(?:请)?(?:以后(?:请)?(?:优先|尽量|不要|只用|多用|少用)|我(?:一直|长期)?(?:更喜欢|偏好|喜欢|不喜欢)|记住[：:，, ]*我(?:喜欢|偏好)).{1,150}',text):
        return text
    return None


def quick_opening(message):
    return bool(re.fullmatch(r'(?:请|帮我|请帮我)?(?:简单|简要)?(?:介绍一下|介绍下|介绍|什么是|讲讲|说说).{1,22}(?:防御|防卫|开局|体系|弃兵|布局)[。？！!? ]*',message.strip())
                and not re.search('我的|最近|对局|战绩|结合|推荐|如何|资料|视频|比较|适合|分析|详细|研究|和|与',message))


def bili_videos(message):
    return bool(re.search(r'B *站|哔哩哔哩|bilibili',message,re.I) and '视频' in message
                and not re.search(r'其他平台|不限|以及|网站|文章|书籍|网页|也行|优先|包括|YouTube|油管|对局|棋局|棋谱|系统学习|分析|变例|顺便|还有|除了',message,re.I))


def tool_set(message,context):
    if quick_opening(message):return {'search_opening_knowledge'}
    matches=[names for pattern,names in GROUPS if re.search(pattern,message)]
    if len(matches)!=1 or len(message)>60 or context.get('initial') or re.search(
            r'https?://|综合|结合|以及|继续|之前|刚才|上次|同时|然后|再|并|推荐|帮我制定',message):
        return None
    return COMMON | matches[0]


def size(value):
    return len(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode())


def page_snapshot(context):
    data={k:v for k,v in context.items() if k not in ('source_session','source_pgn') and v is not None}
    if len(data.get('history',[]))>16:
        data['history_length']=len(data.pop('history'))
        data['history_ref']='get_current_position'
    return data


def clean(role,text):
    if role!='assistant':return text
    text=re.sub(r'\n*\[(?:用户取消，回答未完成|运行失败，保留已有内容)；草案尚未应用\]\s*$','',text)
    return re.sub(r'\n*本轮检索已停止（(?:time_limit|tool_limit|result_size_limit|empty_limit|sdk_turn_limit|execution_limit)）。已完成的工具结果和资源卡片已保留。.*?当前证据不足以补充未经验证的结论；可以缩小范围后继续询问。\s*$','',text,flags=re.S)


def excerpt(text,n):
    if len(text)<=n:return text
    if n<8:return text[-n:] if n else ''
    tail=n//3
    return text[:n-tail-1]+'…'+text[-tail:]


def opening_aliases(terms,question):
    if not terms or not hasattr(terms,'by_id'):return ()
    expanded=terms.expand_query(question)
    return tuple(alias.casefold() for match,group in zip(expanded['matches'],expanded['groups'])
                 if terms.by_id[match['term_id']]['category']=='opening' for alias in group if alias)


def link_kind(url):
    p=urlsplit(url)
    if p.hostname in ('www.bilibili.com','bilibili.com','m.bilibili.com') and p.path.startswith('/video/'):
        return 'video'
    if p.hostname in ('www.youtube.com','youtube.com','m.youtube.com') and (
            p.path=='/watch' and parse_qs(p.query).get('v') or p.path.startswith(('/shorts/','/live/'))):
        return 'video'
    if p.hostname=='youtu.be' and p.path.strip('/'):return 'video'
    return 'web'


def usable_bili_video(row,aliases=()):
    if row['kind'] not in ('video','tutorial') or source_key(row)[0]!='bili':return False
    url=urlsplit(row['url'])
    if not re.fullmatch(r'/video/(?:BV[A-Za-z0-9]{10}|av[0-9]+)/?',url.path):return False
    return relevant_video(row,aliases)


def relevant_video(row,aliases):
    title=row.get('title','').strip()
    if not title or title.casefold()==urlsplit(row.get('url') or '').hostname:return False
    if aliases:
        title=title.casefold().replace('斯堪的那维亚','斯堪的纳维亚')
        if any(alias in title for alias in aliases):return True
        stems=[re.sub(r'(?:体系|系统|防御|开局|布局|弃兵|防卫| defense| system| opening| gambit)$','',w) for w in aliases]
        return bool(re.search('国象|国际象棋|chess|开局|弃兵|变例|残局|中局|棋谱',title)
                    and any(len(w)>=2 and w in title for w in stems))
    return True


def source_key(r):
    # Keep distinct answers, PGNs, tutorial anchors and different cuts of a video.
    from .coach_media import video_link
    address=r.get('url') or r.get('source_url') or ''
    media=video_link(address)
    if media and r['kind'] in ('video','tutorial','web','article'):
        if media['platform']=='哔哩哔哩':return ('bili','/video/'+media['native_id'],str(media['part']),r.get('start_s'))
        return ('youtube',media['native_id'],r.get('start_s'))
    if r['kind'] in ('video','tutorial') and r.get('url'):
        url=urlsplit(r['url'])
        params=parse_qs(url.query)
        if url.hostname in ('www.bilibili.com','bilibili.com','m.bilibili.com') and url.path.startswith('/video/'):
            return ('bili',url.path.rstrip('/'),params.get('p',['1'])[0],r.get('start_s'))
        if r['kind']=='tutorial':return ('tutorial',r['id'])
        if url.hostname=='youtu.be' or (url.hostname in ('www.youtube.com','youtube.com') and params.get('v')):
            return ('youtube',url.path.strip('/') if url.hostname=='youtu.be' else params['v'][0])
        return ('video',r['url'])
    return (r['kind'],r['id'])


def select_resources(candidates,text,ratings=None):
    """Rank explicit choices. A mention alone is not an endorsement."""
    ratings=ratings or {}
    rows=[]
    candidates=list(candidates)
    local={source_key(r):r for r in candidates if r['kind']=='tutorial' and source_key(r)[0]=='bili'}
    for r in candidates:
        rating=ratings.get(r['id'],{})
        original=r
        if r['kind']=='video':r=local.get(source_key(r),r)
        kind=r['kind']
        cited=original['id'] in text or bool(original.get('url') and original['url'] in text)
        cited=cited or r['id'] in text or bool(r.get('url') and r['url'] in text)
        title=r.get('title','')
        mentioned=cited or (len(title)>=3 and title in text)
        tier=rating.get('tier','line' if kind in ('opening','engine') else 'mentioned' if mentioned else 'candidate')
        rows.append({**r,**rating,'tier':tier,'mentioned':mentioned})
    rank={'priority':0,'line':1,'extra':2,'mentioned':3,'candidate':4}
    rows.sort(key=lambda r:(rank[r['tier']],r.get('order',len(ratings)),not r['mentioned']))
    seen=set()
    selected=[]
    for row in rows:
        key=source_key(row)
        if key not in seen:
            selected.append(row)
            seen.add(key)
    return selected


def project(result):
    if not isinstance(result,dict):raise ValueError('工具返回值必须是对象')
    if 'items' in result and isinstance(result['items'],list):
        if result.get('returned',len(result['items']))!=len(result['items']):
            raise ValueError('工具返回条数不一致')
    if 'resources' in result:
        result={**result,'resources':[{k:r[k] for k in ('id','kind','title','url','start_s','quality')
                                       if r.get(k) is not None} for r in result['resources']]}
    items=result.get('items') or []
    if len(items)>1 and all(isinstance(x,dict) for x in items):
        # Factor only identical provenance, without changing individual evidence.
        shared={k:v for k,v in items[0].items() if k in (
            'source','license','attribution','data_version','source_file','ordering','source_path',
            'author','quality_status','warnings','pending','source_url','local_url')
            and all(k in other and other[k]==v for other in items[1:])}
        if shared:
            items=[{k:v for k,v in row.items() if k not in shared} for row in items]
            result={**result,'shared_item_fields':shared,'items':items}
    resources=result.get('resources',[])
    if resources and len(resources)==len(items) and all(isinstance(x,dict) for x in items):
        if all(r['kind'] in ('article','opening','tutorial','video','puzzle') for r in resources):
            result={**result,'items':[dict(row,resource_id=r['id']) for row,r in zip(items,resources)]}
            del result['resources']
    return result


def detail_summary(result):
    fields=('status','coverage','total','returned','has_more','total_games','limitations','metric_scope','title','source')
    summary={k:result[k] for k in fields if k in result}
    for key in ('items','resources'):
        if isinstance(result.get(key),list):
            summary[key]=[{k:excerpt(v,160) if isinstance(v,str) else v for k,v in row.items()
                           if k in ('id','resource_id','title','kind','game_id','ply','opening','games','color','loss_cp','name','eco')}
                          for row in result[key][:3] if isinstance(row,dict)]
    return summary if size(summary)<5000 else {'total':result.get('total')}
