"""One Pawn / 一兵之局. Deterministic original instrumental score and foley; no samples or MIDI files."""
import numpy as np, soundfile as sf
from scipy import signal
from course import *
from timing import FPS,SAMPLES,RATE
pi=np.pi
def rms(v):
    return np.sqrt(np.mean(np.square(v),dtype=np.float64)+1e-12)
def db(v):
    return round(float(20*np.log10(max(v,1e-12))),2)
def second(t):
    return round(t*RATE)
def clock(t):
    return np.arange(second(t),dtype='f')/RATE
def fade(t,a=.005,r=.035):
    return np.minimum(1,t/a)*np.clip((t[-1]-t)/r,0,1)
def voice(d):
    sound=np.zeros(d['totalFrames']*SAMPLES,dtype=np.float32)
    stats=[]
    for c in (c for ch in d['chapters'] for c in ch['cues']):
        raw,s=sf.read(ROOT/'audio'/(c['id']+'.wav'),dtype='float32')
        assert len(raw)==c['samples'] and s==RATE
        # Remove rumble, smooth peaks. Keep the original speech timing including breaths.
        raw=signal.sosfilt(signal.butter(2,73,btype='highpass',fs=RATE,output='sos'),raw)
        y=raw*min(.15/rms(raw),3.2)
        y=.94*np.tanh(y/.94)
        y*=.148/rms(y)
        if max(abs(y))>.86:y*=.86/max(abs(y))
        y*=fade(clock(len(y)/RATE),.01,.012)
        at=c['voiceFrame']*SAMPLES
        sound[at:at+len(y)]=y
        stats.append(dict(id=c['id'],voiceDBFS=db(rms(y))))
    return sound,stats
