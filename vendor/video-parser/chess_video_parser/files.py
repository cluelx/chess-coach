"""Image I/O via Python paths (supports Windows Unicode names)."""
from pathlib import Path
import os
import time
import cv2
import numpy as np

def read_image(path, flags=cv2.IMREAD_COLOR):
    try:
        raw=Path(path).read_bytes()
        return cv2.imdecode(np.frombuffer(raw,dtype=np.uint8),flags) if raw else None
    except OSError:
        return None

def write_image(path,image,params):
    file=Path(path)
    ok,encoded=cv2.imencode(file.suffix,image,params)
    if not ok:return False
    file.write_bytes(encoded.tobytes())
    return True


def replace_file(source, target):
    """Atomic replace; tolerate a Windows reader temporarily holding the target."""
    for delay in (.015, .03, .06, .12, .24, .32, None):
        try:
            os.replace(source, target)
            return
        except OSError as exc:
            # Win32 sharing/lock violations can occur while the workbench polls
            # manifest.json (a short read), or while the scanner opens the file.
            if delay is None or getattr(exc, "winerror", None) not in (5, 32, 33):
                raise
            time.sleep(delay)
