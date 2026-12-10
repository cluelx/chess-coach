"""Small fixed-pool scheduler, independent of CV and network libraries."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import time


@dataclass(frozen=True)
class Policy:
    # Experiment settings, not calibrated production thresholds.
    stages: tuple = (2, 4, 8, 12)
    concurrency: int = 3
    frontier: int = 3
    confidence_p10: float = .75  # inherited from probe V1
    occupied_confidence: float = .85  # inherited from probe V1
    shortlist_rule: str = 'two_clean_frames_then_v1_on_expansion'

    def __post_init__(self):
        if (not self.stages or self.stages[0] < 2 or self.stages[-1] > 12
                or any(a >= b for a, b in zip(self.stages, self.stages[1:]))
                or self.concurrency < 1 or self.frontier < 1):
            raise ValueError('Invalid experimental policy')


FRACTIONS = (.2, .7, .4, .9, .1, .55, .3, .8, .04, .96, .45, .6)


def good(row, policy):
    return bool(row.get('decoded') and row.get('box') and row.get('plausible')
                and row.get('confidence_p10', 0) >= policy.confidence_p10
                and row.get('occupied_confidence', 0) >= policy.occupied_confidence)


def summarize(rows, policy, final=False):
    decoded = [r for r in rows if r.get('decoded')]
    found = [r for r in decoded if r.get('box')]
    good_rows = [r for r in found if good(r, policy)]
    early_clean = len(rows) >= policy.stages[0] and len(good_rows) == len(rows)
    # Additional good frames must be able to rescue a poor initial sample.
    expanded_compatible = len(rows) >= 4 and v1_decision(rows, policy) == 'compatible'
    if early_clean or expanded_compatible:
        state = 'shortlisted'  # Visual evidence only; NEVER final tutorial acceptance.
    elif len(rows) >= 4 and len(decoded) == len(rows) and not found:
        state = 'rejected_no_board_in_samples'
    elif final:
        state = 'uncertain'
    else:
        state = 'needs_more_frames'
    return {'state': state, 'requested': len(rows), 'decoded': len(decoded),
            'board_frames': len(found), 'good_frames': len(good_rows),
            'good_rate': len(good_rows) / max(1, len(rows)),
            'mean_occupied_confidence': sum(r.get('occupied_confidence', 0) for r in found) / max(1, len(found))}


def v1_decision(rows, policy):
    """Mirror the existing probe decision; not its process/session implementation."""
    n = len(rows)
    d = sum(bool(r.get('decoded')) for r in rows)
    b = sum(bool(r.get('decoded') and r.get('box')) for r in rows)
    g = sum(good(r, policy) for r in rows)
    if d < n * .8:
        return 'uncertain'
    if g >= max(3, n // 2):
        return 'compatible'
    if b == 0 or (b >= n * .6 and g == 0):
        return 'incompatible'
    return 'uncertain'


def rank(item):
    # Input order breaks ties; caller supplies a semantically ordered fixed pool.
    s = item['summary']
    return (s['state'] == 'shortlisted', s['good_rate'],
            s['mean_occupied_confidence'], -item['order'])


def screen(cases, backend, policy=None, mode='progressive'):
    if mode not in ('progressive', 'fixed12'):
        raise ValueError('Unknown screening mode')
    policy = policy or Policy()
    started = time.perf_counter()
    seen = set()
    items = []
    for case in cases:
        key = backend.key(case)
        if key in seen:
            continue
        seen.add(key)
        items.append({'case': case, 'order': len(items), 'rows': [],
                      'summary': summarize([], policy)})
    rounds = []

    def advance(item, target):
        try:
            for index in range(len(item['rows']), target):
                fraction = .04 + .92 * index / 11 if mode == 'fixed12' else FRACTIONS[index]
                item['rows'].append(backend.sample(item['case'], fraction))
            item['summary'] = summarize(item['rows'], policy, target == policy.stages[-1])
            if mode == 'fixed12':
                item['summary']['v1_decision'] = v1_decision(item['rows'], policy)
        except Exception as exc:
            # Candidate errors are not negative visual evidence.
            item['summary'] = {**summarize(item['rows'], policy),
                               'state': 'error', 'error': str(exc)}
        return item

    targets = (12,) if mode == 'fixed12' else policy.stages
    with ThreadPoolExecutor(max_workers=policy.concurrency) as executor:
        active = items
        for target in targets:
            if not active:
                break
            before = time.perf_counter()
            list(executor.map(lambda item: advance(item, target), active))
            rounds.append({'target': target, 'candidate_ids': [i['case']['id'] for i in active],
                           'elapsed_s': round(time.perf_counter() - before, 4)})
            if mode == 'fixed12' or any(i['summary']['state'] == 'shortlisted' for i in items):
                break
            # Reserve candidates remain in the pool, never silently become rejected.
            pending = [i for i in items if i['summary']['state'] in ('needs_more_frames', 'uncertain')]
            active = sorted(pending, key=rank, reverse=True)[:policy.frontier]
    ordered = sorted(items, key=rank, reverse=True)
    return {'schema_version': 1, 'mode': mode, 'policy': asdict(policy),
            'elapsed_s': round(time.perf_counter() - started, 4), 'rounds': rounds,
            'requested_frames': sum(len(i['rows']) for i in items),
            'shortlist': [i['case']['id'] for i in ordered if i['summary']['state'] == 'shortlisted'][:policy.frontier],
            'v1_accepted': [i['case']['id'] for i in ordered if i['summary'].get('v1_decision') == 'compatible'],
            'ranking': [i['case']['id'] for i in ordered],
            'scope': 'visual_shortlist_only_not_tutorial_acceptance', 'items': items}
