"""Independently replay the real user-interface receipts, without model/network access.

This prints evidence for a reviewer. Legal SAN, correct duration, and unique URLs do
not establish that a lesson is pedagogically worthwhile; review explanation/activity text too.
"""
import argparse, collections, hashlib, json, re, subprocess
from pathlib import Path
import chess

def main():
    args=argparse.ArgumentParser()
    args.add_argument('qa',type=Path);args.add_argument('--attempt',default='full');args.add_argument('--partial',action='store_true')
    args.add_argument('--ledger',action='store_true');a=args.parse_args();qa=a.qa.resolve(); assert qa.is_dir() and re.fullmatch('[a-z0-9-]{1,24}',a.attempt)
    base=qa/'report'/'evidence';sha=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    ledger=json.loads((base/'attempt-ledger.json').read_text(encoding='utf-8')) if a.ledger else None
    if ledger:assert ledger['candidate']==sha and not ledger['unresolved'] and len(ledger['selection'])==24
    root={'run_commit':sha,'structural_only':True,'gaps':[],'checks':[],'uses_attempt_ledger':bool(ledger)}
    for mode in ('source','desktop'):
     for topic in ('plan','video','opening','basic','london','position'):
      for round in (1,2):
       label=f'repair-{mode}-{topic}-{round}-{a.attempt}';f=base/(label+'.json')
       if ledger:
        chosen=ledger['selection'][label];f=base/(chosen['stem']+'.json');assert re.fullmatch(f'repair-{mode}-{topic}-{round}-(full|retry[1-3])',f.stem) and hashlib.sha256(f.read_bytes()).hexdigest()==chosen['sha256']
       if not f.is_file():root['gaps'].append([label,'absent']);continue
       buf=f.read_bytes();d=json.loads(buf.decode('utf-8-sig'));assert d['commit']==sha
       tests=d.get('cases',[]);item={'journey':label,'source_receipt':f.stem,'sha256':hashlib.sha256(buf).hexdigest(),'ui_pass':d.get('pass') is True,
          'steps':[{'id':t.get('id'),'model':t.get('model'),'status':t.get('http'),'searches':t.get('native'),'aux':(t.get('aux') or {}).get('status')} for t in tests]}
       root['checks'].append(item)
       if not item['ui_pass']:root['gaps'].append([label,d.get('detail') or d.get('pending') or 'incomplete']);continue
       assert all(t.get('model')=='deepseek-v4.1-flash' and t.get('http')==200 for t in tests)
       if topic in ('opening','basic','london'):
        rows=item['chapters']=[]
        for part in d['sections']:
         b=chess.Board(part.get('fen') or chess.STARTING_FEN); assert b.is_valid(),(label,part['fen'])
         san=part.get('san','');facts=[]
         for n,tok in enumerate(san.split()):
          if re.fullmatch(r'\d+\.{1,3}|1-0|0-1|1/2-1/2|\*',tok):continue
          tok=re.sub(r'^\d+\.{1,3}','',tok);mv=b.parse_san(tok);assert mv in b.legal_moves
          facts.append([b.san(mv),chess.square_name(mv.from_square),chess.square_name(mv.to_square),bool(b.is_capture(mv))])
          b.push(mv)
         rows.append({'title':part['title'],'objective':part['objective'],'explanation':part['explanation'],
             'example':part['example'],'activity':part['activity'],'answer':part['check'],'moves':facts,'final_fen':b.fen()})
        assert len(rows)>=2 and len({r['objective'] for r in rows})==len(rows)
       elif topic=='plan':
        days=collections.defaultdict(int);materials=collections.Counter()
        for t in d['plan']:
         days[t['day']]+=t['minutes'];materials[t['key'].split(':')[0]]+=1
        item.update(minutes_by_day=dict(days),formats=dict(materials),history=d.get('historicalAdoptionPreserved'),
           revised=d.get('revisionAdopted'))
        assert days=={day:20 for day in range(1,8)}
        assert all(isinstance(t.get('difficulty'),int) and t['difficulty']<=800 for t in d['plan'] if t['key'].startswith('puzzle:'))
        assert d.get('unrequestedDaysUnchanged') and item['history'] and item['revised']
       elif topic=='video':
        rounds=[[r for r in x['rids'] if r['tier']=='priority' and r['kind']=='video'] for x in tests[:3]]
        item['recommendations']=[[{k:r.get(k) for k in ('title','url','topic','reason')} for r in rs] for rs in rounds]
        assert len(rounds[0])>=3 and rounds[0][1]['id'] in [r['id'] for r in rounds[1]]
       else:
        item['answers']=[(t.get('answer') or t.get('stream') or '')[:3600] for t in tests]
        assert d.get('importedPGN') and tests[-1].get('native')==0
    destination=base/('independent-review-'+a.attempt+('-resolved' if ledger else '')+'.json')
    destination.write_text(json.dumps(root,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Receipts',len(root['checks']),'passing',sum(r['ui_pass'] for r in root['checks']),'gaps',len(root['gaps']))
    return 0 if a.partial or not root['gaps'] else 1
if __name__=='__main__':raise SystemExit(main())
