"""Stage 1 only: classical CV localization, validation and square crops."""
import argparse
import json
import time
from pathlib import Path
import cv2
import numpy as np


def score(frame, box):
    x, y, side = box
    h, w = frame.shape[:2]
    if side < 80 or min(x, y) < 0 or x+side > w+1 or y+side > h+1:
        return 0.0
    crop = frame[y:min(y+side,h), x:min(x+side,w)]
    tiny = cv2.resize(crop, (160,160)).astype(np.float32)
    # Corners of each cell mostly contain background even when occupied.
    cells = tiny.reshape(8,20,8,20,3).transpose(0,2,1,3,4)
    pixels = np.concatenate([cells[:,:,2:6,2:6].reshape(8,8,-1,3),
                             cells[:,:,2:6,14:18].reshape(8,8,-1,3)],axis=2)
    colors = np.median(pixels,axis=2)
    parity = np.indices((8,8)).sum(axis=0)%2
    centers = [np.median(colors[parity==p],axis=0) for p in (0,1)]
    separation = np.linalg.norm(centers[0]-centers[1])
    distance = np.linalg.norm(colors-np.array(centers)[parity],axis=2)
    agreement = np.mean(distance < max(18,separation*.32))
    opposite = np.linalg.norm(colors-np.array(centers)[1-parity],axis=2)
    # Each row/column must show repeated alternating backgrounds.
    correct=(distance+separation*.15<opposite)
    if min(correct.mean(axis=0).min(),correct.mean(axis=1).min())<.625:
        return 0.0
    return float(agreement * min(1,separation/60))


def alignment(gray, box):
    x,y,side=box
    values=[]
    for i in range(1,8):
        xx=round(x+side*i/8)
        yy=round(y+side*i/8)
        values.extend([np.median(np.abs(gray[y:y+side,xx]-gray[y:y+side,xx-1])),
                       np.median(np.abs(gray[yy,x:x+side]-gray[yy-1,x:x+side]))])
    return float(np.mean(values)/255)


def detect(frame):
    h,w = frame.shape[:2]
    # Quantized dominant colors provide background masks without theme constants.
    quant = (frame//16).astype(np.int32)
    ids = quant[:,:,0]*256+quant[:,:,1]*16+quant[:,:,2]
    counts = np.bincount(ids.ravel(),minlength=4096)
    candidates = set()
    for key in np.argsort(counts)[-10:]:
        if counts[key]==0:
            continue
        color = np.median(frame[ids==key],axis=0)
        mask = (np.linalg.norm(frame.astype(np.float32)-color,axis=2)<22).astype(np.uint8)*255
        contours,_ = cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,cw,ch = cv2.boundingRect(contour)
            if min(cw,ch)<12 or abs(cw-ch)>3 or cv2.contourArea(contour)<cw*ch*.75:
                continue
            cell = (cw+ch)/2
            side = round(cell*8)
            if side>min(h,w)+2:
                continue
            for row in range(8):
                for col in range(8):
                    bx,by = round(x-col*cell),round(y-row*cell)
                    if bx>=0 and by>=0 and bx+side<=w+1 and by+side<=h+1:
                        candidates.add((bx,by,side))
    ranked = [(score(frame,b),b) for b in candidates]
    peak=max((s for s,b in ranked),default=0)
    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY).astype(np.float32)
    valid=[(s+.15*alignment(gray,b),s,b) for s,b in ranked if s>=.85 and s>=peak-.025]
    if not valid:
        return None,max((s for s,b in ranked),default=0)
    _,quality,box=max(valid)
    # Mask erosion/compression can make a cell contour a few pixels too small.
    x,y,side=box
    refined=[]
    for dx in range(-2,3):
        for dy in range(-2,3):
            for ds in range(5):
                b=(x+dx,y+dy,side+ds)
                if b[0]<0 or b[1]<0 or b[0]+b[2]>w or b[1]+b[2]>h:
                    continue
                s=score(frame,b)
                if s>=.85 and s>=peak-.025:
                    refined.append((s+.15*alignment(gray,b),s,b))
    if refined:
        _,quality,box=max(refined)
    return box,quality


def run(args):
    out = Path(args.output)
    (out/'crops').mkdir(parents=True,exist_ok=True)
    (out/'previews').mkdir(exist_ok=True)
    cap=cv2.VideoCapture(str(args.video))
    if not cap.isOpened():
        raise RuntimeError('Cannot open video')
    fps=cap.get(cv2.CAP_PROP_FPS)
    count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    box=tuple(args.roi) if args.roi else None
    records=[]
    started=time.perf_counter()
    frame_id=0
    stride=max(1,round(fps*args.interval))
    while True:
        ok=cap.grab()
        if not ok:
            break
        if frame_id%stride:
            frame_id+=1
            continue
        ok,frame=cap.retrieve()
        if not ok:
            raise RuntimeError(f'Failed decoding frame {frame_id}')
        timestamp=cap.get(cv2.CAP_PROP_POS_MSEC)/1000
        quality=score(frame,box) if box else 0
        mode='tracked'
        # Periodic full detection also checks whether a second layout supersedes ROI.
        if quality<.85 or len(records)%max(1,round(args.redetect_seconds/args.interval))==0:
            found,confidence=detect(frame)
            if found:
                box,quality=found,confidence
                mode='detected'
            elif quality<.85:
                box=None
                mode='missing'
        stem=f'{frame_id:06d}'
        record={'frame':frame_id,'time_s':round(timestamp,4),'box_xy_side':box,
                'grid_score':round(quality,4),'mode':mode}
        if box:
            x,y,side=box
            crop=cv2.resize(frame[y:y+side,x:x+side],(args.size,args.size),interpolation=cv2.INTER_AREA)
            cv2.imwrite(str(out/'crops'/f'{stem}.png'),crop)
            record['crop']=f'crops/{stem}.png'
            cv2.rectangle(frame,(x,y),(x+side-1,y+side-1),(0,255,0),2)
        if len(records)%max(1,round(60/args.interval))==0 or not box:
            cv2.putText(frame,f'{timestamp:.2f}s {mode} score={quality:.3f}',(10,25),cv2.FONT_HERSHEY_SIMPLEX,.6,(0,0,255),2)
            cv2.imwrite(str(out/'previews'/f'{stem}.jpg'),frame)
        records.append(record)
        frame_id+=1
    cap.release()
    result={'video':str(Path(args.video).resolve()),'fps':fps,'frame_count_metadata':count,
            'decoded_frames':frame_id,'interval_s':args.interval,'crop_size':args.size,
            'elapsed_s':round(time.perf_counter()-started,2),'redetect_seconds':args.redetect_seconds,'records':records}
    (out/'index.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='records'}))
    print('samples',len(records),'localized',sum(r['box_xy_side'] is not None for r in records))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video')
    p.add_argument('--output',default='outputs')
    p.add_argument('--interval',type=float,default=1)
    p.add_argument('--size',type=int,default=512)
    p.add_argument('--redetect-seconds',type=float,default=60)
    p.add_argument('--roi',type=int,nargs=3,metavar=('X','Y','SIDE'))
    args=p.parse_args()
    if args.interval<=0 or args.size<=0 or args.redetect_seconds<=0:
        p.error('interval and size must be positive')
    run(args)
