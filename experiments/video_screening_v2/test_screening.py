"""Behavior tests: uncertainty, deduplication, budgets, isolated failure and reuse."""
import unittest
from .core import Policy, screen, summarize, v1_decision


def row(kind):
    if kind == 'network':
        return {'decoded': False, 'error': 'timeout'}
    if kind == 'none':
        return {'decoded': True, 'box': None}
    return {'decoded': True, 'box': [0, 0, 256], 'plausible': kind == 'good',
            'confidence_p10': .99 if kind == 'good' else .5,
            'occupied_confidence': .99 if kind == 'good' else .5}


class FakeBackend:
    def __init__(self, kinds):
        self.kinds, self.calls, self.cache = kinds, [], {}

    def key(self, case):
        return case['source'].rstrip('/')

    def sample(self, case, fraction):
        key = (self.key(case), fraction)
        if key not in self.cache:
            self.calls.append(key)
            kind = self.kinds[case['id']]
            if kind == 'error':
                raise ValueError('access_unknown')
            self.cache[key] = row(kind)
        return self.cache[key]


def cases(*names):
    return [{'id': n, 'source': 'https://example/' + n} for n in names]


class ScreeningTests(unittest.TestCase):
    def test_early_shortlist_is_not_final_acceptance(self):
        backend = FakeBackend({'a': 'good', 'b': 'good'})
        result = screen(cases('a', 'b'), backend)
        self.assertEqual(result['requested_frames'], 4)
        self.assertEqual(len(result['rounds']), 1)
        self.assertIn('not_tutorial_acceptance', result['scope'])

    def test_two_empty_frames_need_more_evidence(self):
        self.assertEqual(summarize([row('none')] * 2, Policy())['state'], 'needs_more_frames')
        backend = FakeBackend({'a': 'none'})
        result = screen(cases('a'), backend)
        self.assertEqual(result['requested_frames'], 4)
        self.assertEqual(result['items'][0]['summary']['state'], 'rejected_no_board_in_samples')

    def test_network_failures_never_become_visual_rejection(self):
        result = screen(cases('a'), FakeBackend({'a': 'network'}))
        self.assertEqual(result['items'][0]['summary']['state'], 'uncertain')
        self.assertEqual(result['requested_frames'], 12)

    def test_failed_candidate_does_not_discard_other_results(self):
        result = screen(cases('a', 'b'), FakeBackend({'a': 'error', 'b': 'good'}))
        self.assertEqual(result['shortlist'], ['b'])
        self.assertEqual(result['items'][0]['summary']['state'], 'error')

    def test_candidate_dedup_and_incremental_reuse(self):
        backend = FakeBackend({'a': 'low'})
        pool = cases('a') + [{'id': 'alias', 'source': 'https://example/a/'}]
        result = screen(pool, backend)
        self.assertEqual(len(result['items']), 1)
        self.assertEqual(result['requested_frames'], 12)
        self.assertEqual(len(backend.calls), 12)  # Not 2+4+8+12.
        self.assertEqual(len(set(backend.calls)), 12)

    def test_unvisited_reserves_are_not_rejected(self):
        backend = FakeBackend({n: 'low' for n in 'abcd'})
        result = screen(cases(*'abcd'), backend, Policy(frontier=1))
        self.assertTrue(all(i['summary']['state'] in ('uncertain', 'needs_more_frames') for i in result['items']))
        self.assertLess(result['requested_frames'], 4 * 12)

    def test_fixed12_matches_v1_acceptance_rules(self):
        policy = Policy()
        self.assertEqual(v1_decision([row('good')] * 6 + [row('none')] * 6, policy), 'compatible')
        self.assertEqual(v1_decision([row('network')] * 12, policy), 'uncertain')
        self.assertEqual(v1_decision([row('none')] * 12, policy), 'incompatible')
        result = screen(cases('a'), FakeBackend({'a': 'good'}), mode='fixed12')
        self.assertEqual(result['requested_frames'], 12)

    def test_invalid_policy_is_rejected(self):
        for values in [(2, 2), (4, 2), (2, 13)]:
            with self.assertRaises(ValueError):
                Policy(stages=values)

    def test_additional_good_frames_can_rescue_initial_misses(self):
        rows = [row('none')] * 2 + [row('good')] * 6
        self.assertEqual(summarize(rows, Policy())['state'], 'shortlisted')


if __name__ == '__main__':
    unittest.main()
