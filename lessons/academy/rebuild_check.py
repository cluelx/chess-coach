"""Independently reconstruct one entire movie from JSON + saved validated narration in an empty temporary directory."""
from build import *
import build,film,os
def run(id='london'):
    src=ROOT;orig=src/'out'/id;ref=js(orig/'build.json')
    with tempfile.TemporaryDirectory(prefix='cc-fieldguide-rebuild-') as tmp:
        tmp=Path(tmp);(tmp/'content').mkdir();shutil.copyfile(src/'content'/(id+'.json'),tmp/'content'/(id+'.json'))
        shutil.copytree(src/'cache'/id/'audio',tmp/'cache'/id/'audio');build.ROOT=tmp
        # The renderer hashes the compiler file; identical copy also makes provenance comparable.
        shutil.copyfile(src/'build.py',tmp/'build.py')
        d=build.compile_lesson(tmp/'content'/(id+'.json'));build.audio(d);film.render(d)
        checks={n:dig(orig/n)==dig(tmp/'out'/id/n) for n in [id+'.mp4',id+'.srt',id+'.pgn','script.md','storyboard.md','cover.jpg','timeline.json']}
        dump(src/'qa/rebuild.json',{'id':id,'originalSha256':ref['sha256'],'rebuildSha256':dig(tmp/'out'/id/(id+'.mp4')),'equal':checks,'input':'Fresh isolated folder; source JSON and cached per-cue narration, freshly mixed score/foley and complete new images, encoding and mux; no old MP4 fed to rebuild.'});assert all(checks.values()),checks
if __name__=='__main__':run()
