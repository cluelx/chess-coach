"""One local curriculum source -> validated board states, PGNs, handouts, film and website."""
import argparse,sys,re,os,json,hashlib,io,math,subprocess,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent; REPO=ROOT.parents[1]; SAMPLE=REPO/'lessons/first-game'; WEB=REPO/'web/field-guide'
for path in [REPO/'.tmp/test-deps',REPO/'.tmp/first-game/py',SAMPLE/'tools']:
    if path.is_dir():sys.path.insert(0,str(path))
import chess,chess.pgn
def js(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,data):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
def txt(p,data):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data+'\n',encoding='utf-8')
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def init(start):
    if '/' in start:b=chess.Board(start)
    else:
        b=chess.Board()
        for word in start.split():
            if word!='start':b.push_san(word)
    if not b.is_valid():raise ValueError(start)
    return b
def compile_lesson(p):
    d=js(p); ex=d['exercise']; q=init(ex['start']);ex['fen']=q.fen();ex['uci']=[q.parse_san(a).uci() for a in ex['answers']]
    pg=[];seen={}
    for k,s in enumerate(d['scenes']):
        b=init(s['start']);s['fen']=b.fen();g=chess.pgn.Game();g.setup(b);g.headers.update(Event=d['title']+' / '+s['title'],Site='Chess Coach',White='教学摆例',Black='教学摆例');g.comment=d['goal'];node=g;parent=None
        for j,r in enumerate(s['rows']):
            m=None; f=b.fen();r['before']=f;r['id']=f"{d['id']}.{k+1}.{j+1}";r['parent']=parent;parent=r['id']
            if r['move']!='-':
                try:m=b.parse_san(r['move'])
                except Exception as e:raise ValueError((d['id'],s['title'],r,b.fen())) from e
                r.update(uci=m.uci(),san=b.san(m),movement=b.fullmove_number,side='white' if b.turn else 'black',piece=b.piece_at(m.from_square).symbol(),capture=b.is_capture(m),castle=b.is_castling(m),ep=b.is_en_passant(m));node=node.add_variation(m);b.push(m)
            node.comment=(node.comment+' '+r['text']).strip()
            r['fen']=b.fen();r['mate']=b.is_checkmate();r['stale']=b.is_stalemate()
            for mark in r['marks']:
                for sq in mark.split('>'):chess.parse_square(sq)
            if not b.is_valid():raise ValueError(r)
            seen[r['id']]=1
        g.headers['Result']=b.result(claim_draw=False)
        notation=g.accept(chess.pgn.StringExporter(headers=True,variations=True,comments=True,columns=None));pr=chess.pgn.read_game(io.StringIO(notation));assert not pr.errors and pr.end().board().fen()==b.fen()
        pg.append(notation)
    out=ROOT/'out'/d['id'];txt(out/(d['id']+'.pgn'),'\n\n'.join(pg));return d
def lines(s):
    # Natural phrase boundaries, retaining punctuation; long spoken sentences have matching subtitle segments.
    chunks=[];buf=''
    for x in re.findall(r'[^，。；？！：、]+[，。；？！：、]*',s):
        if buf and len(buf+x)>29:chunks.append(buf);buf=''
        buf+=x
        if len(buf)>16 and buf[-1] in '。？！；':chunks.append(buf);buf=''
    if buf:chunks.append(buf)
    return chunks
def say(s):
    d='零一二三四五六七八';return re.sub(r'([a-h])([1-8])',lambda m:{'a':'诶','b':'比','c':'西','d':'迪','e':'伊','f':'艾弗','g':'吉','h':'艾尺'}[m[1]]+d[int(m[2])],s)
def stamp(t,sep='.'):
    ms=round(t*1000);return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d}{sep}{ms%1000:03d}'
