/* One uninterrupted practice → analysis → dialogue → return → extended-use journey.
 * 66 real, deterministic PGNs; 116 disposable conversations written by the normal APIs.
 * The project's synthetic SDK launcher is used for the sole dialogue. Not a real model test. */
const {suite,assert,delay,replica,fs,path,native}=require('./suite.cjs');
assert.ok(!native);const src=replica('session');
assert.match(fs.readFileSync(path.join(src,'scripts','phase5_test_server.py'),'utf8'),/sdk\.query=fake_query/);
suite('session',async({s,p,pass,capture,observe,metrics})=>{
 const btn=(name,host=p)=>host.getByRole('button',{name,exact:true}).first(),label=name=>p.getByLabel(name,{exact:true}).first();
 const level=p.locator('.desk-level'),question=label('教练问题'),sid=p.locator('.coach-sessions'),conversation=()=>p.evaluate(()=>sessionStorage.getItem('personal-coach-conversation'));
 p.on('dialog',d=>d.accept());
 const api='/api/coach-v1/conversations';
 const earlier=await s.call(api,{});await s.call(api+'/'+earlier.id,{title:'最早的一节课 · ' + '沿着底线将军，先找王的去路。'.repeat(5)},'PATCH');
 for(let i=1;i<116;i++){
   const v=await s.call(api,{});if(i===115)await s.call(api+'/'+v.id,{title:'回看最近的棋局和资料。'.repeat(9)},'PATCH');
 }
 const pgn=await p.evaluate(()=>{
   const lines=[];
   for(const w of ['e4','d4','c4','Nf3','g3','b3'])for(const b of ['e5','e6','c5','d5','c6','d6','Nf6','Nc6','b6','a6','g6']){
    const game=new Chess();game.header('Event','本地课堂 · 第 '+(lines.length+1)+' 局','White','学生甲','Black','学生乙','Result','*');
    for(const m of [w,b])if(!game.move(m))throw Error('Invalid fixture '+m);
    for(let i=0;i<6;i++){const choices=game.moves();game.move(choices[(i*5+4)%choices.length])}
    lines.push(game.pgn());
   }
   return lines.join('\n\n');
 });
 const imported=await s.call('/api/coach-v1/history/import',{pgn,player:'white',confirmed:true});metrics.games=imported.imported;assert.equal(imported.imported,66);
 await p.reload();await p.locator('.desk-levels summary').click();await level.nth(1).click();
 // The POST can finish before the home view has replaced its now-disabled controls.
 const deskReady=async index=>{
   const visibleState=await p.locator('.desk-levels').evaluateAll(boxes=>{
    const pane=boxes[0];if(!pane||pane.open)return -1;
    const buttons=Array.from(pane.querySelectorAll('button.desk-level'));
    if(buttons.some(b=>b.disabled))return -1;
    return buttons.findIndex(x=>x.getAttribute('aria-pressed')==='true');
   });
   return visibleState===index;
 };
 await observe('level 2',async()=>(await s.call('/api/bootstrap')).learner.level===2);
 await observe('new level 2 desk rendered',()=>deskReady(1));
 await p.locator('.desk-levels summary').click();await level.first().click();await observe('level 1',async()=>(await s.call('/api/bootstrap')).learner.level===1);
 await observe('new level 1 desk rendered',()=>deskReady(0));
 const toast=p.locator('#toast');
 await toast.waitFor({state:'attached'});
 await observe('active level feedback',()=>toast.evaluate(t=>t.classList.contains('show')&&getComputedStyle(t).opacity==='1'));
 assert.equal(await toast.evaluate(t=>getComputedStyle(t).transitionProperty.split(',').some(x=>['opacity','all'].includes(x.trim()))),false);
 await capture('level-feedback');
 const start=p.locator('.desk-start');await observe('recommended',()=>start.isEnabled());
 const next=btn('下一道推荐');if(await next.isEnabled()){const first=await p.locator('.desk-caption').innerText();await next.click();assert.notEqual(await p.locator('.desk-caption').innerText(),first);await btn('上一道推荐').click()}
 await start.click();const d=p.getByRole('dialog',{name:'战术练习'});await d.waitFor();await observe('puzzle',()=>btn('提示',d).isEnabled());
 let count=0;
 while(!await d.locator('.exercise-answer').isVisible()&&count++<12){
   const u=await p.evaluate(()=>__cc.expect());assert.ok(u);
   const response=p.waitForResponse(r=>r.url().endsWith('/move'));
   for(const sq of [u.slice(0,2),u.slice(2,4)])await d.locator('[data-sq="'+sq+'"]').click();
   if(u[4])await d.locator('.promo button').nth('qrbn'.indexOf(u[4])).click();
   if((await(await response).json()).status!=='active')break;
   await observe('ready',()=>btn('提示',d).isEnabled());
 }
 await d.getByText(/独立完成，已记录/).waitFor();await btn('关闭',d).click();
 await s.route('profile','.profile-history');await observe('66 games',async()=>await p.locator('.profile-history').getByText(/尚未分析/).count()>=66);
 const last=p.locator('.profile-history').getByRole('button',{name:'分析棋盘',exact:true}).last();await last.scrollIntoViewIfNeeded();await capture('large-history');await last.click();
 await p.locator('.analysis-board-layout').waitFor();await btn('前进').click();
 const actual=await p.evaluate(()=>CoachBridge.snapshot().fen);
 pass('同一档案：切换两档、首页选题并解答、导入 66 局、从历史进入分析');
 await s.route('agent','.coach-full');const latest=await s.call(api+'?limit=100');metrics.conversations=latest.total;assert.equal(latest.total,116);
 await sid.selectOption('__older__');await observe('loaded',async()=>await sid.locator('option').count()===117);
 await sid.selectOption(earlier.id);assert.equal(await conversation(),earlier.id);
 const preserved=await p.evaluate(()=>JSON.parse(sessionStorage.getItem('coach-page-context')||'{}').fen);
 assert.equal(preserved,actual);await capture('long-conversation-title');
 await p.locator('.coach-scope').selectOption('local');await question.fill('慢速查询当前局面的开局思路');
 const request=p.waitForRequest(r=>r.method()==='POST'&&r.url().endsWith('/agent'));
 await question.press('Enter');const submitted=(await request).postDataJSON();assert.equal(submitted.context.fen,actual);
 await s.route('training','.training-page');await s.route('home','.study-home');await s.route('agent','.coach-full');
 await observe('saved reply',async()=>await p.locator('.coach-msg.assistant').getByRole('button',{name:'收藏回答'}).count()===1,25000);
 assert.equal(await conversation(),earlier.id);
 await p.reload();await p.locator('.coach-msg.assistant').getByText(/合成浏览器验收回答/).first().waitFor();
 assert.equal(await sid.inputValue(),earlier.id);
 await p.locator('#theme-toggle').click();await capture('continue');pass('116 个历史对话，第二页首课、长标题；带入真实 FEN，慢速回复中切页后重开，回复和会话正确恢复');
 const client=await p.context().newCDPSession(p);await client.send('Performance.enable');
 const samples=metrics.samples=[];const begin=Date.now();
 const snapshot=async round=>{await delay(650);await client.send('HeapProfiler.collectGarbage');const r=await client.send('Performance.getMetrics');const m=Object.fromEntries(r.metrics.filter(x=>['Nodes','JSHeapUsedSize','JSEventListeners','Documents'].includes(x.name)).map(x=>[x.name,x.value]));
    samples.push({round,...m,ms:Date.now()-begin,requests:s.requests.length});
    assert.equal(await p.locator('.coach-sidebar').count(),1);assert.equal(await p.locator('main#app').count(),1);};
 const routes=['training','openings','library','settings','video','first-game','favorites','home','profile','analysis','agent'];
 const minutes=Number(process.env.ACADEMY_SOAK_MINUTES||4);
 assert.ok(minutes>0&&minutes<=60);
 let round=0;
 do{
    round++;
    for(const route of routes){
      await s.route(route,route==='library'?'.puzzle-row':'',round===1?140:450);
      if(route==='library')assert.ok(await p.locator('.puzzle-row').count()>0);
    }
    const grip=p.locator('.studio-grip');await grip.focus();await p.keyboard.press('ArrowLeft');await p.keyboard.press('ArrowRight');
    await p.locator('#nav-toggle').click();await p.locator('#theme-toggle').click();
    if(round===1||round%4===0){await snapshot(round);console.log('soak',round,Date.now()-begin);}
 }while(Date.now()-begin<60000*minutes);
 await snapshot(round);metrics.rounds=round;metrics.routeChanges=round*routes.length;metrics.soakMs=Date.now()-begin;
 assert.ok(samples.at(-1).JSEventListeners-samples[1].JSEventListeners<40);
 assert.ok(samples.at(-1).JSHeapUsedSize-samples[1].JSHeapUsedSize<5*1024*1024);
 assert.equal(s.requests.filter(([method,path])=>method==='POST'&&path.endsWith('/coach-v1/agent')).length,1);
 assert.equal(await sid.inputValue(),earlier.id);assert.equal((await s.call(api+'/'+earlier.id)).total,2);
 pass('持续切页、换主题、导航收起、分隔线键盘操作；仅一次 Agent 提交，不累积监听器或明显保留堆');
},{sourceRoot:src,synthetic:true});
