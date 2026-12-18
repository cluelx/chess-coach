"""Full HD continuous-time board animation. JPEG pipeline avoids writing frame sequences."""
from build import *
from palette import *
from motion import BoardFilm,fenmap
from PIL import Image
from bisect import bisect_right
from functools import lru_cache
import numpy as np
import render as sample
def words(s,n=13):
    out=[];buf=''
    for c in s:
        buf+=c
        if len(buf)>=n or (len(buf)>=n-3 and c in '，。？！：；'):out.append(buf);buf=''
    if buf:out.append(buf)
    return out
class Frame:
    def __init__(self,d):
        self.d=d;self.bg=field();self.bd=boardbase();self.dst=surface()
        self.table=[(i,s,j,r) for i,s in enumerate(d['scenes']) for j,r in enumerate(s['rows'])];self.times=[r['frame'] for i,s,j,r in self.table]
    def frame(self,k,cover=False):
        i,s,j,r=self.table[bisect_right(self.times,k)-1];c=self.dst.getCanvas();g=G(c);c.drawImage(self.bg,0,0)
        # Reframe the board at every new teaching position; leave settled inspection time.
        age=(k-r['frame'])/30;arr=cl(age/.85); prog=cl((k-s['frame'])/max(1,s['end']*30-s['frame']));c.save();zoom=1+.018*smooth(arr);c.translate(MX,MY);c.scale(zoom,zoom);c.translate(-MX,-MY);c.drawImage(self.bd,0,0);b=BoardFilm(c,None)
        has='uci' in r;u=smooth(cl((k-r.get('motion',k))/25)) if has else 1.; ready=not has or u>=1.;fen=r['fen'] if ready else r['before'];men=fenmap(fen)
        if has:
            a,to=r['uci'][:2],r['uci'][2:4];b.cover(a,BRASS,.34);b.cover(to,BRASS,.53);b.spark(to,JADE,max(0,1-abs(k-r['land'])/16))
        for sq in r['marks']:
            if '>' not in sq:b.cover(sq,JADE,.32);b.ring(sq,BRASS,.73)
        for sq,pc in men.items():
            if has and not ready and u>0:
                if sq==a:continue
                if r['castle'] and sq in (('h1','a1') if r['side']=='white' else ('h8','a8')) and sq[0]==('h' if to[0]=='g' else 'a'):continue
                if sq==to or (r['ep'] and sq==to[0]+a[1]):
                    x,y=center(sq);g.piece(pc,x,y,96*(1-.35*u),1-u);continue
            g.piece(pc,*center(sq),96)
        if has and not ready and u>0:
            x,y=blend(a,to,u);g.piece(men[a],x,y-(32 if men[a][1]=='N' else 4)*sin(pi*u),96+5*sin(pi*u))
            if r['castle']:
                side='w' if r['side']=='white' else 'b';rank=a[1];ks=to[0]=='g';g.piece(side+'R',*blend(('h' if ks else 'a')+rank,('f' if ks else 'd')+rank,u),96)
        for sq in r['marks']:
            if '>' in sq:b.arrow(*sq.split('>'),max(.01,arr),SEAL if j%3==0 else BRASS,9,27,29,.94)
        c.restore()
        g.text('CHESS COACH   /   FIELD NOTES',1045,95,27,WAVE,'code');g.line(1045,124,1802,124,BRASS,2)
        g.text('私 人 棋 院    /    原 创 棋 课',1045,175,28,PAPER,'reg');g.text('NO. '+dnum(self.d),1794,176,27,BRASS,'code','r')
        topic=self.d['title'].split('：')[0] if '：' in self.d['title'] else self.d['title'].split('，')[0]
        g.text(topic,1040,293,73,PAPER,'title',maxw=743);g.text(self.d['sub'],1046,357,30,WAVE,'reg',maxw=744)
        g.box(1044,401,742,322,0x123D40,22);g.box(1044,401,8,322,BRASS,3)
        g.text(f'0{i+1}  /  '+s['title'],1085,457,29,GLOW,'cn',maxw=664);g.text(r['label'],1082,552,55,WHITE,'title',maxw=665)
        visible=[x.get('san','') for x in s['rows'][:j+1] if x.get('san')];san='  '.join(visible[-6:]) or 'POSITION   /   观察局面'
        g.text(san,1085,634,32,PAPER,'cn' if not visible else 'code',maxw=660)
        n=len(s['rows']);g.line(1086,677,1740,677,0x35625F,3);g.line(1086,677,1086+654*(j+1)/n,677,BRASS,4)
        turn=('白方' if fen.split()[1]=='w' else '黑方')+'走棋';g.text(turn,1050,792,34,PAPER);g.text('局面 '+str(j+1)+' / '+str(n),1788,790,29,WAVE,'reg','r')
        for ci in range(len(self.d['scenes'])):g.box(1051+ci*min(145,665/len(self.d['scenes'])),838,min(128,620/len(self.d['scenes'])),6,BRASS if ci==i else 0x42706A,3)
        g.box(0,932,1920,148,0x0A262B);g.box(100,963,7,66,BRASS,2)
        line=next((a[2] for a in r['captions'] if a[0]<=k and k<a[1]*30),None)
        if line:g.text(line,967,1019,48,PAPER,'reg','m',maxw=1610)
        if cover:g.box(0,932,1920,148,0x0A262B);g.text(self.d['title'],960,1030,76,PAPER,'title','m',maxw=1760)
        return self.dst.makeImageSnapshot()
