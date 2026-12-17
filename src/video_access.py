"""Independent access and full-media checks; never bypass paid access."""
import json,math
from urllib.parse import urlsplit,parse_qs


def check_access(ydl,url,info=None):
    info=info or {}
    duration=info.get('duration')
    evidence={}
    if 'bilibili.com' in (urlsplit(url).hostname or ''):
        bvid=urlsplit(url).path.rstrip('/').split('/')[-1]
        with ydl.urlopen('https://api.bilibili.com/x/web-interface/view?bvid='+bvid) as response:
            payload=json.loads(response.read().decode('utf-8'))
        if payload.get('code')!=0:raise ValueError('access_unknown: 无法核验B站访问权限')
        data=payload['data'];rights=data.get('rights') or {}
        evidence={'is_upower_exclusive':data.get('is_upower_exclusive'),'rights':rights}
        blocked = [k for k in ('pay','ugc_pay','ugc_pay_preview','arc_pay') if rights.get(k)]
        if data.get('is_upower_exclusive'):
            blocked.insert(0, 'is_upower_exclusive')
        if blocked:
            raise ValueError('access_restricted: 充电专属、付费或试看视频，已跳过；平台标记=' + ','.join(blocked))
        part=int(parse_qs(urlsplit(url).query).get('p',['1'])[0])
        page=next((x for x in data.get('pages',[]) if x.get('page')==part),None)
        if not page:raise ValueError('access_unknown: 无法核验指定分集')
        duration=page.get('duration')
    if info.get('availability') in ('premium_only','subscriber_only','needs_auth','private') or info.get('is_preview'):
        raise ValueError('access_restricted: 视频访问受限或为试看')
    if not isinstance(duration,(int,float)) or not math.isfinite(duration) or duration<=0:
        raise ValueError('access_unknown: 无法取得原始完整分集时长')
    return {'status':'public','expected_duration_s':duration,'evidence':evidence}


def verify_duration(expected,actual):
    if not isinstance(actual,(int,float)) or not math.isfinite(actual) or actual<=0:
        raise ValueError('incomplete_media: 实际媒体时长未知')
    if abs(actual-expected)>max(3,expected*.02):
        raise ValueError(f'incomplete_media: 原视频{expected:.3f}秒，实际媒体{actual:.3f}秒，拒绝作为完整视频')
    return {'status':'duration_verified','expected_duration_s':expected,'actual_duration_s':actual}
