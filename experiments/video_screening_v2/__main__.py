import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from .core import Policy, screen


def main():
    parser = argparse.ArgumentParser(description='Standalone experiment. Does not call or change the Agent.')
    parser.add_argument('--cases', type=Path, default=Path(__file__).with_name('cases.json'))
    parser.add_argument('--suite', choices=['local', 'remote'], default='local')
    parser.add_argument('--ids', help='Comma-separated subset of frozen pool')
    parser.add_argument('--mode', choices=['progressive', 'fixed12', 'compare'], default='compare')
    parser.add_argument('--output', type=Path, required=True, help='New output directory; never overwrite a run')
    parser.add_argument('--concurrency', type=int, default=3)
    parser.add_argument('--frontier', type=int, default=3)
    parser.add_argument('--reuse-roi', action='store_true', help='Optional ablation; off in primary comparison')
    parser.add_argument('--reverse', action='store_true', help='Reverse comparison order to expose cache/order effects')
    parser.add_argument('--trial-count', type=int, default=0, help='Run original SOP on top N visual shortlists')
    parser.add_argument('--trial-seconds', type=float, default=25)
    parser.add_argument('--trial-fractions', default='0.2,0.65')
    args = parser.parse_args()
    if args.trial_count < 0 or args.trial_seconds <= 0:
        parser.error('Invalid trial count/duration')
    fractions = [float(v) for v in args.trial_fractions.split(',')]
    if not fractions or any(not 0 <= value < 1 for value in fractions):
        parser.error('Trial fractions must be in [0, 1)')
    policy = Policy(concurrency=args.concurrency, frontier=args.frontier)
    cases = json.loads(args.cases.read_text(encoding='utf8'))[args.suite]
    if args.ids:
        wanted = set(args.ids.split(','))
        cases = [c for c in cases if c['id'] in wanted]
        if {c['id'] for c in cases} != wanted:
            parser.error('Unknown case ID')
    if not cases:
        parser.error('Empty pool')
    from .backend import VideoBackend
    from .trial import trial_clip
    args.output.mkdir(parents=True, exist_ok=False)
    # Freeze inputs before any acquisition; the module has no search capability.
    (args.output / 'pool.json').write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding='utf8')
    runs = []
    modes = ['fixed12', 'progressive'] if args.mode == 'compare' else [args.mode]
    if args.reverse:
        modes.reverse()
    for mode in modes:
        start = time.perf_counter()
        backend = VideoBackend(args.output / mode / 'frames', reuse_roi=args.reuse_roi)
        report = screen(cases, backend, policy, mode)
        report.update(cost=backend.cost(), wall_with_setup_s=time.perf_counter()-start,
                      created_utc=datetime.now(timezone.utc).isoformat())
        report['candidate_errors'] = sum(i['summary']['state'] == 'error' for i in report['items'])
        report['trials'] = []
        destination = args.output / mode / 'report.json'
        def save():
            destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        save()  # Preserve screening even if a later clip trial is interrupted.
        if mode == 'progressive':
            for case_id in report['shortlist'][:args.trial_count]:
                case = next(c for c in cases if c['id'] == case_id)
                for index, fraction in enumerate(fractions):
                    try:
                        trial = trial_clip(case, backend, args.output / mode / 'trials' / f'{case_id}-{index}', fraction, args.trial_seconds)
                    except Exception as exc:
                        trial = {'case_id': case_id, 'status': 'error', 'error': str(exc)}
                    report['trials'].append(trial)
                    save()
        report['total_with_trials_s'] = time.perf_counter()-start
        save()
        summary = {k: report[k] for k in ['mode', 'requested_frames', 'wall_with_setup_s', 'shortlist', 'ranking']}
        summary.update(report=str(destination.resolve()), trials=len(report['trials']), candidate_errors=report['candidate_errors'])
        runs.append(summary)
        print(json.dumps(summary, ensure_ascii=False), flush=True)
    if len(runs) == 2:
        by_mode = {r['mode']: r for r in runs}
        denominator = by_mode['fixed12']['requested_frames']
        comparison = {'runs': runs, 'frame_reduction': 1-by_mode['progressive']['requested_frames']/denominator if denominator else None,
                      'valid_performance_comparison': bool(denominator and all(r['candidate_errors'] == 0 for r in runs)),
                      'warning': 'One sequential run, fresh application caches; OS/CDN caches uncontrolled. Fixed12 mirrors V1 sampling/decision, with shared experiment execution backend. Not a calibrated quality benchmark.'}
        (args.output / 'comparison.json').write_text(json.dumps(comparison, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
