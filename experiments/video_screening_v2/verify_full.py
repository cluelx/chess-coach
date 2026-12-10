"""Optional fresh full-video check of the SOP recommendation, without ASR."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from .backend import VideoBackend, PARSER
from src.video_access import verify_duration


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sop-report', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    report = json.loads(args.sop_report.read_text(encoding='utf8'))
    if report['status'] != 'completed' or not report.get('selected_id'):
        p.error('SOP has no completed recommendation')
    case = next(r['case'] for r in report['candidates_tested'] if r['case']['id'] == report['selected_id'])
    args.output.mkdir(parents=True, exist_ok=False)
    backend = VideoBackend(args.output / 'frames')
    start = time.perf_counter()
    source = backend.resolve(case)
    video = args.output / 'video.mkv'
    if not source['remote']:
        p.error('Full verification expects the remote source to avoid old local parser results')
    import imageio_ffmpeg
    command = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-rw_timeout', '8000000']
    if source['headers']:
        command += ['-headers', ''.join(f'{k}: {v}\r\n' for k, v in source['headers'].items())]
    command += ['-i', source['media'], '-map', '0:v:0', '-an', '-c:v', 'copy', str(video.resolve())]
    subprocess.run(command, capture_output=True, timeout=300, check=True)
    import cv2
    cap = cv2.VideoCapture(str(video))
    try:
        duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
    finally:
        cap.release()
    completeness = verify_duration(source['duration'], duration)
    acquisition = time.perf_counter() - start
    run = args.output / 'parser'
    proc = subprocess.run([str(PARSER / '.venv/Scripts/python.exe'), '-B', '-X', 'utf8',
                           '-m', 'chess_video_parser', 'parse', '--source', str(video.resolve()),
                           '--output', str(run.resolve()), '--keep-images', 'all', '--json'],
                          cwd=PARSER, capture_output=True, timeout=1800)
    if proc.returncode:
        raise RuntimeError((proc.stdout + proc.stderr).decode(errors='replace')[-2000:])
    read = lambda path: json.loads(path.read_text(encoding='utf8'))
    graph = read(run / 'result/graph.json')
    from collections import Counter
    sizes = Counter(n['tree'] for n in graph['nodes'] if n.get('active', True))
    result = {'case': case, 'fresh_full_parse': True, 'media_completeness': completeness,
              'media_sha256': hashlib.sha256(video.read_bytes()).hexdigest(),
              'acquisition_s': acquisition, 'total_s': time.perf_counter() - start,
              'graph_summary': graph['summary'], 'single_node_trees': sum(s == 1 for s in sizes.values()),
              'fragments_summary': read(run / 'intermediate/fragments.json')['summary'],
              'correction_summary': read(run / 'intermediate/corrections.json')['summary'],
              'review': str((run / 'result/review.html').resolve()),
              'scope': 'Video/PGN verification only. No ASR, no subtitle alignment, no tutorial quality acceptance.'}
    (args.output / 'report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
