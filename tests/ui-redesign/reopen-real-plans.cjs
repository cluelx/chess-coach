/* Replay only independently isolated earlier model-generated study plans in the current release.
 * No sign-in or model request. Never points at an existing personal or application profile. */
'use strict';
const {Run,fs,path,assert,temp,output}=require('./fixture.cjs'),crypto=require('node:crypto');
const digest=f=>crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
(async()=>{
 const old=path.resolve(process.argv[2]),native=process.argv.includes('--native'),results=[];
 assert.notEqual(old,temp);assert.equal(path.dirname(old),path.dirname(temp));assert.equal(fs.realpathSync(old),old);
 for(const round of [1,2]){
  const key='repair-desktop-plan-'+round+'-full';const files=fs.readdirSync(old).filter(x=>x.startsWith(key+'-')&&/^[A-Za-z0-9]{6}$/.test(x.slice(key.length+1)));
  assert.equal(files.length,1);const earlier=path.join(old,files[0],'独立 测试配置','database','chess_coach.db');assert.equal(fs.realpathSync(earlier),earlier);
  const raw=path.join(old,'report/evidence',key+'.json'),record=JSON.parse(fs.readFileSync(raw,'utf8'));assert.equal(record.pass,true);
  assert.ok(record.cases.every(x=>x.model==='deepseek-v4.1-flash'));const refs=record.cases.map(x=>x.artifacts.find(a=>a.action==='propose_curriculum').ref);assert.equal(refs.length,2);
  const s=new Run('reopen-previous-plan-'+round,{native,seed:false});
  fs.mkdirSync(path.dirname(s.db),{recursive:true});fs.copyFileSync(earlier,s.db,fs.constants.COPYFILE_EXCL);assert.equal(digest(earlier),digest(s.db));
  try{await s.launch();const p=s.page;let modelRequests=0;p.on('request',r=>{if(r.method()==='POST'&&r.url().includes('/coach-v1/chat'))modelRequests++});
   await s.route('agent','.coach-full');const select=p.locator('.coach-full .coach-sessions'),opts=await select.locator('option').evaluateAll(nodes=>nodes.map(x=>x.value).filter(Boolean));
   let found=false;
   for(const id of opts){const d=await s.call('/api/coach-v1/conversations/'+id);if(d.messages.some(x=>String(typeof x.context==='string'?x.context:JSON.stringify(x.context)).includes(refs[0]))){await select.selectOption(id);found=true;break;}}
   assert.equal(found,true);const links=p.locator('.coach-full').getByRole('link',{name:'查看已采用的学习计划',exact:true});await links.nth(1).waitFor();
   const urls=await links.evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));assert.ok(refs.every(ref=>urls.some(u=>u.endsWith(ref))));
   const original=await s.call('/api/academy/plans/'+refs[0]),active=(await s.call('/api/academy/plans')).active;assert.equal(active.id,refs[1]);
   const sign=rows=>rows.filter(t=>t.day!==2).map(t=>[t.id,t.key,t.day,t.minutes,t.goal]).sort((a,b)=>a[0].localeCompare(b[0]));
   assert.deepEqual(sign(active.tasks),sign(original.tasks));assert.equal(active.tasks.filter(t=>t.day===2).reduce((sum,t)=>sum+t.minutes,0),10);
   await s.shot('reopen-real-plans',(native?'desktop':'source')+'-'+round);await s.route('home','.home-direction');
   await p.getByRole('button',{name:/^继续：/}).first().click();await p.waitForFunction(()=>document.body.dataset.route!=='home'||document.querySelector('.desk-progress a[target=_blank]'));
   assert.equal(modelRequests,0);results.push({round,priorReceipt:raw.split(path.sep).pop(),priorReceiptSHA256:digest(raw),priorSyntheticDBSHA256:digest(earlier),twoDurableLinks:true,unchangedDays:6,secondDay:10,openedFromHome:await p.evaluate(()=>location.hash),newModelRequests:modelRequests});
  }finally{await s.stop()}
 }
 output('reopen-real-plans-'+(native?'desktop':'source'),{replayOnly:true,results});
})().catch(e=>{console.error(e.message);process.exitCode=1});