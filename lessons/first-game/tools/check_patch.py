"""Proof that the narrow integration patch plus new files suffices for the exact pre-lesson snapshot.

Optional, private working-copy check. Requires the three local pre-edit backups, which are never distributed.
"""
import os, json, subprocess, tempfile, shutil, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]

def verify():
    snapshots = REPO/'.tmp'/'first-game'
    names = {'web/index.html':'index.before.html','web/js/app.js':'app.before.js','web/js/board.js':'board.before.js'}
    patch = (HERE/'out/website.patch').resolve()
    hashes = {}
    with tempfile.TemporaryDirectory(prefix='first-game-patch-') as d:
        target = Path(d).resolve()
        assert target.parent == Path(tempfile.gettempdir()).resolve() and target.name.startswith('first-game-patch-')
        for name,before in names.items():
            p = target/name
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(snapshots/before,p)
        safe = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
        for switches in [['--check'], []]:
            subprocess.run(['git','apply','--ignore-space-change',*switches,str(patch)], cwd=target, env=safe, check=True)
        for name,before in names.items():
            digest = lambda p: hashlib.sha256(p.read_text(encoding='utf8').encode('utf8')).hexdigest()
            assert digest(target/name)==digest(REPO/name), name
            hashes[name] = {'before':digest(snapshots/before),'after':digest(target/name)}
    result = dict(unifiedDiffOnly=True, files=hashes, comparison='UTF-8 normalized LF', appliedTo='isolated snapshot')
    (HERE/'qa/patch-check.json').write_text(json.dumps(result,indent=2)+'\n', encoding='utf8')
    print('Integration diff reproduced the three touched files on an isolated snapshot.')

if __name__ == '__main__':
    verify()

