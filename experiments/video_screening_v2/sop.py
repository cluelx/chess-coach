"""Fixed-pool screening -> original-SOP clips -> provisional recommendation."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from .core import Policy, screen


def grade(trials):
    measured = [t for t in trials if t.get('status') == 'measured_not_quality_accepted']
    informative = [t for t in measured if t['internal_change_opportunities'] > 0]
    return {'measured_windows': len(measured), 'informative_windows': len(informative),
            'supported_moves': sum(t['observed_supported_moves'] for t in informative),
            'minimum_supported_ratio': min((t['supported_move_ratio'] for t in informative), default=None),
            'single_node_trees': sum(t['single_node_trees'] for t in measured),
            'status': 'evidence_available' if len(informative) >= 2 else 'insufficient_dynamic_evidence'}


def choose(records):
    eligible = [r for r in records if r['grade']['informative_windows'] >= 2
                and r['grade']['supported_moves'] > 0]
    # No weighted quality score. This is a provisional experimental ordering.
    return max(eligible, key=lambda r: (r['grade']['minimum_supported_ratio'],
               r['grade']['supported_moves'], -r['order']))['case']['id'] if eligible else None


def run_sop(pool, backend, clip_runner, output, max_candidates=3, seconds=25, policy=None, early_stop_moves=3):
    if max_candidates < 1 or seconds <= 0 or early_stop_moves < 1:
        raise ValueError('Invalid trial budget')
    policy = policy or Policy()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'pool.json').write_text(json.dumps(pool, ensure_ascii=False, indent=2), encoding='utf8')
    started = time.perf_counter()
    records, screenings, attempted = [], [], set()
    report = {'schema_version': 1, 'topic': pool['topic'], 'search': pool['search'],
              'created_utc': datetime.now(timezone.utc).isoformat(), 'status': 'running',
              'screenings': screenings, 'candidates_tested': records, 'selected_id': None,
              'trial_policy': {'seconds': seconds, 'max_candidates': max_candidates,
                               'early_stop_moves': early_stop_moves, 'calibrated': False},
              'quality_scope': 'Provisional best of tested clips; not full-video/tutorial acceptance',
              'selection_rule': 'At least two dynamic windows and some supported moves; compare minimum diagnostic support ratio, then move evidence, then semantic pool order. Not calibrated accuracy.'}
    def save():
        report.update(elapsed_s=time.perf_counter()-started, cost=backend.cost())
        path = output / 'report.json'
        temp = output / 'report.tmp'
        temp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        temp.replace(path)
    save()
    while len(attempted) < max_candidates:
        remaining = [c for c in pool['candidates'] if c['id'] not in attempted]
        if not remaining:
            break
        selection = screen(remaining, backend, policy)
        screenings.append(selection)
        save()
        if not selection['shortlist']:
            break
        # Prefer Agent-provided semantic order among visual shortlists, not confidence decimals.
        shortlist = set(selection['shortlist'])
        case = next(c for c in remaining if c['id'] in shortlist)
        attempted.add(case['id'])
        record = {'case': case, 'order': len(records), 'trials': []}
        records.append(record)
        for index, fraction in enumerate((.2, .65, .4)):
            if index == 2 and grade(record['trials'])['informative_windows'] >= 2:
                break
            try:
                result = clip_runner(case, backend, output / 'trials' / f'{case["id"]}-{index}', fraction, seconds)
            except Exception as exc:
                result = {'case_id': case['id'], 'status': 'error', 'error': str(exc)}
            record['trials'].append(result)
            record['grade'] = grade(record['trials'])
            save()
        g = record['grade']
        # Stop for clean sampled continuation, while retaining the provisional scope.
        if g['informative_windows'] >= 2 and g['minimum_supported_ratio'] == 1 and g['supported_moves'] >= early_stop_moves:
            report['stop_reason'] = 'sampled_continuations_coherent_experimental'
            break
    report['selected_id'] = choose(records)
    report.update(status='completed', stop_reason=report.get('stop_reason',
                  'trial_budget_exhausted' if len(attempted) >= max_candidates else 'pool_evidence_exhausted'))
    save()
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pool', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--max-candidates', type=int, default=3)
    p.add_argument('--seconds', type=float, default=25)
    p.add_argument('--early-stop-moves', type=int, default=3, help='Uncalibrated experimental event budget')
    args = p.parse_args()
    pool = json.loads(args.pool.read_text(encoding='utf8'))
    # Validate and freeze the pool before creating an execution backend.
    from .backend import VideoBackend
    from .trial import trial_clip
    if args.output.exists():
        p.error('Output already exists')
    # Backend owns frames in a sibling directory; run_sop creates its own output.
    backend = VideoBackend(args.output.with_name(args.output.name + '-frames'))
    report = run_sop(pool, backend, trial_clip, args.output, args.max_candidates, args.seconds,
                     early_stop_moves=args.early_stop_moves)
    print(json.dumps({k: report[k] for k in ('status', 'selected_id', 'elapsed_s', 'stop_reason')}, ensure_ascii=False))
    print(json.dumps({'report': str((args.output / 'report.json').resolve())}))


if __name__ == '__main__':
    main()
