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
 let signal,release;const committed=new Promise(r=>signal=r),locked=new Promise(r=>release=r);
 await p.route('**/api/academy/plans/'+draft.id+'/adopt',async route=>{const response=await route.fetch();assert.equal(response.status(),200);signal();await locked;await route.fulfill({response});});
 try{
   await adopt.click();await Promise.race([committed,new Promise((_,bad)=>{let t=setTimeout(()=>bad(Error('actual adopt not committed')),8000);t.unref()})]);
   const saved=(await s.call('/api/academy/plans')).active;assert.equal(saved.id,draft.id);
   await select.selectOption(other);await adopt.waitFor({state:'hidden'});await select.selectOption(cid);await adopt.waitFor();
   release();await entry.waitFor();assert.ok((await entry.getAttribute('href')).endsWith(draft.id));
   await select.selectOption(other);await entry.waitFor({state:'hidden'});await select.selectOption(cid);await entry.waitFor();
   await s.shot('stale-plan-receipt','adopted');output('stale-plan-receipt'+(s.native?'-desktop':'-source'),{synthetic:true,committed:true,shownAfterLateResponse:true,shownAfterStaleHistory:true});
 }finally{release()}
},{native:process.argv.includes('--native')}).catch(e=>{console.error(e.name,e.message);process.exitCode=1});
