"""Reuse production localization/Fenshot. All experimental assets stay under output."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
PARSER = ROOT.parent / 'chess-video-parser-stage1'
sys.path.insert(0, str(PARSER))
import cv2
import numpy as np
import onnxruntime as ort
from localize import detect, score
from recognize_tiles import WEIGHTS, predict
from src.video_intake import canonical_url
from src.video_access import check_access


class VideoBackend:
    def __init__(self, output, reuse_roi=False):
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.reuse_roi = reuse_roi
        self.sources = {}
        self.cache = {}  # In-run only. A new run always measures cold application cache.
        self.timings = {}
        self.counts = {}
        self.lock = threading.Lock()
        self.model_sha256 = hashlib.sha256(Path(WEIGHTS).read_bytes()).hexdigest()
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.session = self.measure('session_init', ort.InferenceSession, str(WEIGHTS),
                                    sess_options=options, providers=['CPUExecutionProvider'])

    def measure(self, name, fn, *args, **kwargs):
        start = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            with self.lock:
                self.timings[name] = self.timings.get(name, 0) + time.perf_counter() - start
                self.counts[name] = self.counts.get(name, 0) + 1

    def key(self, case):
        source = case['source']
        return canonical_url(source) if source.startswith('https://') else str((ROOT / source).resolve())

    def resolve(self, case):
        key = self.key(case)
        if key in self.sources:
            return self.sources[key]
        if key.startswith('https://'):
            from yt_dlp import YoutubeDL
            from urllib.parse import urlsplit, parse_qs
            with YoutubeDL({'quiet': True, 'noplaylist': True, 'cachedir': False,
                            'format': 'bestvideo[height<=720]/best[height<=720]',
                            'socket_timeout': 15, 'retries': 1}) as ydl:
                self.measure('access', check_access, ydl, key)
                info = self.measure('resolve_media', ydl.extract_info, key, download=False)
                access = self.measure('access', check_access, ydl, key, info)
            if 'bilibili.com' in urlsplit(key).hostname:
                bvid = urlsplit(key).path.rstrip('/').split('/')[-1]
                part = int(parse_qs(urlsplit(key).query)['p'][0])
                valid = [bvid, bvid + '_p1'] if part == 1 else [bvid + f'_p{part}']
                if info.get('id') not in valid:
                    raise ValueError('Resolved video/part differs from candidate')
            result = {'media': info['url'], 'duration': access['expected_duration_s'],
                      'headers': info.get('http_headers', {}), 'remote': True,
                      'video_id': info.get('id'), 'box': None}
        else:
            cap = cv2.VideoCapture(key)
            try:
                fps = cap.get(cv2.CAP_PROP_FPS)
                duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps if fps > 0 else 0
                if not cap.isOpened() or duration <= 0:
                    raise ValueError('Cannot open local video or unknown duration')
            finally:
                cap.release()
            result = {'media': key, 'duration': duration, 'remote': False, 'box': None}
        self.sources[key] = result
        return result

    def sample(self, case, fraction):
        source = self.resolve(case)
        stamp = round(source['duration'] * fraction, 6)
        cache_key = (self.key(case), stamp)
        if cache_key in self.cache:
            return dict(self.cache[cache_key], cache_hit=True)
        row = {'requested_s': stamp, 'decoded': False, 'cache_hit': False}
        if source['remote']:
            import imageio_ffmpeg
            cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'info', '-rw_timeout', '8000000']
            if source['headers']:
                cmd += ['-headers', ''.join(f'{k}: {v}\r\n' for k, v in source['headers'].items())]
            cmd += ['-ss', str(stamp), '-copyts', '-i', source['media'], '-an', '-frames:v', '1',
                    '-vf', 'showinfo', '-f', 'image2pipe', '-vcodec', 'png', 'pipe:1']
            try:
                proc = self.measure('remote_ffmpeg_combined', subprocess.run, cmd, capture_output=True, timeout=12)
                times = re.findall(r'pts_time:([\d.]+)', proc.stderr.decode(errors='replace'))
                row['time_s'] = float(times[0]) if times else None
                frame = self.measure('png_decode', cv2.imdecode, np.frombuffer(proc.stdout, np.uint8), cv2.IMREAD_COLOR) if proc.stdout else None
                ok = (proc.returncode == 0 and frame is not None and bool(times)
                      and abs(row['time_s'] - stamp) <= max(1, source['duration'] * .01))
                if not ok:
                    row['error'] = 'extraction_or_timestamp_failed'
            except subprocess.TimeoutExpired:
                ok, frame = False, None
                row['error'] = 'remote_timeout'
        else:
            cap = cv2.VideoCapture(source['media'])
            try:
                self.measure('local_seek', cap.set, cv2.CAP_PROP_POS_MSEC, stamp * 1000)
                ok, frame = self.measure('local_read', cap.read)
                row['time_s'] = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            finally:
                cap.release()
        row['decoded'] = bool(ok)
        if ok:
            box = source['box']
            grid = self.measure('roi_score', score, frame, box) if self.reuse_roi and box else 0
            if not self.reuse_roi or grid < .85:  # Existing SOP ROI validation value.
                box, grid = self.measure('detect', detect, frame)
            source['box'] = box
            row.update(box=box, grid_score=grid, frame_size=[frame.shape[1], frame.shape[0]])
            if box:
                x, y, side = box
                prediction = self.measure('fenshot', predict, self.session, frame[y:y+side, x:x+side])
                matrix, conf = np.array(prediction['matrix']), np.array(prediction['confidence'])
                occupied = matrix != '1'
                row.update(confidence_p10=float(np.quantile(conf, .1)),
                           occupied_confidence=float(conf[occupied].mean()) if occupied.any() else 0,
                           plausible=bool((matrix == 'K').sum() == 1 and (matrix == 'k').sum() == 1
                                          and not np.isin(matrix[[0, 7]], ['P', 'p']).any() and occupied.sum() <= 32),
                           board_native_side=side)
                pixels = frame[y:y+side, x:x+side]
            else:
                pixels = frame
            identity = hashlib.sha256((self.key(case) + str(stamp)).encode()).hexdigest()[:20]
            path = self.output / f'{identity}.png'
            if not cv2.imwrite(str(path), pixels):
                raise RuntimeError('Cannot write experimental frame evidence')
            row['evidence'] = str(path.resolve())
        self.cache[cache_key] = row
        return row

    def cost(self):
        return {'timings_s': self.timings, 'operation_counts': self.counts,
                'model_sha256': self.model_sha256, 'reuse_roi': self.reuse_roi,
                'downloaded_bytes': None,
                'note': 'Stage times are aggregate work across threads, not pool wall time. FFmpeg combines network/video decode/PNG encoding.'}
