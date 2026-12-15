"""Sparse compatibility probe using the existing parser models."""
import argparse,json,os,sys,time,subprocess,re,uuid,hashlib
from pathlib import Path
from . import paths

PARSER=Path(os.environ.get("CHESS_COACH_PARSER_ROOT") or (Path(__file__).resolve().parents[2]/'chess-video-parser-stage1'))
_UNAVAILABLE=None
try:
    import numpy as np
    import cv2
    import onnxruntime as ort
    sys.path.insert(0,str(PARSER))
    from localize import detect
    from recognize_tiles import predict,WEIGHTS
except Exception as _exc:  # 桌面精简版不随包携带视频探测依赖
    np = cv2 = ort = None
    detect = predict = None
    WEIGHTS = ""
    _UNAVAILABLE = _exc

def probe(source,samples=12):
    if _UNAVAILABLE is not None:
        raise RuntimeError(f"当前版本未集成视频探测组件：{_UNAVAILABLE}")
    started=time.monotonic();media=source;remote=source.startswith(('https://','http://'));cap=None
    evidence=paths.data_root()/'video-probes'/uuid.uuid4().hex
    evidence.mkdir(parents=True)
    provenance={'model_sha256':hashlib.sha256(Path(WEIGHTS).read_bytes()).hexdigest(),'input':source,'remote':remote,'cache_used':False,'probe_id':evidence.name}
    headers={}
    if remote:
        from yt_dlp import YoutubeDL
        from .video_intake import canonical_url
        source=canonical_url(source)
        with YoutubeDL({'quiet':True,'noplaylist':True,'format':'bestvideo[height<=720]/best[height<=720]','socket_timeout':15,'retries':1}) as ydl:
            from .video_access import check_access
            access=check_access(ydl,source) if 'bilibili.com' in source else None
            info=ydl.extract_info(source,download=False)
            access=check_access(ydl,source,info)
            media=info['url'];headers=info.get('http_headers',{});duration=info.get('duration')
            from urllib.parse import urlsplit,parse_qs
            part=int(parse_qs(urlsplit(source).query).get('p',['1'])[0])
            if 'bilibili.com' in urlsplit(source).hostname:
                expected=urlsplit(source).path.rstrip('/').split('/')[-1]
                if info.get('id') not in ([expected,expected+'_p1'] if part==1 else [expected+f'_p{part}']):
                    raise ValueError('Resolved video ID/part differs from candidate')
            provenance.update(canonical_url=source,video_id=info.get('id'),title=info.get('title'),part=int(__import__('urllib.parse',fromlist=['parse_qs']).parse_qs(__import__('urllib.parse',fromlist=['urlsplit']).urlsplit(source).query).get('p',['1'])[0]),method='ffmpeg_remote_seek')
        if not duration:raise ValueError('Unknown remote duration')
    else:
        cap=cv2.VideoCapture(str(media))
        if not cap.isOpened():raise ValueError('Cannot open video')
        fps=cap.get(cv2.CAP_PROP_FPS);count=cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if fps<=0 or count<=0:cap.release();raise ValueError('Unknown duration')
        duration=count/fps
        provenance.update(local_path=str(Path(source).resolve()),method='local_seek')
    try:
        session=ort.InferenceSession(str(WEIGHTS),providers=['CPUExecutionProvider'])
        records=[]
        for stamp in np.linspace(duration*.04,duration*.96,samples):
            row={'requested_s':round(float(stamp),3)};records.append(row)
            if time.monotonic()-started>80:
                row.update(decoded=False,error='probe_time_budget_exhausted');continue
            if remote:
                import imageio_ffmpeg
                command=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','info','-rw_timeout','8000000']
                if headers:command+=['-headers',''.join(f'{k}: {v}\r\n' for k,v in headers.items())]
                command+=['-ss',str(float(stamp)),'-copyts','-i',media,'-an','-frames:v','1','-vf','showinfo','-f','image2pipe','-vcodec','png','pipe:1']
                try:
                    proc=subprocess.run(command,capture_output=True,timeout=12)
                    frame=cv2.imdecode(np.frombuffer(proc.stdout,dtype=np.uint8),cv2.IMREAD_COLOR) if proc.stdout else None
                    times=re.findall(r'pts_time:([0-9.]+)',proc.stderr.decode(errors='replace'))
                    row['time_s']=float(times[0]) if times else None
                    row['timestamp_verified']=bool(times)
                    ok=proc.returncode==0 and frame is not None
                    if not ok:row['error']='remote_frame_extraction_failed'
                except subprocess.TimeoutExpired:
                    ok=False;frame=None;row['error']='remote_frame_timeout'
            else:
                cap.set(cv2.CAP_PROP_POS_MSEC,float(stamp)*1000);ok,frame=cap.read()
                row['time_s']=cap.get(cv2.CAP_PROP_POS_MSEC)/1000
            if ok and remote and (row.get('time_s') is None or abs(row['time_s']-float(stamp))>max(1,duration*.01)):
                ok=False;row['error']='unverified_or_mismatched_sample_timestamp'
            row['decoded']=bool(ok)
            if not ok:continue
            image=evidence/f'{len(records):03d}.jpg';cv2.imwrite(str(image),frame)
            row['evidence_file']=str(image);row['image_sha256']=hashlib.sha256(image.read_bytes()).hexdigest()
            box,score=detect(frame);row.update(grid_score=score,box=box)
            if box is None:continue
            x,y,side=box;r=predict(session,frame[y:y+side,x:x+side]);matrix=np.array(r['matrix']);conf=np.array(r['confidence']);occupied=matrix!='1'
            plausible=bool((matrix=='K').sum()==1 and (matrix=='k').sum()==1 and not np.isin(matrix[[0,7]],['P','p']).any() and occupied.sum()<=32)
            row.update(confidence_p10=float(np.quantile(conf,.1)),occupied_confidence=float(conf[occupied].mean()) if occupied.any() else 0,plausible=plausible,normalized_box=[x/frame.shape[1],y/frame.shape[0],side/min(frame.shape[:2])])
        decoded=[r for r in records if r['decoded']];found=[r for r in decoded if r.get('box')];good=[r for r in found if r['plausible'] and r['confidence_p10']>=.75 and r['occupied_confidence']>=.85]
        rate=len(found)/max(1,len(decoded));decision='uncertain';reasons=[]
        if len(decoded)<samples*.8:reasons.append('insufficient_decoded_frames')
        elif len(good)>=max(3,samples//2):decision='compatible'
        elif len(found)==0:decision='incompatible';reasons.append('no_board_in_sampled_frames')
        elif len(found)>=samples*.6 and not good:decision='incompatible';reasons.append('persistently_low_recognition_quality')
        else:reasons.append('insufficient_consistent_evidence')
        stability=float(np.median(np.std([r['normalized_box'] for r in found],axis=0))) if found else None
        result={'provenance':provenance,'status':'completed','decision':decision,'scope':'sampled_frames_only','board_style':'unknown','board_verified':False,'reasons':reasons,'metrics':{'decoded_frames':len(decoded),'board_frames':len(found),'good_frames':len(good),'detection_rate':rate,'box_dispersion':stability},'samples':records,'threshold_profile':'experimental-v1-unvalidated','cost':{'downloaded_bytes':None,'network_budget':'time_limited_not_byte_metered'},'elapsed_s':round(time.monotonic()-started,2)}
        (evidence/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        return result
    finally:
        if cap is not None:cap.release()

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('--samples',type=int,default=12);a=p.parse_args()
    if not 4<=a.samples<=24:p.error('samples must be 4..24')
    try:print(json.dumps(probe(a.source,a.samples),ensure_ascii=False))
    except Exception as e:print(json.dumps({'status':'failed','decision':'uncertain','error':str(e)}));sys.exit(1)
