'use strict';
// Measures the same real page on both versions. Local markdown stream is intentionally synthetic.
const {run,output,delay,assert}=require('./fixture.cjs');
const phase=process.argv[2]||'after';
async function performanceCase(s,p){
 const client=await p.context().newCDPSession(p);
 await client.send('Performance.enable');
 const result={firstHomeMs:s.homeMs,launchMs:s.startMs,home:[],routing:[],snapshots:[],features:{}};
 const mem=async()=>{await delay(340);await client.send('HeapProfiler.collectGarbage');const {metrics}=await client.send('Performance.getMetrics');return Object.fromEntries(metrics.filter(x=>['JSHeapUsedSize','Nodes','JSEventListeners','Documents','LayoutCount'].includes(x.name)).map(x=>[x.name,x.value]))};
 if(phase==='before'){
  const summary=await s.call('/api/learning-v5/summary'),boot=await s.call('/api/bootstrap');
  console.log(JSON.stringify({active:summary.active_plan,goals:summary.resource_tasks,practice:summary.practice,plan:summary.plan_progress,level:boot.levels,stats:boot.stats,progress:boot.progress,review:await s.call('/api/review/saved'),next:(await s.call('/api/training/recommendations?mode=mixed&limit=1'))}).slice(0,2200));
 }
 for(let i=0;i<4;i++){const t=performance.now();await p.reload();await p.waitForSelector('#app .home,#app .study-home');result.home.push(Math.round(performance.now()-t))}
 const routes=['training','library','favorites','profile','agent','analysis','video','home'];
 for(let j=0;j<9;j++){
   const batch=[];
   for(const r of routes){const ms=await s.route(r,'',25);batch.push(ms)}
   result.routing.push(batch);
   if([0,3,6,8].includes(j)) result.snapshots.push({cycle:j+1,...await mem(),requests:s.requests.length});
 }
 await s.route('analysis');
 await p.evaluate(()=>window.AnalysisBoard.open({type:'pgn',pgn:'1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *'},'white'));
 await p.waitForSelector('.variation-tree button');
 result.analysis=await p.evaluate(async()=>{
   const t=performance.now();
   for(let j=0;j<80;j++){
    const buttons=document.querySelectorAll('.variation-tree button');
    buttons[j%buttons.length].click();
    document.querySelector('.board').getBoundingClientRect();
   }
   const stepMs=(performance.now()-t)/80;
   const el=document.createElement('div');el.style.width='480px';document.querySelector('#app').append(el);
   const b=new Board(el,{interactive:true});const start=performance.now();
   for(let j=0;j<40;j++){
    for(const name of ['e2','e4'])el.querySelector('[data-sq='+name+']').click();
    b.undo();el.getBoundingClientRect();
   }
   const clickMoveUndoMs=(performance.now()-start)/40;el.remove();
   return {stepMs,clickMoveUndoMs}
 });
 await s.route('agent');
 result.chat=await p.evaluate(async()=>{
  const render=document.querySelector('.coach-messages'),thread=document.querySelector('.coach-thread');
  const node=document.createElement('div');node.className='coach-md';render.append(node);
  const text=('## 中心控制\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6\n\n|走法|说明|\n|---|---|\n| Nf3 | 出动并保护中心 |\n\n').repeat(60);
  const t=performance.now();
  for(let j=1;j<=40;j++){CoachMarkdown(node,text.slice(0,Math.floor(j*text.length/40)));node.getBoundingClientRect()}
  const syntheticMarkdownMs=(performance.now()-t)/40;
  const dt=[];
  for(let j=0;j<36;j++){
   const a=performance.now();thread.scrollTop=thread.scrollHeight*(1-j/36);
   await new Promise(r=>requestAnimationFrame(r));dt.push(Math.round(performance.now()-a));
  }
  const height=thread.scrollHeight;node.remove();
  return {syntheticMarkdownMs,height,scrollFrameMs:dt};
 });
 if(phase!=='before'){
  for(const sel of ['#theme-toggle','#nav-toggle']){
   result.features[sel]=await p.evaluate(async selector=>{const times=[];for(let k=0;k<8;k++){
    const el=document.querySelector(selector),t=performance.now();el.click();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));times.push(Math.round(performance.now()-t));
   }return times},sel);await delay(280);
  }
  const grip=await p.locator('.studio-grip').boundingBox(),t=performance.now();
  await p.mouse.move(grip.x+4,grip.y+20);await p.mouse.down();
  for(let i=0;i<30;i++)await p.mouse.move(grip.x+Math.sin(i/5)*110,grip.y+20);
  await p.mouse.up();
  result.features.dragFrameMs=(performance.now()-t)/30;
 }
 result.routes=routes;result.errors=s.errors;result.staticErrors=s.notFound;
 result.warnings=[...new Set(s.warnings)].slice(0,8);
 output('performance-'+phase,result);
 console.log(phase,result.home,result.analysis,result.chat.syntheticMarkdownMs,result.snapshots.map(x=>[x.cycle,x.JSHeapUsedSize,x.JSEventListeners]));
 assert.deepEqual(s.errors,[]);assert.deepEqual(s.notFound,[]);
}
run('perf-'+phase,performanceCase).catch(e=>{console.error(e.message.slice(0,400));process.exitCode=1});
