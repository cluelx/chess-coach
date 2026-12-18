"""Rasterise original vector artwork frame by frame, then stream BGRA directly to FFmpeg (no temporary sequence)."""
from panel import *
from timing import stamp
from PIL import Image, ImageDraw
from pathlib import Path
import argparse, time, os, shutil, subprocess, contextlib
OUT=ROOT/'out';QA=ROOT/'qa'
def ffmpeg():
    exe=os.getenv('CHESS_LESSON_FFMPEG') or shutil.which('ffmpeg')
    if exe:return str(exe)
    optional=next((REPO/'.tmp/test-deps/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'),None)
    if optional:return str(optional)
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()
def raw_image(skimg):
    return Image.frombytes('RGBA',(skimg.width(),skimg.height()),skimg.tobytes(),'raw','BGRA').convert('RGB')
def sheet(items,file,columns=3,tile=460):
    hh=round(tile*9/16)
    sheet=Image.new('RGB',(tile*columns,(hh+21)*math.ceil(len(items)/columns)),(4,19,23))
    d=ImageDraw.Draw(sheet)
    for i,(label,img) in enumerate(items):
        x=i%columns*tile;y=i//columns*(hh+21)
        sheet.paste(img.resize((tile,hh),Image.Resampling.LANCZOS),(x,y))
        d.text((x+5,y+hh+3),label,fill=(224,194,126))
    sheet.save(file,quality=94,subsampling=0)
class Renderer:
    def __init__(self):
        self.field=field();self.base=boardbase()
        self.back=None;self.prevstart=-1
        self.dst=surface()
    def scene(self,s,z):
        c=s.getCanvas();g=G(c)
        c.drawImage(self.field,0,0)
        BoardFilm(c,z).board(self.base)
        Panel(c,z,s.makeImageSnapshot() if z.id in OPTICS else None).draw()
        return g
    def frame(self,k):
        z=Film(k)
        g=self.scene(self.dst,z)
        if z.i and z.age<.385:
            if self.prevstart!=z.ch['frame']:
                target=surface()
                self.scene(target,Film(z.ch['frame']-1))
                self.back=target.makeImageSnapshot()
                self.prevstart=z.ch['frame']
            edge=remap(-245,W+255,smooth(z.age/.385))
            g.c.save()
            g.c.clipPath(path([(edge+210,0),(W+600,0),(W+600,949),(edge-210,949)]))
            g.c.drawImage(self.back,0,0)
            g.c.restore()
            g.line(edge+210,0,edge-210,949,BRASS,9)
            g.line(edge+225,0,edge-195,949,PAPER,3)
        captions(g,z)
        return self.dst.makeImageSnapshot()
    def sample(self):
        t=time.monotonic()
        items=[]
        for i,ch,j,cue in CUES:
            k=round(cue['voiceFrame']*.38+(cue['end']*FPS)*.62)
            img=raw_image(self.frame(k))
            name=cue['id']
            if name in ('hook-01','setup-05','queen-01','knight-03','check-05','ep-02','game-08'):
                img.save(QA/(name+'.png'))
            items.append((name+'  '+stamp(k/FPS),img.resize((480,270),Image.Resampling.LANCZOS)))
        for n in range(0,len(items),12):
            sheet(items[n:n+12],QA/f'board-{n//12:02}.jpg',3,480)
        print('Proofs:',len(items),round(time.monotonic()-t,2))
    def chapters(self):
        meta=QA/'chapters.ffmeta'
        lines=[';FFMETADATA1','title='+data['title'],'artist=Chess Coach']
        for ch in data['chapters']:
            lines.extend(['[CHAPTER]','TIMEBASE=1/'+str(FPS),'START='+str(ch['frame']),'END='+str(round(ch['end']*FPS)),'title='+ch['title']])
        meta.write_text('\n'.join(lines)+'\n',encoding='utf8',newline='\n')
        return str(meta)
    def mp4(self,begin=0,stop=None,threads=4):
        last=stop if stop is not None else data['totalFrames']
        assert 0<=begin<last<=data['totalFrames']
        master=begin==0 and last==data['totalFrames']
        target=OUT/'first-game.mp4' if master else QA/f'pilot-{begin}.mp4'
        tmp=target.with_suffix('.partial.mp4')
        count=last-begin
        log=QA/('encode.log' if master else 'pilot.log')
        cmd=[ffmpeg(),'-hide_banner','-loglevel','warning','-y','-f','rawvideo','-pix_fmt','bgra','-s','1920x1080',
             '-r',str(FPS),'-i','pipe:0','-ss',f'{begin/FPS:.9f}','-t',f'{count/FPS:.9f}','-i',str(QA/'mix.wav')]
        if master:cmd+=['-i',self.chapters(),'-map_metadata','2','-map_chapters','2']
        cmd+=['-map','0:v:0','-map','1:a:0','-filter_threads','2','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
              '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv',
              '-c:v','libx264','-crf','16.5','-preset','veryfast','-threads:v',str(threads),
              '-g','90','-c:a','aac','-ar','48000','-b:a','192k','-movflags','+faststart',str(tmp)]
        t=time.monotonic()
        with log.open('w',encoding='utf8') as notes:
            child=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=notes,stderr=notes,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                for k in range(begin,last):
                    pic=self.frame(k)
                    child.stdin.write(pic.tobytes())
                    del pic
                    if k%450==0 and k>begin:print(f'{k-begin}/{count}  {(k-begin)/(time.monotonic()-t):.1f} fps',flush=True)
                child.stdin.close()
                if child.wait():raise RuntimeError('encoding failed; inspect '+str(log))
            except BaseException:
                with contextlib.suppress(Exception):child.stdin.close()
                child.wait()
                raise
        tmp.replace(target)
        print(target,target.stat().st_size,'B',round(time.monotonic()-t,2),'s',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--proofs',action='store_true')
    p.add_argument('--clip',nargs=2,type=float,metavar=('START_SEC','STOP_SEC'))
    p.add_argument('--movie',action='store_true')
    p.add_argument('--threads',default=4,type=int)
    args=p.parse_args()
    engine=Renderer()
    if args.proofs:engine.sample()
    if args.clip:engine.mp4(*[round(a*FPS) for a in args.clip],args.threads)
    if args.movie:engine.mp4(threads=args.threads)

