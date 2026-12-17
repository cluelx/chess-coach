'use strict';
/*
 * QA only. Run with playwright-core available via NODE_PATH. No model requests,
 * no prompts, no external logins. Tests disposable, isolated profiles only.
 * node scripts/smoke_windows_preview.cjs <exe> <qa-parent> [official-win.whl | --official-download | --opening-pack file.zip]
 */
const { _electron } = require('playwright-core');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const executablePath = path.resolve(process.argv[2]);
const qa = fs.mkdtempSync(path.join(path.resolve(process.argv[3]), 'preview-qa-'));
const profile = path.join(qa, '用户 数据');
fs.mkdirSync(profile);
const online = process.argv[4] === '--official-download';
const openings = process.argv[4] === '--opening-pack' ? path.resolve(process.argv[5]) : null;
const wheel = process.argv[4] && !online && !openings ? path.resolve(process.argv[4]) : null;
const fen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
const pgn = '[Event "Offline QA"]\n[White "A"]\n[Black "B"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 *';
const env = { ...process.env, HOME: qa, USERPROFILE: qa, APPDATA: qa, LOCALAPPDATA: qa,
  CHESS_COACH_DEFAULT_PROVIDER: 'api', CHESS_COACH_API_KEY: 'fake-qa-marker', CODEBUDDY_CODE_PATH: path.join(qa,'bogus.exe') };
