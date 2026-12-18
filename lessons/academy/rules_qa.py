from publish_catalog import *
import chess.engine
from collections import Counter
def run():
    data=js(WEB/'courses.json');engpath=next((REPO/'engine/stockfish').glob('*avx2.exe'));e=chess.engine.SimpleEngine.popen_uci(str(engpath));e.configure({'Threads':1,'Hash':24});rows=[];ids=set();mt=0;branches=0;engine=[]
    try:
        for d in data:
            q=init(d['exercise']['start']);assert q.is_valid() and q.fen()==d['exercise']['fen']
            assert set(d['exercise']['uci'])=={q.parse_san(x).uci() for x in d['exercise']['answers']}
            for s in d['scenes']:
                b=init(s['start']);assert b.fen()==s['fen']
                for r in s['rows']:
                    assert r['before']==b.fen() and r['id'] not in ids;ids.add(r['id'])
                    if r.get('uci'):m=b.parse_uci(r['uci']);assert b.san(m)==r['san'];b.push(m)
                    assert r['fen']==b.fen() and b.is_valid() and r['mate']==b.is_checkmate() and r['stale']==b.is_stalemate()
                    if s.get('branch'):branches+=1
            target=ROOT/'out'/d['id']/(d['id']+'.pgn')
            with target.open(encoding='utf8') as p:
                for s in d['scenes']:
                    g=chess.pgn.read_game(p);assert g and not g.errors and g.board().fen()==s['fen'] and g.end().board().fen()==s['rows'][-1]['fen']
                assert chess.pgn.read_game(p) is None
            limit=chess.engine.Limit(nodes=25000);info=e.analyse(q,limit,multipv=min(3,q.legal_moves.count()))
            judge=lambda z:{'score':str(z['score'].pov(q.turn)),'depth':z.get('depth'),'pv':q.variation_san(z['pv'][:6])}
            constrained=e.analyse(q,limit,root_moves=[q.parse_uci(x) for x in d['exercise']['uci']])
            answers=d['exercise']['uci'];mates=[]
            for m in list(q.legal_moves):
                q.push(m)
                if q.is_checkmate():mates.append(m.uci())
                q.pop()
            if d['id']=='mate-one':assert set(mates)==set(answers)
            if d['id']=='draw':
                q.push_uci(answers[0]);assert q.can_claim_threefold_repetition() and not q.is_fivefold_repetition();q.pop()
            if d['id'] in ('rook-box','ladder','queen-box','ends','first-game'):assert set(answers)<=set(mates)
            if d['id']=='special':assert q.parse_uci(answers[0]).promotion==chess.ROOK
            # Compare graph lines in positions with concrete tactical claims, not just the exercise.
            branches_info=[]
            if d['id'] in ('london','italian','caro','safety','queen-box','opening-choices','skewer','guard','backrank'):
                for s in d['scenes']:
                    for r in s['rows']:
                        if not r.get('uci'):continue
                        b=chess.Board(r['before']);m=b.parse_uci(r['uci']);a=e.analyse(b,chess.engine.Limit(nodes=10000),root_moves=[m]);branches_info.append({'node':r['id'],'score':str(a['score'].pov(b.turn)),'line':b.variation_san(a['pv'][:6])})
            engine.append({'id':d['id'],'reference':list(answers),'top3':[judge(x) for x in info],'teachingMove':judge(constrained),'mateInOne':mates,'sampledNodes':branches_info})
            rows.append({'id':d['id'],'scenes':len(d['scenes']),'nodes':sum(len(s['rows']) for s in d['scenes']),'exercise':'pass','pgn':'pass'})
        assert len(data)==len({d['id'] for d in data})==25
        dump(ROOT/'qa/logic.json',dict(courses=rows,uniqueNodes=len(ids),verifiedAt='2026-12-18',engine=e.id,threads=1,hashMiB=24,exerciseNodes=25000,selectedLineNodes=10000,engineChecks=engine))
    finally:e.quit()
    print('logic',len(rows),len(ids),'Stockfish',len(engine))
if __name__=='__main__':run()
