"""Explicit, fingerprinted run stages. Run directories contain data only."""
import contextlib
import dataclasses
import hashlib
import json
import os
import re
import time
import uuid
from urllib.parse import parse_qs, urlsplit
from pathlib import Path
import cv2
from .artifacts import read, write, capture, recognize, materialize, clean_images, extract_images
from .files import read_image

ROOT=Path(__file__).resolve().parents[1]

@dataclasses.dataclass
class ParserConfig:
    interval: float=.1
    stable_seconds: float=.2
    redetect_seconds: float=60
    cursor_enabled: bool=False
    keep_images: str='none'

@dataclasses.dataclass
class ParseResult:
    run_id: str
    status: str
    manifest_path: str
    pgn_path: str|None=None
    graph_path: str|None=None
    review_path: str|None=None
    audit_path: str|None=None
    summary: dict=dataclasses.field(default_factory=dict)
    pending_reviews: list=dataclasses.field(default_factory=list)

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()

def parse_chess_video(source,*,output_dir=None,config=None,review_decisions=None,resume_run=None):
    from recognize_tiles import WEIGHTS
    from reconstruct_weighted import correct
    from reconstruct import build_fragments
    from stitch_local import stitch
    from state_graph import build
    from search_gaps import find_gaps
    from forest_reconstruction import reconstruct, validate_export
    from .render import render
    config=config or ParserConfig()
    if min(config.interval,config.stable_seconds,config.redetect_seconds)<=0:raise ValueError('Intervals must be positive')
    if config.keep_images not in ('none','all'):raise ValueError('keep_images must be none or all')
    if str(source).startswith(('http://','https://')):
        url=urlsplit(str(source))
        match=re.fullmatch(r'/video/(BV[0-9A-Za-z]+)/?',url.path)
        if url.scheme!='https' or url.hostname not in ('www.bilibili.com','bilibili.com') or url.port not in (None,443) or url.username or url.password or not match:
            raise ValueError('Supported sources: local file or public Bilibili HTTPS URL')
        part=int(parse_qs(url.query).get('p',['1'])[0])
        if part<1:raise ValueError('Video part must be positive')
        from .download import download
        source=download(match[1],ROOT/'data/downloads'/match[1],part=part)
    video=Path(source).resolve(strict=True)
    model=Path(WEIGHTS).resolve(strict=True)
    out=Path(resume_run or output_dir or ROOT/'outputs/runs'/uuid.uuid4().hex[:12]).resolve()
    if resume_run:
        manifest=read(out/'manifest.json')
        if manifest.get('schema_version')!=2:raise ValueError('Legacy run: create a new run')
        if manifest['input']['sha256']!=digest(video):raise ValueError('Resume video differs')
    else:
        out.mkdir(parents=True,exist_ok=False)
        manifest={'schema_version':2,'run_id':out.name,'stages':{}}
    for name in ['logs','observations','intermediate','result']:(out/name).mkdir(exist_ok=True)
    manifest.update(status='running',input={'video':str(video),'sha256':digest(video)},
                    config=dataclasses.asdict(config),model={'path':str(model),'sha256':digest(model)})
    manifest.pop('error',None)
    manifest['code_sha256']={str(p.relative_to(ROOT)):digest(p) for p in
                            list(ROOT.glob('*.py'))+list((ROOT/'chess_video_parser').glob('*.py'))}
    cv2.setNumThreads(1)
    def save():write(out/'manifest.json',manifest)
    save()
    def stage(name,inputs,outputs,func,code):
        # Stage-specific code and upstream artifacts invalidate only dependents.
        sig=fingerprint({'inputs':inputs,'code':{n:digest(ROOT/n) for n in code},'framework':digest(Path(__file__))})
        old=manifest['stages'].get(name,{})
        if old.get('status')=='complete' and old.get('fingerprint')==sig and all(
            (out/p).is_file() and digest(out/p)==old.get('outputs',{}).get(p) for p in outputs):
            return
        manifest['stages'][name]={'status':'running','fingerprint':sig,'started':time.time()};save()
        with (out/'logs'/f'{name}.log').open('w',encoding='utf8') as log, contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
            func()
        manifest['stages'][name].update(status='complete',finished=time.time(),outputs={p:digest(out/p) for p in outputs});save()
    def hashes(*paths):return {p:digest(out/p) for p in paths}
    try:
        stage('capture',{'video':manifest['input']['sha256'],'geometry':os.getenv('CHESS_COACH_VIDEO_GEOMETRY','upstream'),'sampling':[config.interval,config.stable_seconds,config.redetect_seconds]},
              ['observations/index.json','intermediate/events.json'],lambda:capture(video,out,config),['changes.py','localize.py','chess_video_parser/artifacts.py'])
        def inference():
            extract_images(video,out)
            recognize(out,model)
        stage('recognition',{'model':manifest['model']['sha256'],**hashes('observations/index.json')},
              ['intermediate/predictions.jsonl'],inference,['recognize_tiles.py','chess_video_parser/artifacts.py'])
        annotation_path=out/'intermediate/cursors.json'
        if config.cursor_enabled:
            from cursor_detection import CursorDetector, template_root
            def cursors():
                extract_images(video,out)
                detector=CursorDetector(enabled=True,profile='legacy-v1')
                rows=read(out/'observations/index.json')['observations'];cache={};annotations={}
                for row in rows:
                    key=row['prediction_id']
                    if key not in cache:cache[key]=detector.detect(read_image(out/row['image']))
                    annotations[row['id']]=cache[key]
                write(annotation_path,annotations)
            stage('cursor',{'observations':hashes('observations/index.json'),'templates':{p.name:digest(p) for p in template_root().glob('*.png')}},
                  ['intermediate/cursors.json'],cursors,['cursor_detection.py'])
        else:
            manifest['stages']['cursor']={'status':'skipped','reason':'disabled'};save()
            if annotation_path.exists():annotation_path.unlink()
        def fragments():
            raw,events=materialize(out)
            corrected,decisions=correct(raw,events,read(annotation_path) if config.cursor_enabled else {})
            write(out/'intermediate/corrections.json',decisions)
            source=stitch(build_fragments(corrected,events))
            write(out/'intermediate/fragments.json',source)
        stage('fragments',{'cursor':digest(annotation_path) if config.cursor_enabled else None,**hashes('intermediate/predictions.jsonl','intermediate/events.json')},
              ['intermediate/corrections.json','intermediate/fragments.json'],fragments,
              ['reconstruct_weighted.py','reconstruct.py','stitch_local.py','chess_video_parser/artifacts.py'])
        def gaps():
            source=read(out/'intermediate/fragments.json')
            write(out/'intermediate/gap-candidates.json',find_gaps(source,build(source)[0],digest(out/'intermediate/fragments.json')))
        stage('gaps',hashes('intermediate/fragments.json'),['intermediate/gap-candidates.json'],gaps,['search_gaps.py','state_graph.py','stitch_local.py'])
        decisions=read(review_decisions) if review_decisions else manifest.get('review_decisions')
        manifest['review_decisions']=decisions;save()
        def forest():
            source=read(out/'intermediate/fragments.json')
            if decisions:
                from apply_confirmed_gaps import apply_paths
                candidates=read(out/'intermediate/gap-candidates.json')
                if decisions['video_sha256']!=manifest['input']['sha256'] or decisions['source_sha256']!=candidates['source_sha256']:raise ValueError('Approval fingerprint differs')
                keys={(x['left_group'],x['right_group'],tuple(x['uci'])) for x in decisions['accepted_paths']}
                accepted=[]
                for row in candidates['boundaries']:
                    for path in row.get('paths',[]):
                        if (row['left_group'],row['right_group'],tuple(path['uci'])) in keys:
                            if row['status']!='unique_within_two_ply' or not row['complete']:raise ValueError('Approval candidate is not complete/unique')
                            accepted.append(row)
                if len(accepted)!=len(keys):raise ValueError('Approval path missing')
                source=apply_paths(source,accepted)
            graph=reconstruct(source)
            write(out/'result/graph.json',graph)
            (out/'result/all.pgn').write_text(validate_export(graph),encoding='utf8')
            # Only approval-generated evidence needs a separate source snapshot.
            if decisions:write(out/'intermediate/approved-fragments.json',source)
        stage('forest',{'decisions':decisions,**hashes('intermediate/fragments.json','intermediate/gap-candidates.json')},
              ['result/graph.json','result/all.pgn']+(['intermediate/approved-fragments.json'] if decisions else []),forest,
              ['forest_reconstruction.py','reconcile_trees.py','reconcile_nearby_cached.py','state_graph.py','apply_confirmed_gaps.py'])
        # Rendering and deletion are deliberately last; failures retain raw evidence.
        if config.keep_images=='all':extract_images(video,out)
        source=read(out/('intermediate/approved-fragments.json' if decisions else 'intermediate/fragments.json'))
        render(out,source,config.keep_images)
        manifest['image_cleanup']=clean_images(out,config.keep_images)
        manifest.update(status='completed_with_pending',summary=read(out/'result/graph.json')['summary']);save()
        return ParseResult(out.name,manifest['status'],str(out/'manifest.json'),
                           *[str(out/'result'/n) for n in ('all.pgn','graph.json','review.html','audit.html')],
                           summary=manifest['summary'],pending_reviews=[{'kind':'gap_candidates','path':str(out/'intermediate/gap-candidates.json')},
                           {'kind':'conditional_merges','path':str(out/'result/graph.json')}])
    except Exception as exc:
        manifest.update(status='failed',error=str(exc))
        for entry in manifest['stages'].values():
            if entry.get('status')=='running':entry.update(status='failed',error=str(exc))
        save();raise
