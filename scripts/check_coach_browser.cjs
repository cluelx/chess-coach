/* Run against an isolated test service. No model request unless --live-agent is explicit. */
const {chromium}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const base=process.env.COACH_TEST_URL||'http://127.0.0.1:8767';
const output=path.resolve('.tmp/coach-browser');fs.mkdirSync(output,{recursive:true});
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.COACH_BROWSER||'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'});
  const context=await browser.newContext({viewport:{width:1600,height:1000}});
  const page=await context.newPage();const errors=[];const results=[];
  page.on('pageerror',error=>errors.push(error.message));page.on('dialog',dialog=>dialog.accept());
  try{
    const seeded=await context.request.post(base+'/api/review',{data:{pgn:'[Event "Integration fixture"]\n[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1"]\n\n1. Kh1 Qxe1+ 2. Kh2 *',color:'white',depth:10},timeout:60000});
    assert(seeded.ok(),await seeded.text());const game=await seeded.json();assert(game.engine.used);
    await page.goto(base+'/#/review?review_id='+game.id+'&ply=1');
    await page.waitForSelector('.coach-pv-line',{timeout:30000});
    assert.equal(await page.locator('.coach-pv-line').count(),2);results.push('default two PVs');
    const before=await page.evaluate(()=>CoachBridge.snapshot());
    await page.locator('.coach-pv-line').nth(1).getByRole('button',{name:'下一步',exact:true}).click();
    const after=await page.evaluate(()=>CoachBridge.snapshot());assert.notEqual(after.fen,before.fen);assert.equal(after.line_role,'recommended_best_response');results.push('PV replay updates main board context');
    await page.keyboard.press('ArrowRight');const keyboard=await page.evaluate(()=>CoachBridge.snapshot());assert.equal(keyboard.line_role,null);results.push('keyboard main-line navigation');
    await page.goto(base+'/#/review?review_id='+game.id+'&ply=1');await page.waitForSelector('.coach-pv-line');
    await page.getByRole('button',{name:'Decode 这个转折点',exact:true}).click();
    await page.waitForSelector('.coach-key-node',{timeout:90000});
    const nodeCount=await page.locator('.coach-pv-key-nodes .coach-key-node').count();assert(nodeCount<=6);
    await page.locator('.coach-pv-key-nodes .coach-key-node').first().click();results.push('Decode key concept/event jump');
    const materialNode=page.locator('.coach-pv-key-nodes .coach-key-node').filter({hasText:'至少多一个兵'}).first();
    await materialNode.click();await page.waitForSelector('.board-wrap .sq.mark');assert(await page.locator('.board-wrap .sq.mark').count()>0);results.push('concept static witnesses highlighted on board');
    await page.locator('.coach-developer summary').first().click();await page.waitForSelector('.coach-developer pre');
    assert((await page.locator('.coach-developer pre').first().textContent()).includes('raw_engine'));results.push('developer raw retained');
    // Test the exact sidebar receive/apply path without spending model credits.
    const standard=await (await context.request.get(base+`/api/coach-v1/reviews/${game.id}/decisions/1`)).json();
    let mockedRevision;
    await page.route('**/api/coach-v1/agent',async route=>{
      const body=route.request().postDataJSON();mockedRevision=body.context.revision;
      const line=standard.lines.find(l=>l.role==='recommended_best_response');
      const events=[{type:'run',run_id:'mock-run',conversation_id:'mock-conversation'},
        {type:'ui',command:{action:'select_pv',revision:mockedRevision,review_id:game.id,decision_ply:1,role:line.role,line,ply:1}},
        {type:'answer',text:'本地模拟回答，推荐着已定位。'},{type:'done',model:'mock-only'}];
      await route.fulfill({contentType:'application/x-ndjson',body:events.map(x=>JSON.stringify(x)).join('\n')+'\n'});
    });
    await page.locator('.coach-toggle').click();await page.getByLabel('教练问题',{exact:true}).fill('显示推荐路线');
    await page.locator('.coach-sidebar').getByRole('button',{name:'发送',exact:true}).click();
    await page.waitForFunction(()=>document.querySelector('.coach-status').textContent.includes('回答完成'));
    assert.equal((await page.evaluate(()=>CoachBridge.snapshot())).line_role,'recommended_best_response');results.push('sidebar controlled UI command');
    const stale=await page.evaluate(revision=>{try{CoachBridge.apply({action:'jump_ply',review_id:1,ply:1},revision);return false;}catch{return true;}},mockedRevision);assert(stale);results.push('stale context rejected');
    await page.unroute('**/api/coach-v1/agent');
    await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:path.join(output,'review-desktop.png'),fullPage:true});
    await page.getByRole('link',{name:'画像与记忆',exact:true}).click();await page.waitForSelector('.profile-grid .card');assert.equal(await page.locator('.profile-grid .card').count(),6);
    await page.getByPlaceholder('明确填写希望教练记住的内容；聊天不会自动写入长期记忆。').fill('优先学习车兵残局');
    await page.getByRole('button',{name:'确认保存记忆',exact:true}).click();await page.waitForSelector('.profile-memory');
    assert((await page.locator('.profile-memory').textContent()).includes('优先学习车兵残局'));
    await page.locator('.profile-memory').getByRole('button',{name:'删除',exact:true}).click();await page.waitForFunction(()=>document.querySelectorAll('.profile-memory').length===0);results.push('profile six metrics and confirmed memory CRUD');
    assert(await page.locator('.coach-sidebar').isVisible());results.push('sidebar persists across routes');
    await page.screenshot({path:path.join(output,'profile-desktop.png'),fullPage:true});
    await page.setViewportSize({width:390,height:844});await page.locator('.coach-sidebar header').getByRole('button',{name:'收起',exact:true}).click();
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));results.push('mobile profile without horizontal overflow');
    assert(await page.evaluate(()=>document.querySelector('.brand-text').getBoundingClientRect().height<40));results.push('mobile navigation labels remain horizontal');
    await page.evaluate(()=>scrollTo(0,0));
    await page.screenshot({path:path.join(output,'profile-mobile.png'),fullPage:true});
    await page.goto(base+'/#/review?review_id='+game.id+'&ply=1');await page.waitForSelector('.coach-pv-line');
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));results.push('mobile review without horizontal overflow');
    if(process.argv.includes('--live-agent')){
      await page.setViewportSize({width:1600,height:1000});await page.goto(base+'/#/review?review_id='+game.id+'&ply=1');await page.waitForSelector('.coach-pv-line');
      await page.locator('.coach-toggle').click();await page.getByRole('button',{name:'新建对话',exact:true}).click();
      await page.getByLabel('教练问题',{exact:true}).fill('请先读取当前局面，用Stockfish分析当前局面，再查询第1半步复盘对比。简要解释实战着和推荐着的差异并注明证据；最后用受控UI工具切换到第1半步的推荐PV并定位该PV的第1半步。只使用本地工具。');
      const start=Date.now();await page.locator('.coach-sidebar').getByRole('button',{name:'发送',exact:true}).click();
      await page.waitForFunction(()=>document.querySelector('.coach-sidebar button.btn.primary').disabled===false,{},{timeout:130000});
      const text=await page.locator('.coach-sidebar .coach-messages').textContent();const trace=await page.locator('.coach-diagnostics pre').textContent();const status=await page.locator('.coach-status').textContent();
      fs.writeFileSync(path.join(output,'live-agent.json'),JSON.stringify({elapsed_ms:Date.now()-start,text,trace,status,context:await page.evaluate(()=>CoachBridge.snapshot())},null,2));
      assert(status.includes('回答完成'),status);assert(trace.includes('analyze_position'));assert(trace.includes('get_review_comparison'));assert(trace.includes('UI 已应用'));
      assert.equal((await page.evaluate(()=>CoachBridge.snapshot())).line_role,'recommended_best_response');results.push('LIVE DeepSeek Flash: tool analysis, comparison, answer and controlled UI');
      await page.screenshot({path:path.join(output,'live-agent.png'),fullPage:true});
    }
    assert.deepEqual(errors,[]);fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({passed:results,errors},null,2));console.log(JSON.stringify({passed:results,errors},null,2));
  }finally{await context.close();await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
