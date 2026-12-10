// Run with PLAYWRIGHT_MODULE pointing to an installed Playwright package.
const fs=require('fs'),path=require('path'),assert=require('assert');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
 const report={date:'2026-11-26',checks:[],errors:[]};
 try{
 for(const v of 'abcd'){
  const context=await browser.newContext({viewport:{width:1440,height:1050}});const page=await context.newPage();
  page.on('pageerror',e=>report.errors.push(v+': '+e.message));page.on('response',r=>{if(r.status()>=400)report.errors.push(v+': HTTP '+r.status()+' '+r.url());});
  await page.goto(`http://127.0.0.1:8879/variant-${v}/`);await page.waitForSelector('#board .sq img');
  assert.equal(await page.locator('#board .sq').count(),64);
  assert.equal(await page.evaluate(()=>[...document.images].filter(i=>!i.complete||i.naturalWidth===0).length),0);
  const legality=await page.evaluate(()=>{const c=new Chess();if(!c.load_pgn(DEMO.pgn))throw Error('PGN');const h=c.history(),r=new Chess(),f=[r.fen()];h.forEach(m=>{r.move(m);f.push(r.fen())});for(const l of DEMO.lessons)for(const k of ['actualLine','bestLine']){const b=new Chess(f[l.ply-1]);for(const m of l[k])if(!b.move(m))throw Error(l.label+' '+m);}return h.length;});assert.equal(legality,33);
  await page.screenshot({path:path.join(__dirname,`preview-${v}.png`)});
  let initial=await page.evaluate(()=>demoState());await page.locator('[data-action=next]').click();assert.equal((await page.evaluate(()=>demoState())).ply,initial.ply+1);await page.locator('[data-action=prev]').click();assert.equal((await page.evaluate(()=>demoState())).fen,initial.fen);
  for(let i=0;i<3;i++){await page.locator(`[data-lesson="${i}"]`).click();assert.equal((await page.evaluate(()=>demoState())).ply,[5,15,17][i]);}
  if(v==='d')await page.locator('.detail-toggle').click();
  await page.locator('[data-tab=summary]').click();assert.match(await page.locator('#panel').innerText(),/少追/);
  await page.locator('[data-tab=engine]').click();await page.locator('[data-action=best]').click();assert.equal((await page.evaluate(()=>demoState())).lineIndex,1);const firstLine=await page.evaluate(()=>demoState().fen);await page.locator('[data-action=next]').click();assert.notEqual(await page.evaluate(()=>demoState().fen),firstLine);await page.locator('[data-action=prev]').click();assert.equal(await page.evaluate(()=>demoState().fen),firstLine);
  await page.locator('[data-tab=coach]').click();await page.locator('[data-action=practice]').click();
  await page.locator('[data-sq=b8]').click();assert(await page.locator('.sq.hint').count()>0);await page.locator('[data-sq=d7]').click();assert.match(await page.locator('#feedback').innerText(),/预设候选一致/);assert((await page.evaluate(()=>demoState())).done.includes(2));
  await page.locator('[data-action=save]').click();await page.reload();assert((await page.evaluate(()=>demoState())).done.includes(2));
  if(v==='d')await page.locator('.detail-toggle').click();
  for(const i of [0,1]){await page.locator(`[data-lesson="${i}"]`).click();if(await page.locator('[data-action=reveal]').count())await page.locator('[data-action=reveal]').click();await page.locator('[data-action=complete]').click();}
  assert.equal((await page.evaluate(()=>demoState())).done.length,3);assert(await page.locator('.finished').isVisible());
  await page.locator('[data-action=import]').click();await page.locator('#pgn-input').fill('1. e4 e5');await page.locator('[data-action=load]').click();assert.match(await page.locator('#import-error').innerText(),/仅提供统一样例/);await page.locator('[data-action=fill]').click();await page.locator('[data-action=load]').click();assert.equal(await page.locator('#import-dialog').isVisible(),false);
  await page.locator('#toast').evaluate(e=>e.classList.remove('show'));
  for(const width of [1440,1024,768,390]){await page.setViewportSize({width,height:950});const dimensions=await page.evaluate(()=>({w:innerWidth,scroll:document.documentElement.scrollWidth,board:document.querySelector('.board').getBoundingClientRect().width}));assert(dimensions.scroll<=dimensions.w+1,`${v} overflow ${width}: ${dimensions.scroll}`);assert(dimensions.board>200);if(width===390)await page.screenshot({path:path.join(__dirname,`mobile-${v}.png`),fullPage:true});}
  report.checks.push({variant:v,legalPgn:true,legalBranches:6,replay:true,criticalJumps:3,tabs:true,branchReplay:true,legalTrial:true,persistence:true,allTasksComplete:true,importValidation:true,widths:[1440,1024,768,390]});await context.close();
 }
 const p=await browser.newPage();await p.goto('http://127.0.0.1:8879/');await p.waitForLoadState('networkidle');assert.equal(await p.locator('.design-card').count(),4);assert.equal(await p.evaluate(()=>[...document.images].filter(i=>!i.complete||i.naturalWidth===0).length),0);
 assert.equal(report.errors.length,0,report.errors.join('\n'));
 }finally{fs.writeFileSync(path.join(__dirname,'test-report.json'),JSON.stringify(report,null,2));await browser.close();}
 console.log(JSON.stringify(report,null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});

