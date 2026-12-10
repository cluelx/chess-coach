from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from .sop import run_sop, choose, grade
from .test_screening import FakeBackend, cases


def trial(moves=2, opportunities=2):
    return {'status': 'measured_not_quality_accepted', 'observed_supported_moves': moves,
            'internal_change_opportunities': opportunities, 'single_node_trees': 0,
            'supported_move_ratio': moves/opportunities if opportunities else None}


class SopTests(unittest.TestCase):
    def run_pool(self, names, runner, limit=3):
        backend = FakeBackend({n: 'good' for n in names})
        backend.cost = lambda: {'physical_requests': len(backend.calls)}
        with TemporaryDirectory() as directory:
            report = run_sop({'topic':'test', 'search':{}, 'candidates':cases(*names)},
                             backend, runner, Path(directory)/'run', max_candidates=limit)
        return report, backend

    def test_clip_failure_falls_back_and_cached_frames_are_reused(self):
        def runner(case, *args):
            if case['id'] == 'a':
                raise RuntimeError('unavailable clip')
            return trial()
        report, backend = self.run_pool('ab', runner)
        self.assertEqual(report['selected_id'], 'b')
        self.assertEqual(len(backend.calls), 4)
        self.assertEqual(len(report['candidates_tested'][0]['trials']), 3)

    def test_fragmented_candidate_loses_to_coherent_candidate(self):
        report, _ = self.run_pool('ab', lambda case, *args: trial(1,4) if case['id']=='a' else trial())
        self.assertEqual(report['selected_id'], 'b')

    def test_static_window_requests_one_additional_window(self):
        calls=[]
        def runner(case, backend, output, fraction, seconds):
            calls.append(fraction)
            return trial(0,0) if fraction == .65 else trial()
        report, _ = self.run_pool('a', runner)
        self.assertEqual(calls, [.2,.65,.4])
        self.assertEqual(report['selected_id'], 'a')

    def test_no_dynamic_evidence_has_no_recommendation(self):
        report, _ = self.run_pool('a', lambda *args: trial(0,0))
        self.assertIsNone(report['selected_id'])
        self.assertEqual(report['candidates_tested'][0]['grade']['status'], 'insufficient_dynamic_evidence')


if __name__ == '__main__':
    unittest.main()
