/* Local-only UI acceptance. Never points at an existing server, Chrome profile or personal database. */
'use strict';
const {chromium, _electron}=require('playwright-core');
const {spawn,execFileSync}=require('node:child_process');
const fs=require('node:fs'), path=require('node:path'), net=require('node:net'), assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../..');
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const {ACADEMY_QA,ACADEMY_DESKTOP,ACADEMY_PYTHON,QA_BROWSER}=process.env;
if(![ACADEMY_QA,ACADEMY_DESKTOP,ACADEMY_PYTHON,QA_BROWSER].every(p=>typeof p==='string'&&path.isAbsolute(p))){
 throw Error('Use absolute ACADEMY_QA, ACADEMY_DESKTOP, ACADEMY_PYTHON and QA_BROWSER paths (see README).');
}
const temp=path.resolve(ACADEMY_QA), desktop=path.resolve(ACADEMY_DESKTOP), docs=path.join(temp,'report');
assert.ok(temp!==path.parse(temp).root&&!root.startsWith(temp+path.sep)&&!temp.startsWith(root+path.sep),'Use a dedicated QA directory outside the source tree');
assert.ok(desktop.startsWith(temp+path.sep),'Use the ZIP extracted into the dedicated QA directory');
fs.mkdirSync(docs,{recursive:true});
const resources=path.join(desktop,'resources'), tools=path.join(resources,'backend','_internal','vendor');
const python=ACADEMY_PYTHON;
const output=(name,data)=>{const file=path.join(docs,'evidence',name+'.json');fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,JSON.stringify(data,null,2)+'\n')};
async function port(){
 const s=net.createServer();await new Promise(res=>s.listen(0,'127.0.0.1',res));
 const n=s.address().port;await new Promise(res=>s.close(res));return n;
}
function clean(text){
 return String(text).replace(/[?&](token|auth|key|session)=[^\s&"']+/gi,'[redacted]').replace(/\b(?:sk-|Bearer\s+)[a-zA-Z0-9_-]+/ig,'[redacted]').replace(/https?:\/\/\S+/g,'[url]').replace(/[A-Za-z]:[\\/][^\n]*/g,'[local]');
}
class Run {
 constructor(name,{native=false,seed=true,sourceRoot=root,synthetic=false}={}){
  this.sourceRoot=path.resolve(sourceRoot);this.synthetic=synthetic;
  assert.ok(this.sourceRoot===root||this.sourceRoot.startsWith(temp+path.sep));
  assert.ok(!synthetic||this.sourceRoot.startsWith(temp+path.sep));
  fs.mkdirSync(temp,{recursive:true});
  this.folder=fs.mkdtempSync(path.join(temp,name+'-'));
  this.profile=path.join(this.folder,'独立 测试配置');
  this.native=native;this.seed=seed;
  this.db=native?path.join(this.profile,'database','chess_coach.db'):path.join(this.profile,'qa.db');
  if(synthetic){
    const dir=path.join(this.sourceRoot,'.tmp','phase5-browser');
    fs.mkdirSync(dir,{recursive:true});this.db=path.join(dir,path.basename(this.folder)+'.db');
  }
  this.errors=[];this.requests=[];this.notFound=[];this.warnings=[];this.controls=[];
  fs.mkdirSync(this.profile,{recursive:true});fs.mkdirSync(path.join(this.profile,'data'));
  const env=this.env={...process.env,HOME:this.profile,USERPROFILE:this.profile,APPDATA:this.profile,LOCALAPPDATA:this.profile,
   PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1',HF_HUB_OFFLINE:'1'};
  for(const k of Object.keys(env)) if(/^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|CHESS_COACH_|FENSHOT_MODEL|HF_TOKEN|GITHUB_TOKEN|GH_TOKEN|ELECTRON_)/i.test(k)) delete env[k];
 }
 async launch(){
  const start=performance.now(), {profile,db,env}=this;
  if(this.native){
    const executablePath=path.join(desktop,'Chess Coach.exe');
    assert.ok(path.relative(temp,executablePath)&&!path.relative(temp,executablePath).startsWith('..')&&!path.isAbsolute(path.relative(temp,executablePath)), 'Use an extracted preview inside ACADEMY_QA');
    this.electron=await _electron.launch({executablePath,cwd:profile,env:{...env,PATH:path.join(process.env.SystemRoot,'System32')},
     args:['--user-data-dir='+profile,'--disable-background-networking','--disable-renderer-backgrounding','--disable-background-timer-throttling'],
     timeout:75000});
    this.page=await this.electron.firstWindow({timeout:55000});
    this.nativeSize=await this.electron.evaluate(({BrowserWindow})=>{const w=BrowserWindow.getAllWindows()[0];w.hide();return {frame:w.getSize(),content:w.getContentSize()}});
    await this.page.waitForURL(/^http:\/\/127\.0\.0\.1:\d+\//,{timeout:60000});
    this.origin=new URL(this.page.url()).origin;
  }else{
    const number=this.number??=await port();
    if(this.seed&&!fs.existsSync(db))fs.copyFileSync(path.join(root,'desktop-resources','seed','chess_coach.db'),db);
    Object.assign(env,{CHESS_COACH_PORT:String(number),CHESS_COACH_NO_BROWSER:'1',CHESS_COACH_HOME:profile,CHESS_COACH_DATA_DIR:path.join(profile,'data'),
     CHESS_COACH_DB_PATH:db,CHESS_COACH_LOG_DIR:path.join(profile,'logs'),CHESS_COACH_KNOWLEDGE_DIR:path.join(profile,'knowledge'),
     CHESS_COACH_MODELS_DIR:path.join(profile,'models'),CHESS_COACH_BUNDLED_MODELS_DIR:path.join(root,'models'),
     CHESS_COACH_ENGINE_DIR:path.join(resources,'engine'),CHESS_COACH_KB_ARCHIVE:path.join(resources,'knowledge','chess_kb_collection.zip'),
     CHESS_COACH_WHISPER_MODEL:path.join(tools,'whisper-tiny'),IMAGEIO_FFMPEG_EXE:path.join(tools,'ffmpeg','bin','ffmpeg.exe')});
    this.origin='http://127.0.0.1:'+number;
    for(let attempt=0;attempt<4;attempt++){
      if(attempt){this.number=await port();env.CHESS_COACH_PORT=String(this.number);this.origin='http://127.0.0.1:'+this.number;}
      if(this.synthetic)env.COACH_PHASE5_PORT=String(this.number);
      const logFile=path.join(this.folder,'run-'+attempt+'.log'), fd=fs.openSync(logFile,'a');
      this.process=spawn(python,['-B',this.synthetic?'scripts/phase5_test_server.py':'run.py'],{cwd:this.sourceRoot,env,windowsHide:true,stdio:['ignore',fd,fd]});fs.closeSync(fd);
      let ready=false;
      for(let i=0;i<240&&this.process.exitCode===null;i++){
        try{if((await fetch(this.origin+'/health')).ok){ready=true;break}}catch{} await delay(125);
      }
      if(ready)break;
      const collision=/10013|10048|already in use|access permissions/i.test(fs.readFileSync(logFile,'utf8'));
      if(!collision||attempt===3)throw Error('Isolated run.py not ready; inspect local '+path.basename(logFile));
    }
    this.browser=await chromium.launchPersistentContext(path.join(profile,'临时 Chromium'),{executablePath:process.env.QA_BROWSER,headless:true,
      args:['--disable-background-networking','--disable-renderer-backgrounding'],viewport:{width:1440,height:900},acceptDownloads:true});
    this.page=this.browser.pages()[0];
  }
  this.startMs=Math.round(performance.now()-start);
  const page=this.page;
  page.setDefaultTimeout(10000);
  page.on('pageerror',e=>this.errors.push(clean(e.message)));
  page.on('console',e=>{if(['error','warning'].includes(e.type()))this.warnings.push(clean(e.text()).slice(0,200))});
  page.on('response',r=>{
   const u=new URL(r.url()); if(u.origin!==this.origin)return;
   if(u.pathname.startsWith('/api/'))this.requests.push([r.request().method(),u.pathname,r.status()]);
   else if(r.status()>=400)this.notFound.push([u.pathname,r.status()]);
  });
  await page.addInitScript(()=>{window.addEventListener('unhandledrejection',e=>console.error('rejection',e.reason?.name||'unknown'));});
  const t=performance.now();
  await page.goto(this.origin+'/#/home',{waitUntil:'domcontentloaded'});
  await page.waitForSelector('#app .home,#app .study-home');
  this.homeMs=Math.round(performance.now()-t);
  const {engine,puzzles}=await this.call('/api/health');
  this.health={engine,puzzles};if(this.seed)assert.equal(puzzles,34745);
  return this;
 }
 async call(route,body,method=body?'POST':'GET'){
   return this.page.evaluate(async({route,body,method})=>{const r=await fetch(route,{method,headers:{'content-type':'application/json'},body:body&&JSON.stringify(body)});if(!r.ok)throw Error('Fixture API '+method+' '+route.split('?')[0]+' returned '+r.status);return await r.json()},{route,body,method});
 }
 async route(hash,selector='',delayMs=220){
  const p=this.page, start=performance.now();
  await p.evaluate(h=>{location.hash='#/'+h},hash);
  const expected=['learning','coach'].includes(hash.split('?')[0])?'agent':hash.split(/[/?]/)[0];
  await p.waitForFunction(r=>document.body.dataset.route===r&&document.querySelector('#app')?.innerText.trim().length>1,expected);
  if(selector)await p.locator(selector).first().waitFor();
  await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))));
  const ms=Math.round(performance.now()-start);
  if(delayMs)await delay(delayMs);
  return ms;
 }
 async capture(file,fullPage=false,page=this.page){
  // Electron hidden/composited windows can hang in the DevTools captureScreenshot
  // transport. Native capturePage reads the actual tested BrowserWindow, not a DOM
  // reconstruction; only use the viewport path for viewport-sized requests.
  if(this.native&&!fullPage){
   // CSS/accessibility can update one compositor frame before the Windows
   // backing surface; capture the settled, displayed interaction state.
   await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
   await delay(160);
   const expected=page.url().split('?')[0].split('#')[0], png=await this.electron.evaluate(async({BrowserWindow},url)=>{
    const w=BrowserWindow.getAllWindows().find(w=>!w.isDestroyed()&&w.webContents.getURL().split('?')[0].split('#')[0]===url);
    if(!w)throw Error('Expected native test window not found');
    const img=await Promise.race([w.webContents.capturePage(undefined,{stayHidden:true,stayAwake:true}),new Promise((_,reject)=>setTimeout(()=>reject(Error('native capture timed out')),9000))]);
    const raw=img.toBitmap(),colors=new Set();for(let i=0;i+2<raw.length&&colors.size<40;i+=100)colors.add(raw[i]+','+raw[i+1]+','+raw[i+2]);
    if(img.isEmpty()||img.getSize().width<260||img.getSize().height<180||colors.size<32)throw Error('native screenshot is blank, unpainted or too small');
    return img.toPNG().toString('base64');
   },expected);fs.writeFileSync(file,Buffer.from(png,'base64'));return;
  }
  await page.screenshot({path:file,fullPage,animations:'disabled',timeout:18000});
 }
 async shot(group,name,fullPage=false){
  const dir=path.join(docs,'screenshots',this.native&&['p0','experience'].includes(group)?group+'-desktop':group); fs.mkdirSync(dir,{recursive:true});
  await this.page.evaluate(()=>document.fonts.ready);
  await this.capture(path.join(dir,name+'.png'),fullPage);
 }
 async inspect(){
   return this.page.evaluate(()=>{
    const text=document.querySelector('#app')?.innerText||document.body.innerText;
    // Layout boxes in a closed details subtree can retain stale dimensions in Chromium.
    const visible=e=>{
     const closed=e.closest('details:not([open])');
     if(closed&&!closed.querySelector(':scope>summary')?.contains(e))return false;
     const r=e.getBoundingClientRect();
     return r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden'&&
       (!e.checkVisibility||e.checkVisibility({visibilityProperty:true,contentVisibilityAuto:true}));
    };
    const boards=[...document.querySelectorAll('.board')].filter(visible).map(e=>{const b=e.getBoundingClientRect();return [b.width,b.height,b.left,b.top].map(Math.round)});
    const buttons=[...document.querySelectorAll('button,a.btn,[role=button]')].filter(visible);
    const unnamed=buttons.filter(b=>!(b.innerText.trim()||b.getAttribute('aria-label')||b.getAttribute('title')||b.querySelector('img[alt]'))).map(b=>b.className);
    const contained=[];
    const clip=[...document.querySelectorAll('button,input,select,textarea,a.btn,dialog,[role=dialog]')].filter(visible).filter(b=>{
      const r=b.getBoundingClientRect();if(r.left>=-1&&r.right<=innerWidth+1)return false;
      for(let a=b.parentElement;a&&a!==document.body;a=a.parentElement){
       const box=a.getBoundingClientRect();
       if(['auto','scroll'].includes(getComputedStyle(a).overflowX)&&a.scrollWidth>a.clientWidth+1&&box.left>=-1&&box.right<=innerWidth+1){
         contained.push([b.className,a.className]);return false;
       }
      }
      return true
    }).map(b=>b.className);
    return {viewport:[innerWidth,innerHeight],theme:document.documentElement.dataset.theme,heading:text.trim().split('\n')[0].slice(0,50),len:text.length,
     x:document.documentElement.scrollWidth-document.documentElement.clientWidth,y:document.documentElement.scrollHeight-document.documentElement.clientHeight,boards,unnamed,clip,contained};
   });
 }
 async stop(){
  if(this.electron){await this.electron.close();this.electron=null}
  if(this.browser){await this.browser.close();this.browser=null}
  if(this.process){const p=this.process;this.process=null;if(p.exitCode===null)await new Promise(r=>{p.once('exit',r);p.kill()})}
 }
}
async function run(name,fn,options){
 const s=new Run(name,options);
 try{await s.launch();await fn(s,s.page)}finally{await s.stop()}
}
function trackedSource() {
 return execFileSync('git',['ls-files','-z','--','src','vendor','scripts','models','tests','desktop',
   'desktop-resources','.github','data/demos.json','run.py','VERSION','README.md','THIRD_PARTY_NOTICES.md',
   'requirements.txt','requirements-dev.txt'],{cwd:root,encoding:'utf8',windowsHide:true}).split('\0').filter(Boolean);
}
function replica(name,original=false){
 assert.match(name,/^[a-z0-9-]+$/i);
 const dest=fs.mkdtempSync(path.join(temp,'replica-'+name+'-'));
 for(const rel of trackedSource()){
   const src=path.resolve(root,rel),to=path.resolve(dest,rel);
   assert.ok(to.startsWith(dest+path.sep)&&fs.realpathSync(src).startsWith(root+path.sep));
   fs.mkdirSync(path.dirname(to),{recursive:true});fs.copyFileSync(src,to);
 }
 const web=path.join(original?path.join(temp,'original'):root,'web');
 fs.cpSync(web,path.join(dest,'web'),{recursive:true,filter:s=>!['tutorials','tmp.js'].includes(path.basename(s))});
 for(const dir of ['phase5-browser','training-browser','coach-browser','analysis-browser'])fs.mkdirSync(path.join(dest,'.tmp',dir),{recursive:true});
 return dest;
}
module.exports={fs,path,root,docs,temp,python,desktop,delay,assert,output,clean,Run,run,replica,port};
