/* Export a small gallery and a receipt manifest. Do not export databases, SDK profiles,
 * credentials, request headers, raw provider/sidecar logs, or private environment values. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const assert=require('node:assert/strict'),cp=require('node:child_process');
const qa=path.resolve(process.env.ACADEMY_QA||''),proof=path.join(qa,'report','evidence');
assert.ok(process.env.ACADEMY_QA&&fs.existsSync(proof));
const dest=path.resolve(process.argv[2]||'');assert.ok(process.argv[2]&&!fs.existsSync(dest)&&path.relative(qa,dest)&&!path.relative(qa,dest).startsWith('..'));
const rev=cp.execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const esc=s=>String(s).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const receipts=[],shots=[];
const journeys=['plan','video','opening','london','basic','position'];
const attempt=process.argv[3]||'release';assert.ok(/^[a-z0-9-]{1,24}$/.test(attempt),'Invalid run label');
const ledger=process.argv.includes('--ledger')?JSON.parse(fs.readFileSync(path.join(proof,'attempt-ledger.json'),'utf8')):null;
if(ledger)assert.ok(ledger.candidate===rev&&!ledger.unresolved.length&&Object.keys(ledger.selection).length===24);
for(const mode of ['source','desktop'])for(const kind of journeys)for(const round of [1,2]){
 const slot='repair-'+mode+'-'+kind+'-'+round+'-'+attempt,label=ledger?ledger.selection[slot].stem:slot,file=path.join(proof,label+'.json');
 if(ledger){assert.ok(new RegExp('^repair-'+mode+'-'+kind+'-'+round+'-(?:full|retry[1-3])$').test(label));assert.equal(sha(fs.readFileSync(file)),ledger.selection[slot].sha256);}
 if(!fs.existsSync(file)){receipts.push({mode,kind,round,pass:false,reason:'尚无本轮收据'});continue;}
 const r=JSON.parse(fs.readFileSync(file,'utf8'));assert.equal(r.commit,rev,'Candidate mismatch: '+label);
 receipts.push({mode,kind,round,source_receipt:label,pass:r.pass===true,reason:r.pass?'':r.detail||r.pending||'未通过',receipt_sha256:sha(fs.readFileSync(file)),
  cases:r.cases.map(c=>({step:c.id,actual_model:c.model||null,ms:c.elapsedMs,click_wait_ms:c.sendReadyMs,deltas:c.deltas,web_searches:c.native,selected:c.rids?.filter(x=>x.tier==='priority').length,aux_status:c.aux?.status,aux_model:c.aux?.model})),
  chapters:r.sections?.map(x=>x.title),profile_invitation:r.invitedFromSavedProfile||undefined,unchanged_other_days:r.unrequestedDaysUnchanged||undefined,local_lesson_opened:r.openedLocalReading||undefined,imported_pgn:r.importedPGN||undefined});
 const folders=fs.readdirSync(qa,{withFileTypes:true}).filter(d=>d.isDirectory()&&d.name.startsWith(label+'-')).map(d=>path.join(qa,d.name)).sort((a,b)=>fs.statSync(b).mtimeMs-fs.statSync(a).mtimeMs);
 if(!folders.length)continue;
 // Inspect all chapters from the external QA directory; share one example per type.
 if(round!==1)continue;
 for(const name of ({plan:['adopted'],video:['shortlist','local-reading'],opening:['lesson-overview','section-1','section-2','saved-and-scheduled'],london:['section-1'],basic:['section-1'],position:['short-answer','research-reviewed']}[kind])){
  const im=path.join(folders[0],name+'.png');if(fs.existsSync(im))shots.push({label:mode+'-'+kind+'-'+name,f:im});
 }
}
fs.mkdirSync(dest,{recursive:false});const files=path.join(dest,'images');fs.mkdirSync(files);
const images=shots.map(({label,f})=>{const buf=fs.readFileSync(f);assert.ok(buf.subarray(1,4).equals(Buffer.from('PNG')));const url='images/'+label+'.png';fs.writeFileSync(path.join(dest,url),buf);return{label,url,sha256:sha(buf)};});
if(ledger)fs.writeFileSync(path.join(dest,'attempt-ledger.json'),JSON.stringify(ledger,null,2));
const summary={candidate:rev,failed_attempts_retained:ledger?ledger.attempts.filter(r=>r.pass===false).length:undefined,passed:receipts.filter(x=>x.pass).length,total:receipts.length,receipts,images};
fs.writeFileSync(path.join(dest,'manifest.json'),JSON.stringify(summary,null,2));
const title='Chess Coach 2.2.1 · 真实学习旅程';
fs.writeFileSync(path.join(dest,'index.html'),'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>'+title+'</title><style>body{max-width:1060px;margin:2rem auto;padding:0 1rem;font:16px/1.6 system-ui;color:#183c30;background:#faf8f2}img{max-width:100%;border:1px solid #bcbeb4}figure{margin:2.3rem 0}code{overflow-wrap:anywhere}</style><h1>'+title+'</h1><p>当前候选 <code>'+esc(rev)+'</code>；验收通过 '+summary.passed+' / '+summary.total+'；保留失败尝试 '+(summary.failed_attempts_retained??'见原始记录')+'。这是自动旅程统计，不代替逐课棋理审核或人工主观评价。</p><p><a href="manifest.json">逐次结果及截图校验值</a></p>'+images.map(im=>'<figure><figcaption>'+esc(im.label)+'</figcaption><a href="'+esc(im.url)+'"><img loading="lazy" alt="'+esc(im.label)+'" src="'+esc(im.url)+'"></a></figure>').join('')+'</html>');
console.log('Evidence:',summary.passed,'/',summary.total,'screens:',images.length);
