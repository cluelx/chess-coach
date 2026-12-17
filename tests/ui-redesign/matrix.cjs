/* Run with "before" only on original 1.1.3. Repeated final runs replace only this QA run's evidence. */
const {fs,path,docs,assert,delay,run,output}=require('./fixture.cjs');
const phase=process.argv[2]||'after', before=phase==='before', native=process.argv.includes('--native'), quick=process.argv.includes('--quick');
const tag=phase+(native?'-electron':'');
const routes=['home','agent','training','library','practice','courses','openings','favorites','learning-plan','analysis','review','video','profile','settings'];
if(!before)routes.splice(routes.indexOf('courses')+1,0,'first-game');
const shots=[],observations=[],flags=[],metrics={};
const pgn='[White "Local"]\n[Black "Practice"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 *';
const axes=['color-contrast','button-name','link-name','label','select-name','aria-allowed-attr','aria-valid-attr-value','aria-required-attr','aria-hidden-focus','image-alt','aria-dialog-name','duplicate-id-aria'];
async function axe(p){
 if(!await p.evaluate(()=>!!window.axe))await p.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
 return p.evaluate(async rules=>{
  const r=await window.axe.run(document,{runOnly:{type:'rule',values:rules}});
  return r.violations.map(x=>[x.id,x.nodes.length,x.nodes.slice(0,20).map(n=>[n.target.join(','),n.failureSummary?.split('\n').at(-1).slice(0,135)])]);
 },axes);
}
async function test(s,p){
 const save=()=>output('matrix-'+tag,{nativeSize:s.nativeSize,health:s.health,startMs:s.startMs,firstHomeMs:s.homeMs,metrics,shots,flags,errors:s.errors,notFound:s.notFound,warnings:[...new Set(s.warnings)].slice(0,10),requests:s.requests.length,observations});
 const audit=async (group,route,ms,checkAxe)=>{
   await p.mouse.move(2,2);
   await delay(65);
   const obs=await s.inspect(); const violations=checkAxe?await axe(p):[];
   await s.shot(group,route);
   shots.push({group,route,ms,...obs,violations});
   if(obs.x>0||obs.boards.some(([w,h])=>Math.abs(w-h)>1)||obs.unnamed.length||obs.clip.length||violations.length)
     flags.push([group,route,obs.x,obs.clip.length,obs.unnamed.length,violations.map(x=>x.slice(0,2))]);
   save();
 };
 try{
  const dims=native?[['default',0,0]]:quick?[['1440x900',1440,900]]:[['1440x900',1440,900],['1920x1080',1920,1080],['1024x700',1024,700]];
  const openings=await s.call('/api/openings'); const opening=Array.isArray(openings)&&openings[0]?.id;
  const boot=await s.call('/api/bootstrap'); const sample=await s.call('/api/learning-v5/summary');
  observations.push({bootKeys:Object.keys(boot),summaryKeys:Object.keys(sample),tutorialsPublished:boot.tutorials_published,opening});
  for(const [size,width,height] of dims){
   if(width)await p.setViewportSize({width,height});
   for(const theme of before?['original']:['light','dark']){
    if(!before&&await p.evaluate(()=>document.documentElement.dataset.theme)!==theme){
      await p.locator('#theme-toggle').click();await delay(260);
      assert.equal(await p.evaluate(()=>document.documentElement.dataset.theme),theme);
    }
    const group=tag+'/'+size+'-'+theme;
    const checkAxe=!before&&!native&&width===1440;
    for(const route of routes){
      // Browser contexts are disposable. Separate the empty importer from the restored game.
      if(!before&&route==='analysis')await p.evaluate(()=>sessionStorage.removeItem('cc-analysis-active'));
      const ms=await s.route(route,route==='agent'?'.coach-full':route==='first-game'?'.fg-board .board':'',route==='agent'?400:310);
      await audit(group,route,ms,checkAxe);
      if(route==='openings'&&opening){
       const d=await s.route('openings/'+opening);await audit(group,'opening-detail',d,checkAxe);
      }
      if(route==='analysis'){
       const start=performance.now();
       await p.evaluate(pgn=>window.AnalysisBoard.open({type:'pgn',pgn},'white'),pgn);
       await p.locator('#app .board [data-sq=e2]').first().waitFor();
       await delay(450);
       await audit(group,'analysis-pgn',Math.round(performance.now()-start),checkAxe);
      }
    }
    for(const [route,url] of [['coach-window','/static/coach-analysis.html'],['review-lab','/static/review-lab/index.html']]){
     const begin=performance.now();await p.goto(s.origin+url);await delay(450);await audit(group,route,Math.round(performance.now()-begin),checkAxe);
    }
    await p.goto(s.origin+'/#/home');await p.waitForSelector('#app .home,#app .study-home');
    console.log(tag,size,theme,'screens',shots.length,'flags',flags.length,'runtime',s.errors.length);
   }
  }
  if(!before){assert.deepEqual(s.errors,[]);assert.deepEqual(s.notFound,[]);}
 }finally{save()}
}
run('matrix-'+tag,test,{native}).catch(e=>{console.error(e.message.slice(0,600),e.stack.split('\n').filter(l=>l.includes('.cjs:')).slice(0,3));process.exitCode=1});
