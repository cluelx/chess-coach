"""Prepare source resources without copying personal data or replacing user models."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASE = 'https://raw.githubusercontent.com/cluelx/chess-coach/main/'
MODEL_SHA = '883f6a8e639e6d6b6399b3fda0508ad772e3c6f9cefa2e678a13f27b9fa6248d'
SEED_SHA = 'fe6dd5820f39d9b1973276c1e7471e2d6c8b972722da4c18d709cdf8f0a89d03'
ENGINE_SHA = '40cc975817e7eee270b03f354810d20956df565420d320f6dd37d454dc81a139'

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def ensure_file(path, relative, sha):
    path = Path(path)
    if path.is_file():
        if digest(path) != sha:
            raise RuntimeError(f'Resource checksum differs: {path}. Existing file preserved.')
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + '.download')
    for attempt in range(3):
        try:
            print(f'Downloading {relative}', flush=True)
            request = urllib.request.Request(BASE + relative, headers={'User-Agent': 'chess-coach-source'})
            with urllib.request.urlopen(request, timeout=60) as src, partial.open('wb') as dst:
                while chunk := src.read(1024 * 1024):
                    dst.write(chunk)
            if digest(partial) != sha:
                raise RuntimeError('Downloaded resource checksum mismatch')
            os.replace(partial, path)
            return
        except Exception:
            partial.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2)

def seed_puzzles(seed):
    from src import db
    db.init_db()
    with db.db() as connection:
        if connection.execute('SELECT COUNT(*) FROM puzzle').fetchone()[0]:
            print('Existing puzzle database reused.', flush=True)
            return
        ensure_file(seed, 'desktop-resources/seed/chess_coach.db', SEED_SHA)
        connection.execute('ATTACH DATABASE ? AS seed', (str(seed),))
        for table in ('puzzle', 'puzzle_theme'):
            connection.execute(f'INSERT INTO main.{table} SELECT * FROM seed.{table}')
    print('Public puzzles initialized; personal records preserved.', flush=True)

def main():
    from src import paths, engine, model_manager
    binary = engine.find_binary()
    if not binary:
        target = paths.engine_dirs()[0]
        subprocess.run([sys.executable, str(ROOT / 'scripts/fetch_engine.py'), '--platform', 'win',
                        '--arch', 'x64', '--version', 'sf_18', '--sha256', ENGINE_SHA,
                        '--output', str(target)], check=True)
        binary = engine.find_binary()
    if not binary:
        raise RuntimeError('Stockfish not found after installation')
    result = subprocess.run([binary], input='uci\nquit\n', text=True, capture_output=True, timeout=20)
    if result.returncode or 'uciok' not in result.stdout:
        raise RuntimeError('Stockfish UCI smoke test failed')
    print('Stockfish ready.', flush=True)
    model = model_manager.local_model_path()
    if not model:
        model = paths.bundled_models_dir() / 'fenshot/current/chess-tiles-v2.onnx'
        if not model.is_file() or digest(model) != MODEL_SHA:
            raise RuntimeError('Bundled FENShot missing or damaged. Restore models/fenshot from the complete source archive.')
    ok, reason = model_manager.smoke_test(model)
    if not ok:
        raise RuntimeError(f'Model smoke test failed: {reason}')
    seed_puzzles(ROOT / 'desktop-resources/seed/chess_coach.db')
    print('Resources ready. Opening Chess Coach...', flush=True)

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'Preparation failed: {exc}', file=sys.stderr)
        sys.exit(1)
