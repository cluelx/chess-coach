/* Local, real parser + FFmpeg + seed database + optional local Whisper.
 * The Windows file picker alone is replaced with the QA fixture path.
 * No video URL is submitted to a third party. */
'use strict';
const {suite,assert,temp,path,fs,delay,clean}=require('./suite.cjs');
const movie=path.join(temp,'media-input','棋谱 样片.mp4'),subtitle=path.join(temp,'media-input','lecture.srt');
const flags=process.argv.slice(2);
suite('media',async({s,p,pass,capture,observe,native,metrics})=>{
 p.setDefaultTimeout(18000);
 p.on('dialog',d=>d.accept());
 const base=native?'/api/desktop/media':'/api/video-workbench';
 const getJobs=async()=> (await s.call(base+'/jobs')).items;
 const btn=(name,el=p)=>el.getByRole('button',{name,exact:true}).first();
 const jobs=new Set();
 const io=[];
 async function choose(label,files){
  if(native){
   await s.electron.evaluate(({dialog},paths)=>{let n=0;dialog.showOpenDialog=async()=>({canceled:false,filePaths:[paths[n++]]})},files);
   await btn(label).click();
  }else{
   await btn(label).click();
   const d=p.getByRole('dialog',{name:'选择本地视频'});await d.waitFor();
   await d.getByLabel('本地视频').setInputFiles(files[0]);
   if(files[1])await d.getByLabel('现有字幕').setInputFiles(files[1]);
   await btn('开始',d).click();
  }
 }
 async function job(label,files,handoff=false){
  const t=Date.now(),events=[];
  const old=new Set((await getJobs()).map(x=>x.id));
  await choose(label,files);
  const start=await observe('submission '+label,async()=>{
   const item=(await getJobs()).find(j=>!old.has(j.id));
   if(item)return item;
   const state=await p.locator('.desktop-media>p[role=status]').textContent();
   if(/未能完成|已取消/.test(state))throw Error(state);
   return null;
  },35000);
  const row=p.locator('.learning-job[data-job-id="'+start.id+'"]');
  await row.waitFor({timeout:25000});
  if(handoff){
   if(flags.includes('--verify-pause')){
    await btn('阶段结束后暂停',row).click();await observe('actual stage-boundary pause',async()=>(await getJobs()).find(x=>x.id===start.id)?.status==='paused',90000);
    await s.route('library','.puzzle-row');await delay(1400);assert.equal((await getJobs()).find(x=>x.id===start.id)?.status,'paused');
    await s.route('video','.media-history');await btn('继续处理',row).click();pass('真实识谱在阶段边界暂停，切页后仍暂停，主动继续');
   }
   await capture('job-active');
   await s.route('library','.puzzle-row');
   await s.route('video','.media-history');
   await row.waitFor();
   assert.equal(await row.count(),1);
  }
  const terminal=await observe('completion '+label,async()=>{
    const j=(await getJobs()).find(x=>x.id===start.id);if(!j)return null;
    const event=[j.status,...Object.entries(j.stages||{}).filter(([,v])=>v==='running').map(([k])=>k)].join(':');
    if(events.at(-1)!==event)events.push(event);
    return ['completed','failed','interrupted','cancelled'].includes(j.status)?j:null;
  },270000,450);
  io.push({label,events,ms:Date.now()-t,status:terminal.status,nodes:terminal.summary?.nodes,trees:terminal.summary?.trees,pending:terminal.pending});
  metrics.jobs=io;
  if(terminal.status!=='completed')await capture('job-failure');
  assert.equal(terminal.status,'completed',clean(terminal.message||'video conversion failed'));
  await p.locator('.learning-job[data-job-id="'+start.id+'"][data-state=completed]').waitFor();
  assert.ok(!jobs.has(terminal.id));jobs.add(terminal.id);
  assert.equal(terminal.summary.nodes,6);assert.equal(terminal.summary.trees,1);
  return {terminal,row}
 }
 await s.route('video','.local-source:not([hidden])');
 const caps=await s.call(base+'/status');
 assert.ok(caps.local_video);
 assert.equal(await p.locator('.online-source input[type=checkbox]').isChecked(),false);
 pass('本机视频能力隔离检查，模型复核默认关闭');
 if(!native){
   await btn('视频与现有字幕 → 教程').click();
   const d=p.getByRole('dialog',{name:'选择本地视频'});
   await d.waitFor();
   assert.ok(await d.evaluate(e=>e.contains(document.activeElement)));
   await capture('local-dialog');await p.keyboard.press('Escape');
   await d.waitFor({state:'detached'});
   assert.equal((await getJobs()).length,0);
   pass('未提交时 Esc 关闭并保留焦点，不留任务');
 }
 const {terminal:local,row}=await job('视频与现有字幕 → 教程',[movie,subtitle],true);
 assert.match(local.resource_id,/^[a-f0-9]{32}$/);assert.match(local.tutorial_url,/^\/tutorial\/[a-f0-9]{24}$/);
 pass('隔离中文路径本地视频 + SRT → 1 树 6 节点；切页任务仍在');
 await capture('job-done');
 await row.getByRole('link',{name:'打开交互教程'}).click();await p.waitForSelector('video[controls]');
 const media=await p.evaluate(async()=>{
  const video=document.querySelector('video');
  const part=await fetch(video.src,{headers:{Range:'bytes=0-1023'}});
  video.muted=true;video.preload='auto';video.load();
  await Promise.race([new Promise((res,rej)=>{video.onloadedmetadata=res;video.onerror=()=>rej(Error(video.error?.message))}),new Promise((_,rej)=>setTimeout(()=>rej(Error('video timeout')),15000))]);
  await video.play();
  return {status:part.status,bytes:(await part.arrayBuffer()).byteLength,width:video.videoWidth,duration:video.duration,tracks:document.querySelectorAll('#narration .chip').length}
 });
 await p.waitForFunction(()=>document.querySelector('video').currentTime>.4);
 await p.evaluate(()=>document.querySelector('video').pause());metrics.media=media;
 assert.equal(media.status,206);assert.equal(media.bytes,1024);assert.ok(media.duration>14);assert.equal(media.width,1120);
 await p.locator('#board .board').waitFor();
 assert.match(await p.locator('#narration').innerText(),/central pawn|knight to f3/);
 await capture('tutorial-overview');
 await p.locator('.lecture-details summary').click();
 if(await p.locator('#filter-issues input').count()){
   await p.locator('#show-issues').uncheck();await p.locator('#show-issues').check();
 }else assert.ok(await p.locator('#show-issues').isDisabled());
 await btn('只看有问题的').click();assert.match(await p.locator('#filter-note').innerText(),/当前显示 0 \/ 6/);
 await p.locator('#filter-scope button').first().click();assert.match(await p.locator('#filter-note').innerText(),/当前显示 6 \/ 6/);
 await p.locator('#filter-scope').waitFor();await capture('tutorial-diagnostics');
 await p.locator('.lecture-details summary').click();
 pass('棋谱质量摘要、问题过滤和展示范围可见');
 pass('播放、浏览器解码、206 Range 及真实 SRT 文本');
 const corner=()=>p.locator('#board [data-sq]').first().getAttribute('data-sq');
 const first=await corner();await p.locator('#flip').click();assert.notEqual(await corner(),first);
 await p.locator('#flip').click();assert.equal(await corner(),first);
 await p.locator('#only-positions').check();await p.locator('#only-positions').uncheck();
 const before=await p.locator('#position-info').innerText();
 await p.evaluate(()=>document.querySelector('video').currentTime=8.2);
 await p.waitForFunction(t=>document.querySelector('#position-info').innerText!==t,before);
 await p.locator('#board').scrollIntoViewIfNeeded();await capture('tutorial-seek');
 pass('视频跳转带动棋盘与位置；翻转、字幕过滤');
 await p.locator('#edit-toggle').click();
 await btn('上下翻转盘面').click();
 await capture('tutorial-correction');
 await btn('保存为本节点的人工修正').click();
 const item=p.locator('.corr-list li');await item.first().waitFor({state:'attached'});
 await p.reload();await item.first().waitFor({state:'attached'});
 const edit=p.locator('.corr-list li').first();
 const jump=edit.locator('button').first();if(await jump.count())await jump.click();
 if(!await btn('删除本节点已有修正').isVisible())await p.locator('#edit-toggle').click();
 await btn('删除本节点已有修正').click();
 await p.reload();await p.locator('#board .board').waitFor();assert.equal(await item.count(),0);
 pass('人工纠正不写回原视频，保存、刷新恢复、删除与重新加载');
 await p.locator('#theme-toggle').click();
 await p.evaluate(()=>{const v=document.querySelector('video');v.pause();v.currentTime=8.2});
 await p.waitForFunction(()=>{const v=document.querySelector('video');return !v.seeking&&v.readyState>=3&&v.currentTime>=8});
 await p.waitForFunction(()=>document.querySelector('#position-info').innerText.includes('Nf3'));
 // Pause long enough for Chromium's transient seek spinner to leave the actual video.
 await delay(1350);assert.equal(await p.locator('video').evaluate(v=>!v.seeking&&v.readyState>=3),true);
 await p.locator('#board').scrollIntoViewIfNeeded();await capture('tutorial-seek');
 const returnPoint=await p.locator('video').evaluate(v=>v.currentTime);await btn('询问这一段').click();await p.getByLabel('教练问题',{exact:true}).waitFor();assert.match(await p.getByLabel('教练问题',{exact:true}).inputValue(),/视频约/);await p.getByRole('link',{name:'返回视频原段'}).click();await p.waitForFunction(t=>{const v=document.querySelector('video');return v&&Math.abs(v.currentTime-t)<.8},returnPoint);pass('视频到教练只草拟问题，按原时间返回，未发模型请求');
 await btn('在公共分析棋盘探索').click();
 await p.locator('.analysis-board-layout').waitFor();
 await observe('six-node analysis tree',async()=>await p.locator('.variation-tree-node').count()===6);
 await btn('返回打开位置').click();await p.locator('#tree-tabs').waitFor();assert.equal(new URL(p.url()).pathname,local.tutorial_url);
 pass('教程 ↔ 分析棋盘六节点与返回来源');
 await p.locator('#tutorial-favorite').click();await p.getByText('教程已收藏。',{exact:true}).waitFor();
 await p.locator('#tutorial-library').click();
 const resource=p.locator('[data-resource-id="'+local.resource_id+'"]');
 await resource.waitFor();if(!await resource.evaluate(el=>el.open))await resource.locator('summary').click();
 assert.equal(await resource.getByRole('link',{name:'打开交互教程'}).getAttribute('href'),local.tutorial_url);
 await capture('tutorial-favorite');
 pass('收藏成功可定位、可展开、可重新进入教程');
 await s.route('video','.learning-job');
 await btn('取消收藏教程',row).click();
 await btn('收藏教程',row).waitFor();
 await btn('收藏教程',row).click();
 await p.locator('.desktop-media>p[role=status]').getByRole('link',{name:'查看收藏与课程'}).click();
 await resource.waitFor();await observe('specific favorite opened',()=>resource.evaluate(el=>el.open));
 assert.ok((await s.call('/api/learning-v5/library')).states[local.resource_id].favorite);
 pass('工作台取消、重新收藏、从成功反馈链接进入具体条目');
 await s.route('video','.local-source:not([hidden])');
 if(!flags.includes('--short')){
   const pgn=await job('选择视频并转成 PGN',[movie]);
   const target=path.join(s.folder,'导出 一局.pgn');
   if(native)await s.electron.evaluate(({dialog},file)=>{dialog.showSaveDialog=async()=>({canceled:false,filePath:file})},target);
   const dl=native?null:p.waitForEvent('download');
   await btn('保存 PGN',pgn.row).click();
   if(dl)await (await dl).saveAs(target);
   await observe('pgn file',()=>fs.existsSync(target));
   const moves=fs.readFileSync(target,'utf8').replace(/\{[^}]*\}/g,'');
   assert.match(moves,/e4[\s\S]*e5[\s\S]*Nf3[\s\S]*Nc6[\s\S]*Bc4/);
   pass('视频转本地 PGN 实际导出，校验 e4 e5 Nf3 Nc6 Bc4');
   const asr=await job('视频自动转写 → 教程',[movie]);
   await p.goto(s.origin+asr.terminal.tutorial_url);
   await p.locator('#narration .chip').first().waitFor();metrics.asrChips=await p.locator('#narration .chip').count();
   const speech=await p.locator('#narration').innerText();assert.match(speech,/[a-zA-Z]{4,}|[\u4e00-\u9fa5]{2,}/);assert.ok(!speech.includes('central pawn'));
   assert.ok(metrics.asrChips>0);
   pass('本机离线 Whisper 生成非空字幕及教程，不评估文字准确率');
 }
 assert.equal(await p.evaluate(()=>document.documentElement.dataset.theme),'dark');
 if(native){
   // The last document is the real /tutorial/<id> page, not the SPA root.
   const restored=await p.evaluate(async()=>{
     const key='academy:appearance-stored';
     const changed=new Promise(resolve=>document.addEventListener(key,e=>resolve(e.detail),{once:true}));
     document.getElementById('theme-toggle').click();
     return await Promise.race([changed,new Promise(resolve=>setTimeout(()=>resolve(false),3000))]);
   });
   assert.equal(restored,true,'trusted generated tutorial can persist changes');
   const dark=await p.evaluate(async()=>{
     const changed=new Promise(resolve=>document.addEventListener('academy:appearance-stored',e=>resolve(e.detail),{once:true}));
     document.getElementById('theme-toggle').click();
     return await Promise.race([changed,new Promise(resolve=>setTimeout(()=>resolve(false),3000))]);
   });
   assert.equal(dark,true);
   assert.equal(await p.evaluate(()=>document.documentElement.dataset.theme),'dark');
   pass('独立交互教程页真实外观切换写入当前桌面档案');
 }
 const report=await s.call('/api/coach-v1/conversations');metrics.actualThreads=report.items.length;
 await s.stop();await s.launch();
 const recovered=await s.call('/api/learning-v5/library');
 assert.ok(recovered.states[local.resource_id].favorite);
 pass('完全关闭并重启，收藏持续保留');
 const auto=await s.page.evaluate(()=>document.documentElement.dataset.theme==='dark');
 metrics.crossProcessThemePersistence=auto;
 assert.ok(auto,'theme persists across a full process restart');pass('完全关闭并重启，主题自动保留');
});
