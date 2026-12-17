/* Tests only the temporary seeded profile created by fixture.cjs. No platform or model traffic. */
const {suite,assert,delay}=require('./suite.cjs');
suite('profile',async({s,p,pass,capture,metrics,observe,native})=>{
 const btn=(name,host=p)=>host.getByRole('button',{name,exact:true}).first();
 const label=name=>p.getByLabel(name,{exact:true}).first();
 let ok=true;
 const changed='先看将军，再看吃子和威胁。';
 p.on('dialog',d=>ok?d.accept(d.type()==='prompt'?changed:undefined):d.dismiss());
 if(native)await s.electron.evaluate(({dialog})=>{dialog.showMessageBoxSync=()=>0});
 await s.route('settings','.engine-options');
 if(native){
   assert.equal(await label('CodeBuddy 登录地区').inputValue(),'cn');
   assert.equal(await p.locator('.preferences input[type=password]').count(),0);
   const status=await s.call('/api/desktop/codebuddy/status');metrics.sdk={ready:status.ready,region:status.region,default:status.selection};assert.equal(status.region,'cn');
   assert.ok((await p.locator('.preferences').innerText()).includes(status.ready?'当前 SDK 文件夹':'如果下载安装，将保存到'));
   await btn('重新检测本机 SDK').click();await observe('rescan button',()=>btn('重新检测本机 SDK').isEnabled());
   pass('桌面只显示 SDK 国内默认、实际本机状态、文件夹提示与复检，无外部授权');
 }else{
   const provider=p.locator('.preferences label').filter({hasText:'接入方式'}).locator('select');
   const original=await provider.inputValue();await provider.selectOption('api');assert.ok(await p.locator('.preferences input[type=password]').first().isVisible());
   await provider.selectOption('codebuddy');assert.ok(await p.locator('.preferences fieldset').filter({hasText:'CodeBuddy CLI'}).isVisible());
   await provider.selectOption(original);pass('浏览器 CodeBuddy 和自配 API 字段切换，不填密钥、不发测试请求');
 }
 await label('初始复盘深度').fill('10');await label('实时目标深度').fill('11');await btn('保存引擎设置').click();
 await observe('saved',async()=>(await s.call('/api/analysis-board/settings')).review_depth===10);
 assert.equal((await s.call('/api/analysis-board/settings')).realtime_depth,11);
 await label('棋谱平台').selectOption('other');await label('平台用户名').fill('QA-Academy-7');await btn('添加用户名').click();
 const name=p.locator('.settings-section').getByText('QA-Academy-7',{exact:true});
 await name.waitFor();await btn('删除',name.locator('..')).click();await name.waitFor({state:'hidden'});
 assert.equal((await s.call('/api/settings/identities')).items.length,0);pass('引擎配置生效，新增与删除临时平台别名');
 await s.route('profile','.profile-measure');
 const profile=()=>s.call('/api/coach-v1/profile'),typed=label('记忆内容'),saved=p.locator('.profile-memory');
 assert.equal(await p.locator('.profile-measure').count(),6);
 await label('长期记忆类型').selectOption('goal');await typed.fill('提高残局水平，注意闷杀。');
 if(!native){ok=false;await btn('确认保存记忆').click();assert.equal((await profile()).memories.length,0);ok=true;}
 await btn('确认保存记忆').evaluate(el=>{el.click();el.click()});await saved.waitFor();assert.equal((await profile()).memories.length,1);
 await btn('修改',saved).click();
 if(native){
   const d=p.getByRole('dialog',{name:'修改长期记忆'});await d.waitFor();
   assert.ok(await d.locator('textarea').evaluate(t=>document.activeElement===t));await p.keyboard.press('Escape');await d.waitFor({state:'hidden'});
   assert.notEqual((await profile()).memories[0].text,changed);await btn('修改',saved).click();
   await d.locator('textarea').fill(changed);await capture('edit-memory');await btn('确认',d).click();
 }
 await saved.getByText(changed).waitFor();assert.equal((await profile()).memories[0].text,changed);
 await p.locator('.profile-grid summary').first().click();await capture('memory');await btn('删除',saved).click();
 await saved.waitFor({state:'hidden'});assert.equal((await profile()).memories.length,0);
 pass('六维证据与置信度、确认记忆、重复点击保护、修改和删除');
 const pgna='[Event "测试一"]\n[White "校内白方"]\n[Black "校内黑方"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *';
 const pgnb='[Event "测试二"]\n[White "学生甲"]\n[Black "学生乙"]\n[Result "*"]\n\n1. d4 d5 2. c4 e6 3. Nc3 Nf6 *';
 const file=content=>({name:'学习记录.pgn',mimeType:'application/x-chess-pgn',buffer:Buffer.from(content,'utf8')});
 const submit=btn('确认导入'),preview=btn('预览 PGN'),draft=label('多盘 PGN'),history=p.locator('.profile-history');
 const notes='未提交的草稿不应在刷新后丢失';await typed.fill(notes);await draft.fill(pgna);
 if(!native){
   let release;const gate=new Promise(res=>release=res);
   const endpoint='**/api/coach-v1/history/preview';
   await p.route(endpoint,async r=>{await gate;await r.continue()});
   const old=p.waitForResponse(r=>r.url().endsWith('/history/preview'));
   await preview.click();await draft.fill(pgnb);release();await old;await p.unroute(endpoint);
   await delay(230);assert.ok(await submit.isDisabled());await draft.fill(pgna);
 }
 await preview.click();await observe('preview',()=>submit.isEnabled());
 await label('批量 PGN 文件').setInputFiles(file(pgnb));await observe('file chosen',async()=>(await draft.inputValue()).includes('测试二'));
 assert.ok(await submit.isDisabled());await preview.click();await observe('preview of new file',()=>submit.isEnabled());
 await label('批量导入执子方').selectOption('black');assert.ok(await submit.isDisabled());await preview.click();await observe('black',()=>submit.isEnabled());
 await capture('preview');await submit.evaluate(el=>{el.click();el.click()});await btn('分析此盘',history).waitFor();
 assert.equal((await profile()).games.length,1);assert.equal(await typed.inputValue(),notes);
 assert.equal(s.requests.filter(([method,path])=>method==='POST'&&path.endsWith('/history/import')).length,1);
 await preview.click();await p.locator('.history-preview').getByText(/可新增 0 盘 · 重复 1/).waitFor();assert.ok(await submit.isDisabled());
 pass('批量 PGN：旧响应、替换文件、变更执子方均使旧确认失效；去重和防双提交');
 await label('棋谱来源').selectOption('local');await label('上传单局或多局 PGN').setInputFiles(file(pgna));await btn('一键导入').click();
 await p.locator('.game-import select[aria-label^="逐盘执子"]').first().selectOption('white');
 // Preserve the real backend payload; delay just the first UI refresh so its obsolete
 // one-game DOM is still visible when the learner asks to analyse the entire batch.
 await p.evaluate(()=>{const original=window.fetch;let release;const hold=new Promise(r=>{release=r});window.__profileDelay={seen:false,release:()=>{release();window.fetch=original}};window.fetch=async(...args)=>{const response=await original.apply(window,args);if(new URL(response.url).pathname==='/api/coach-v1/profile'&&!window.__profileDelay.seen){window.__profileDelay.seen=true;await hold}return response}});try{
  await btn('按选择导入').click();await p.locator('.game-import').getByText(/新增 1 局/).waitFor();await p.waitForFunction(()=>window.__profileDelay.seen,null,{timeout:10000});
  assert.equal(await history.getByRole('button',{name:'分析此盘',exact:true}).count(),1);
  const posted=p.waitForRequest(r=>new URL(r.url()).pathname==='/api/coach-v1/history/analyse'&&r.method()==='POST',{timeout:15000});
  await btn('分析未分析棋局').click();const body=(await posted).postDataJSON();assert.equal(new Set(body.game_ids).size,2);metrics.freshBatch=2;
 }finally{await p.evaluate(()=>window.__profileDelay.release())}
 await p.locator('.profile-jobs').getByText(/history_analysis/).first().waitFor();
 const complete=await observe('Stockfish batch',async()=>{const jobs=await s.call('/api/coach-v1/jobs');return jobs.items.find(x=>x.kind==='history_analysis'&&x.status==='completed')},90000,800);
 metrics.batch=complete.status;const rich=await profile();metrics.games=rich.games.map(g=>[g.headers.Event,g.analysed,g.analysis_depth]);
 assert.ok(rich.games.every(g=>g.analysed));await btn('按当前设置重新分析',history).waitFor({timeout:15000});
 assert.equal(await typed.inputValue(),notes);assert.equal(rich.memories.length,0);
 await p.locator('#theme-toggle').click();await btn('检索历史局面').click();await observe('filtered',async()=>(await p.locator('.profile-search [role=status]').innerText()).length>0);
 await capture('analysed');await label('检索关键词').fill('unknown-qa-keyword');await label('棋局阶段').selectOption('endgame');await btn('检索历史局面').click();
 await p.locator('.profile-search').getByText(/没有找到/).waitFor();
 await btn('分析棋盘',history).click();await p.locator('.analysis-board-layout').waitFor();await btn('返回打开位置').click();await p.locator('.profile-page').waitFor();
 pass('逐盘确认颜色、本地导入、真实批量 Stockfish、任务轮询不覆盖草稿、检索与返回');
});
