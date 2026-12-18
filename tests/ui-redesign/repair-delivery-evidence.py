"""Audit the single release commit; previous builds are negative controls, never substitutions.
Never copies, renames, or rewrites producer receipts. No auth files/URLs/private learner DBs are exported.
Every accepted journey is from the two normal user interfaces of the same release candidate."""
import argparse, collections, hashlib, html, json, re, subprocess, sys
from pathlib import Path
import chess
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from src.coach_board_facts import verify_occupancy

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()

def main():
 p=argparse.ArgumentParser();p.add_argument('current',type=Path);p.add_argument('previous',type=Path);p.add_argument('previous_rev');p.add_argument('out',type=Path);p.add_argument('--runtime',default='HEAD');a=p.parse_args()
 now,old,dest=[x.resolve() for x in (a.current,a.previous,a.out)];rev=git('rev-parse',a.runtime+'^{commit}');assert not git('diff','--name-only',rev,'HEAD','--','src','web','desktop','scripts','VERSION');oldrev=git('rev-parse',a.previous_rev+'^{commit}')
 assert now.is_dir() and old.is_dir() and now.parent==old.parent and dest.parent==now and not dest.exists()
 assert not any(x.is_symlink() for x in (old,now,dest.parent));git('merge-base','--is-ancestor',oldrev,rev)
 changes=git('diff','--name-only',oldrev,rev,'--','src','web','desktop','scripts','VERSION').splitlines()
 assert changes,'previous must be a distinct, earlier runtime; no prior run substitutes for a final receipt'
 manifests={}
 for role,q,sha in [('current',now,rev),('previous',old,oldrev)]:
  m=read(q/'report/gates'/sha/'package.json');assert m['commit']==sha
  manifests[role]={k:m[k] for k in ('commit','version','sha256','bytes')}
 ledger=read(now/'report/evidence/attempt-ledger.json');assert ledger['candidate']==rev and not ledger['unresolved'] and len(ledger['selection'])==24
 selected=[];errors=[];images=[];attempts=[];review=[]
 for mode in ('source','desktop'):
  for topic in ('plan','video','opening','london','basic','position'):
   for rnd in (1,2):
    slot=(mode,topic,rnd);base=f'repair-{mode}-{topic}-{rnd}';root=now;sha=rev
    raw=list((root/'report/evidence').glob(base+'-full.json'))+sorted((root/'report/evidence').glob(base+'-retry[1-3].json'))
    # Keep every result including failed attempts. Explicit per-mode/round labels only.
    if not raw:errors.append([base,'absent']);continue
    for f in raw:
     d=read(f);assert d['mode']==mode and d['commit']==sha
     attempts.append(dict(file=f.name,commit=sha,sha256=digest(f),pass_ui=d.get('pass'),reason=d.get('detail') or d.get('pending')))
    chosen=ledger['selection'][base+'-full'];f=root/'report/evidence'/(chosen['stem']+'.json');assert f in raw and digest(f)==chosen['sha256'];d=read(f)
    if d.get('pass') is not True:errors.append([base,d.get('detail') or d.get('pending') or 'incomplete']);continue
    dirs=sorted([x for x in root.glob(f.stem+'-*') if x.is_dir()],key=lambda x:x.stat().st_mtime_ns)
    assert len(dirs)==1 and not dirs[0].is_symlink();run=dirs[0];facts_checked=None
    test=d['cases'];assert test and all(t.get('http')==200 and t.get('model')=='deepseek-v4.1-flash' for t in test)
    stage={'slot':base,'origin':'current','commit':sha,'receipt':f.name,'receipt_sha256':digest(f),
      'calls':[dict(step=t['id'],actual_model=t['model'],ms=t.get('elapsedMs'),click_ms=t.get('sendReadyMs'),deltas=t.get('deltas'),websearch=t.get('native'),aux=(t.get('aux') or {}).get('status'),tools=dict(collections.Counter(x.get('name') for x in t.get('trace',[]) if x.get('stage')=='tool_started'))) for t in test]}
    if topic=='plan':
     dur=collections.Counter();formats=collections.Counter()
     for t in d['plan']:
      dur[t['day']]+=t['minutes'];formats[t['key'].split(':')[0]]+=1
      if t['key'].startswith('puzzle:'):assert isinstance(t.get('difficulty'),int) and t['difficulty']<=800
     assert dur=={i:20 for i in range(1,8)} and d.get('unrequestedDaysUnchanged') and d.get('revisionAdopted') and d.get('historicalAdoptionPreserved')
     stage.update(minutes=dict(dur),formats=dict(formats),adopted_and_revised=True,opened_today=d['openedTodayFromHome'])
     review.append({'slot':base,'study_tasks':d['plan']})
    elif topic=='video':
     vv=[[v for v in t['rids'] if v.get('tier')=='priority' and v.get('kind')=='video'] for t in test[:3]]
     assert len(vv[0])>=3 and vv[0][1]['id'] in {v['id'] for v in vv[1]} and test[-1]['native']==0 and d.get('openedLocalReading','').startswith('#/first-game?section=')
     stage.update(counts=list(map(len,vv)),local_chapter=d['openedLocalReading'])
     review.append({'slot':base,'first_three_lists':[[{k:v.get(k) for k in ('title','url','reason')} for v in group] for group in vv],'local':test[-1].get('answer','')})
    elif topic=='position':
     assert d.get('importedPGN') and test[0]['fen']!=chess.STARTING_FEN and test[0]['native']==test[-1]['native']==0
     text=d.get('researchEvidence','');assert text and 'f3' in test[0].get('answer','') and 'e5' in test[0].get('answer','')
     ctx={'fen':test[0]['fen'],'initial':chess.STARTING_FEN,'history':['e2e4','e7e5','g1f3'],'route':'#/analysis','ply':0}
     assert verify_occupancy(text,ctx)[1]==0,(base,'wrong current-board occupancy')
     assert re.search(r'实际经过\s+[1-9]\d*\s+秒',d.get('visibleElapsed','')), (base,'missing user-visible measured duration')
     stage.update(imported_pgn=True,short_answer=test[0].get('answer'),research=True,visible_elapsed=d['visibleElapsed'])
     review.append({'slot':base,'research':text})
    else:
     assert len(d['sections'])>=2 and d.get('favoriteSurvivesNavigation')
     for section in d['sections']:
      board=chess.Board(section.get('fen') or chess.STARTING_FEN);assert board.is_valid()
      for token in section.get('san','').split():
       if re.fullmatch(r'\d+\.{1,3}|1-0|0-1|1/2-1/2|\*',token):continue
       board.push_san(re.sub(r'^\d+\.{1,3}','',token))
      assert all(section.get(k) for k in ('title','objective','explanation','activity','check'))
     stage.update(chapters=[v['title'] for v in d['sections']]);review.append({'slot':base,'chapters':d['sections']})
    selected.append(stage)
    if rnd==1:
     for pic in {'plan':['adopted'],'video':['shortlist','local-reading'],'opening':['lesson-overview','section-1','section-2','saved-and-scheduled'],'london':['section-1'],'basic':['section-1'],'position':['short-answer','research-reviewed']}[topic]:
      src=run/(pic+'.png')
      if src.is_file():images.append((base+'-'+pic,src,sha))
 # Explicitly preserve superseded negative evidence and the known semantic failure from the prior run.
 historical=[]
 prior_issues={'repair-desktop-london-2-full':'该候选的 UI 门禁通过，教学审读判失败：b1 马被说成只能到 d2；在示范第六回合，合法着还有 Na3。'}
 for f in sorted((old/'report/evidence').glob('repair-*-full.json')):
  r=read(f);note=prior_issues.get(f.stem) or ('前序 UI 失败' if r.get('pass') is False else None)
  if note:historical.append(dict(file=f.name,commit=oldrev,sha256=digest(f),note=note,detail=r.get('detail')))
 print('accepted',len(selected),'/24 on exact final runtime '+rev[:12],'gaps',errors)
 if errors:return 1
 assert len(selected)==24
 dest.mkdir();imgs=dest/'images';imgs.mkdir();shot=[]
 for label,src,sha in images:
  blob=src.read_bytes();assert blob.startswith(b'\x89PNG');to=imgs/(label+'.png');to.write_bytes(blob);shot.append(dict(label=label,url='images/'+to.name,sha256=hashlib.sha256(blob).hexdigest(),commit=sha))
 report=dict(runtime=rev,builds=manifests,runtime_changed_files=changes,acceptance=selected,all_selected_attempts=attempts,retained_prior_failures=historical,images=shot)
 dump(dest/'manifest.json',report);dump(dest/'learning-content.json',review)
 esc=html.escape
 parts=['<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Chess Coach · 真实学习体验</title><style>body{max-width:1100px;margin:2rem auto;padding:0 1rem;font:16px/1.55 system-ui;color:#13392e;background:#faf8f0}img{max-width:100%;border:1px solid #abb6ad}figure{margin:2rem 0}code{overflow-wrap:anywhere}</style><h1>Chess Coach 2.2.1 · 实际 UI 学习验收</h1><p>源码/实际解压桌面两种界面，每种 6 类 × 2 轮，24 个单元全部来自同一候选。逐次列出提交、模型、用时、工具、原始收据哈希及失败。早期候选不充当最终实测。</p><p><a href="manifest.json">逐次门禁与原始失败</a> · <a href="learning-content.json">逐课、逐计划和研究内容（合成学员）</a></p>']
 for im in shot:parts.append('<figure><figcaption>'+esc(im['label'])+' · '+esc(im['commit'][:9])+'</figcaption><a href="'+esc(im['url'])+'"><img loading=lazy src="'+esc(im['url'])+'"></a></figure>')
 (dest/'index.html').write_text(''.join(parts)+'</html>',encoding='utf-8');return 0
if __name__=='__main__':raise SystemExit(main())