def dnum(d):return d.get('num') or 'WEB'
def render(d):
    import skia
    from build import ROOT as R
    out=R/'out'/d['id'];work=R/'cache'/d['id'];qa=work/'qa';engine=Frame(d)
    settings={'source':dig(R/'content'/(d['id']+'.json')),'renderer':dig(Path(__file__)),'mix':dig(qa/'mix.wav'),'compiler':dig(R/'build.py')}
    meta=qa/'frames.ffmeta';txt(meta,';FFMETADATA1\ntitle='+d['title']+'\nartist=Chess Coach\n'+'\n'.join(f"[CHAPTER]\nTIMEBASE=1/30\nSTART={s['frame']}\nEND={round(s['end']*30)}\ntitle={s['title']}" for s in d['scenes']))
    target=out/(d['id']+'.mp4');sig=out/'build.json'
    if target.exists() and sig.exists() and js(sig).get('inputs')==settings and js(sig).get('sha256')==dig(target):print('cached',target);return
    sample.raw_image(engine.frame(d['scenes'][0]['rows'][min(1,len(d['scenes'][0]['rows'])-1)]['endFrame']-4,True)).save(out/'cover.jpg',quality=94,subsampling=0)
    dst=target.with_suffix('.partial.mp4'); ff=sample.ffmpeg();cmd=[ff,'-hide_banner','-loglevel','warning','-y','-f','image2pipe','-framerate','30','-vcodec','mjpeg','-i','pipe:0','-i',str(qa/'mix.wav'),'-i',str(meta),'-map','0:v','-map','1:a','-map_chapters','2','-map_metadata','2','-filter_threads','2','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-c:v','libx264','-preset','veryfast','-crf','18','-threads:v','3','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',str(dst)]
    with (qa/'encode.log').open('w') as f:
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=f,stderr=f,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            prev=None; jpg=None
            for k in range(d['totalFrames']):
                i,s,j,r=engine.table[bisect_right(engine.times,k)-1];age=k-r['frame']
                # Content remains stationary when the movement and highlights settle; cache identical frames rather than repeat rasterization.
                cap=next((a[0] for a in r['captions'] if a[0]<=k<a[1]*30),None)
                key=(r['id'],k if age<58 else -1,cap)
                if key!=prev:
                    pic=engine.frame(k);jpg=bytes(pic.encodeToData(skia.kJPEG,94));prev=key
                p.stdin.write(jpg)
            p.stdin.close()
            if p.wait():raise RuntimeError('FFmpeg failed: '+str(qa/'encode.log'))
        finally:
            if not p.stdin.closed:p.stdin.close()
            p.wait()
    dst.replace(target);dump(sig,{'inputs':settings,'sha256':dig(target),'frames':d['totalFrames'],'duration':d['duration']})
    print('DELIVERED',target,d['duration'],flush=True)
