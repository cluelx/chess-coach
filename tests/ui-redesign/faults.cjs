/* Deliberate response failures (HTTP / offline / renderer timeout), local parser rejection,
 * and real offline FENShot. All data is disposable. No user AI call, upload, or external auth. */
const {suite,assert,delay,fs,temp,path}=require('./suite.cjs');
suite('faults',async({s,p,pass,capture,metrics,observe,native})=>{
 const btn=(name,host=p)=>host.getByRole('button',{name,exact:true}).first();
 const label=name=>p.getByLabel(name,{exact:true}).first(),open='**/api/openings';
 const failed=(code,msg)=>(r=>r.fulfill({status:code,json:{detail:msg}}));
 if(!native){
    const q=p.context();await p.route(open,failed(503,'测试：开局目录暂不可用。'));
    await s.route('openings','.failure');await p.locator('.failure summary').click();assert.match(await p.locator('.failure').innerText(),/测试：开局目录/);await capture('read-error');
    await p.unroute(open);await btn('重新加载').click();await p.locator('.opening-shelf').waitFor();
    await s.route('home');await q.setOffline(true);
    try{await s.route('openings','.failure');await p.locator('.failure').getByText(/当前网络已断开/).waitFor();await capture('offline')}
    finally{await q.setOffline(false)}
    await btn('重新加载').click();await p.locator('.opening-shelf').waitFor();
    await s.route('home');await p.route(open,async r=>{await delay(650);await r.continue().catch(()=>{})});
    // Only shorten the browser timer for this test; production uses 15 s.
    await p.evaluate(()=>{window.nativeTimeout=AbortSignal.timeout;AbortSignal.timeout=ms=>ms===15000?window.nativeTimeout.call(AbortSignal,120):window.nativeTimeout.call(AbortSignal,ms)});
    await s.route('openings','.failure');assert.match(await p.locator('.failure').innerText(),/响应超时/);await capture('timeout');
    await p.unroute(open);await p.evaluate(()=>AbortSignal.timeout=window.nativeTimeout);await btn('重新加载').click();await p.locator('.opening-shelf').waitFor();
    pass('模拟 HTTP 503、浏览器离线和本地读取超时都可重试恢复');
    await s.route('home');const pending='**/api/openings';
    let done;const gate=new Promise(res=>done=res);
    await p.route(pending,async r=>{await gate;await r.continue()});
    await s.route('openings','.opening-book [role=status]');await capture('loading');await s.route('training','.training-page');
    done();await delay(450);await p.unroute(pending);assert.equal(await p.locator('.opening-shelf').count(),0);assert.equal(await p.locator('.training-page').count(),1);
    pass('慢请求未污染新路由，旧请求完成后不抢页面');
 }
 await p.route('**/api/analysis-board/realtime/start',failed(503,'测试：引擎离线。'));
 await s.route('analysis','.analysis-form');await btn('从初始局面开始').click();await btn('启动引擎').click();await p.getByText(/引擎暂不可用/).first().waitFor();
 await capture('engine-down');await p.unroute('**/api/analysis-board/realtime/start');await label('实时目标深度').fill('7');await btn('继续').click();
 await p.locator('.analysis-eval-text[data-fen]').waitFor({timeout:30000});await btn('停止').click();pass('模拟引擎不可用后真实启动 Stockfish，恢复评分与推荐');
 await s.route('agent','.coach-full');
 let guarded=0;
 await p.route('**/api/coach-v1/agent',r=>{guarded++;return r.fulfill({status:503,json:{detail:'测试：AI 未配置。'}})});
 const input=label('教练问题'),question='请分析这个局面。';await input.fill(question);
 if(native&&await btn('前往设置').isVisible()){
    await btn('发送').click();assert.equal(guarded,0);assert.match(await p.locator('.coach-status').innerText(),/获取 CodeBuddy/);
 }else{
    await p.locator('.coach-scope').selectOption('local');await btn('发送').click();await p.locator('.coach-status').getByText(/测试：AI 未配置/).waitFor();assert.equal(guarded,1);
 }
 await capture('missing-provider');assert.equal(await input.inputValue(),question);pass('AI 不可用时不丢失输入、不发模型请求');
 const file=p.locator('.coach-composer input[type=file]'),fen=label('核对并编辑 FEN');
 await file.setInputFiles(path.join(temp,'media-input','stage-0.png'));await fen.waitFor({timeout:45000});
 metrics.placement=(await fen.inputValue()).split(' ')[0];assert.equal(metrics.placement,'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR');
 await capture('recognise');await fen.fill('not-a-fen');await btn('校验并打开棋盘').click();await observe('rejected',async()=>s.requests.some(([,path,c])=>path.endsWith('/learning/position')&&c>=400));
 assert.ok(await fen.isVisible());await fen.fill(metrics.placement+' w KQkq - 0 1');await btn('校验并打开棋盘').click();
 await p.locator('.analysis-board-layout').waitFor();assert.equal((await p.evaluate(()=>CoachBridge.snapshot().fen)).split(' ')[0],metrics.placement);
 pass('本机 FENShot 识别自制样片初始局面，非法 FEN 拦截，手动校验后进分析');
 await s.route('video','.local-source:not([hidden])');
 const bad=path.join(s.folder,'损坏的本地样片.mp4');fs.writeFileSync(bad,'QA fixture: intentionally not valid media.');
 if(native)await s.electron.evaluate(({dialog},file)=>{dialog.showOpenDialog=async()=>({canceled:false,filePaths:[file]})},bad);
 await btn('选择视频并转成 PGN').click();
 if(!native){
    const d=p.getByRole('dialog',{name:'选择本地视频'});await d.getByLabel('本地视频').setInputFiles(bad);await btn('开始',d).click();
 }
 const state=p.locator('.desktop-media>p[role=status]'),row=p.locator('.learning-job[data-state=failed]');
 await observe('invalid video',async()=>await row.count()||/未能完成|失败/.test(await state.innerText()),90000,500);
 metrics.rejection=await row.count()?'worker failed':'input refused';
 const shown=await row.count()?await row.first().textContent():await state.innerText();
 assert.doesNotMatch(shown,/Users[\\\/]?cluel|cc-private-academy|\.tmp\\|AppData/i);
 if(metrics.rejection==='worker failed')assert.match(shown,/视频无法解码|未能处理|视频文件|无效视频/);
 assert.doesNotMatch(shown,/cookie|[?&]token=|Bearer |\w:[\\\/]Users/i);
 if(await row.count())await row.first().scrollIntoViewIfNeeded();
 await capture('bad-video');pass('损坏的本地 MP4：真实拒绝并正确呈现失败，没有使用在线地址');
},{seed:false});
