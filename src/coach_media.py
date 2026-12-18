"""Stable public-media identity and metadata-only conversion preflight."""
from __future__ import annotations

import json
from urllib.parse import urlsplit, parse_qs, urlencode
import re
from urllib.request import Request, urlopen

from . import paths


def video_link(value):
    """Normalize recognized public links. No redirects, cookies or signed query strings."""
    try:
        u=urlsplit(value or '')
        if u.scheme not in ('http','https') or u.username is not None or u.password is not None or u.port not in (None,443,80):return None
        if u.hostname in ('www.bilibili.com','bilibili.com','m.bilibili.com'):
            v=re.fullmatch(r'/video/(BV[A-Za-z0-9]{10}|av[0-9]{1,16})/?',u.path)
            p=parse_qs(u.query).get('p',['1'])[0]
            if v and re.fullmatch(r'[1-9][0-9]{0,4}',p):
                return {'platform':'哔哩哔哩','url':f'https://www.bilibili.com/video/{v[1]}?p={p}',
                        'native_id':v[1],'part':int(p),'supported':v[1].startswith('BV')}
        if u.hostname in ('www.youtube.com','youtube.com','m.youtube.com','youtu.be'):
            if u.hostname=='youtu.be':vid=u.path.strip('/')
            elif u.path.startswith(('/shorts/','/live/')):vid=u.path.split('/')[2]
            else:vid=parse_qs(u.query).get('v',[''])[0] if u.path=='/watch' else ''
            if re.fullmatch(r'[a-zA-Z0-9_-]{11}',vid):
                return {'platform':'YouTube','url':'https://www.youtube.com/watch?v='+vid,
                        'native_id':vid,'part':1,'supported':False}
    except ValueError:pass
    return None


def public_bili(link):
    query=urlencode({'bvid':link['native_id']})
    request=Request('https://api.bilibili.com/x/web-interface/view?'+query,
                    headers={'User-Agent':'ChessCoach/2.2','Accept':'application/json'})
    try:
        with urlopen(request,timeout=7) as f:
            if urlsplit(f.url).hostname!='api.bilibili.com':return {'status':'unknown','reason':'原站元数据无法核验，未下载视频。'}
            answer=json.loads(f.read(1_000_000))
    except (OSError,ValueError):return {'status':'unknown','reason':'未能访问 B 站元数据，可能是网络或平台限制。未下载视频。'}
    if answer.get('code') in (-404,62002,62004,-403):
        return {'status':'unavailable','reason':'原站不存在、不可见或已下架。可打开原链接复核。'}
    data=answer.get('data')
    if answer.get('code')!=0 or not isinstance(data,dict):return {'status':'unknown','reason':'无法核验该视频是否可访问；未下载。'}
    rights=data.get('rights') or {}
    if data.get('is_upower_exclusive') or any(rights.get(k) for k in ('pay','ugc_pay','ugc_pay_preview','arc_pay')):
        return {'status':'restricted','reason':'这是付费、充电专属或试看内容，不支持下载和转换。'}
    page=next((p for p in data.get('pages',[]) if p.get('page')==link['part']),None)
    if not page or type(page.get('duration')) is not int or page['duration']<1:
        return {'status':'unavailable','reason':'指定分集缺失或没有完整时长。'}
    return {'status':'public_metadata','duration_s':page['duration'],'reason':'原站公开元数据和分集已核对；尚未检测实际画面。'}


def conversion_preflight(url,*,check):
    entry=video_link(url)
    if not entry or not entry['supported']:
        return {'can_start':False,'status':'unsupported','reason':'保留原链接。当前转换支持 B 站的完整 BV 单视频或指定分集。'}
    if not paths.has_video_pipeline():
        return {'can_start':False,'status':'missing_components','reason':'当前版本未安装识谱组件。可打开原视频。'}
    from .media_runtime import ffmpeg, parser_environment, MissingComponent
    try:
        ffmpeg()
        selected=parser_environment()
    except MissingComponent as exc:
        return {'can_start':False,'status':'missing_components','reason':str(exc)}
    status=public_bili(entry) if check else {'status':'not_checked','reason':'组件可用，未联网检查。'}
    return {'can_start':status['status']=='public_metadata','part':entry['part'],'model_source':selected.model_source,
            'pipeline':'检测二维棋盘 → 下载该分集 → 识谱输出 PGN → 字幕或离线转写 → 复核',
            **status}
