"""Decode complete streams, compare mux clocks, capture layout samples and original audio excerpts."""
from build import *
import av,numpy as np
from PIL import Image,ImageDraw
def job(id):
    base=ROOT/'out'/id
    web=js(WEB/'courses.json')
    d=js((SAMPLE/'out/course.zh-CN.json') if id=='first-game' else base/'timeline.json')
    p=SAMPLE/'out/first-game.mp4' if id=='first-game' else base/(id+'.mp4');data=ROOT/'qa/media'/id;data.mkdir(parents=True,exist_ok=True)
    srt=SAMPLE/'out/first-game.zh-CN.srt' if id=='first-game' else base/(id+'.srt');s=srt.read_text(encoding='utf8')
    def secs(t):hh,mm,ss=t.replace(',','.').split(':');return int(hh)*3600+int(mm)*60+float(ss)
    times=[(secs(a),secs(b),t.strip()) for a,b,t in re.findall(r'(\d+:\d+:\d+,\d+) --> (\d+:\d+:\d+,\d+)\n(.*?)(?:\n\n|\Z)',s,re.S)]
    assert times and all(0<=a<b<=d['duration']+.001 for a,b,_ in times) and all(x[1]<=y[0] for x,y in zip(times,times[1:]))
    if id!='first-game':actual=[(x[0]/30,x[1],x[2]) for sc in d['scenes'] for r in sc['rows'] for x in r['captions']]
    else:actual=[(c['start'],c['end'],c['text']) for sc in d['chapters'] for c in sc['cues']]
    assert len(times)==len(actual) and all(abs(a-x)<.0011 and abs(b-y)<.0011 for (a,b,t),(x,y,u) in zip(times,actual))
    if id!='first-game':assert all(t==u for (a,b,t),(x,y,u) in zip(times,actual))
    # Select actual start, one settled frame per scene, on-move and outro frames.
    scenes=d['chapters'] if id=='first-game' else d['scenes'];chosen={1,d['totalFrames']-10}
    for sc in scenes:
        if id=='first-game':
            if sc['moves']:chosen.add(sc['moves'][0]['endFrame']+4)
        else:
            animated=next((r for r in sc['rows'] if r.get('motion')),None)
            if animated:chosen.update([animated['motion']+12,animated['land']+5])
    total=0;samples=0;endA=0;early=[];frames=[];a_end=v_end=None
    with av.open(str(p)) as f:
        v=f.streams.video[0];a=f.streams.audio[0];assert (v.width,v.height,float(v.average_rate))==(1920,1080,30) and v.codec_context.name=='h264' and a.codec_context.name=='aac';v.thread_type='AUTO';v.codec_context.thread_count=2
        for frame in f.decode(video=0):
            if total in chosen:
                im=frame.to_image().resize((416,234));frames.append((total,im.copy()))
            total+=1
        assert total==d['totalFrames'],(id,total,d['totalFrames'])
    with av.open(str(p)) as f:
        for frame in f.decode(audio=0):
            samples+=frame.samples;endA=float(frame.time or 0)+frame.samples/frame.sample_rate
    assert abs(endA-d['duration'])<.06
    sheet=Image.new('RGB',(416*3,259*math.ceil(len(frames)/3)),(15,40,40));dr=ImageDraw.Draw(sheet)
    for n,(k,img) in enumerate(frames):
        x=(n%3)*416;y=(n//3)*259;sheet.paste(img,(x,y));dr.text((x+4,y+238),str(k)+'   '+stamp(k/30),fill='white')
    sheet.save(data/'contact.jpg',quality=90)
    import render
    ff=render.ffmpeg();points=[.35,max(1,d['duration']*.49),max(1,d['duration']-4.8)]
    filters=';'.join(f'[0:a]atrim=start={at:.4f}:duration=4.5,asetpts=PTS-STARTPTS[a{i}]' for i,at in enumerate(points))+';[a0][a1][a2]concat=n=3:v=0:a=1[o]'
    subprocess.run([ff,'-v','error','-y','-i',str(p),'-filter_complex',filters,'-map','[o]','-ac','1','-ar','24000','-c:a','libmp3lame','-b:a','48k',str(data/'listen.mp3')],check=True)
    if id=='first-game':
        # New publishing cover only; artwork remains the original rendered illustration.
        with av.open(str(p)) as f:
            pic=next(f.decode(video=0)).to_image()
        from PIL import ImageFont
        font=ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',66);dc=ImageDraw.Draw(pic);dc.rectangle((0,922,1920,1080),fill=(12,47,48));dc.text((65,961),'只吃一个兵，怎么就赢了？',fill=(255,242,218),font=font);pic.save(base/'cover.jpg',quality=93)
    result=dict(id=id,path=str(p.relative_to(REPO)),sha256=dig(p),bytes=p.stat().st_size,frames=total,duration=d['duration'],audioSamples=samples,audioEnd=endA,cues=len(times),snapshotFrames=sorted(chosen),listeningExcerptStarts=points);dump(data/'result.json',result);print(id,total,len(times),flush=True)
if __name__=='__main__':
    from publish_catalog import ORDER
    for id in (sys.argv[1:] or ['first-game','london','safety','queen-box','opening-choices','italian','caro']):job(id)