def audio(d):
    import soundfile as sf,numpy as np
    import voice,score
    out=ROOT/'out'/d['id'];work=ROOT/'cache'/d['id'];(work/'audio').mkdir(parents=True,exist_ok=True);(work/'qa').mkdir(exist_ok=True)
    cache=work/'audio/takes.json';hashes=js(cache) if cache.exists() else {};engine=None;last=0;caps=[];sb=[];chapters=[]
    for i,s in enumerate(d['scenes']):
        ch={'id':'academy'+str(i),'cues':[],'moves':[],'start':last/30};s['frame']=last;s['start']=last/30
        for j,r in enumerate(s['rows']):
            r['frame']=last;r['captions']=[]
            if r.get('uci'):
                r['motion']=last+7; r['land']=last+32
                ch['moves'].append(dict(**{k:r[k] for k in ('uci','capture','castle','side','mate')},start=r['motion']/30,end=r['land']/30))
            for t,line in enumerate(lines(r['text'])):
                name=f'{i:02d}-{j:02d}-{t:02d}';fn=work/'audio'/(name+'.wav');spoken=say(line);speed=1.06;signature=hashlib.sha256((spoken+str(speed)+'76').encode()).hexdigest()
                if not fn.is_file() or hashes.get(name)!=signature:
                    engine=engine or voice.engine();wav=voice.synth(engine,spoken,76,speed);sf.write(fn,wav*.82/max(abs(wav)),24000,subtype='PCM_16');hashes[name]=signature;dump(cache,hashes)
                n=sf.info(fn).frames;begin=last+(12 if j==0 and t==0 else 5);end=begin/30+n/24000;cue={'id':name,'samples':n,'voiceFrame':begin}
                ch['cues'].append(cue);r['captions'].append([begin,end,line]);caps.append(f"{len(caps)+1}\n{stamp(begin/30,',')} --> {stamp(end,',')}\n{line}")
                sb.append(f"| {stamp(begin/30)} | {s['title']} | {r['id']} | {r.get('san','观察')} | {r['label']} | {line} |")
                last=math.ceil(end*30)+(8 if line[-1] in '？！。' else 4)
            if '?' in r['text'] or '？' in r['text']:last+=40
            r['endFrame']=last
        s['end']=last/30;ch['end']=last/30;chapters.append(ch)
        print('synth',d['id'],s['title'],round(s['end']),flush=True)
    last+=26;d['scenes'][-1]['rows'][-1]['endFrame']=last;d['scenes'][-1]['end']=last/30;chapters[-1]['end']=last/30;d['totalFrames']=last;d['duration']=last/30
    score.ROOT=work;score.mix(dict(totalFrames=last,duration=last/30,chapters=chapters))
    txt(out/(d['id']+'.srt'),'\n\n'.join(caps));txt(out/'storyboard.md','# '+d['title']+'\n\n|时间|段落|节点|着法|镜头焦点|口播与字幕|\n|---|---|---|---|---|---|\n'+'\n'.join(sb));txt(out/'script.md','# '+d['title']+'\n\n'+'\n\n'.join('## '+s['title']+'\n\n'+'\n\n'.join(r['text'] for r in s['rows']) for s in d['scenes']));dump(out/'timeline.json',d);return d
def catalog():
    courses=[]
    for p in sorted((ROOT/'content').glob('*.json')):
        d=compile_lesson(p);out=ROOT/'out'/d['id'];tt=out/'timeline.json'
        if tt.exists():
            film=js(tt)
            if all([s['rows'][j]['text']==r['text'] for s,t in zip(d['scenes'],film['scenes']) for j,r in enumerate(t['rows'])]):
                for s,t in zip(d['scenes'],film['scenes']):s['start']=t['start']
        courses.append(d)
    dump(WEB/'courses.json',courses)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('id',nargs='?');ap.add_argument('--movie',action='store_true');ap.add_argument('--catalog',action='store_true');args=ap.parse_args()
    if args.id:
        d=compile_lesson(ROOT/'content'/(args.id+'.json'))
        if args.movie:
            d=audio(d);from film import render;render(d)
    if args.catalog:
        from publish_catalog import run as publish_catalog
        publish_catalog()
