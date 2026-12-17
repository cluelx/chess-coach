"""Stage 2: per-cell visual changes and temporal settling; no piece recognition."""
import argparse
import json
import time
from pathlib import Path
import cv2
from chess_video_parser.files import write_image as write_image_file
import numpy as np
from localize import detect, score
from collections import defaultdict


def features(image):
    small=cv2.resize(image,(256,256),interpolation=cv2.INTER_AREA)
    small=cv2.GaussianBlur(small,(3,3),0)
    gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
    # Black/white silhouettes survive common colored square highlights.
    ink=((gray<65)|(gray>225)).astype(np.uint8)
    count,labels,stats,_=cv2.connectedComponentsWithStats(ink,8)
    keep=np.zeros(count,dtype=np.uint8)
    keep[1:]=(stats[1:,cv2.CC_STAT_AREA]>=40)
    ink=keep[labels]
    return small,ink


def difference(a,b):
    rgb=np.max(np.abs(a[0].astype(np.int16)-b[0].astype(np.int16)),axis=2)>28
    ink=a[1]!=b[1]
    def cells(mask):
        # Discard cell borders and coordinate labels near the frame edges.
        return mask.reshape(8,32,8,32).transpose(0,2,1,3)[:,:,4:28,4:28].mean(axis=(2,3))
    color=cells(rgb)
    shape=cells(ink)
    changed=(color>.08)|(shape>.025)
    return changed,shape,color


def significant(a,b):
    return bool(difference(a,b)[0].any())


def moving(a,b):
    _,shape,color=difference(a,b)
    return bool((shape>.035).any() or (color>.25).any())


