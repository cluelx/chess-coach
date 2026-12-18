"""Verify actual recommendation metadata at Bilibili; no cookies, media downloads or login."""
import argparse, hashlib, json, re, time
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.parse import parse_qs,urlsplit,urlencode
from urllib.request import build_opener,Request
def main():
    p=argparse.ArgumentParser();p.add_argument('qa',type=Path);p.add_argument('--attempt',default='full');a=p.parse_args()
    assert re.fullmatch('[a-z0-9-]{1,24}',a.attempt)
    evidence=a.qa.resolve()/'report'/'evidence';out=evidence/('public-recommendation-check-'+a.attempt+'.json')
    prior=json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    videos={}
    for file in sorted(evidence.glob('repair-*-video-?-'+a.attempt+'.json')):
        receipt=json.loads(file.read_text(encoding='utf-8-sig'))
        for turn in receipt.get('cases',[]):
            for row in turn.get('rids') or []:
                if row.get('kind')!='video' or row.get('tier')!='priority':continue
                u=urlsplit(row.get('url',''));m=re.fullmatch('/video/(BV[a-zA-Z0-9]{10})/?',u.path)
                if u.scheme!='https' or u.hostname not in ('www.bilibili.com','bilibili.com','m.bilibili.com') or not m:continue
                part=parse_qs(u.query).get('p',['1'])[0];assert re.fullmatch('[1-9][0-9]{0,4}',part)
                key=m[1]+':'+part;videos.setdefault(key,[]).append({'journey':file.stem,'step':turn['id'],'title':row.get('title','')})
    launcher=build_opener()
    for key,ctx in videos.items():
        if key in prior:prior[key]['actual_recommendations']=ctx;continue
        bv,part=key.split(':');data={'actual_recommendations':ctx,'official_bv':bv,'part':int(part)};prior[key]=data
        try:
            endpoint='https://api.bilibili.com/x/web-interface/view?'+urlencode({'bvid':bv})
            req=Request(endpoint,headers={'User-Agent':'ChessCoach/2.2.1 public metadata QA','Accept':'application/json'})
            with launcher.open(req,timeout=10) as r:response=json.loads(r.read(2_000_000));data['http']=r.status
            record=response.get('data') or {};data['platform_code']=response.get('code')
            if response.get('code')==0 and record.get('bvid')==bv:
                pages=record.get('pages') or [];ep=next((v for v in pages if v.get('page')==int(part)),None)
                data.update(status='metadata-confirmed' if ep else 'part-not-found',title=record.get('title',''),duration=ep.get('duration') if ep else None,episode_title=ep.get('part') if ep else '')
            else:data['status']='platform-not-confirmed'
        except HTTPError as e:data.update(status='http-error',http=e.code)
        except (URLError,ValueError,TimeoutError):data['status']='network-or-response-error'
        out.write_text(json.dumps(prior,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        time.sleep(.6)
    out.write_text(json.dumps(prior,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Unique surfaced Bilibili episodes',len(videos),'proven metadata',sum(prior[k].get('status')=='metadata-confirmed' for k in videos))
if __name__=='__main__':main()
