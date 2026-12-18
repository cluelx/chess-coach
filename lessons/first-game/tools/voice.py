"""Render the Chinese dialogue locally, one semantic cue per WAV. No online speech API."""
from pathlib import Path
import sys, os, json, re
import numpy as np, soundfile as sf
from fetch_voice import ensure, BASE, MODEL
ROOT=Path(__file__).resolve().parents[1]
RATE=24000
def engine():
    import sherpa_onnx as so
    directory=ensure()
    d=lambda x: str(directory/x)
    m=so.OfflineTtsKokoroModelConfig(model=d("model.onnx"), voices=d("voices.bin"), tokens=d('tokens.txt'), lexicon=d('lexicon-zh.txt')+','+d('lexicon-us-en.txt'))
    c=so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(kokoro=m,num_threads=3,provider='cpu'),max_num_sentences=1,silence_scale=.25)
    if not c.validate(): raise RuntimeError('Invalid TTS runtime')
    return so.OfflineTts(c)
def synth(tts,txt,sid,speed):
    speech=tts.generate(txt,sid=sid,speed=speed)
    assert speech.sample_rate==RATE
    x=np.asarray(speech.samples,dtype=np.float32)
    # Trim only leading and trailing silence. Keep quiet consonants near each word.
    nz=np.where(np.abs(x)>.004)[0]
    if not len(nz): raise RuntimeError(txt)
    x=x[max(0,nz[0]-1800):min(len(x),nz[-1]+2300)].copy()
    x-=np.mean(x)
    x[:240]*=np.linspace(0,1,240)
    x[-480:]*=np.linspace(1,0,480)
    return x
def cast():
    tts=engine()
    print('available speakers',tts.num_speakers)
    voices=[46,49,53,58,64,68,76,83,89,96,99,102]
    out=ROOT/'qa'/'voice-audition'
    out.mkdir(exist_ok=True)
    text='你看，白棋只吃了一个兵，怎么就赢了呢？'
    mix=[]
    for i in voices:
        y=synth(tts,text,i,1.)
        sf.write(out/f'{i}.wav',y,RATE)
        mix.extend([y*.62/np.abs(y).max(),np.zeros(12000)])
        print(i,round(len(y)/RATE,2),flush=True)
    sf.write(out/'cast.wav',np.concatenate(mix),RATE)
if __name__=='__main__':cast()