def run(args):
    out=Path(args.output)
    (out/'events').mkdir(parents=True,exist_ok=True)
    (out/'segments').mkdir(exist_ok=True)
    cap=cv2.VideoCapture(args.video)
    if not cap.isOpened(): raise RuntimeError('Cannot open video')
    fps=cap.get(cv2.CAP_PROP_FPS)
    next_sample=0.0
    box=None
    last_search=-1e9
    baseline=None
    pending=None
    previous=None
    events=[]
    segments=[]
    gaps=[]
    frame_id=0
    samples=0
    searches=0
    started=time.perf_counter()
    last_t=0
    timings=defaultdict(float)
    counts=defaultdict(int)
    def measured(name,func,*values):
        start=time.perf_counter()
        try:return func(*values)
        finally:
            timings[name]+=time.perf_counter()-start
            counts[name]+=1
    def write_image(path,image):
        ok=measured('image_write',write_image_file,path,image,[cv2.IMWRITE_PNG_COMPRESSION,1])
        if not ok:raise RuntimeError(f'Cannot save {path}')
    def cursor_pending():
        return {'detections':[],'occluded_cells_rc':[],'unknown_if_not_detected':True,'status':'not_run','detection_disabled':True}
    def save_event(before,after,onset,settled):
        changed,shape,color=difference(before['features'],after['features'])
        path=out/'events'/f'{len(events):05d}'
        path.mkdir(exist_ok=True)
        if 'saved_path' not in before:
            write_image(path/'before.png',before['image'])
            before['saved_path']=str((path/'before.png').relative_to(out))
        write_image(path/'after.png',after['image'])
        after['saved_path']=str((path/'after.png').relative_to(out))
        marked=after['image'].copy()
        for row,col in np.argwhere(changed):
            cv2.rectangle(marked,(int(col)*64,int(row)*64),(int(col+1)*64-1,int(row+1)*64-1),(0,0,255),2)
        if getattr(args,'save_marked',False):write_image(path/'changed.png',marked)
        item={'id':len(events),'segment':len(segments)-1,'before_time_s':before['time'],'before_box_xy_side':before['box'],'after_box_xy_side':after['box'],
              'change_seen_s':onset,'stable_from_s':after['time'],'confirmed_s':settled,
              'kind':'piece_like' if (shape>.025).any() else 'visual_only',
              'changed_cells_rc':np.argwhere(changed).tolist(),
              'shape_fraction':shape.round(4).tolist(),'color_fraction':color.round(4).tolist(),
              'before':before['saved_path'],
              'after':str((path/'after.png').relative_to(out)),
              'marked':str((path/'changed.png').relative_to(out)) if getattr(args,'save_marked',False) else after['saved_path'],
              'marked_generated':bool(getattr(args,'save_marked',False))}
        item['before_cursor']=cursor_pending()
        item['after_cursor']=cursor_pending()
        events.append(item)
        (path/'event.json').write_text(json.dumps(item,indent=2),encoding='utf-8')
    while measured('video_grab',cap.grab):
        idx=frame_id
        frame_id+=1
        sample_time=cap.get(cv2.CAP_PROP_POS_MSEC)/1000
        if sample_time+1e-8<next_sample: continue
        next_sample=(int((sample_time+1e-8)/args.interval)+1)*args.interval
        ok,frame=measured('video_retrieve',cap.retrieve)
        if not ok: raise RuntimeError(f'Cannot decode {idx}')
        t=round(cap.get(cv2.CAP_PROP_POS_MSEC)/1000,4)
        last_t=t
        samples+=1
        quality=measured('roi_score',score,frame,box) if box else 0
        old=box
        if (quality<.85 and t-last_search>=args.retry_seconds) or t-last_search>=args.redetect_seconds:
            found,conf=measured('full_localization',detect,frame)
            searches+=1
            last_search=t
            if found:
                # Keep almost-identical fixed ROI to avoid artificial pixel shifts.
                if not box or quality<.85 or max(abs(a-b) for a,b in zip(found,box))>5:
                    box=found
                quality=measured('roi_score',score,frame,box)
            elif quality<.85: box=None
        if quality<.85: box=None
        if box is None:
            if not gaps or gaps[-1]['end_s']<t-args.interval*1.6:
                gaps.append({'start_s':t,'end_s':t})
            else: gaps[-1]['end_s']=t
            baseline=pending=previous=None
            continue
        if old and box!=old:
            baseline=pending=previous=None
        x,y,s=box
        image=measured('crop_resize',cv2.resize,frame[y:y+s,x:x+s],(512,512),None,0,0,cv2.INTER_AREA)
        current={'image':image,'features':measured('features',features,image),'time':t,'box':box}
        if baseline is None:
            # Wait for a settled initial position before using a new segment.
            if pending is None or measured('stability',moving,pending['features'],current['features']):
                pending=current
            elif t-pending['time']>=args.stable_seconds:
                baseline=pending
                path=f"segments/{len(segments):04d}.png"
                write_image(out/path,baseline['image'])
                baseline['saved_path']=path
                segments.append({'id':len(segments),'time_s':baseline['time'],'image':path,'box_xy_side':box,
                                 'cursor':cursor_pending()})
                pending=None
            previous=current
            continue
        if not measured('difference',significant,baseline['features'],current['features']):
            pending=None
        elif pending is None:
            pending={**current,'onset':t}
        elif measured('stability',moving,pending['features'],current['features']):
            pending={**current,'onset':pending['onset']}
        elif t-pending['time']>=args.stable_seconds:
            save_event(baseline,pending,pending['onset'],t)
            baseline=pending
            pending=None
        previous=current
    cap.release()
    result={'video':str(Path(args.video).resolve()),'settings':vars(args),'fps':fps,
            'timings_s':dict(timings),'operation_counts':dict(counts),'cursor_mode':'deferred',
            'decoded_frames':frame_id,'sampled_frames':samples,'last_sample_s':last_t,
            'searches':searches,'elapsed_s':round(time.perf_counter()-started,2),
            'events':events,'segments':segments,'gaps':gaps,
            'unconfirmed_at_eof':pending is not None}
    (out/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('events','segments','gaps')},ensure_ascii=True))
    print('events',len(events),'segments',len(segments),'gaps',len(gaps))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video')
    p.add_argument('--output',default='outputs/stage2')
    p.add_argument('--interval',type=float,default=.1)
    p.add_argument('--stable-seconds',type=float,default=.2)
    p.add_argument('--redetect-seconds',type=float,default=60)
    p.add_argument('--retry-seconds',type=float,default=2)
    p.add_argument('--save-marked',action='store_true',help='Also save annotated change previews')
    args=p.parse_args()
    if min(args.interval,args.stable_seconds,args.redetect_seconds,args.retry_seconds)<=0:
        p.error('All timing options must be positive')
    run(args)
