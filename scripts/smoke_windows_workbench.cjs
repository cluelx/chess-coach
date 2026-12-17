'use strict';
// Runs only against a disposable profile, with an authored local fixture.
const {_electron}=require('playwright-core');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto');
const {execFileSync}=require('node:child_process');
const args=process.argv.slice(2), exe=path.resolve(args[0]), root=path.resolve(args[1]);
const fixture=path.resolve(args[2]);
const overrideModel=args[3]?path.resolve(args[3]):null;
const version=fs.readFileSync(path.join(__dirname,'..','VERSION'),'utf8').trim();
const qa=fs.mkdtempSync(path.join(root,'portable-gui-')), profile=path.join(qa,'隔离 数据');
const template=path.join(qa,'qa-exported-tutorial');
const movie=path.join(fixture,'fixture-lesson.mp4'), srt=path.join(fixture,'lecture.srt');
const env={...process.env,USERPROFILE:qa,HOME:qa,APPDATA:qa,LOCALAPPDATA:qa,PATH:path.join(process.env.SystemRoot,'System32')};
for(const key of Object.keys(env))if(/^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|CHESS_COACH_API_|GH_TOKEN|GITHUB_TOKEN)/i.test(key))delete env[key];
delete env.CHESS_COACH_VIDEO_MODEL;
delete env.FENSHOT_MODEL;
const log=(...v)=>console.log('[ok]',...v);
let app,page,origin;const errors=[];
async function get(route){
 return page.evaluate(async route=>{const r=await fetch(route); const s=await r.text(); if(!r.ok)throw Error(route+': '+r.status+' '+s.slice(0,250));return JSON.parse(s);},route);
}
async function picker(files) {
 await app.evaluate(({dialog},paths)=>{let i=0;dialog.showOpenDialog=async()=>{
  if(i>=paths.length)throw new Error('Unexpected native picker');
  return {canceled:false,filePaths:[paths[i++]]};
 };},files);
}
async function action(label){
 const button=page.getByRole('button',{name:label,exact:true});
 await button.waitFor({state:'visible',timeout:16000});
 await button.evaluate(b=>{if(b.disabled)throw Error("Disabled action: "+b.textContent);b.click();});
}
async function setPage(hash,selector){
 if(new URL(page.url()).pathname!=='/')await page.goto(origin+'/'+hash);
 else await page.evaluate(x=>location.hash=x,hash);
 await page.locator(selector).first().waitFor({state:'visible',timeout:60000});
}
async function waitCount(n) {
 const deadline=Date.now()+185000;
 for(let now=Date.now();now<deadline;now=Date.now()){
   const j=(await get('/api/desktop/media/jobs')).items;
   if(j.length>=n&&!['queued','running'].includes(j[0].status))return j[0];
   await new Promise(resolve=>setTimeout(resolve,1200));
 }
 throw Error('Video job did not finish in time');
}
async function playback(url) {
 assert.match(url,/^\/tutorial\/[0-9a-f]{24}$/);
 await page.goto(origin+url,{timeout:45000});
 await page.locator('#lecture-meta').waitFor({state:'visible'});
 assert.match(await page.locator('#lecture-meta').innerText(),/\d+ 段字幕/);
 await page.locator('.lecture-details > summary').click();
 await page.locator('#subtitle').waitFor({state:'visible'});
 assert.ok(await page.locator('#subtitle').innerText());
 await page.waitForFunction(()=>!!document.querySelector('video'),null,{timeout:25000});
 const measured=await page.evaluate(async()=>{
  const v=document.querySelector('video');
  const range=await fetch(v.src,{headers:{Range:'bytes=0-1023'}});
  const hash=(await range.arrayBuffer()).byteLength;
  v.muted=true;v.preload='auto';
  // A loaded element already proves decoding. Calling load() in that
  // case discards the metadata and used to race the assertion below.
  if(v.readyState<1||!Number.isFinite(v.duration)||!v.videoWidth){
   const p=new Promise((res,rej)=>{
    v.addEventListener('loadedmetadata',res,{once:true});
    v.addEventListener('error',()=>rej(Error('Media decode '+v.error?.message)),{once:true});
   });
   v.load();
   await Promise.race([p,new Promise((_,rej)=>setTimeout(()=>rej(Error('no decoded metadata')),12000))]);
  }
  return [range.status,hash,v.duration,v.videoWidth];
 });
 assert.equal(measured[0],206);
 assert.equal(measured[1],1024);
 assert.ok(measured[2]>13 && measured[3]>600,JSON.stringify(measured));
 log('actual local playback loaded decoded MP4 and supports range seek',measured);
}
async function launch(profileDir){
 app=await _electron.launch({executablePath:exe,env,args:['--user-data-dir='+profileDir,'--disable-background-networking'],timeout:50000});
 page=await app.firstWindow({timeout:65000});page.on('pageerror',e=>errors.push(e.message));
 await page.waitForFunction(()=>window.chessDesktop?.edition&&document.querySelector('#app')?.textContent?.length>10,null,{timeout:55000});
 origin=new URL(page.url()).origin;
}
async function main(){
 await launch(profile);
 const actual=await app.evaluate(({app,BrowserWindow})=>{
   BrowserWindow.getAllWindows().forEach(w=>w.hide());
   return [app.isPackaged,app.getName(),app.getVersion(),app.getPath('userData')];
 });
 assert.deepEqual(actual,[true,'chess-coach-portable',version,profile]);
 const info=await get('/api/desktop/info');
 assert.equal(info.edition,'full');
 assert.equal(info.capabilities.chat,'codebuddy_sdk');
 assert.equal(info.capabilities.local_video_to_pgn,true);
 assert.equal((await get('/api/desktop/codebuddy/status')).region,'cn');
 assert.equal((await get('/api/learning-v5/capabilities')).openings.available,true);
 const health=await get('/api/health');
 assert.equal(health.puzzles,34745);assert.equal(health.engine,true);
 log('packaged edition, domestic SDK defaults, Stockfish and CC0 openings',health.puzzles);
 const scripts=await page.evaluate(async()=>{
  const s=document.createElement('script');s.src='/static/review-lab/features.js';
  const p=new Promise((res,rej)=>{s.onload=()=>res(typeof window.createReviewEvidence);s.onerror=()=>rej(Error('missing review feature module'));});
  document.head.append(s);
  const code=await fetch('/static/js/coach-research.js');
  return [await p,code.status,typeof window.CoachResearch];
 });
 assert.deepEqual(scripts,['function',200,'object']);
 const evidence=await page.evaluate(async()=>{
   const response=await fetch('/api/static-features',{method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({fen:'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1'})});
   return {status:response.status,rules:(await response.json()).rules||[]};
 });
 assert.equal(evidence.status,200);
 assert.ok(evidence.rules.length>=21 && evidence.rules.some(r=>r.visualization_status==='ready'));
 log('reachable concept feature renderer, actual static-feature evidence, original research UI',evidence.rules.length);
 const nav=page.getByRole('link',{name:'视频工作台',exact:true}).first();
 await nav.waitFor({state:'visible',timeout:16000});
 await nav.evaluate(el=>el.click());
 await page.locator('.desktop-media').waitFor({state:'visible',timeout:35000});
 const media=await get('/api/desktop/media/status');
 assert.equal(media.ffmpeg_ready,true);
 assert.equal(await page.getByRole('button',{name:/安装.*FFmpeg/}).count(),0);
 const ff=path.join(path.dirname(exe),'resources','backend','_internal','vendor','ffmpeg','bin','ffmpeg.exe');
 const converted=path.join(qa,'ffmpeg-audio.wav');
 execFileSync(ff,['-hide_banner','-loglevel','error','-i',movie,'-vn','-t','2',converted],{env,timeout:30000,windowsHide:true});
 assert.ok(fs.statSync(converted).size>1000);
 log('bundled FFmpeg ready on first launch and decoded MP4 audio with restricted PATH');
   await picker([movie]);
   await action('选择视频并转成 PGN');
   const job=await waitCount(1);
   assert.equal(job.status,'completed',JSON.stringify(job));
   assert.equal(job.summary.trees,1);
   assert.equal(job.summary.nodes,6);
   const dest=path.join(qa,'saved.pgn');
   await app.evaluate(({dialog,app},opts)=>{
     if(opts.emulateUserDocuments){
       const original=app.getPath.bind(app);
       app.getPath=(key)=>key==='documents'?opts.directory:original(key);
     }
     dialog.showSaveDialog=async()=>({canceled:false,filePath:opts.dest});
   },{dest,directory:qa,emulateUserDocuments:process.env.QA_EMULATE_USER_DOCUMENTS==='1'});
   await action('保存 PGN');
   await page.getByText('PGN 已保存。',{exact:true}).waitFor({state:'visible',timeout:25000});
   const pgn=fs.readFileSync(dest,'utf8').replace(/\{[^}]*\}/g,' ');
   assert.match(pgn,/1\.\s*e4\s*1\.\.\.\s*e5\s*2\.\s*Nf3\s*2\.\.\.\s*Nc6\s*3\.\s*Bc4\s*\*/);
   log('genuine frozen parser through native movie selection and Save PGN',job.summary);
   await picker([movie,srt]);await action('视频与现有字幕 → 教程');
   const local=await waitCount(2);
   assert.equal(local.status,'completed',JSON.stringify(local));
   await playback(local.tutorial_url);
   await setPage('#/video','.desktop-media');
   await picker([movie]);await action('视频自动转写 → 教程');
   const voice=await waitCount(3);
   assert.equal(voice.status,'completed',JSON.stringify(voice));
   assert.notEqual(local.tutorial_id,voice.tutorial_id);
   const trans=JSON.parse(fs.readFileSync(path.join(profile,'data','video-intake',voice.tutorial_id,'transcript.json'),'utf8'));
   assert.equal(trans.source,'faster-whisper');
   assert.ok(trans.segments.length>0);
   log('actual offline model transcribed authored speech with timestamped segments',trans.segments.length);
   const out=path.join(profile,'data','tutorial-pages',local.tutorial_id);
   fs.mkdirSync(template,{recursive:true});
   for(const f of ['meta.json','tutorial-data.json'])fs.copyFileSync(path.join(out,f),path.join(template,f));
   fs.copyFileSync(movie,path.join(template,'video.mp4'));
   await app.close();
   app=null;
   await launch(path.join(qa,'导入 资料'));
   await setPage('#/video','.desktop-media');
   await picker([template]);await action('导入已有交互教程');
   const a=page.getByRole('link',{name:'打开教程',exact:true});
   await a.waitFor({state:'visible',timeout:30000});
   await playback(await a.getAttribute('href'));
   log('imported and played exported interactive tutorial');
   await setPage('#/video','.desktop-media');
   const index=path.join(qa,'licensed-qa.jsonl');
   fs.writeFileSync(index,JSON.stringify({kind:'article',title:'Certified QA knowledge',source:'https://example.invalid/license-fixture',source_id:'qd1',
     body:'workbenchfts demonstrates isolated indexing',metadata:{usage:'index_and_display',license:'CC0-1.0',attribution:'Authored QA fixture'}})+'\n');
   await picker([index]); await action('导入知识库 JSONL');
   await page.getByText(/知识导入完成/).waitFor({state:'visible',timeout:30000});
   const hits=await get('/api/learning-v5/knowledge?query=workbenchfts');
   assert.ok(hits.items.some(x=>x.title==='Certified QA knowledge'));
   log('isolated import indexed and displayed an authorized knowledge record');

 if(overrideModel){
   await app.close();
   app=null;
   env.CHESS_COACH_VIDEO_MODEL=overrideModel;
   const alternate=path.join(qa,'已有模型 验收');
   await launch(alternate);
   await setPage('#/video','.desktop-media');
   await picker([movie]);
   await action('选择视频并转成 PGN');
   const job=await waitCount(1);
   assert.equal(job.status,'completed',JSON.stringify(job));
   const manifest=JSON.parse(fs.readFileSync(path.join(alternate,'data','local-video-jobs',job.id,'output','manifest.json'),'utf8'));
   const digest=crypto.createHash('sha256').update(fs.readFileSync(overrideModel)).digest('hex');
   assert.equal(path.resolve(manifest.model.path),overrideModel);
   assert.equal(manifest.model.sha256,digest);
   log('packaged app passed the explicit local ONNX override to the genuine parser',digest);
 }
 assert.deepEqual(errors,[]);
 console.log('WINDOWS PORTABLE',version,'WORKBENCH PASSED',qa);
}
main().catch(async e=>{console.error(e.stack);if(page&&!page.isClosed()){
  await page.screenshot({path:path.join(qa,'error.png')}).catch(()=>{});
  console.error((await page.locator('body').innerText({timeout:1500}).catch(()=>'' )).slice(-1300));
 }process.exitCode=1;}).finally(async()=>{if(app)await app.close();});
