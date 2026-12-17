"""Refine a video ROI with the screenshot detector when the coarse crop is suspect."""
from __future__ import annotations

import hashlib
from pathlib import Path
import os

import chess
import cv2
import numpy as np
from PIL import Image
from .fenshot.scan import locate_board_crops, overlap


def _valid(matrix):
    def fen(board):
        fields=[]
        for row in board:
            s=""; n=0
            for p in row:
                if p=="1":n+=1
                else:
                    if n:s+=str(n);n=0
                    s+=p
            fields.append(s+(str(n) if n else ""))
        return "/".join(fields)
    for orientation in (matrix,[row[::-1] for row in matrix[::-1]]):
        placement=fen(orientation)
        if any(chess.Board(f"{placement} {turn} - - 0 1").is_valid() for turn in ("w","b")):
            return True
    return False


def install(model):
    """Adapt only the ROI. Downstream temporal linking still uses original observations."""
    import localize
    import onnxruntime as ort
    from recognize_tiles import predict
    base = localize.detect
    env = ort.SessionOptions()
    env.intra_op_num_threads = 1
    env.inter_op_num_threads = 1
    session=ort.InferenceSession(str(model),sess_options=env,providers=["CPUExecutionProvider"])
    os.environ["CHESS_COACH_VIDEO_GEOMETRY"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest() if Path(__file__).is_file() else "crop-refinement-v1"

    def confidence(frame, box):
        x,y,s=box
        data=predict(session,frame[y:y+s,x:x+s])
        conf=np.asarray(data["confidence"],dtype=float)
        return (float(conf.mean()),float(conf.min())) if _valid(data["matrix"]) else None

    def refined(frame):
        box, quality=base(frame)
        if not box or quality<.85:
            return box,quality
        old=confidence(frame,box)
        if old and old[1] >= .68:
            return box,quality
        x,y,edge=box
        original=(x,y,x+edge,y+edge)
        img=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
        ranked=[]
        for x0,y0,x1,y1 in locate_board_crops(img)[:12]:
            if overlap(original,(x0,y0,x1,y1))<.74:
                continue
            side=min(x1-x0,y1-y0)
            candidate=(x0,y0,side)
            grid=localize.score(frame,candidate)
            if grid<.85:
                continue
            c=confidence(frame,candidate)
            if c and c[1]>=.44:
                ranked.append((.85*c[0]+.15*c[1], grid, candidate))
        if not ranked:
            return box,quality
        value,grid,geometry=max(ranked)
        if old and value < old[0]*.85+old[1]*.15+.01:
            return box,quality
        return geometry,grid

    localize.detect=refined
