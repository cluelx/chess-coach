"""Require two consecutive completed passes per mode/journey on the exact runtime.
Retain every failure, never relabel or overwrite a producer receipt."""
import argparse, hashlib, json, re, subprocess
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('qa',type=Path);a=p.parse_args()
    qa=a.qa.resolve();base=qa/'report'/'evidence';rev=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    out={'candidate':rev,'rule':'last two completed attempts of each journey are successes in distinct rounds; no overwritten attempts','attempts':[],'selection':{},'unresolved':[]}
    for mode in ('source','desktop'):
        for topic in ('plan','video','opening','basic','london','position'):
            runs=[]
            for f in base.glob(f'repair-{mode}-{topic}-*-*.json'):
                m=re.fullmatch(f'repair-{mode}-{topic}-([12])-(full|retry[1-3])',f.stem)
                if not m:continue
                raw=f.read_bytes();r=json.loads(raw.decode('utf-8-sig'))
                assert r['commit']==rev and r['mode']==mode
                data={'stem':f.stem,'mode':mode,'topic':topic,'round':int(m[1]),'attempt':m[2],'pass':r.get('pass'),'ended_ns':f.stat().st_mtime_ns,'sha256':hashlib.sha256(raw).hexdigest(),'failure':r.get('detail') or r.get('pending')}
                runs.append(data)
            runs.sort(key=lambda r:r['ended_ns']);out['attempts'].extend(runs)
            if not {r['round'] for r in runs if r['attempt']=='full'}=={1,2} or not (len(runs)>=2 and all(r['pass'] is True for r in runs[-2:]) and {r['round'] for r in runs[-2:]}=={1,2}):
                out['unresolved'].append(mode+'/'+topic);continue
            for r in runs[-2:]:out['selection'][f"repair-{mode}-{topic}-{r['round']}-full"]={'stem':r['stem'],'sha256':r['sha256']}
    dest=base/'attempt-ledger.json';dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f"{len(out['selection'])}/24 defensible acceptance slots; {len(out['attempts'])} original receipts; {sum(x['pass'] is False for x in out['attempts'])} failed attempts retained; unresolved:",', '.join(out['unresolved']))
    return int(bool(out['unresolved']))
if __name__=='__main__':raise SystemExit(main())

