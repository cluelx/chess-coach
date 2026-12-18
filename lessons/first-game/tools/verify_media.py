"""Decode the delivered file from start to end. Verify every subtitle frame, the entire audio clock, and scene crops."""
from render import *
from timing import stamp
from scipy import signal
import av,soundfile as sf,numpy as np,collections
def report(path):
    d=load()
    total=d['totalFrames'];fps=d['fps'];duration=d['duration']
    with av.open(str(path)) as con:
        vid=con.streams.video[0];aud=con.streams.audio[0]
        vid.codec_context.thread_count=3
        report={'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
           'width':vid.width,'height':vid.height,'fps':float(vid.average_rate),'video':vid.codec_context.name,'format':vid.format.name,
           'audio':aud.codec_context.name,'channels':aud.channels,'rate':aud.rate,'duration':con.duration/1e6,
           'chapters':len(con.chapters() if callable(con.chapters) else con.chapters)}
        print(report,flush=True)
        assert (vid.width,vid.height,int(vid.average_rate))==(1920,1080,fps)
        assert (report['video'],report['audio'],report['format'])==('h264','aac','yuv420p')
        assert aud.rate==48000 and aud.channels==2
        assert abs(con.duration/1e6-duration)<.06
        assert report['chapters']==len(d['chapters'])
        cues=[cue for _,_,_,cue in CUES]
        lines=(OUT/'first-game.zh-CN.srt').read_text(encoding='utf8').strip().split('\n\n')
        assert len(lines)==len(cues)
        hasSub=np.zeros(total,bool)
        selected={0,total-1};cuekeys={};expectedBoundaries=set()
        for i,c in enumerate(cues):
            a,b=c['start'],c['end']
            assert lines[i]=='%d\n%s --> %s\n%s'%(i+1,stamp(a,','),stamp(b,','),c['text'])
            assert abs(b-a-c['samples']/24000)<.00001
            start=c['voiceFrame'];end=math.ceil(b*fps-1e-7)
            hasSub[start:end]=True
            if start>0:expectedBoundaries.add(start)
            expectedBoundaries.add(end)
            cuekeys[round((a*.43+b*.57)*fps)]=c['id']
            selected.update((start,end-1))
        for ch in d['chapters']:
            for move in ch['moves']:
                selected.update([move['startFrame'],(move['startFrame']+move['endFrame'])//2,move['endFrame']])
        selected.update(cuekeys)
        renderer=Renderer()
        error=[];maes=[];lows=[];prevY=None;events=[];samplelist=[];eyes=[];still=0;longest=0
        for k,frame in enumerate(con.decode(video=0)):
            if k>=total:raise ValueError('extra frame')
            assert abs(frame.time-k/fps)<.00003,(k,frame.time)
            p=frame.planes[0];y=np.frombuffer(p,dtype='uint8',count=p.line_size*H).reshape(H,p.line_size)[:,:W]
            lit=np.count_nonzero(y[976:1055:2,120:-120:2]>155)
            if bool(lit>145)!=hasSub[k]:error.append((k,int(lit)))
            if k%3==0:
                board=y[30:914:5,70:960:5].astype('i2')
                if board.std()<10:lows.append(k)
                if prevY is not None:
                    diff=np.abs(board-prevY).mean()
                    if diff<.035:still+=3
                    else:still=0
                    longest=max(longest,still)
                prevY=board
            if k in selected:
                # Lossy encoding is measured in RGB, with tolerances for matrix/colour conversion.
                true=np.array(raw_image(renderer.frame(k)).resize((480,270),Image.Resampling.BILINEAR),dtype='i2')
                observed=frame.reformat(width=480,height=270,format='rgb24').to_ndarray().astype('i2')
                mae=round(float(abs(true-observed).mean()),3)
                maes.append((mae,k))
            if k in cuekeys:
                eyes.append((cuekeys[k]+' '+stamp(k/fps),frame.reformat(width=432,height=244,format='rgb24').to_image()))
            if k%15==0:
                samplelist.append((stamp(k/fps)[3:],frame.reformat(width=260,height=146,format='rgb24').to_image()))
                if len(samplelist)==40:
                    sheet(samplelist,QA/f'view-{k//600:02}.jpg',5,258)
                    samplelist=[]
            if k and k%1800==0:print('Decoded:',k,flush=True)
        if samplelist:sheet(samplelist,QA/f'view-{k//600:02}.jpg',5,258)
        for i in range(0,len(eyes),12):
            sheet(eyes[i:i+12],QA/f'film-{i//12:02}.jpg',3,432)
        report.update(frames=k+1,subtitleCues=len(cues),subtitleFrameDisagreements=error[:16],
           blankSamples=lows,longestNearlyStillBoardSeconds=round(longest/fps,3),reconstructed=len(maes),
           avgRgbError=round(float(np.mean([x[0] for x in maes])),3),largestRgbError=max(maes),maxBoundarySamples=len(expectedBoundaries))
        print('Frames and captions:',report,flush=True)
    with av.open(str(path)) as con:
        sound=[];last=0
        for frame in con.decode(audio=0):
            assert abs(frame.time-last/48000)<.0002
            sound.append(frame.to_ndarray().T.copy());last+=frame.samples
        mix48=np.vstack(sound)
        stereo,sr=sf.read(QA/'mix.wav',dtype='float32')
        assert sr==24000 and len(stereo)==total*800
        pcm=signal.resample_poly(mix48,1,2,axis=0)
        assert 0<=len(pcm)-len(stereo)<1024,(len(pcm),len(stereo))
        x=pcm[:len(stereo)].mean(axis=1);y=stereo.mean(axis=1)
        lags=[];corr=[]
        for c in cues:
            t=c['voiceFrame']*800;b=t+c['samples']
            q=x[t:b];r=y[t:b]
            cc=signal.correlate(q,r,method='fft',mode='full')
            lags.append(int(np.argmax(cc))-(len(r)-1))
            corr.append(float(np.dot(q,r)/(np.linalg.norm(q)*np.linalg.norm(r))))
        report.update(decodedAudioSamples=last,decodedSamplePeakDb=round(float(20*np.log10(abs(mix48).max())),3),
          maxSpeechLagMs=round(max(abs(k) for k in lags)/24,4),minCorrelation=round(min(corr),6),
          maxSrtQuantizationMs=round(max(abs(x-round(x*1000)/1000) for c in cues for x in (c['start'],c['end']))*1000,6))
    (QA/'media.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    print(report)
    assert report['frames']==total and not error and not lows
    assert report['largestRgbError'][0]<12
    assert report['maxSpeechLagMs']<15 and report['minCorrelation']>.91
    assert report['decodedSamplePeakDb']<0
if __name__=='__main__':report(OUT/'first-game.mp4')

