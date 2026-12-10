"""Temporary clip lifecycle must not remove earlier experiments."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from .trial import trial_clip


class TrialTests(TestCase):
    def test_existing_output_is_never_cleaned(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'existing'
            output.mkdir()
            clip = output / 'clip.mkv'
            clip.write_bytes(b'previous experiment')
            with self.assertRaises(FileExistsError):
                trial_clip({}, None, output)
            self.assertEqual(clip.read_bytes(), b'previous experiment')

    def test_new_temporary_clip_is_removed_on_failure(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'new'
            backend = SimpleNamespace(output=Path(directory))
            def fail(*args):
                output.mkdir()
                (output / 'clip.mkv').write_bytes(b'temporary')
                raise RuntimeError('parser failed')
            with patch('experiments.video_screening_v2.trial.shutil.disk_usage', return_value=SimpleNamespace(free=2**30)), \
                 patch('experiments.video_screening_v2.trial._trial_clip', side_effect=fail):
                with self.assertRaisesRegex(RuntimeError, 'parser failed'):
                    trial_clip({}, backend, output)
            self.assertFalse((output / 'clip.mkv').exists())
