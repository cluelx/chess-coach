/* All answers use the existing chessboard UI. Agent responses are mocked, never billed. */
const {chromium}=require('playwright');const fs=require('node:fs');const path=require('node:path');const assert=require('node:assert/strict');
const base='http://127.0.0.1:8767',out=path.resolve('.tmp/training-browser');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.COACH_BROWSER||'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'});
 const ctx=await browser.newContext({viewport:{width:1500,height:1000}});const page=await ctx.newPage();const errors=[],passed=[];page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
 const get=async path=>{const r=await ctx.request.get(base+path);assert(r.ok(),await r.text());return r.json();};
 const post=async(path,data)=>{const r=await ctx.request.post(base+path,{data,timeout:60000});assert(r.ok(),await r.text());return r.json();};
 try{
  const review=await post('/api/review',{pgn:'[Event "Stage4 real Stockfish"]\n[SetUp "1"]\n[FEN "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1"]\n\n1. Qg8+ Kxg8 1/2-1/2',color:'white',depth:10});
  assert(review.engine.used);assert(review.findings.some(f=>f.motif==='missed_mate'));passed.push('real review verifies missed mate');
  const personal=await get('/api/training/recommendations?mode=personal&review_id='+review.id);assert.equal(personal.items.length,1);passed.push('review generates legal personal exercise');
  await page.goto(base+'/#/review?review_id='+review.id+'&ply=1');await page.locator('.review-training-feedback').getByRole('button',{name:'复习个人漏杀',exact:true}).waitFor();
  await page.locator('.review-training-feedback').getByRole('button',{name:'复习个人漏杀',exact:true}).click();
  const dialog=page.getByRole('dialog',{name:'战术练习',exact:true});
  async function solve(){
   while(true){
    await page.waitForFunction(()=>{const b=document.querySelector('.training-puzzle-overlay .feedback');return b&&!b.textContent.includes('正在创建')&&!b.textContent.includes('保存未确认');});
    const u=await page.evaluate(()=>window.__cc.expect());if(!u)break;
    const previous=await page.evaluate(()=>window.__cc.idx());
    await dialog.locator(`[data-sq="${u.slice(0,2)}"]`).click();await dialog.locator(`[data-sq="${u.slice(2,4)}"]`).click();
    await page.waitForFunction(previous=>window.__cc.idx()>previous||document.querySelector('.training-puzzle-overlay .feedback').textContent.includes('保存未确认'),previous,{timeout:10000});
    if((await dialog.locator('.feedback').textContent()).includes('独立完成')||(await dialog.locator('.feedback').textContent()).includes('本次有错误'))break;
   }
  }
  await page.waitForFunction(()=>document.querySelector('.training-puzzle-overlay .feedback').textContent==='');
  await solve();await dialog.getByText('独立完成，已记录耗时并更新复习与计划进度。',{exact:true}).waitFor();await dialog.getByRole('button',{name:'关闭',exact:true}).click();
  assert.equal((await get('/api/training/history')).items[0].correct,1);passed.push('existing board solves personal exercise and records effect');
  await page.goto(base+'/#/training');await page.getByRole('heading',{name:'任务与进度'}).waitFor();
  const inputs=page.locator('.training-form input');await inputs.nth(0).fill('练习一步杀');await inputs.nth(1).fill('1');await inputs.nth(2).fill('2');await inputs.nth(3).fill('mateIn1');await inputs.nth(4).fill('400');await inputs.nth(5).fill('1600');
  await page.route('**/api/training/plan/preview',async route=>{await new Promise(resolve=>setTimeout(resolve,250));await route.continue();});
  await page.getByRole('button',{name:'预览计划',exact:true}).click();
  assert(await inputs.nth(0).isDisabled());assert.equal(await page.getByRole('button',{name:'确认应用计划',exact:true}).count(),0);
  await page.getByRole('button',{name:'确认应用计划',exact:true}).click();await page.unroute('**/api/training/plan/preview');
  await page.waitForFunction(()=>document.querySelector('.training-page').textContent.includes('版本 1'));passed.push('confirmed plan with daily tasks');
  const appliedConfig=(await get('/api/training/plan')).plan.config;assert.equal(appliedConfig.daily_count,1);assert.equal(appliedConfig.days,2);assert.equal(appliedConfig.rating_min,400);
  const taskResponse=page.waitForResponse(r=>r.url().includes('/api/training/recommendations?')&&r.url().includes('rating_min=400'));
  await page.getByRole('button',{name:'练习此任务',exact:true}).click();await taskResponse;
  await page.waitForFunction(()=>document.querySelector('.training-page .quiz-item .idx')?.textContent==='Lichess');
  await page.locator('.training-page .quiz-item').first().getByRole('button',{name:'开始',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('.training-puzzle-overlay .feedback').textContent==='');await solve();
  await page.waitForFunction(()=>document.querySelector('.training-page').textContent.includes('1 / 2 道独立完成'));await dialog.getByRole('button',{name:'关闭',exact:true}).click();
  assert.equal((await get('/api/training/plan')).progress.completed,1);passed.push('task progress updates from verified puzzle result');
  await page.getByRole('button',{name:'再练一次',exact:true}).first().click();await page.waitForFunction(()=>document.querySelector('.training-puzzle-overlay .feedback').textContent==='');
  await dialog.getByRole('button',{name:'提示',exact:true}).click();await dialog.getByText(/提示已记录/).waitFor();await solve();
  await dialog.getByText(/本次有错误或使用提示/).waitFor();await dialog.getByRole('button',{name:'关闭',exact:true}).click();
  const history=await get('/api/training/history');assert(history.items[0].hints>0&&!history.items[0].correct);assert.equal((await get('/api/training/plan')).progress.completed,1);passed.push('hinted repeat logged without inflating plan progress');
  const schedule=await get('/api/training/reviews');assert(schedule.items.some(x=>x.lapses>0&&x.interval_days<1));passed.push('assisted attempt enters short-interval review');
  assert((await get('/api/coach-v1/profile')).training.attempts>=3);passed.push('profile includes updated training evidence');
  await page.locator('.training-diagnostics summary').click();await page.locator('.training-diagnostics pre').waitFor();passed.push('training diagnostics shows evidence and schedule');
  // Simulate the Agent's proposal event; a model must never apply this automatically.
  const candidate=await post('/api/training/plan/preview',{goal:'调整为每天两题',daily_count:2});
  await page.route('**/api/coach-v1/agent',r=>r.fulfill({contentType:'application/x-ndjson',body:[{type:'run',run_id:'mock',conversation_id:'mock-training'},{type:'ui',command:{action:'propose_plan_update',proposal:candidate}},{type:'answer',text:'建议已提出，请确认后应用。'},{type:'done',model:'mock-only'}].map(x=>JSON.stringify(x)).join('\n')+'\n'}));
  await page.locator('.coach-toggle').click();await page.getByLabel('教练问题',{exact:true}).fill('调整训练计划');await page.locator('.coach-sidebar').getByRole('button',{name:'发送',exact:true}).click();
  await page.locator('.coach-sidebar .training-proposal').waitFor();assert.equal((await get('/api/training/plan')).revision,1);
  await page.locator('.coach-sidebar .training-proposal').getByRole('button',{name:'确认应用计划',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('.coach-status').textContent.includes('用户已确认'));assert.equal((await get('/api/training/plan')).revision,2);passed.push('Agent proposal applies only after user confirmation');
  await page.waitForFunction(()=>document.querySelector('.training-page').textContent.includes('版本 2'));
  assert.equal((await get('/api/training/plan')).progress.completed,1);passed.push('plan adjustment preserves compatible earned progress');
  await page.locator('.coach-sidebar header').getByRole('button',{name:'收起',exact:true}).click();await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:path.join(out,'desktop.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.evaluate(()=>scrollTo(0,0));assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));await page.screenshot({path:path.join(out,'mobile.png'),fullPage:true});passed.push('mobile training layout has no horizontal overflow');
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({passed,errors,review_id:review.id,history:history.items.map(s=>({key:s.puzzle_key,status:s.status,correct:s.correct,ms:s.ms}))},null,2));console.log(JSON.stringify({passed,errors},null,2));
 }catch(e){await page.screenshot({path:path.join(out,'failure.png'),fullPage:true});throw e;}finally{await ctx.close();await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
