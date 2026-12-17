"""Masked OpenCV cursor template matching. Never modifies piece labels."""
import json
import os
from chess_video_parser.files import read_image
from pathlib import Path
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parent


def template_root():
    return Path(os.environ.get("CHESS_COACH_VIDEO_CURSOR_TEMPLATES") or (ROOT / "cursor-templates"))

class CursorDetector:
    def __init__(self, enabled=False, profile='reference-v2'):
        # Temporarily opt-in while measuring the pipeline without cursor matching.
        self.enabled=enabled
        self.templates=[]
        if not self.enabled:
            return
        # Original templates aren't redistributed. Use only an explicit
        # authorized local copy if the opt-in cursor mode is wanted.
        root = template_root()
        for name in (('hand','arrow') if profile=='legacy-v1' else ('hand',)):
            image=read_image(root / f'{name}.png', cv2.IMREAD_GRAYSCALE)
            mask=read_image(root / f'{name}-mask.png', cv2.IMREAD_GRAYSCALE)
            if image is None or mask is None or image.shape != mask.shape:
                raise ValueError("缺少可用游标模板；请设置 CHESS_COACH_VIDEO_CURSOR_TEMPLATES 或不使用 --cursor。")
            for scale in (.9,1.067,1.25,1.75,2.5):
                size=(round(image.shape[1]*scale),round(image.shape[0]*scale))
                self.templates.append((name,cv2.resize(image,size),cv2.resize(mask,size,interpolation=cv2.INTER_NEAREST)))
        if profile=='legacy-v1':return
        image=read_image(root / 'reference-arrow.png', cv2.IMREAD_GRAYSCALE)
        mask=read_image(root / 'reference-arrow-mask.png', cv2.IMREAD_GRAYSCALE)
        if image is not None and mask is not None:
            for height in (20,24,28,32,36,40,48):
                size=(round(image.shape[1]*height/image.shape[0]),height)
                self.templates.append(('reference-arrow',cv2.resize(image,size,interpolation=cv2.INTER_AREA),cv2.resize(mask,size,interpolation=cv2.INTER_NEAREST)))

    def detect(self,image):
        if not self.enabled:
            return {'detections':[],'occluded_cells_rc':[],
                    'unknown_if_not_detected':True,'detection_disabled':True,'status':'disabled'}
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        best=None
        for name,template,mask in self.templates:
            result=cv2.matchTemplate(gray,template,cv2.TM_CCOEFF_NORMED,mask=mask)
            result=np.nan_to_num(result,nan=-1,posinf=-1,neginf=-1)
            _,score,_,location=cv2.minMaxLoc(result)
            threshold=.84 if name=='hand' else .90
            if score>=threshold and (best is None or score>best['score']):
                x,y=location;h,w=template.shape
                # A two-pixel margin covers anti-aliasing/compression edges.
                x0,y0=max(0,x-2),max(0,y-2)
                x1,y1=min(image.shape[1],x+w+2),min(image.shape[0],y+h+2)
                cells=[[r,c] for r in range(8) for c in range(8)
                       if c*image.shape[1]/8<x1 and (c+1)*image.shape[1]/8>x0
                       and r*image.shape[0]/8<y1 and (r+1)*image.shape[0]/8>y0]
                best={'template':name,'score':round(score,5),'box_xyxy':[x0,y0,x1,y1],'occluded_cells_rc':cells}
        return {'status':'detected' if best else 'not_detected','detections':[best] if best else [],'occluded_cells_rc':best['occluded_cells_rc'] if best else [],
                'unknown_if_not_detected':True}

    @staticmethod
    def draw(image,result):
        marked=image.copy()
        for r,c in result['occluded_cells_rc']:
            cv2.rectangle(marked,(c*64,r*64),((c+1)*64-1,(r+1)*64-1),(0,180,255),2)
        for hit in result['detections']:
            x0,y0,x1,y1=hit['box_xyxy']
            cv2.rectangle(marked,(x0,y0),(x1,y1),(0,0,255),1)
        return marked


