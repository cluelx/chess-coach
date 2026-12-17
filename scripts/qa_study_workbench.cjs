/* Real Chromium/Electron acceptance for the shared study and video workflow.
 * The only test double is the Electron OS file dialog's file selection.
 * The online video is anonymous/public; never use a real CodeBuddy account.
 */
'use strict';
const {chromium,_electron}=require('playwright-core');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'),net=require('node:net');
const {spawn,execFileSync}=require('node:child_process');
const {performance}=require('node:perf_hooks');
const flags=process.argv.slice(2);
const mode=flags[0],qa=path.resolve(flags[1]),clip=path.resolve(flags[2]),subtitle=path.resolve(flags[3]);
const launchable=path.resolve(flags[4]);
const source=mode==='source',repo=path.resolve(__dirname,'..');
const publicURL='https://www.bilibili.com/video/BV1LE411P73j?p=1';
const edition=fs.readFileSync(path.join(repo,'VERSION'),'utf8').trim();
const reuse=process.env.QA_EXISTING_CASE;
const caseRoot=reuse?path.resolve(reuse):fs.mkdtempSync(path.join(qa,mode+'-')),profile=path.join(caseRoot,'独立 测试配置');
assert.ok(path.relative(qa,caseRoot)&&!path.relative(qa,caseRoot).startsWith('..')&&!path.isAbsolute(path.relative(qa,caseRoot)));
const data=path.join(profile,'data'), dbname=source?'source.db':'chess_coach.db';
const dbase=source?path.join(profile,dbname):path.join(profile,'database',dbname);
const env={...process.env,HOME:profile,USERPROFILE:profile,APPDATA:profile,LOCALAPPDATA:profile};
for(const k of Object.keys(env))if(/^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|CHESS_COACH_|FENSHOT_MODEL|HF_TOKEN|GITHUB_TOKEN|GH_TOKEN)/i.test(k))delete env[k];
env.PYTHONUTF8='1';env.PYTHONDONTWRITEBYTECODE='1';env.HF_HUB_OFFLINE='1';
const log=(name,v={})=>console.log(JSON.stringify({mode,case:name,...v}));
let browser,page,electron,backend,origin;
const errors=[],requests=[],traces=[];
const stopwatch=()=>performance.now();
async function unusedPort(){
  const s=net.createServer();
  await new Promise(res=>s.listen(0,'127.0.0.1',res));
  const p=s.address().port;
  await new Promise(res=>s.close(res));return p;
}
async function launch(){
  const begin=stopwatch();
  fs.mkdirSync(profile,{recursive:true});
  if(source){
    fs.mkdirSync(data,{recursive:true});
    if(!fs.existsSync(dbase))fs.copyFileSync(path.join(repo,'desktop-resources','seed','chess_coach.db'),dbase);
    const port=await unusedPort(),tools=process.env.QA_BUILD_ASSETS;
    Object.assign(env,{CHESS_COACH_PORT:String(port),CHESS_COACH_NO_BROWSER:'1',CHESS_COACH_HOME:profile,
      CHESS_COACH_DATA_DIR:data,CHESS_COACH_DB_PATH:dbase,CHESS_COACH_LOG_DIR:path.join(profile,'logs'),
      CHESS_COACH_KNOWLEDGE_DIR:path.join(profile,'knowledge'),CHESS_COACH_MODELS_DIR:path.join(profile,'models'),
      CHESS_COACH_BUNDLED_MODELS_DIR:path.join(repo,'models'),CHESS_COACH_ENGINE_DIR:path.join(tools,'resources','engine'),
      CHESS_COACH_KB_ARCHIVE:path.join(tools,'resources','knowledge','chess_kb_collection.zip'),
      CHESS_COACH_WHISPER_MODEL:path.join(tools,'cache','assets','asr-tiny'),
      IMAGEIO_FFMPEG_EXE:path.join(tools,'resources','ffmpeg','bin','ffmpeg.exe')});
    origin='http://127.0.0.1:'+port;
    const logfile=fs.openSync(path.join(caseRoot,'python-run.log'),'a');
    backend=spawn(launchable,['run.py'],{cwd:repo,env,windowsHide:true,stdio:['ignore',logfile,logfile]});
    fs.closeSync(logfile);
    for(let i=0;;i++){
      if(backend.exitCode!==null||i>=150)throw Error('python run.py did not start');
      try{if((await fetch(origin+'/health')).ok)break;}catch{}
      await new Promise(r=>setTimeout(r,100));
    }
    browser=await chromium.launch({executablePath:process.env.QA_BROWSER,headless:true,args:['--disable-background-networking']});
    page=await browser.newPage({viewport:{width:1400,height:910},acceptDownloads:true});
    await page.goto(origin+'/#/video');
  } else {
    const packageEnv={...env,PATH:path.join(process.env.SystemRoot,'System32')};
    electron=await _electron.launch({executablePath:launchable,cwd:profile, env:packageEnv,
      args:['--user-data-dir='+profile,'--disable-background-networking','--disable-renderer-backgrounding',
            '--disable-background-timer-throttling'],timeout:75000});
    page=await electron.firstWindow({timeout:55000});
    await electron.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>w.hide()));
    await page.waitForURL(/^http:\/\/127\.0\.0\.1:\d+\//,{timeout:60000});
    origin=new URL(page.url()).origin;
    await page.goto(origin+'/#/video');
  }
  page.on('pageerror',e=>errors.push(e.message));
  page.on('response',r=>{if(new URL(r.url()).origin===origin&&new URL(r.url()).pathname.startsWith('/api/'))
    requests.push({method:r.request().method(),status:r.status(),route:new URL(r.url()).pathname});});
  await page.getByRole('heading',{name:'视频工作台',exact:true}).waitFor();
  await page.getByRole('button',{name:'选择视频并转成 PGN',exact:true}).waitFor();
  const health=await read('/api/health');
  assert.equal(health.puzzles,34745);
  assert.equal(health.engine,true);
  log('app_start',{ms:Math.round(stopwatch()-begin),sourceEntrypoint:source?'python run.py':'extracted Chess Coach.exe',health});
}
async function stop(){
  if(electron){await electron.close();electron=null;}
  if(browser){await browser.close();browser=null;}
  if(backend){const proc=backend;backend=null;
    if(proc.exitCode===null)await new Promise(res=>{proc.once('exit',res);proc.kill();});
  }
}
async function call(route,body,method=body?'POST':'GET'){
  return page.evaluate(async ({route,method,body})=>{
    const r=await fetch(route,body?{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{method,cache:'no-store'});
    let data;try{data=await r.json();}catch{data=null;}
    return {status:r.status,data};
  },{route,method,body});
}
async function read(route) {
  const result=await call(route);assert.equal(result.status,200,JSON.stringify(result));return result.data;
}
const base=()=>source?'/api/video-workbench':'/api/desktop/media';
async function click(label,context=page){
  const b=context.getByRole('button',{name:label,exact:true}).first();await b.waitFor({timeout:25000});
  await b.evaluate(el=>{if(el.disabled)throw Error('Disabled: '+el.textContent);el.click();});
}
async function goto(hash,heading) {
  await page.goto(origin+'/'+hash);
  if(heading)await page.getByRole('heading',{name:heading,exact:true}).waitFor({timeout:35000});
}
async function choose(label,files) {
  if(!source) {
    await electron.evaluate(({dialog},fs)=>{let i=0;dialog.showOpenDialog=async()=>({canceled:false,filePaths:[fs[i++]]});},files);
    await click(label);return;
  }
  await click(label);
  const d=page.getByRole('dialog');await d.waitFor();
  await d.getByLabel('本地视频').setInputFiles(files[0]);
  if(files[1])await d.getByLabel('现有字幕').setInputFiles(files[1]);
  await click('开始',d);
}
async function expectJob(predicate,{timeout=260000,used=[]}={}) {
  const start=stopwatch(),seen=new Map();
  do{
    const jobs=(await read(base()+'/jobs')).items;
    for(const j of jobs)if(predicate(j)&&!used.includes(j.id)){
      const key=j.status+'·'+j.message;
      if(!seen.has(key))seen.set(key,Math.round(stopwatch()-start));
      if(['completed','failed','cancelled','interrupted'].includes(j.status)){
        traces.push({id:j.id,seen:[...seen]});return j;
      }
    }
    await new Promise(r=>setTimeout(r,350));
  }while(stopwatch()-start<timeout);
  throw Error('Timed out waiting for job: '+JSON.stringify([...seen]));
}
async function play(url){
  assert.match(url,/^\/tutorial\/[a-f0-9]{24}$/);
  await page.goto(origin+url);
  await page.locator('#title').waitFor();
  await page.waitForFunction(()=>!!document.querySelector('video'));
  const media=await page.evaluate(async()=>{
    const video=document.querySelector('video'),resp=await fetch(video.src,{headers:{Range:'bytes=0-1023'}});
    video.muted=true;video.preload='auto';video.load();
    await new Promise((resolve,reject)=>{
      if(video.readyState>=1)return resolve();
      const timer=setTimeout(()=>reject(Error('decode timeout')),15000);
      video.addEventListener('loadedmetadata',()=>{clearTimeout(timer);resolve();},{once:true});
      video.addEventListener('error',()=>{clearTimeout(timer);reject(Error(video.error?.message));},{once:true});
    });
    return [resp.status,(await resp.arrayBuffer()).byteLength,video.duration,video.videoWidth];
  });
  assert.deepEqual(media.slice(0,2),[206,1024]);assert.ok(media[2]>0&&media[3]>100);
  await page.locator('#board').waitFor();
  return media;
}
async function openFavorite(id,title){
  await goto('#/favorites/'+id,'收藏与课程');
  const row=page.locator('[data-resource-id="'+id+'"]');
  await row.waitFor();
  assert.equal(await row.evaluate(x=>x.open),true);
  if(title)await row.getByText(title,{exact:false}).first().waitFor();
  return row;
}
async function saveSnapshot(action,title) {
  await click(action);
  const d=page.getByRole('dialog');await d.waitFor();
  await d.getByLabel(action==='生成课程'?'课程名称':'收藏标题').fill(title);
  const response=page.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/learning-v5/library');
  await click(action==='生成课程'?'确认生成':'确认收藏',d);
  const result=await response;assert.equal(result.status(),200);
  return result.json();
}
async function realPost(route,body) {
  const start=stopwatch(),r=await call(route,body);
  assert.equal(r.status,200,route+' '+JSON.stringify(r));
  log('api',{route,ms:Math.round(stopwatch()-start),status:r.status});
  return r.data;
}
async function broad(online){
  const pgn='[Event "QA"]\n[White "QA local"]\n[Black "Reference"]\n[Result "0-1"]\n\n1. f3 e5 2. g4 Qh4# 0-1';
  const fen='rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  const preview=await realPost('/api/coach-v1/history/preview',{pgn,player:'white'});
  assert.equal(preview.parsed,1);
  const history=await realPost('/api/coach-v1/history/import',{pgn,player:'white',confirmed:true});
  assert.ok(history.game_ids?.length);
  const board=await realPost('/api/analysis-board/session',{type:'fen',fen});
  assert.ok(Object.keys(board.nodes).length);
  const moved=await realPost('/api/analysis-board/move',{fen,uci:'e2e4'});
  assert.equal(moved.node.san,'e4');
  assert.equal((await call('/api/analysis-board/move',{fen,uci:'e2e5'})).status,400);
  const analysis=await realPost('/api/analysis-board/analyse',{fen,depth:8});
  assert.match(analysis.best_uci||analysis.uci,/^[a-h][1-8][a-h][1-8][qrbn]?$/);
  const review=await realPost('/api/review',{pgn,color:'white',depth:8});
  assert.equal(review.moves.length,4);assert.ok(review.turning_points.length>0);
  const recalled=await read('/api/review/saved/'+review.id);
  assert.equal(recalled.res.moves.length,review.moves.length);
  const features=await realPost('/api/static-features',{fen:moved.node.fen});
  assert.ok(features.rules?.length>0);
  const profileInfo=await read('/api/coach-v1/profile');
  assert.ok(profileInfo&&Object.keys(profileInfo).length>3);
  const candidates=await read('/api/training/recommendations?limit=3');
  assert.ok(candidates.items.length>0);
  const session=await realPost('/api/training/sessions',{puzzle_key:candidates.items[0].training_key});
  const wrong=await realPost('/api/training/sessions/'+session.id+'/move',{request_id:'wrong',uci:'a1a1'});
  assert.equal(wrong.move_correct,false);
  const duplicate=await realPost('/api/training/sessions/'+session.id+'/move',{request_id:'wrong',uci:'a1a1'});
  assert.equal(duplicate.errors,wrong.errors);
  for(let i=0,steps=0;i<session.puzzle.solution.length&&steps<30;steps++){
    const res=await realPost('/api/training/sessions/'+session.id+'/move',{request_id:'answer-'+i,uci:session.puzzle.solution[i]});
    assert.equal(res.move_correct,true);assert.ok(res.cursor>i);i=res.cursor;
  }
  assert.ok((await read('/api/training/history')).items.some(x=>x.id===session.id));
  assert.ok((await read('/api/training/reviews')).items.some(x=>x.puzzle_key===candidates.items[0].training_key));
  const proposal=await realPost('/api/training/plan/preview',{goal:'QA 实际战术复习',daily_count:2,days:3});
  const plan=await realPost('/api/training/plan',{config:proposal.config,base_revision:proposal.base_revision,confirmed:true});
  assert.ok(plan.tasks.length===3);
  const changed=await realPost('/api/training/plan',{config:{...proposal.config,days:2},base_revision:plan.revision,confirmed:true});
  assert.equal(changed.tasks.length,2);
  const learning=await realPost('/api/learning-v5/tasks',{resource_id:online.resource_id,goal:'复习战术',reason:'学习实际公开教程',minutes:8,confirmed:true});
  const updated=await call('/api/learning-v5/tasks/'+learning.id,{status:'completed',feedback:'已核对棋谱',confirmed:true},'PUT');
  assert.equal(updated.status,200);
  const knowledge=path.join(caseRoot,'QA 已获授权.jsonl');
  const facts=[
    {source_id:'qa-coach-opening',kind:'article',title:'开局验收 openingfixture',body:'开局验收 QA 案例。Four Knights openingfixture controls the center.'},
    {source_id:'qa-coach-tactic',kind:'qa',title:'战术验收 tacticfixture',body:'Fool\'s mate tacticfixture demonstrates the weakness on h4.'},
    {source_id:'qa-coach-pgn',kind:'annotated_game',title:'注释棋谱验收 pgnaudit',body:'pgnaudit annotated instructional game',structured:{pgn,fen}}
  ].map(x=>({...x,source:'https://example.invalid/chess-coach-qa',metadata:{usage:'index_and_display',license:'CC0-1.0',attribution:'QA authored content'}}));
  fs.writeFileSync(knowledge,facts.map(x=>JSON.stringify(x)).join('\n')+'\n');
  await goto('#/video','视频工作台');
  if(!source) {
    await electron.evaluate(({dialog},file)=>{dialog.showOpenDialog=async()=>({canceled:false,filePaths:[file]});},knowledge);
    await click('导入知识库 JSONL');
  } else {
    await click('导入知识库 JSONL');
    const d=page.getByRole('dialog');await d.getByLabel('知识库 JSONL').setInputFiles(knowledge);await click('开始',d);
  }
  await page.getByText(/知识导入完成/).waitFor();
  for(const q of ['openingfixture','开局验收','tacticfixture','pgnaudit']){
    const data=await read('/api/learning-v5/knowledge?query='+encodeURIComponent(q));
    assert.ok(data.items.some(x=>x.source==='https://example.invalid/chess-coach-qa'),q);
  }
  assert.equal((await read('/api/learning-v5/knowledge?query=neverlocatedqa000')).items.length,0);
  const c=await realPost('/api/coach-v1/conversations',{});
  assert.equal((await read('/api/coach-v1/conversations/'+c.id)).messages.length,0);
  assert.ok((await read('/api/coach-v1/conversations')).items.some(x=>x.id===c.id));
  log('core_workflows',{review:review.id,training:session.id,plan:changed.plan.id,conversation:c.id,isolated:true});
}
function processTree(pid) {
  assert.ok(Number.isInteger(pid)&&pid>0);
  const cmd="$q=[Collections.Generic.Queue[int]]::new();$q.Enqueue("+pid+");$n=0;$ws=0;" +
    "while($q.Count){$p=$q.Dequeue();$o=Get-Process -Id $p -ErrorAction SilentlyContinue;if($o){$n++;$ws+=$o.WorkingSet64};" +
    "Get-CimInstance Win32_Process -Filter ('ParentProcessId='+$p) | ForEach-Object {$q.Enqueue([int]$_.ProcessId)}};'+{0},{1}' -f $n,$ws";
  const result=execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',cmd],
                            {encoding:'utf8',windowsHide:true,timeout:20000}).trim().match(/\+(\d+),(\d+)/);
  return result?{treeProcesses:Number(result[1]),workingSetMiB:Math.round(Number(result[2])/1024/1024)}:null;
}
async function memory(){
  if(source)log('memory_snapshot',{backendTree:processTree(backend.pid)});
  else log('memory_snapshot',{portableTree:processTree(await electron.evaluate(()=>process.pid))});
}
async function extra() {
  await goto('#/video','视频工作台');
  const catalog=await read('/api/learning-v5/video-candidates?query='+encodeURIComponent('意大利'));
  assert.ok(catalog.items.some(x=>x.url.includes('BV1qTp6zJEHC')));
  await page.getByText('找公开视频候选',{exact:true}).first().evaluate(x=>x.click());
  await page.getByLabel('本地视频候选关键词').fill('意大利');
  await click('搜索已登记候选');
  await page.getByText(/国际象棋最详细新手教程/).first().waitFor();
  await click('使用此链接');
  assert.match(await page.getByLabel('B 站分集链接').inputValue(),/^https:\/\/www\.bilibili\.com\/video\/BV/);
  const restricted='https://www.bilibili.com/video/BV1KvSVB6E7v?p=1';
  await page.getByLabel('B 站分集链接').fill(restricted);
  await click('生成交互教程');await click('开始处理',page.getByRole('dialog'));
  const denied=await expectJob(j=>j.source_url===restricted&&j.online_tutorial,{timeout:50000});
  assert.equal(denied.status,'failed',JSON.stringify(denied));
  assert.match(denied.message,/充电专属/);
  assert.ok(!denied.tutorial_url&&!denied.resource_id);
  const row=page.locator('[data-job-id="'+denied.id+'"]');
  await row.getByRole('button',{name:'重试',exact:true}).waitFor();
  // Re-verify access, but cancel the repeat before any media work.
  await click('重试',row);await click('重试',page.getByRole('dialog'));
  let retry;
  for(let i=0;i<100&&!retry;i++){
    retry=(await read(base()+'/jobs')).items.find(x=>x.online_tutorial&&x.source_url===restricted&&x.id!==denied.id);
    if(!retry)await new Promise(res=>setTimeout(res,100));
  }
  assert.ok(retry);
  await realPost('/api/coach-v1/jobs/'+retry.id+'/cancel',{});
  const after=await expectJob(j=>j.id===retry.id,{timeout:30000});
  assert.ok(['cancelled','failed'].includes(after.status)&&!after.tutorial_url);
  log('restricted_confirm_retry_cancel',{code:'access_restricted',initial:denied.id,retry:retry.id,status:after.status});
  await memory();
}
async function pendingBootNavigation() {
  const pattern='**/api/bootstrap';
  await page.route(pattern,async route=>{
    await new Promise(resolve=>setTimeout(resolve,850));
    await route.continue();
  });
  try{
    await page.goto(origin+'/',{waitUntil:'domcontentloaded'});
    await page.getByText('正在加载题库…',{exact:false}).waitFor({timeout:10000});
    await page.evaluate(()=>{location.hash='#/favorites';setTimeout(()=>location.hash='#/video',80);});
    await page.getByRole('heading',{name:'视频工作台',exact:true}).waitFor({timeout:30000});
    log('fast_nav_while_bootstrap_pending',{visible:true});
  }finally{await page.unroute(pattern);}
}
async function alignment() {
  const record=JSON.parse(fs.readFileSync(process.env.QA_ALIGNMENT_REPORT||path.join(qa,mode+'-report.json'),'utf8'));
  const media=await play(record.online.tutorial_url);
  const chip=page.locator('#narration .chip:not(.filtered-out)').filter({hasText:/t=[1-9][0-9]*(?:\.[0-9]+)?s/}).first();
  await chip.waitFor({timeout:12000});
  const label=await chip.locator('.meta').innerText();
  const expected=Number(label.match(/t=([\d.]+)s/)[1]);
  await chip.evaluate(n=>n.click());
  const boardTime=Number((await page.locator('#position-info strong').first().textContent()).replace('s',''));
  assert.ok(expected>0&&Math.abs(boardTime-expected)<.05);
  const jump=page.locator('#position-info a').filter({hasText:'在原视频定位'}).first();
  const t=Number(new URL(await jump.getAttribute('href')).searchParams.get('t'));
  await jump.evaluate(n=>n.click());
  await page.waitForFunction(t=>Math.abs(document.querySelector('video').currentTime-t)<.3,t,{timeout:18000});
  const boardLabel=(await page.locator('#position-info').innerText()).split('\n')[0];
  let auth;
  if(!source){
    const local=await read('/api/desktop/codebuddy/status');
    assert.equal(local.region,'cn');
    auth={region:local.region,ready:!!local.ready};
    const oldPrompt=await page.evaluate(()=>{try{window.prompt('QA built-in prompt check');return 'dialog returned';}
      catch(e){return String(e.message);}});
    log('prompt_runtime_behavior',{oldPrompt});
  }
  log('genuine_url_alignment',{cuePosition_s:expected,localSeek_s:t,boardLabel,range:media[0],codebuddy:auth});
}
async function main(){
  assert.ok(source||mode==='portable');await launch();
  if(process.env.QA_TARGETED){
    if(process.env.QA_TARGETED==='memory')await memory();
    else if(process.env.QA_TARGETED==='alignment'||process.env.QA_TARGETED==='upgrade'){
      if(process.env.QA_TARGETED==='upgrade'){
        const preserved=await read('/api/learning-v5/knowledge?query=qalegacykeep');
        assert.ok(preserved.items.some(x=>x.title==='既有保留资料 qalegacykeep'));
        const library=await read('/api/learning-v5/library');
        assert.ok(library.items.some(x=>x.title==='既有保留资料 qalegacykeep'&&library.states[x.id]?.favorite));
        log('upgraded_previous_database',{legacyKnowledgeAndFavoriteRetained:true});
      }
      await pendingBootNavigation();
      await alignment();
    }
    else await extra();
    assert.deepEqual(errors,[]);log('TARGETED PASS',{caseRoot});return;
  }
  const caps=await read(base()+'/status');assert.ok(caps.local_video&&caps.online_video);
  const start=stopwatch();
  await choose('视频与现有字幕 → 教程',[clip,subtitle]);
  const local=await expectJob(j=>j.tutorial&&!j.online_tutorial);
  assert.equal(local.status,'completed',JSON.stringify(local));
  assert.equal(local.summary.nodes,6);assert.match(local.resource_id,/^[a-f0-9]{32}$/);
  const localMedia=await play(local.tutorial_url);
  await page.getByRole('button',{name:'收藏教程',exact:true}).waitFor();
  await click('收藏教程');
  await page.getByText('教程已收藏。',{exact:true}).waitFor();
  const localRow=await openFavorite(local.resource_id);
  assert.equal(await localRow.getByRole('link',{name:'打开交互教程'}).getAttribute('href'),local.tutorial_url);
  log('local_tutorial',{elapsed_ms:Math.round(stopwatch()-start),media:localMedia,resource:local.resource_id,nodes:local.summary.nodes});
  await goto('#/video','视频工作台');
  const input=page.getByRole('textbox',{name:'B 站分集链接'});
  await input.fill(publicURL);
  await click('生成交互教程');
  await click('开始处理',page.getByRole('dialog'));
  let running;
  for(let i=0;i<90;i++){
    running=(await read(base()+'/jobs')).items.find(j=>j.online_tutorial&&j.source_url===publicURL);
    if(running)break;
    await new Promise(r=>setTimeout(r,300));
  }
  assert.ok(running);
  // Call the real submission again during/after the first; it must reuse the same job.
  const duplicate=await page.evaluate(async ({source,publicURL,base})=>{
    if(!source)return window.chessDesktop.startMediaOnline(publicURL,'tutorial',false);
    return (await fetch(base+'/online',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({url:publicURL,mode:'tutorial',confirmed:true})})).json();
  },{source,publicURL,base:base()});
  assert.equal(duplicate.id,running.id);assert.equal(duplicate.reused,true);
  await page.reload();
  await page.locator('[data-job-id="'+running.id+'"]').waitFor();
  const online=await expectJob(j=>j.id===running.id);
  assert.equal(online.status,'completed',JSON.stringify(online));
  assert.equal((await read(base()+'/jobs')).items.filter(j=>j.source_url===publicURL&&j.online_tutorial).length,1);
  const remoteMedia=await play(online.tutorial_url);
  await click('收藏教程');await page.getByText('教程已收藏。',{exact:true}).waitFor();
  await openFavorite(online.resource_id);
  log('real_public_tutorial',{resource:online.resource_id,elapsed_ms:Math.round(stopwatch()-start),media:remoteMedia,job:online.id});
  // Use the genuine tutor completion message from the real video pipeline.
  // This is not a claim that a remote CodeBuddy model produced a reply.
  await goto('#/agent');
  const threads=await read('/api/coach-v1/conversations');
  const workbench=threads.items.find(x=>x.title==='视频工作台');assert.ok(workbench);
  const view=await read('/api/coach-v1/conversations/'+workbench.id);
  assert.ok(view.messages.some(x=>x.role==='assistant'&&JSON.parse(x.context).resources?.some(r=>r.id===online.resource_id)));
  await page.getByLabel('历史教练对话').selectOption(workbench.id);
  await page.getByRole('button',{name:'生成课程',exact:true}).first().waitFor({timeout:30000});
  const saved=await saveSnapshot('收藏回答','QA 真实视频的任务回答');
  const course=await saveSnapshot('生成课程','QA B 站战术课程');
  const again=await saveSnapshot('生成课程','QA B 站战术课程');
  assert.equal(again.id,course.id);
  await openFavorite(saved.id,'QA 真实视频的任务回答');
  const lesson=await openFavorite(course.id,'QA B 站战术课程');
  await lesson.getByRole('heading',{name:'第 1 课',exact:true}).waitFor();
  assert.equal((await read('/api/learning-v5/library')).items.filter(x=>x.id===course.id).length,1);
  log('saved_research_and_course',{saved:saved.id,course:course.id,repeat:again.id});
  await stop();await launch();
  await openFavorite(course.id,'QA B 站战术课程');await openFavorite(saved.id);
  const by=await openFavorite(online.resource_id);assert.equal(await by.getByRole('link',{name:'打开交互教程'}).getAttribute('href'),online.tutorial_url);
  assert.ok((await read(base()+'/jobs')).items.some(j=>j.id===online.id&&j.status==='completed'));
  const research=await openFavorite(saved.id);
  await click('取消收藏',research);
  await click('取消收藏',page.getByRole('dialog'));
  await page.waitForFunction(id=>!document.querySelector('[data-resource-id="'+id+'"]'),saved.id);
  assert.ok(!(await read('/api/learning-v5/library')).items.some(x=>x.id===saved.id));
  assert.ok((await read('/api/coach-v1/conversations/'+workbench.id)).messages.some(x=>x.role==='assistant'));
  log('preserved_after_restart',{course:course.id,tutorial:online.resource_id,cancelledFavorite:saved.id});
  await broad(online);
  await extra();
  assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(qa,mode+'-report.json'),JSON.stringify({edition,caseRoot,dbase,local,online,saved,course,requests,traces},null,2));
  log('PASS',{edition,caseRoot});
}
main().catch(async e=>{
  console.error(e.stack);
  if(page&&!page.isClosed()){await page.screenshot({path:path.join(caseRoot,'error.png')}).catch(()=>{});
    console.error((await page.locator('body').innerText({timeout:1200}).catch(()=>'' )).slice(-1800));}
  process.exitCode=1;
}).finally(stop);
