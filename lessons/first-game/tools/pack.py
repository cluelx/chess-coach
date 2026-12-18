"""Assemble only this lesson. Never zip a working tree, application database, model cache, or rendered movie."""
from __future__ import annotations
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
OUT, QA = ROOT/'out', ROOT/'qa'
UI = REPO/'web/first-game'
PRODUCTS = ['course.zh-CN.json', 'first-game.html', 'first-game.pgn', 'first-game.zh-CN.srt',
            'script.md', 'storyboard.md', 'website.patch']
BUNDLE = 'first-game-source.zip'
PROGRAMS = ['art.py','browser.cjs','course.py','fetch_voice.py','highlights.py','make.py','motion.py',
            'pack.py','palette.py','panel.py','playback.cjs','regression.py','render.py','score.py',
            'speak.py','timing.py','verify_course.py','verify_media.py','voice.py','web.py']


def read(p):
    return json.loads(p.read_text(encoding='utf8'))


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def source_files():
    files = [UI/x for x in ['course.zh-CN.json','player.css','player.js']]
    files += [UI/'pieces'/(side+kind+'.svg') for side in 'wb' for kind in 'KQRBNP']
    files += [REPO/'web/js/board.js', REPO/'web/vendor/chess.min.js']
    files += [ROOT/x for x in ['DESIGN.md','requirements.txt','.gitignore']]
    files += [ROOT/'tools'/name for name in PROGRAMS]
    data = read(UI/'course.zh-CN.json')
    files += [ROOT/'audio'/'takes.json']
    for chapter in data['chapters']:
        for cue in chapter['cues']:
            assert re.fullmatch('[a-z]+-[0-9]{2}',cue['id'])
            files.append(ROOT/'audio'/(cue['id']+'.wav'))
    files += [OUT/x for x in PRODUCTS]
    return files


def qa_files():
    result = [ROOT/'README.md',ROOT/'TEST-REPORT.md']
    result += [QA/x for x in ['app.json','standalone.json','patch-check.json','course-check.json','mix.json',
                               'media.json','chapter-check.json','playback.json','pytest-summary.txt','app-laptop.png','app-entry.png',
                               'standalone-narrow.png','standalone-intro.png','app-ep.png','pilot-decoded.jpg']]
    result += [QA/('film-%02d.jpg'%i) for i in range(6)]
    result += [QA/('view-%02d.jpg'%i) for i in (3,7,11,13)]
    return result


