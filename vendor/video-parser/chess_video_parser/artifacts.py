"""Run-owned observations, content-deduplicated inference and image lifecycle."""
import hashlib
import json
import os
import contextlib
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import onnxruntime as ort
from .files import read_image,write_image,replace_file


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".json-",suffix=".tmp",dir=path.parent,
                                     delete=False,mode="w",encoding="utf8") as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, indent=2)
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        replace_file(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextlib.contextmanager
def capture_workspace(out):
    path = Path(tempfile.mkdtemp(prefix='.capture-', dir=out)).resolve()
    assert path.is_relative_to(out.resolve())
    try:
        yield str(path)
    except BaseException:
        # Keep incomplete capture evidence for diagnosis, never delete on failure.
        raise
    else:
        shutil.rmtree(path)


def capture(video, out, config):
    from changes import run
    # The detector already writes each stable baseline once. Normalize its temporary
    # artifacts into a run-level observation index, preserving temporal occurrences.
    with capture_workspace(out) as temp:
        stage = run(SimpleNamespace(video=str(video), output=temp, interval=config.interval,
                    stable_seconds=config.stable_seconds, redetect_seconds=config.redetect_seconds,
                    retry_seconds=2, save_marked=False))
        records = {}
        images = out / 'observations/images'
        images.mkdir(parents=True, exist_ok=True)
        def register(path, time_s, segment, box):
            if path in records:
                return records[path]['id']
            image = read_image(Path(temp) / path)
            if image is None:
                raise RuntimeError(f'Cannot read observation {path}')
            key = hashlib.sha256(image.tobytes()).hexdigest()
            # Keep the full SHA in metadata but shorten disk names to stay
            # below Win32 MAX_PATH in deep per-video data directories.
            basename = key[:32] + '.png'
            target = images / basename
            if not target.exists():
                (Path(temp) / path).replace(target)
            else:
                previous = read_image(target)
                if previous is None or hashlib.sha256(previous.tobytes()).hexdigest() != key:
                    raise RuntimeError("Observation filename collision or unreadable stale image")
            record = dict(id=f'o{len(records):06d}', time_s=time_s, segment=segment,
                          box_xy_side=box, image=f'observations/images/{basename}', prediction_id=key)
            records[path] = record
            return record['id']
        segments = []
        for s in stage['segments']:
            oid = register(s['image'], s['time_s'], s['id'], s['box_xy_side'])
            segments.append({k:v for k,v in s.items() if k not in ('image','cursor')} | {'observation_id':oid})
        events = []
        for e in stage['events']:
            before = register(e['before'], e['before_time_s'], e['segment'], e['before_box_xy_side'])
            after = register(e['after'], e['stable_from_s'], e['segment'], e['after_box_xy_side'])
            events.append({k:v for k,v in e.items() if k not in
                           ('before','after','marked','before_cursor','after_cursor','marked_generated')}
                          | {'before_observation_id':before,'after_observation_id':after})
        write(out/'observations/index.json', {'schema_version':1,'observations':list(records.values())})
        write(out/'intermediate/events.json', {'events':events,'segments':segments,'gaps':stage['gaps'],
              'fps':stage['fps'],'timings_s':stage['timings_s'],'sampled_frames':stage['sampled_frames']})


def extract_images(video, out, ids=None):
    """Restore exact sampled video frames and recorded crops, without inference."""
    rows = read(out/'observations/index.json')['observations']
    wanted = set(ids) if ids is not None else {r['id'] for r in rows}
    targets = {r['image']:r for r in rows if r['id'] in wanted}
    cap = cv2.VideoCapture(str(video))
    try:
        for rel, row in sorted(targets.items(), key=lambda pair:pair[1]['time_s']):
            path = out/rel
            if path.exists():
                continue
            cap.set(cv2.CAP_PROP_POS_MSEC, row['time_s']*1000)
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError(f"Cannot restore {row['id']}")
            x,y,s = row['box_xy_side']
            image = cv2.resize(frame[y:y+s,x:x+s], (512,512), interpolation=cv2.INTER_AREA)
            if hashlib.sha256(image.tobytes()).hexdigest() != row['prediction_id']:
                raise RuntimeError(f"Restored pixels differ for {row['id']}; keep original evidence")
            path.parent.mkdir(parents=True, exist_ok=True)
            if not write_image(path, image, [cv2.IMWRITE_PNG_COMPRESSION,1]):
                raise RuntimeError(f'Cannot save {path}')
    finally:
        cap.release()


def recognize(out, model):
    from recognize_tiles import predict
    options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1
    session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
    rows=read(out/'observations/index.json')['observations']
    unique={r['prediction_id']:r for r in rows}
    path=out/'intermediate/predictions.jsonl'
    temporary=path.with_suffix('.tmp')
    with temporary.open('w',encoding='utf8') as stream:
        for key,row in unique.items():
            image=read_image(out/row['image'])
            if image is None:raise RuntimeError(row['image'])
            stream.write(json.dumps({'prediction_id':key,**predict(session,image)})+'\n')
    replace_file(temporary,path)
    print(f'{len(rows)} observations, {len(unique)} unique inferences')


def materialize(out):
    """Join references in memory. Probabilities have exactly one persisted owner."""
    predictions={r['prediction_id']:r for r in
                 (json.loads(line) for line in (out/'intermediate/predictions.jsonl').read_text().splitlines())}
    observations={r['id']:r for r in read(out/'observations/index.json')['observations']}
    events=read(out/'intermediate/events.json')
    items=[]
    for kind, entries in [('segment',events['segments']),('after',events['events'])]:
        for entry in entries:
            oid=entry['observation_id'] if kind=='segment' else entry['after_observation_id']
            row=observations[oid]
            items.append({**predictions[row['prediction_id']], 'observation_id':oid,
                          'time_s':row['time_s'],'segment':row['segment'],'kind':kind,
                          'image':'../'+row['image'],
                          **({'event':entry['id']} if kind=='after' else {})})
    return items,events


def clean_images(out, policy):
    rows=read(out/'observations/index.json')['observations']
    if policy=='all':
        kept={r['image'] for r in rows}
    elif policy=='none':
        kept=set()
    else:
        raise ValueError('keep_images must be none or all')
    deleted=0
    image_root=(out/'observations/images').resolve()
    for path in image_root.glob('*.png'):
        if path.relative_to(out).as_posix() not in kept:
            assert path.resolve().is_relative_to(image_root)
            path.unlink();deleted+=1
    return {'policy':policy,'deleted':deleted,'retained':len(kept)}