for (const k of Object.keys(env)) {
  if (/^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_(?!CODE_PATH)|GH_TOKEN|GITHUB_TOKEN|CHESS_COACH_GITHUB_TOKEN|CHESS_COACH_SDK_)/i.test(k)
      || /^(PATH|VIRTUAL_ENV|CONDA_PREFIX|PYTHONUSERBASE|PYENV_ROOT|UV_TOOL_DIR)$/i.test(k)) delete env[k];
}
env.Path=path.join(process.env.SystemRoot,'System32');
const log = (label, result) => console.log('[ok]', label, JSON.stringify(result));
let app, page, rootURL, caught = [], network = [];
async function launch() {
  app = await _electron.launch({executablePath, env, cwd:qa,
    args:['--user-data-dir='+profile, '--disable-background-networking'],timeout:55000});
  const actual = await app.evaluate(({ app })=>({profile:app.getPath('userData'), name:app.getName(),
    packaged:app.isPackaged, version:app.getVersion(), electron:process.versions.electron}));
  assert.equal(path.resolve(actual.profile),profile);
  assert.ok(['chess-coach-portable'].includes(actual.name));
  assert.equal(actual.packaged,true);
  log('real packaged process',actual);
  page = await app.firstWindow({timeout:60000});
  page.on('pageerror',err=>caught.push(err.message));
  page.on('response',r=>{if(r.status()>=400) network.push([new URL(r.url()).pathname,r.status()]);});
  page.on('console',m=>{if(m.type()==='error') console.log('[renderer]',m.text().slice(0,220));});
  await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>w.hide()));
  await page.waitForFunction(()=>window.chessDesktop?.isDesktop && !!window.Chess && document.querySelector('#app')?.textContent?.trim().length>15,null,{timeout:40000});
  rootURL = page.url();
  assert.match(rootURL,/^http:\/\/127\.0\.0\.1:\d+\/(?!\?token)/);
  assert.equal(await page.evaluate(()=>typeof window.chessDesktop.storeSecrets),'undefined');
  assert.equal(await page.evaluate(()=>typeof require),'undefined');
  log('renderer shell', [rootURL,await page.title()]);
}
async function api(route,data) {
  const res = await page.evaluate(async ({route,data})=>{
    const r = await fetch(route, data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const body=await r.text();
    if(!r.ok) return {error:r.status, detail:body.slice(0,230)};
    return {data:JSON.parse(body)};
  },{route,data});
  assert.ok(!res.error,route+' '+JSON.stringify({error:res.error,detail:res.detail}));
  return res.data;
}
async function go(hash,css){
  await page.evaluate(h=>{location.hash=h;},hash);
  await page.locator(css).first().waitFor({state:'attached',timeout:18000});
}
async function quit(){
  if (!app) return;
  await app.close(); app=null;
}
async function main(){
  console.log('QA root:',qa);
  await launch();
  const health=await api('/api/health');
  assert.equal(health.puzzles,34745);assert.equal(health.engine,true);log('seed + Stockfish',health);
  const info=await api('/api/desktop/info');
  assert.equal(info.capabilities.chat,'codebuddy_sdk'); assert.ok(info.model.compatible);
  log('FENShot + provider', [info.model.installed,info.model.compatible,info.capabilities]);
  const before=await api('/api/learning/settings');
  assert.equal(before.provider,'codebuddy');assert.ok(!before.has_api_key&&!before.cli_detected);
  await page.screenshot({path:path.join(qa,'home.png')});
  await go('#/settings','#app .learning-settings');
  assert.equal(await page.locator('#app .learning-settings input').count(),0);
  const setup=page.locator('#app .learning-settings');
  assert.match(await setup.innerText(),/CodeBuddy Agent SDK/);
  assert.equal(await setup.getByText('去 AI 教练登录').isVisible(),false);
  await page.screenshot({path:path.join(qa,'settings.png')});
  await go('#/agent','#app .coach-sidebar');
  await page.locator('.coach-auth').getByText('前往设置').waitFor({state:'visible'});
  assert.equal((await api('/api/coach-v1/auth')).status,'sdk_required');
  log('no local CLI fallback + install CTA',true);
  await page.locator('.coach-auth').getByText('前往设置').click();
  await page.locator('#app .learning-settings').waitFor({state:'attached'});
  if(wheel||online) {
    if(online) {
      // Approve only the test app's known package download confirmation.
      await app.evaluate(({dialog})=>{
        dialog.showMessageBox=async (_win,options)=>{
          if(options.title!=='获取 CodeBuddy SDK') throw new Error('Unexpected dialog');
          return {response:0};
        };
      });
      await setup.getByText('下载并安装 CodeBuddy',{exact:true}).click();
    } else {
    // Stub the native file picker only, never the HTTP backend or SDK.
    await app.evaluate(({dialog},source)=>{dialog.showOpenDialog=async()=>({canceled:false,filePaths:[source]});},wheel);
    await setup.locator('summary').click();
    await setup.getByText('选择已下载的 .whl 文件',{exact:true}).click();
    }
    await setup.getByText(/已安装并通过校验/).waitFor({state:'visible',timeout:140000});
    assert.equal(await setup.getByText('下载并安装 CodeBuddy',{exact:true}).isVisible(),false);
    log('SDK acquisition',online?'official HTTPS download':'offline file selection');
    assert.equal((await api('/api/learning/settings')).cli_detected,true);
    const installed = await api('/api/desktop/codebuddy/status');
    if (installed.region !== undefined) {
      assert.equal(installed.source,'managed');
      assert.equal(installed.region,'cn');
      const runtime = path.join(profile,'data','codebuddy-runtime','0.3.303');
      assert.equal(installed.install_dir,runtime);
      assert.ok(fs.statSync(path.join(runtime,'sdk.whl')).size>70e6);
      assert.ok((await setup.innerText()).includes(runtime));
      await app.evaluate(({shell})=>{shell.openPath=async value=>{globalThis.__qaOpened=value;return '';};});
      await setup.getByText('打开 SDK 文件夹',{exact:true}).click();
      const opened=await app.evaluate(async()=>{
        for(let j=0;j<50 && !globalThis.__qaOpened;j++) await new Promise(resolve=>setTimeout(resolve,100));
        return globalThis.__qaOpened;
      });
      assert.equal(opened,runtime);
      log('official SDK path displayed, open-folder IPC points to installed files',true);
    }
    assert.equal((await api('/api/coach-v1/auth')).status,'unknown');
    await setup.getByText('去 AI 教练登录').click();
    await page.locator('.coach-auth').getByText('登录 CodeBuddy',{exact:true}).waitFor({state:'visible'});
    await page.screenshot({path:path.join(qa,'agent.png')});
    log('native IPC + pinned SDK + user login entry',true);
  }
  await go('#/practice','#app h1');
  await page.getByRole('heading',{name:'题库练习'}).first().waitFor();
  const practice=await api('/api/practice?level=1&count=2');
  assert.ok(practice.puzzles.length===2);
  const first=practice.puzzles[0];
  const attempt=await api('/api/attempt',{puzzle_id:first.id,correct:true,ms:3100});
  assert.ok(attempt.ok && attempt.stats.attempts===1);log('practice recorded',attempt.stats);
  await page.screenshot({path:path.join(qa,'practice.png')});
  const pos=await api('/api/analysis/position',{initial:fen,history:['e2e4'],depth:8});
  assert.match(pos.uci,/^[a-h][1-8][a-h][1-8]/);
  log('Stockfish UCI real position',[pos.uci,pos.san,pos.depth]);
  const png=await page.evaluate(async ()=>{
    const c=document.createElement('canvas'),g=c.getContext('2d'); c.width=c.height=640;
    const squares=['rnbqkbnr','pppppppp','        ','        ','        ','        ','PPPPPPPP','RNBQKBNR'];
    const pieces={};
    await Promise.all(Array.from('rnbqkpRNBQKP').map(async p=>{
      const img=new Image();img.src='/static/vendor/pieces/'+(p===p.toUpperCase()?'w':'b')+p.toUpperCase()+'.svg';
      await img.decode();pieces[p]=img;
    }));
    for(let y=0;y<8;y++)for(let x=0;x<8;x++){
      g.fillStyle=(x+y)%2?'#769656':'#eeeed2';g.fillRect(80*x,80*y,80,80);
      const p=squares[y][x];if(p!==' ')g.drawImage(pieces[p],80*x,80*y,80,80);
    }
    return c.toDataURL('image/png').split(',')[1];
  });
  const boards=await api('/api/learning/image',{data:png});
  assert.ok(boards.some(b=>b.placement===fen.split(' ')[0]),'FEN recognition failed: '+JSON.stringify(boards.map(b=>b.placement)));
  log('actual board PNG -> FEN',boards[0].placement);
  await go('#/review','#app .rv-import');
  const review=await api('/api/review',{pgn,color:'white',depth:6});
  assert.ok(review.id&&review.moves.length===4);
  log('PGN -> saved review',[review.id,review.moves.length,review.analysis_version]);
  await api('/api/learning/favorites',{id:'test-favorite',title:'持久化测试'});
  if(openings) {
    const before = await api('/api/learning-v5/capabilities');
    assert.equal(before.openings.available,false);
    const najdorf='[Event "Opening QA"]\n[White "Chess Tester"]\n[Black "Player B"]\n[Result "*"]\n\n1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 *';
    const intake=await api('/api/coach-v1/history/import',{pgn:najdorf,player:'white',confirmed:true});
    log('pre-archive opening capability and game import',[before.openings,intake]);
  }
  const oldURL=rootURL;
  await quit();
  if(openings) {
    assert.equal(require('node:crypto').createHash('sha256').update(fs.readFileSync(openings)).digest('hex'),
      '790e5b9d267f1856950f09f859d49762a89c17308335bc12163ca6a7224cbb3f');
    fs.copyFileSync(openings, path.join(profile,'knowledge','chess_kb_collection.zip'),fs.constants.COPYFILE_EXCL);
  }
  await launch();
  if(openings) {
    const after = await api('/api/learning-v5/capabilities');
    assert.equal(after.openings.available,true);
    const backfill=await api('/api/learning-v5/openings/backfill?confirmed=true',{});
    const summary=await api('/api/learning-v5/openings?group_by=variation');
    assert.ok(summary.items.some(item=>item.opening.includes('Najdorf')&&item.eco==='B90'),JSON.stringify(summary));
    log('optional CC0 archive loaded on restart; historic game recognized',[after.openings,backfill,summary.items.map(x=>[x.opening,x.eco])]);
  }
  assert.notEqual(rootURL,oldURL);
  assert.equal((await api('/api/learning/favorites'))['test-favorite'].title,'持久化测试');
  assert.ok((await api('/api/review/saved')).items.some(r=>r.id===review.id));
  const stats=(await api('/api/bootstrap')).stats;
  assert.equal(stats.attempts,1);
  if(wheel||online)assert.equal((await api('/api/desktop/codebuddy/status')).ready,true);
  log('relaunch: favorites, attempts, review and SDK persistent',stats);
  assert.ok(!fs.existsSync(path.join(profile,'secrets.bin')));
  assert.ok(!fs.readFileSync(path.join(profile,'database','chess_coach.db')).includes('fake-qa-marker'));
  await quit();
  for(const u of [oldURL,rootURL]) {
    let stopped=false;
    try {await fetch(new URL('/health',u),{signal:AbortSignal.timeout(1800)});} catch {stopped=true;}
    assert.ok(stopped,'backend still listening');
  }
  log('both sidecars stopped',true);
  log('renderer exceptions + failed HTTP requests',[caught,network]);
  assert.deepEqual(caught,[]); assert.deepEqual(network,[]);
  console.log('WINDOWS PREVIEW QA PASSED');
}
main().catch(async err=>{
  if(page&&!page.isClosed()) {
    await page.screenshot({path:path.join(qa,'error.png')}).catch(()=>{});
    console.error('page:',page.url(),(await page.locator('body').innerText().catch(()=>'' )).slice(0,480));
  }
  console.error(err.stack,caught,network);process.exitCode=1;
}).finally(quit);
