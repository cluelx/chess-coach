/* Delayed-response regression for proposal receipts. Only the displayed model proposal and stale
 * GET snapshot are fixtures. The plan, adopt POST, and active version are real in an isolated DB.
 * This is not evidence that a live model generated any content. */
'use strict';
const {run,assert,output}=require('./fixture.cjs');
run('stale-plan-receipt',async(s,p)=>{
 const cid=(await s.call('/api/coach-v1/conversations',{})).id,other=(await s.call('/api/coach-v1/conversations',{})).id;
 const material=(await s.call('/api/academy/catalog')).items.find(x=>x.kind==='course');
 const draft=await s.call('/api/academy/plans',{title:'合成故障注入：学习将军',base_revision:0,tasks:[{day:1,key:material.key,minutes:10,goal:'区分将军和将死'}]});
 const path='/api/coach-v1/conversations/'+cid;
 const proposal={action:'propose_curriculum',ref:draft.id,title:draft.title,preview:[]};
 await p.route('**'+path+'?*',async r=>{
   const u=new URL(r.request().url());
   // Polls must see a consistent message count, but the deliberately stale trial has no receipt.
   await r.fulfill({status:200,contentType:'application/json',body:JSON.stringify({
    id:cid,total:1,jobs:[],has_more:false,messages:[{id:'F'.repeat(32),role:'assistant',content:'已备好课程安排。',context:JSON.stringify({ui_proposals:[proposal]})}]})});
 });
 await p.reload();await s.route('agent','.coach-full'); const box=p.locator('.coach-full');
 const select=box.locator('.coach-sessions');await select.selectOption(cid);
 const adopt=box.getByRole('button',{name:'采用整份学习计划',exact:true}), entry=box.getByRole('link',{name:'查看已采用的学习计划',exact:true});
 // Delay in the renderer, not Playwright's separate HTTP client: Electron's real
 // HttpOnly session cookie must stay inside its normal request and never be exported.
 await p.evaluate(ref=>{const actual=window.fetch.bind(window),probe=window.__staleReceipt={committed:false};const held=new Promise(ok=>probe.release=ok);
  window.fetch=async(...args)=>{const response=await actual(...args);if(new URL(typeof args[0]==='string'?args[0]:args[0].url,location.href).pathname==='/api/academy/plans/'+ref+'/adopt'){
    probe.status=response.status;probe.committed=true;await held;}return response;};},draft.id);
 const release=()=>p.evaluate(()=>window.__staleReceipt?.release());
 try{
   await adopt.click();await p.waitForFunction(()=>window.__staleReceipt.committed,null,{timeout:12000});assert.equal(await p.evaluate(()=>window.__staleReceipt.status),200);
   const saved=(await s.call('/api/academy/plans')).active;assert.equal(saved.id,draft.id);
   await select.selectOption(other);await adopt.waitFor({state:'hidden'});await select.selectOption(cid);await adopt.waitFor();
   await release();await entry.waitFor();assert.ok((await entry.getAttribute('href')).endsWith(draft.id));
   await select.selectOption(other);await entry.waitFor({state:'hidden'});await select.selectOption(cid);await entry.waitFor();
   await s.shot('stale-plan-receipt','adopted');output('stale-plan-receipt'+(s.native?'-desktop':'-source'),{synthetic:true,committed:true,shownAfterLateResponse:true,shownAfterStaleHistory:true});
 }finally{await release()}
},{native:process.argv.includes('--native')}).catch(e=>{console.error(e.name,e.message);process.exitCode=1});
