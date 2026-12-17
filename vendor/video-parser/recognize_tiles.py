"""Stage 3: independent 13-class tile inference, no move reconstruction."""
import json
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort

ROOT=Path(__file__).resolve().parent
import os
# Unmodified Stage1 checkouts still use their local v3. The integration's
# standalone CLI also works without a second checkout or copied private model.
_STAGE1_MODEL = ROOT / "models/fenshot-v3/finetuned.onnx"
_REPO_MODEL = ROOT.parent.parent / "models/fenshot/current/chess-tiles-v2.onnx"
WEIGHTS = Path(os.getenv("CHESS_COACH_VIDEO_MODEL") or os.getenv("FENSHOT_MODEL")
               or (_STAGE1_MODEL if _STAGE1_MODEL.is_file() else _REPO_MODEL))
LABELS=list('1KQRBNPkqrbnp')

def predict(session,image):
    gray=cv2.cvtColor(cv2.resize(image,(256,256),interpolation=cv2.INTER_LINEAR),cv2.COLOR_BGR2GRAY)
    tiles=(gray.astype(np.float32)/255).reshape(8,32,8,32).transpose(0,2,1,3)[::-1].reshape(64,1024)
    probabilities=session.run(None,{session.get_inputs()[0].name:tiles})[0].reshape(8,8,13)[::-1]
    ids=probabilities.argmax(axis=-1)
    return {'matrix':np.array(LABELS)[ids].tolist(),'confidence':probabilities.max(axis=-1).tolist(),
            'class_order':LABELS,'probabilities':probabilities.tolist()}

