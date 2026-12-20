import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location('bootstrap_source', Path(__file__).parents[1] / 'scripts/bootstrap_source.py')
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)

def test_existing_resource_is_reused_and_mismatch_preserved(tmp_path, monkeypatch):
    resource = tmp_path / 'model'
    resource.write_bytes(b'valid')
    monkeypatch.setattr(boot.urllib.request, 'urlopen', lambda *a, **k: pytest.fail('unexpected download'))
    boot.ensure_file(resource, 'unused', boot.digest(resource))
    with pytest.raises(RuntimeError):
        boot.ensure_file(resource, 'unused', '0' * 64)
    assert resource.read_bytes() == b'valid'

def test_download_checksum_and_retry(tmp_path, monkeypatch):
    import io
    resource = tmp_path / 'model'
    calls = []
    def download(*args, **kwargs):
        calls.append(1)
        return io.BytesIO(b'bad' if len(calls) == 1 else b'good')
    monkeypatch.setattr(boot.urllib.request, 'urlopen', download)
    monkeypatch.setattr(boot.time, 'sleep', lambda _: None)
    import hashlib
    boot.ensure_file(resource, 'model', hashlib.sha256(b'good').hexdigest())
    assert len(calls) == 2 and resource.read_bytes() == b'good'
    assert not resource.with_name('model.download').exists()

def test_seed_only_imports_public_tables(tmp_path, monkeypatch):
    from src import db
    monkeypatch.setattr(db, 'DB_PATH', str(tmp_path / 'user.db'))
    db.init_db()
    db.execute("INSERT INTO learner(id,name,created_at) VALUES('existing','Existing user',0)")
    boot.seed_puzzles(boot.ROOT / 'desktop-resources/seed/chess_coach.db')
    assert db.one('SELECT COUNT(*) FROM puzzle')[0] > 0
    assert db.one("SELECT COUNT(*) FROM learner WHERE id='existing'")[0] == 1
    before = db.one('SELECT COUNT(*) FROM puzzle')[0]
    boot.seed_puzzles(tmp_path / 'missing.db')
    assert db.one('SELECT COUNT(*) FROM puzzle')[0] == before
