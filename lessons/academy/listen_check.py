"""Independent ASR inspection of the final mixed audio: this is not human listening."""
from build import *
import difflib
from faster_whisper import WhisperModel
home=Path(os.getenv('USERPROFILE',''));models=home/'.cache/huggingface/hub/models--Systran--faster-whisper-tiny/snapshots'
path=next(p for p in models.iterdir() if (p/'model.bin').is_file())
eng=WhisperModel(str(path),device='cpu',compute_type='int8',cpu_threads=2,local_files_only=True)
for id in sys.argv[1:]:
    base=ROOT/'qa/media'/id;rs=js(base/'result.json');vf=REPO/rs['path'];ts=js((SAMPLE/'out/course.zh-CN.json') if id=='first-game' else ROOT/'out'/id/'timeline.json')
    if id=='first-game':cues=[(c['start'],c['end'],c['text']) for s in ts['chapters'] for c in s['cues']]
    else:cues=[(t/30,e,c) for s in ts['scenes'] for r in s['rows'] for t,e,c in r['captions']]
    import numpy as np,render
    mono=np.frombuffer(subprocess.check_output([render.ffmpeg(),'-v','error','-i',str(vf),'-vn','-f','f32le','-ar','16000','-ac','1','-']),dtype=np.float32)
    segs,info=eng.transcribe(mono,language='zh',beam_size=1,condition_on_previous_text=False,vad_filter=False)
    lines=[{'start':s.start,'end':s.end,'asr':s.text} for s in segs]
    clean=lambda t:re.sub(r'[\s，。？！、；：,.!?\-]','',t)
    for r in lines:
        src=''.join(c for t,e,c in cues if e>r['start'] and t<r['end']);r['overlappingCaptions']=src;r['roughSimilarity']=round(difflib.SequenceMatcher(None,clean(src),clean(r['asr'])).ratio(),3)
    dump(base/'asr.json',dict(approximate=True,model='Systran faster-whisper tiny / local '+path.name,language=info.language,decodedAudioSeconds=info.duration,segments=lines));print(id,len(lines),round(info.duration,1),flush=True)
