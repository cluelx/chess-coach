"""Compare actual chapter metadata and web/PGN/video snapshots; registry coverage and iteration notes."""
from publish_catalog import *
import av, numpy as np
def verify():
    data=js(WEB/'courses.json');checks={};student=[];qadir=ROOT/'qa'
    for d in data:
        id=d['id'];x=d['exercise'];src=init(x['start']);seen=[r for s in d['scenes'] for r in s['rows']];fencmp=lambda f:' '.join(f.split()[:4]);transfer=fencmp(x['fen']) not in {fencmp(r['before']) for r in seen}
        student.append(dict(id=id,task=x['question'],visiblyObservable=bool(x['uci']),unseenBoard=transfer,kind='new board' if transfer else 'guided reinforcement of demonstrated/set position',learnerOutcomesTested=False))
        if not d['num']:continue
        p=ROOT/'qa/media'/id;rs=js(p/'result.json');vf=REPO/rs['path'];source=js(SAMPLE/'out/course.zh-CN.json' if id=='first-game' else ROOT/'out'/id/'timeline.json');st=source.get('scenes') or source['chapters']
        with av.open(str(vf)) as f:ch=f.chapters()
        assert len(ch)==len(st)==len(d['scenes'])
        for sc,c,w in zip(st,ch,d['scenes']):
            assert c['metadata']['title']==w['title']==sc['title']; t=float(c['time_base'])*c['start'];end=float(c['time_base'])*c['end'];assert abs(t-sc['start'])<.04 and abs(t-w['videoSeconds'])<.04 and abs(end-sc['end'])<.05,(id,c,sc['title'])
            if id=='first-game':
                for m,r in zip(sc['moves'],w['rows'][1:]):assert m['uci']==r['uci'] and chess.Board(m['fen']).fen()==r['fen'] and set(chess.Board(m['fen']).legal_moves)==set(chess.Board(r['fen']).legal_moves) and r['text']==m['comment']
            else:
                for a,b in zip(sc['rows'],w['rows']):assert (a['id'],a['fen'],a.get('uci'),a['text'],a['marks'])==(b['id'],b['fen'],b.get('uci'),b['text'],b['marks'])
        from PIL import Image
        with Image.open(ROOT/'out'/id/'cover.jpg') as im:assert im.width==1920 and im.height==1080
        mix=js((SAMPLE if id=='first-game' else ROOT/'cache'/id)/'qa/mix.json')
        checks[id]=dict(trueChapters=len(ch),independentMuxTime=round(rs['duration'],3),minSeparation=mix['minSeparationDB'],medianSeparation=mix['medianSeparationDB'],peak=mix['peakDBFS'],coverPixels=[1920,1080],sameBindings=True)
    assert all(r['unseenBoard'] for r in student if r['id'] in ('london','italian','caro','skewer'))
    dump(qadir/'crosscheck.json',dict(films=checks,teaching=student));print('crosscheck',len(checks),len(student),sum(r['unseenBoard'] for r in student),'transfer positions')
if __name__=='__main__':verify()
