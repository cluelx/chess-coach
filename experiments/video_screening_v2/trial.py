"""Continuous clip adapter to the unchanged production parser CLI."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import shutil

from .backend import PARSER


def trial_clip(case, backend, output, fraction=.2, seconds=25):
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError('Trial output already exists; choose a new directory')
    if shutil.disk_usage(backend.output).free < 512 * 1024 * 1024:
        raise RuntimeError('Insufficient free space for temporary lossless clip (512 MiB reserve)')
    try:
        return _trial_clip(case, backend, output, fraction, seconds)
    finally:
        (output / 'clip.mkv').unlink(missing_ok=True)


def _trial_clip(case, backend, output, fraction, seconds):
    import imageio_ffmpeg
    source = backend.resolve(case)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    start = min(source['duration'] * fraction, max(0, source['duration'] - seconds))
    length = min(seconds, source['duration'] - start)
    video = output / 'clip.mkv'
    command = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error']
    if source['remote']:
        command += ['-rw_timeout', '8000000']
        if source['headers']:
            command += ['-headers', ''.join(f'{k}: {v}\r\n' for k, v in source['headers'].items())]
    # Accurate seek and lossless video encoding; do not scale or join windows.
    command += ['-ss', str(start), '-i', source['media'], '-t', str(length),
                '-map', '0:v:0', '-an', '-c:v', 'ffv1', '-y', str(video)]
    started = time.perf_counter()
    proc = subprocess.run(command, capture_output=True, timeout=120)
    if proc.returncode:
        raise RuntimeError('Clip acquisition failed: ' + proc.stderr.decode(errors='replace')[-1000:])
    acquired = time.perf_counter() - started
    run = output / 'parser'
    command = [str(PARSER / '.venv/Scripts/python.exe'), '-B', '-X', 'utf8', '-m',
               'chess_video_parser', 'parse', '--source', str(video.resolve()),
               '--output', str(run.resolve()), '--keep-images', 'all', '--json']
    parsed = time.perf_counter()
    proc = subprocess.run(command, cwd=PARSER, capture_output=True, timeout=600)
    if proc.returncode:
        raise RuntimeError('Original SOP failed: ' + (proc.stdout + proc.stderr).decode(errors='replace')[-1000:])
    read = lambda path: json.loads(path.read_text(encoding='utf8'))
    graph = read(run / 'result/graph.json')
    corrections = read(run / 'intermediate/corrections.json')
    decisions = corrections['decisions']
    # Exclude the first observation (window starts without prior state).
    internal = decisions[1:]
    moves = sum(bool(d.get('accepted') and d.get('action') == 'move') for d in internal)
    opportunities = sum(not (d.get('accepted') and d.get('action') == 'unchanged') for d in internal)
    sizes = Counter(n['tree'] for n in graph['nodes'] if n.get('active', True))
    report = {'case_id': case['id'], 'status': 'measured_not_quality_accepted',
              'original_start_s': start, 'original_end_s': start + length,
              'time_mapping': 'original_time = clip_time + original_start_s',
              'boundary_policy': 'First observation excluded. New roots can be independent examples or unavailable pre-window history.',
              'clip_acquire_s': acquired, 'parser_wall_s': time.perf_counter() - parsed,
              'observed_supported_moves': moves, 'internal_change_opportunities': opportunities,
              'supported_move_ratio': moves / opportunities if opportunities else None,
              'graph_summary': graph['summary'], 'correction_summary': corrections['summary'],
              'single_node_trees': sum(n == 1 for n in sizes.values()),
              'history_events': dict(Counter(e['action'] for e in graph.get('events', []))),
              'review': str((run / 'result/review.html').resolve()),
              'manifest': str((run / 'manifest.json').resolve()),
              'clip_retention': 'Temporary lossless clip removed after parsing; original URL/window and observed PNG evidence retained. Regenerate clip before parser resume.',
              'limitation': 'Ratio mixes true moves, backtracks, example changes and unresolved recognition; it is a diagnostic, not accuracy. No new acceptance threshold.'}
    (output / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    return report