def score(d):
    n=d['totalFrames']*SAMPLES
    music=np.zeros((n,2),dtype='f');foley=np.zeros_like(music)
    rng=np.random.default_rng(420)
    def play(sec,wav,pan=0,fx=False):
        k=second(sec)
        if k>=n:return
        assert k>=0
        a=foley if fx else music
        a[k:k+len(wav)] += wav[:n-k,None]*np.array([np.sqrt(1-pan),np.sqrt(1+pan)],dtype='f')
    def instrument(sec,midi,kind,velocity=.5,pan=0,dur=1.1):
        freq=440*2**((midi-69)/12)
        t=clock(dur)
        w=2*pi*freq*t
        # Felt keys, a rounded double bass, soft wood and the occasional bell.
        if kind=='keys':
            theta=w+.004*np.sin(31*t)
            v=(np.sin(theta)+.33*np.sin(2.001*theta)*np.exp(-t*3)+.1*np.sin(3.005*theta)*np.exp(-t*5))
            v=(v+.38*np.sin(theta*.997))*np.exp(-2.3*t)*fade(t,.022,.25)
        elif kind=='bass':
            v=(np.sin(w)+.35*np.sin(2*w)+.13*np.sin(3*w)*np.exp(-t*11))*np.exp(-t*2.2)*fade(t,.015,.11)
        elif kind=='wood':
            v=(np.sin(w)+.3*np.sin(2.99*w)*np.exp(-t*13)+.3*np.sin(w*2.02)*np.exp(-t*9))*np.exp(-t*5.8)*fade(t,.006,.08)
        else:
            v=(np.sin(w+.005*np.sin(21*t))+.21*np.sin(w*2.003)+.31*np.sin(w*1.003))*np.exp(-t*2.44)*fade(t,.015,.24)
        play(sec,v*velocity,pan)
    def brush(sec,vel=.04):
        t=clock(.16)
        v=signal.sosfilt(signal.butter(2,[4800,8100],btype='bandpass',fs=RATE,output='sos'),rng.normal(size=t.shape))
        play(sec,vel*v*np.exp(-t*28)*fade(t,.009,.015),.18)
    def knock(sec,soft=1,low=1,pan=0):
        t=clock(.23)
        v=signal.sosfilt(signal.butter(2,[360,3500],btype='bandpass',fs=RATE,output='sos'),rng.normal(size=t.shape))
        body=2*pi*t*low
        m=(np.sin(body*339)+.67*np.sin(body*609)+.23*np.sin(body*1280))
        m=m*np.exp(-47*t)+1.7*v*np.exp(-128*t)
        play(sec,soft*m*fade(t,.001,.022),pan,True)
        play(sec+.046,m*.067*soft*fade(t),-pan,True)
    # Eight bars in D, alternate voicings in A and a darker bridge under the king's escape.
    normal=[(38,54,57,61,64),(37,52,57,59,64),(35,50,54,57,61),(33,52,55,59,61),
            (31,50,54,57,59),(30,49,52,57,61),(28,50,55,59,62),(33,50,52,57,59)]
    bridge=[(35,50,54,57,61),(30,49,52,56,59),(31,50,54,57,59),(33,52,55,57,61)]
    # Call and answer: a feather-light upbeat and four descending variations.
    themes=[[(0,2),(.58,3),(1.45,2),(2.68,1)],[(.51,1),(1.41,2),(2.39,0)],
           [(.02,3),(1.38,2),(2.13,1),(3.61,0)],[(.38,1),(.95,0),(2.03,2)],
           [(0,3),(.63,1),(2.18,2)],[(1.32,0),(1.83,2),(2.56,3),(3.49,1)]]
    bar=0;sec=.015
    while sec<d['duration']-4.1:
        sid=next(h['id'] for h in d['chapters'] if sec<h['end'])
        tense=sid in ('check','mate','stalemate')
        quick=sid in ('knight','game')
        beat=60/(94 if not tense else 87)
        if quick:beat=60/102
        idx=bar%8
        chord=bridge[idx%4] if tense else normal[idx]
        root,*notes=chord
        light=bar%16 in (7,14,15) or sid=='hook'
        instrument(sec,root,'bass',.55 if not tense else .64,0,beat*1.82)
        if not light:instrument(sec+(2.6 if bar%3 else 2)*beat,root+7,'bass',.25,0,beat*.98)
        for i,note in enumerate(notes):
            instrument(sec+.039*i+.014*rng.random(),note,'keys',.24 if not light else .2,(-1)**i*.28,beat*3.69)
        if not tense and not light:
            for i in (1,3):brush(sec+beat*i,.085 if not quick else .115)
            if idx in (2,6):brush(sec+beat*2.65,.042)
        if (bar%4 in (0,2) or quick) and not tense:
            motif=themes[(bar//2+bar//7)%len(themes)]
            for j,(offset,pitch) in enumerate(motif):
                instrument(sec+beat*offset+.008*rng.random(),notes[pitch]+12,'wood' if bar%5 else 'bell',.18 if not quick else .15,.24*(-1)**j,1.12)
        elif bar%4==1 or tense:
            for i,key in enumerate((1,3) if not tense else (0,1,2)):
                instrument(sec+(.54+i*.87)*beat,notes[key]+(0 if tense else 12),'keys',.105,(-1)**i*.4,.85)
        sec+=4*beat;bar+=1
    # Resolve with an original lifted D6/9 arpeggio.
    last=d['duration']-3.9
    for j,k in enumerate((38,50,54,57,64,66,69,74)):
        instrument(last+j*.29,k,'keys' if j<4 else 'bell',.37 if j<4 else .23,(-1)**j*.18,2.7)
    for i,ch in enumerate(d['chapters']):
        if i in (1,2,8,11,14):
            for j,k in enumerate((66,69)):instrument(ch['start']+.04+j*.114,k,'wood',.26,(-1)**j*.2,.76)
        for m in ch['moves']:
            p=(ord(m['uci'][2])-100.5)*.067
            x=m['end']
            if m['capture']:knock(x-.09,.59,1.52,p)
            if m['castle']:knock(m['start']+(x-m['start'])*.43,.96,.84,-.25)
            knock(x,.96 if m['side']=='white' else .9,1 if m['side']=='white' else .79,p)
            if m['mate'] and ch['id']!='hook':
                for j,k in enumerate((69,74)):instrument(x+.17+j*.202,k,'bell',.28,.2,1.25)
        if ch['id']=='promote':
            for j,k in enumerate((62,66,69,74)): instrument(ch['moves'][0]['end']+.123*j,k,'wood',.25,.22,.65)
    # A soft short stereo reflection, a music fade and a clean tail.
    for k in (.088,.182):
        j=second(k)
        music[j:]+=.088*music[:-j,::-1]
    music[-second(1.25):]*=np.linspace(1,0,second(1.25),dtype='f')[:,None]
    return music,foley
def mix(d):
    v,stats=voice(d)
    bg,sfx=score(d)
    # Center voice; control music using smoothed short-term energy, with a small anticipation.
    energy=np.sqrt((v.reshape((-1,SAMPLES))**2).mean(axis=1))
    gate=np.clip(energy*52,0,1)
    gate=np.convolve(gate,np.hanning(35)/np.hanning(35).sum(),mode='same')
    duck=np.interp(np.arange(len(v),dtype='f'),(np.arange(len(gate))-1.5)*SAMPLES,gate)
    bg*=.023/rms(bg)
    bg*=(1-.38*duck)[:,None]
    sfx*=.28/np.max(np.abs(sfx))
    levels=[]
    for cue,row in zip((c for ch in d['chapters'] for c in ch['cues']),stats):
        at=cue['voiceFrame']*SAMPLES; sl=slice(at,at+cue['samples'])
        vs=db(rms(v[sl])/rms(bg[sl]))
        row.update(musicDBFS=db(rms(bg[sl])),voiceOverMusicDB=vs)
        levels.append(vs)
    stereo=bg+sfx+v[:,None]
    # Transparent safety limiter only on rare overlapping peaks.
    stereo=np.where(abs(stereo)>.77,np.sign(stereo)*(.77+.10*np.tanh((abs(stereo)-.77)/.10)),stereo)
    sf.write(ROOT/'qa/mix.wav',stereo,RATE,subtype='PCM_24')
    quality=dict(totalSamples=len(v),rate=RATE,voiceDBFS=db(rms(v)),musicDBFS=db(rms(bg)),peakDBFS=db(np.max(abs(stereo))),
        minSeparationDB=min(levels),medianSeparationDB=round(float(np.median(levels)),2),cues=stats)
    print({k:v for k,v in quality.items() if k!='cues'})
    (ROOT/'qa/mix.json').write_text(json.dumps(quality,indent=2),encoding='utf8')
if __name__=='__main__':mix(load())