def assemble(destination, paths):
    items = {}
    with zipfile.ZipFile(destination,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(paths):
            name = p.relative_to(REPO).as_posix()
            assert not p.is_symlink() and p.resolve() == p and p.is_file()
            assert p.suffix.lower() not in {'.mp4','.onnx','.zip','.sqlite','.sqlite3','.db','.log','.env'}
            assert name not in items
            items[name] = digest(p)
            item = zipfile.ZipInfo(name, (1980,1,1,0,0,0))
            item.external_attr = 0o644 << 16
            z.writestr(item, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(destination) as z:
        assert z.testzip() is None and len(z.namelist()) == len(items) and set(z.namelist()) == set(items)
        for name, expected in items.items():
            assert hashlib.sha256(z.read(name)).hexdigest()==expected
    return items


def replay(archive, items, target, pilot=False, browser=False):
    with zipfile.ZipFile(archive) as z:
        for name in items:
            rel = PurePosixPath(name)
            assert not rel.is_absolute() and '..' not in rel.parts
            p = target/rel
            assert p.resolve().is_relative_to(target.resolve())
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(z.read(name))
    lesson = target/'lessons/first-game'
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
    exe = next((REPO/'.tmp/test-deps/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'), None)
    if exe:
        env.setdefault('CHESS_LESSON_FFMPEG', str(exe))
    pw = REPO/'.tmp/test-deps/playwright/driver/package'
    if pw.exists():
        env.setdefault('QA_PLAYWRIGHT', str(pw))
    cmd = [sys.executable,'-B','tools/make.py','--art']
    if browser:
        cmd.extend(['--browser','standalone'])
    if pilot:
        cmd.extend(['--pilot','--threads','2'])
    result = subprocess.run(cmd,cwd=lesson,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=480)
    if result.returncode:
        print(result.stdout.decode('utf8',errors='replace')[-2400:])
        raise RuntimeError('Extracted lesson rebuild failed.')
    generated = [name for name in items if name.startswith('web/first-game/') or
                 (name.startswith('lessons/first-game/out/') and not name.endswith('.patch'))]
    for name in generated:
        assert digest(target/name) == items[name], name
    info = {'sourceReplay':True, 'matchedAssets':len(generated), 'rebuiltProducts':len(PRODUCTS)-1}
    if browser:
        info['offlineStates'] = read(lesson/'qa/standalone.json')['checkedStates']
    if pilot:
        import av
        with av.open(str(lesson/'qa/pilot-0.mp4')) as con:
            assert con.streams.audio[0].channels == 2
            frames = sum(1 for _ in con.decode(video=0))
            assert frames == 19*30
        info['decodedPreviewFrames'] = frames
        info['matchedMix'] = digest(lesson/'qa/mix.wav') == digest(QA/'mix.wav')
    return info


def check_chapters(movie):
    import av
    data = read(UI/'course.zh-CN.json')
    with av.open(str(movie)) as con:
        assert con.metadata['title'] == data['title']
        chapters = con.chapters() if callable(con.chapters) else con.chapters
        assert len(chapters) == len(data['chapters'])
        review = []
        for idx, (row, expected) in enumerate(zip(chapters,data['chapters'])):
            assert row['metadata']['title'] == expected['title']
            all_frames = [row[x]*row['time_base']*data['fps'] for x in ('start','end')]
            assert all_frames == [expected['frame'],round(expected['end']*data['fps'])]
            review.append({'section':idx+1,'title':expected['title'],'frames':list(map(int,all_frames))})
        summary = {'chapterTitlesAndRanges':True,'chapters':review}
        (QA/'chapter-check.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof',action='store_true',help='Rebuild a temporary archive of the sources, without producing a delivery ZIP.')
    parser.add_argument('--pilot',action='store_true',help='Also render and decode a 19-second pilot from the extracted kit.')
    parser.add_argument('--browser',action='store_true',help='Also test the extracted file in an offline browser.')
    args=parser.parse_args()
    if sys.flags.optimize:
        parser.error('Do not run with python -O')
    if not args.proof:
        movie = OUT/'first-game.mp4'
        check_chapters(movie)
        media = read(QA/'media.json')
        playback = read(QA/'playback.json')
        assert media['sha256']==digest(movie) and media['bytes']==movie.stat().st_size==playback['bytes']
        assert media['frames']==read(UI/'course.zh-CN.json')['totalFrames']
        assert playback['ended'] and abs(playback['duration']-media['duration'])<.06
        assert not media['subtitleFrameDisagreements'] and not media['blankSamples']
        assert read(QA/'course-check.json')['courseHash']==digest(UI/'course.zh-CN.json')
    with tempfile.TemporaryDirectory(prefix='first-game-proof-') as stage:
        root = Path(stage).resolve()
        assert root.parent == Path(tempfile.gettempdir()).resolve() and root.name.startswith('first-game-proof-')
        draft = root/BUNDLE if args.proof else OUT/(BUNDLE+'.partial')
        files = source_files() + ([] if args.proof else qa_files())
        items = assemble(draft, files)
        info = replay(draft, items, root/'复现 chess',args.pilot,args.browser)
        info.update(files=len(items), crc=True, sha256=digest(draft), bytes=draft.stat().st_size)
        print(json.dumps(info,indent=2))
        if not args.proof:
            draft.replace(OUT/BUNDLE)
            checksum = ''.join(digest(OUT/name)+'  '+name+'\n' for name in ['first-game.mp4',*PRODUCTS,BUNDLE])
            (OUT/'SHA256SUMS.txt').write_text(checksum,encoding='ascii',newline='\n')
        log = 'source-replay.json' if args.proof else 'bundle-check.json'
        (QA/log).write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    main()

