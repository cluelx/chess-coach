"""Rebuild this one lesson without changing application dependencies, users, or installers."""
from __future__ import annotations
from pathlib import Path
import argparse
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', action='store_true',
                        help='Resynthesize only changed cues (first run may fetch the pinned public voice model).')
    parser.add_argument('--art', action='store_true', help='Regenerate the 12 SVG files from art.py.')
    parser.add_argument('--pilot', action='store_true', help='Also render the opening 19 seconds and page proofs.')
    parser.add_argument('--movie', action='store_true', help='Mix, render the full MP4 and decode it for verification.')
    parser.add_argument('--threads', type=int, choices=range(1,17), default=4, metavar='1..16')
    parser.add_argument('--browser', choices=['standalone','app','both'])
    parser.add_argument('--playback', action='store_true', help='Play the full MP4 in a disposable headless Chrome profile.')
    parser.add_argument('--regression', action='store_true', help='Run the full project tests (requires the Chess Coach checkout).')
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error('Assertions are part of lesson verification. Do not use -O.')
    for name in ['audio','out','qa']:
        (ROOT/name).mkdir(exist_ok=True)
    env = {**os.environ, 'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'}
    env.pop('PYTHONOPTIMIZE', None)
    env.setdefault('OPENBLAS_NUM_THREADS','1')
    env.setdefault('OMP_NUM_THREADS','2')
    env.setdefault('MKL_NUM_THREADS','1')

    def run(file, *options):
        print('> ' + file + ' ' + ' '.join(options), flush=True)
        interpreter = ['node'] if file.endswith('.cjs') else [sys.executable,'-B','-u']
        subprocess.run([*interpreter,'tools/'+file,*options], cwd=ROOT, env=env, check=True)

    run('course.py')
    if args.art:
        run('art.py')
    if args.record:
        run('speak.py')
    run('timing.py')
    run('web.py')
    run('verify_course.py')
    if args.movie or args.pilot:
        run('score.py')
        options = ['--threads',str(args.threads),'--proofs']
        if args.pilot:
            options.extend(['--clip','0','19'])
        if args.movie:
            options.append('--movie')
        run('render.py', *options)
    if args.movie:
        run('verify_media.py')
    if args.browser:
        run('browser.cjs', args.browser)
    if args.regression:
        run('regression.py')
    if args.playback:
        run('playback.cjs')


if __name__ == '__main__':
    main()

