/* Read UI from an already completed, synthetic, real-provider QA journey; no new model calls. */
'use strict';
const {Run,assert,output,fs,path,temp}=require('./fixture.cjs');
const source=process.argv[2],expected=process.argv[3];
assert.ok(/^repair-desktop-plan-[12]-[a-z0-9-]+-[a-zA-Z0-9]{6}$/.test(source));
const s=new Run('history-adopted',{native:true}), profile=path.join(temp,source,'独立 测试配置');
assert.ok(fs.existsSync(path.join(profile,'database','chess_coach.db')));
s.profile=profile;s.db=path.join(profile,'database','chess_coach.db');for(const k of ['HOME','USERPROFILE','APPDATA','LOCALAPPDATA'])s.env[k]=profile;
(async()=>{try{
 await s.launch();const p=s.page;await s.route('agent','.coach-full');
 const select=p.locator('.coach-full .coach-sessions');
 await p.waitForFunction(()=>[...document.querySelectorAll('.coach-full .coach-sessions option')].some(x=>x.value&&x.value!=='__more__'));
 const options=await select.locator('option').evaluateAll(rows=>rows.map(x=>({id:x.value,title:x.text})));
 for(const {id} of options.filter(x=>/^[a-f0-9-]{16,40}$/.test(x.id))){
  await select.selectOption(id);
  const box=p.locator('.coach-full .coach-artifact').filter({hasText:/采用整份学习计划|查看已采用的学习计划/}).first();
  try{await box.waitFor({timeout:4000})}catch{continue}
  const data=await s.call('/api/academy/plans');const card=await box.innerText();const href=await box.locator('a').first().getAttribute('href');const result={adopted:!!data.active,historyCorrect:card.includes('已采用')&&!card.includes('采用整份学习计划'),card,href};
  output('reopen-adopted-'+(expected||'baseline'),result);console.log(JSON.stringify(result));
  if(expected==='fixed')assert.ok(result.historyCorrect);else assert.ok(result.adopted);return;
 }
 throw Error('No saved history card found');
 }finally{await s.stop()}})().catch(e=>{console.error(e.name,e.message);process.exitCode=1});
