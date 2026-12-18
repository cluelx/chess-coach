"""Record or re-record changed lines. The MP4 renderer never sends text to a network service."""
from voice import *
from course import load
import hashlib
def record(data):
    output=ROOT/'audio'
    meta=output/'takes.json'
    done=json.loads(meta.read_text(encoding='utf8')) if meta.is_file() else {}
    tts=None
    total=0
    for chapter in data['chapters']:
        for cue in chapter['cues']:
            txt=cue.get('talk',cue['text'])
            sid=data['speaker']['sid'];speed=cue.get('speed',data['speaker']['speed'])
            conf={'voice':sid,'speed':speed,'text':txt}
            cid=cue['id']
            dest=output/(cid+'.wav')
            if (done.get(cid,{}).get('settings')!=conf or not dest.is_file() or done.get(cid,{}).get('sha256')!=hashlib.sha256(dest.read_bytes()).hexdigest()):
                if not tts:tts=engine()
                wav=synth(tts,txt,sid,speed)
                if len(wav)<.75*RATE or len(wav)>11*RATE:raise RuntimeError(f'{cid} invalid length')
                sf.write(dest,wav*.82/max(abs(wav)),RATE,subtype='PCM_16')
                done[cid]={'settings':conf,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()}
                meta.write_text(json.dumps(done,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
            duration=sf.info(dest).duration
            print(cid,round(duration,2),txt,flush=True)
            total+=duration
    print('voice seconds',round(total,3))
if __name__=='__main__':record(load())

