"""Verify extraction failures and timestamp checks cannot become board evidence."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import subprocess
import threading
import cv2
import numpy as np
from .backend import VideoBackend


class BackendTests(TestCase):
    def backend(self, output):
        # No model loading or network required for extraction failure tests.
        b = VideoBackend.__new__(VideoBackend)
        b.output, b.cache, b.sources = Path(output), {}, {}
        b.timings, b.counts, b.lock = {}, {}, threading.Lock()
        b.reuse_roi = False
        case = {'id': 'test', 'source': 'https://www.bilibili.com/video/BV1qh4y1R7Bd?p=1'}
        b.sources[b.key(case)] = {'remote': True, 'duration': 100, 'media': 'https://example.invalid/media', 'headers': {}, 'box': None}
        return b, case

    def test_wrong_pts_does_not_run_recognition_and_repeated_request_is_cached(self):
        _, png = cv2.imencode('.png', np.zeros((80, 80, 3), np.uint8))
        with TemporaryDirectory() as temp:
            b, case = self.backend(temp)
            proc = SimpleNamespace(returncode=0, stdout=png.tobytes(), stderr=b'pts_time:1.0')
            with patch('subprocess.run', return_value=proc) as run:
                a = b.sample(case, .2)
                second = b.sample(case, .2)
            self.assertFalse(a['decoded'])
            self.assertEqual(a['error'], 'extraction_or_timestamp_failed')
            self.assertTrue(second['cache_hit'])
            self.assertEqual(run.call_count, 1)
            self.assertNotIn('detect', b.counts)
            self.assertFalse(list(Path(temp).glob('*.png')))

    def test_timeout_stays_unknown(self):
        with TemporaryDirectory() as temp:
            b, case = self.backend(temp)
            with patch('subprocess.run', side_effect=subprocess.TimeoutExpired('ffmpeg', 12)):
                result = b.sample(case, .2)
            self.assertFalse(result['decoded'])
            self.assertEqual(result['error'], 'remote_timeout')
