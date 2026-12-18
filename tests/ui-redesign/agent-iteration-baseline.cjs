/* Retained baseline probe. Run against a clean 3ac6013 checkout and the matching extracted baseline. */
'use strict';
const {Run,assert,output}=require('./fixture.cjs');
const s=new Run('agent-iteration-baseline');
const receipt={checks:{}};
(async()=>{
 try{
  await s.launch();
  receipt.checks.firstScreenLinks=await s.page.locator('#app a[href^="#/"]').evaluateAll(xs=>xs.map(a=>a.getAttribute('href')));
  const links=receipt.checks.firstScreenLinks;
  assert.ok(links.includes('#/agent')&&links.includes('#/learning-plan'));
  receipt.checks.missingDirectLinks=['#/play','#/repertoire','#/history','#/academy-courses','#/growth','#/background-tasks'].filter(h=>!links.includes(h));
  await s.route('agent','.coach-full');
  const p=s.page;
  await p.evaluate(()=>{window.baselineConfirm=CoachResearch.confirmPlan('帮我找几个伦敦体系视频','mixed');});
  await p.getByRole('dialog',{name:'确认研究计划'}).waitFor();
  receipt.checks.simpleVideoRequiresDialog=true;
  await p.getByRole('button',{name:'取消',exact:true}).click();
  receipt.checks.directPlanScope=(await p.evaluate(()=>CoachResearch.confirmPlan('帮我制定两天学习计划','mixed'))).scope;
  assert.equal(receipt.checks.directPlanScope,'local');
  const c=await s.call('/api/coach-v1/conversations',{});
  const recent=await s.call('/api/coach-v1/conversations');
  receipt.checks.blankConversationTitle=recent.items.find(row=>row.id===c.id)?.title||null;
  receipt.checks.missingModelConfig=await p.evaluate(async()=>(await fetch('/api/coach-v1/models')).status===404);
  receipt.checks.missingSharedAssignment=await p.evaluate(async()=>[404,405].includes((await fetch('/api/academy/assign')).status));
  receipt.checks.videoScopes=await p.locator('.coach-scope option').evaluateAll(xs=>xs.map(x=>x.value));
  assert.ok(receipt.checks.missingModelConfig&&receipt.checks.missingSharedAssignment);
  output('agent-iteration-p0',receipt);
  console.log('baseline',JSON.stringify(receipt));
 }catch(e){console.error(e);process.exitCode=1}
 finally{await s.stop()}
})();
