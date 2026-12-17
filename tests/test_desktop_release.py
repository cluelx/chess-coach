"""Offline release gates. Do not import src.app or open the user's database."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request

from scripts import fetch_engine, verify_desktop_release
from src import model_manager as mm
from src import paths

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "models/fenshot/current"


def manifest(tag):
    return {**mm.read_manifest(BUNDLED), "model_version": tag, "release_tag": tag}


class ModelSafety(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "CHESS_COACH_MODELS_DIR": str(self.root),
            "CHESS_COACH_BUNDLED_MODELS_DIR": str(ROOT / "models"),
            "CHESS_COACH_MODEL_RELEASES_URL": "",
            "CHESS_COACH_VERSION": "1.0.0",
        }))
        self.enterContext(patch.object(mm, "_runtime_installed", return_value="1.21.0"))
        mm.ensure_seeded()

    def install(self, version="1.0.1", **changes):
        def download(url, dest, **kwargs):
            shutil.copyfile(BUNDLED / mm.MODEL_FILE, dest)
        with patch.object(mm, "_download", download), patch.object(mm.subprocess, "run") as smoke:
            smoke.return_value.returncode = 0
            return mm.install_manifest({**manifest("fenshot-v" + version), **changes}, "mock")

    def test_failed_replace_preserves_both_slots(self):
        self.install()
        before = mm.status()
        with patch.object(mm.os, "replace", side_effect=OSError("power loss before commit")):
            with self.assertRaises(OSError):
                self.install("1.0.2")
            self.assertEqual(mm.status(), before)
            with self.assertRaises(OSError):
                mm.rollback()
        self.assertEqual(mm.ensure_seeded(), before)
        self.assertFalse(list(mm._model_root().glob(".staging-*")))
        self.assertFalse(list(mm._model_root().glob(".active-*")))
        self.assertEqual(mm.rollback()["status"]["current"], before["previous"])
        self.assertEqual(mm.rollback()["status"], before)

    def test_rename_or_sha_failure_does_not_replace_a_working_model(self):
        self.install()
        before = mm.status()
        with patch.object(Path, "rename", side_effect=OSError("locked")):
            with self.assertRaises(OSError):
                self.install("1.0.2")
        with self.assertRaises(ValueError):
            self.install("1.0.2", sha256="0" * 64)
        self.assertEqual(mm.status(), before)
        self.assertFalse(list(mm._model_root().glob(".staging-*")))

    def test_damaged_models_never_selected(self):
        self.install()
        (mm.previous_dir() / mm.MODEL_FILE).write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            mm.rollback()
        (mm.current_dir() / mm.MODEL_FILE).write_bytes(b"corrupt")
        self.assertEqual(mm.local_model_path(), BUNDLED / mm.MODEL_FILE)
        self.assertTrue(mm.ensure_seeded()["current"]["integrity"])

    def test_manifest_constraints(self):
        for key, value in (("model_file", "../model.onnx"), ("model_file", "other.onnx"),
                           ("size_bytes", -1), ("size_bytes", mm.MAX_MODEL_BYTES + 1),
                           ("runtime_version", ">=invalid"), ("release_tag", "fenshot-v2.0.1"),
                           ("min_app_version", "2.0.0")):
            with self.subTest(key=key):
                self.assertFalse(mm.validate_manifest({**manifest("fenshot-v1.0.1"), key: value})[0])

    def test_transport_and_redirect_credentials(self):
        for url in ("http://github.com/file", "https://unknown.invalid/file",
                    "https://user@github.com/x", "file:///tmp", "https://github.com:8443/file"):
            with self.assertRaises(ValueError):
                mm._validate_url(url)
        req = Request("https://api.github.com/test", headers={"Authorization": "Bearer mock"})
        handler = mm._ModelRedirect()
        redirected = handler.redirect_request(req, None, 302, "", {}, "https://release-assets.githubusercontent.com/d")
        self.assertFalse(redirected.has_header("Authorization"))
        with self.assertRaises(ValueError):
            handler.redirect_request(req, None, 302, "", {}, "http://github.com/x")
        with patch.object(mm, "_open", return_value=io.BytesIO(b"1" * 100)):
            with self.assertRaises(ValueError):
                mm._fetch_json("mock", limit=20)

    def test_writer_lock_excludes_second_process(self):
        statement = ("from src import model_manager as m\n"
                     "try:\n    with m._writer(): pass\n"
                     "except OSError: raise SystemExit(42)\n")
        with mm._writer():
            result = subprocess.run([sys.executable, "-B", "-c", statement], cwd=ROOT, timeout=15)
            self.assertEqual(result.returncode, 42)

    def test_paginated_compatible_model_selection(self):
        def row(tag):
            return {"tag_name": tag, "assets": [
                {"name": name, "browser_download_url": f"https://github.com/{tag}/{name}"}
                for name in ("manifest.json", mm.MODEL_FILE)]}

        def fetch(url, timeout, **kwargs):
            if "page=1" in url:
                return [row(f"v1.0.{n}") for n in range(50)]
            if "page=2" in url:
                return [row("fenshot-v1.0.1"), row("fenshot-v2.0.0"),
                        {**row("fenshot-v3.0.0"), "draft": True}]
            tag = url.split("/")[-2]
            return {**manifest(tag), "min_app_version": "9.0.0" if tag.endswith("2.0.0") else "1.0.0"}

        with patch.object(mm, "_fetch_json", fetch):
            result = mm.check_latest()
            self.assertTrue(result["update_available"], result)
            self.assertEqual(result["latest"]["tag"], "fenshot-v1.0.1")
            with self.assertRaises(ValueError):
                mm.update_from_github(tag="fenshot-v2.0.0", sha256="0" * 64)


class ReleaseGates(unittest.TestCase):
    def test_asset_and_arch_selection(self):
        baseline = {"name": "stockfish-windows-x86-64.zip"}
        avx = {"name": "stockfish-windows-x86-64-avx2.zip"}
        self.assertEqual(fetch_engine.pick_asset([avx, baseline], "win", "x64"), baseline)
        self.assertIsNone(fetch_engine.pick_asset([avx], "win", "x64"))
        for plat, arch in (("win", "x64"), ("mac", "arm64")):
            with self.assertRaises(SystemExit):
                fetch_engine.verify_arch(b"bad", plat, arch)

    def test_artifact_digest_and_missing_zip(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML unavailable")
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        windows = root / "chess-coach-1.0.0-windows-x64-portable.zip"
        windows.write_bytes(b"windows")
        digest = hashlib.sha256(b"windows").hexdigest()
        windows.with_suffix(".zip.sha256").write_text(f"{digest}  {windows.name}\n", encoding="ascii")
        files = []
        for suffix in ("arm64.zip", "arm64.dmg"):
            name = "chess-coach-1.0.0-" + suffix
            data = name.encode()
            (root / name).write_bytes(data)
            digest = base64.b64encode(hashlib.sha512(data).digest()).decode()
            files.append({"url": name, "sha512": digest, "size": len(data)})
        metadata = {"version": "1.0.0", "files": files, "path": files[0]["url"], "sha512": files[0]["sha512"]}
        (root / "latest-mac.yml").write_text(yaml.safe_dump(metadata), encoding="utf-8")
        verify_desktop_release.verify(root, "1.0.0")
        archive = root / "chess-coach-1.0.0-arm64.zip"
        archive.write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            verify_desktop_release.verify(root, "1.0.0")
        archive.unlink()
        with self.assertRaises(FileNotFoundError):
            verify_desktop_release.verify(root, "1.0.0")

    def test_desktop_startup_requires_loopback_and_token(self):
        from desktop.backend_entry import _serve
        with patch.dict(os.environ, {"CHESS_COACH_TOKEN": ""}):
            self.assertEqual(_serve("127.0.0.1", 0, True), 2)
        with patch.dict(os.environ, {"CHESS_COACH_TOKEN": "a" * 64}):
            self.assertEqual(_serve("0.0.0.0", 0, True), 2)


if __name__ == "__main__":
    unittest.main()
