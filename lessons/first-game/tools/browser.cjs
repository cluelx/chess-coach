/* Headless QA: no real browser profile, home directory, tokens or private games. No network other than loopback. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process'),net=require('node:net'),{pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..'),repo=path.resolve(root,'../..'),qa=path.join(root,'qa');
let chromium;
try{({chromium}=require(process.env.QA_PLAYWRIGHT||'playwright-core'));}catch{({chromium}=require(path.join(repo,'.tmp/test-deps/playwright/driver/package')));}
const source=JSON.parse(fs.readFileSync(path.join(repo,'web/first-game/course.zh-CN.json'),'utf8'));
const browserPath=process.env.QA_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe';
const fixture=fs.mkdtempSync(path.join(os.tmpdir(),'cc-first-game-'));
const mode=process.argv[2]||'both';
let browser,server,origin;
const env={...process.env};
for(const k of Object.keys(env))if(/^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|CHESS_COACH_|FENSHOT_MODEL|HF_TOKEN|GITHUB_TOKEN|GH_TOKEN|PYTHONPATH)/i.test(k))delete env[k];
async function listen(){
  const s=net.createServer();
  await new Promise(ok=>s.listen(0,'127.0.0.1',ok));const port=s.address().port;
  await new Promise(ok=>s.close(ok));return port;
}
async function backend(){
 const port=await listen();
 origin='http://127.0.0.1:'+port;
 const profile=path.join(fixture,'国际象棋 科普 课');const data=path.join(profile,'data');fs.mkdirSync(data,{recursive:true});
 const db=path.join(profile,'demo.db');
 fs.copyFileSync(path.join(repo,'desktop-resources/seed/chess_coach.db'),db);
 Object.assign(env,{CHESS_COACH_PORT:String(port),CHESS_COACH_NO_BROWSER:'1',CHESS_COACH_HOME:profile,
   CHESS_COACH_DATA_DIR:data,CHESS_COACH_DB_PATH:db,CHESS_COACH_LOG_DIR:path.join(profile,'logs'),
   CHESS_COACH_KNOWLEDGE_DIR:path.join(profile,'knowledge'),CHESS_COACH_MODELS_DIR:path.join(profile,'models'),
   CHESS_COACH_BUNDLED_MODELS_DIR:path.join(repo,'models'),CHESS_COACH_ENGINE_DIR:path.join(profile,'engine'),
   HOME:profile,USERPROFILE:profile,APPDATA:profile,LOCALAPPDATA:profile,PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1',HF_HUB_OFFLINE:'1'});
 const fd=fs.openSync(path.join(qa,'qa-service.log'),'w');
 server=spawn(process.env.QA_PYTHON||'python',['run.py'],{cwd:repo,env,windowsHide:true,stdio:['ignore',fd,fd]});fs.closeSync(fd);
 for(let i=0;i<220;i++){
  if(server.exitCode!==null)throw Error('python run.py failed; see qa-service.log');
  try{if((await fetch(origin+'/health')).ok)return;}catch{}
  await new Promise(r=>setTimeout(r,100));
 }
 throw Error('server startup timed out');
}
function expected(fen){
 const state={};
 fen.split(' ')[0].split('/').forEach((row,r)=>{
   let col=0;
   for(const ch of row)if(/[1-8]/.test(ch)){col+=Number(ch);}else{
     const key=String.fromCharCode(97+col)+(8-r);
     state[key]=(ch===ch.toUpperCase()?'w':'b')+ch.toLowerCase();col++;
   }
   assert.equal(col,8);
 });return state;
}
async function check(page,idx,p,record){
 const ch=source.chapters[idx],m=ch.moves[p-1],row=m||ch;
 await page.locator('.fg-lesson[data-section="'+idx+'"][data-ply="'+p+'"]').waitFor({timeout:5500});
 const actual=await page.locator('.fg-lesson').evaluate(async root=>{
   const men={};
   const all=[...root.querySelectorAll('.sq')];
   await Promise.all(all.flatMap(el=>[...el.querySelectorAll('img')].map(async img=>{
     await img.decode();if(!img.naturalWidth)throw Error('piece missing');
     men[el.dataset.sq]=img.alt;
   })));
   return {time:root.querySelector('.fg-time').textContent,men,count:all.length,fen:root.dataset.fen,note:root.querySelector('.fg-body').textContent,
      title:root.querySelector('h1').textContent,selected:root.querySelector('.fg-move[aria-pressed=true]')?.dataset.step||'0',
      score:[...root.querySelectorAll('.fg-move b')].map(e=>e.textContent),
      ends:all.filter(e=>e.classList.contains('last')).map(el=>el.dataset.sq).sort(),
      marks:all.filter(e=>e.classList.contains('mark')).map(e=>e.dataset.sq).sort(),
      arrows:root.querySelectorAll('.arrow-layer line').length,checks:root.querySelectorAll('.sq.check').length,
      size:root.querySelector('.board').getBoundingClientRect().toJSON()};
 });
 const pad=t=>String(Math.floor(t)).padStart(2,'0');
 assert.equal(actual.time,'视频 '+pad(row.start/60)+':'+pad(row.start%60));
 assert.equal(actual.count,64);assert.equal(actual.title,ch.title);assert.equal(actual.fen,row.fen);
 assert.equal(actual.note,m?m.comment:ch.note);assert.deepEqual(actual.men,expected(row.fen));
 assert.deepEqual(actual.ends,m?[m.uci.slice(0,2),m.uci.slice(2,4)].sort():[]);
 assert.deepEqual(actual.score,ch.moves.map(x=>x.san));assert.deepEqual(actual.marks,(row.marks||[]).slice().sort());
 assert.equal(actual.arrows,(row.arrows||[]).length);
 assert.equal(actual.selected,String(p));assert.equal(actual.checks,Number(!!m?.check));
 assert.ok(Math.abs(actual.size.width-actual.size.height)<1.5);
 record.checkedStates++;record.decodedPieces+=Object.keys(actual.men).length;
}
async function capture(page,id,width,height){
 await page.setViewportSize({width,height});
 await page.evaluate(()=>document.fonts.ready);
 const b=await page.evaluate(()=>{
   const host=document.querySelector('.fg-lesson'),r=host.getBoundingClientRect();
   const over=[...host.querySelectorAll('.fg-identity,.fg-move,.fg-action,h1,.fg-body,.fg-caption,.fg-tag,.fg-turn')].filter(e=>e.scrollWidth>e.clientWidth+3).map(e=>[e.className,e.scrollWidth,e.clientWidth]);
   const s=host.querySelector('.board').getBoundingClientRect();
   return {page:document.documentElement.scrollWidth,viewport:innerWidth,width:r.width,right:r.right,board:s.width,over};
 });
 await page.screenshot({path:path.join(qa,id+'.png'),fullPage:true});
 assert.ok(b.right<=width+1&&b.width>225&&b.board>220,id+JSON.stringify(b));
 assert.equal(b.page,b.viewport,id+' scroll '+JSON.stringify(b));
 assert.deepEqual(b.over,[],id+JSON.stringify(b));return b;
}
async function exercise(label){
 const offline=label==='standalone';
 const issues=[],netlog=[],refusals=[],errors=[];
 const stage=await browser.newContext({viewport:{width:1360,height:870},serviceWorkers:'block',offline});
 const page=await stage.newPage();
 page.setDefaultTimeout(6500);
 page.on('pageerror',e=>errors.push(String(e)));
 page.on('response',r=>{if(r.status()>=400)issues.push([new URL(r.url()).pathname,r.status()]);});
 page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,200));});
 await page.route('**/*',route=>{
   const u=new URL(route.request().url());
   if((offline&&u.protocol==='file:')||(!offline&&u.origin===origin)){netlog.push(u.pathname);return route.continue();}
   if(u.protocol==='data:')return route.continue();
   refusals.push(u.protocol+'//'+u.hostname);return route.abort();
 });
 const launch=offline?pathToFileURL(path.join(root,'out','first-game.html')).href:origin+'/#/home';
 await page.goto(launch,{waitUntil:'domcontentloaded'});
 const result={label,browser:browser.version(),checkedStates:0,decodedPieces:0,scoreMoves:0,layouts:{},errors,issues,refusals};
 try{
   if(!offline){
     const entry=page.locator('.hero-actions a[href="#/first-game"]');
     await entry.waitFor();await page.screenshot({path:path.join(qa,'app-entry.png')});await entry.click();
   }
   await page.locator('.fg-lesson[data-ply="0"]').waitFor();
   if(offline)assert.deepEqual(await page.locator('#fg-data').evaluate(e=>JSON.parse(e.textContent)),source);
   const moves=await page.evaluate(chs=>chs.map(ch=>{
     const chess=new Chess(ch.fen);
     return ch.moves.map(m=>{
      const x=chess.move({from:m.uci.slice(0,2),to:m.uci.slice(2,4),promotion:m.uci[4]});
      if(!x)return null;return [x.san,chess.fen(),chess.in_checkmate(),chess.in_stalemate()];
     });
   }),source.chapters);
   for(const [i,ch] of source.chapters.entries()){
      assert.deepEqual(moves[i],ch.moves.map(m=>[m.san,m.fen,m.mate,m.stalemate]));
      result.scoreMoves+=ch.moves.length;
   }
   const selector=page.locator('.fg-chapters'),btn=cls=>page.locator('.fg-'+cls);
   await check(page,0,0,result);
   assert.ok(await btn('prev').isDisabled());assert.ok(await btn('prior').isDisabled());
   result.layouts.wide=await capture(page,label+'-intro',1360,870);
   await btn('next').click();await check(page,0,1,result);
   await btn('next').click();await check(page,1,0,result);
   await btn('prev').click();await check(page,0,1,result);
   await btn('following').click();await check(page,1,0,result);
   await btn('prior').click();await check(page,0,0,result);
   for(const [i,ch] of source.chapters.entries()){
     await selector.selectOption(String(i));
     await check(page,i,0,result);
     for(let j=ch.moves.length;j>0;j--){
       await page.locator('.fg-move[data-step="'+j+'"]').click();
       await check(page,i,j,result);
     }
     await btn('prev').click();await check(page,i,0,result);
     await btn('next').click();await check(page,i,1,result);
     await btn('reset').click();await check(page,i,0,result);
     await btn('board').focus();
     await page.keyboard.press('ArrowRight');await check(page,i,1,result);
     await page.keyboard.press('ArrowLeft');await check(page,i,0,result);
     await page.keyboard.press('ArrowRight');await page.keyboard.press('Home');await check(page,i,0,result);
   }
   const last=source.chapters.at(-1),k=source.chapters.length-1;
   await page.locator('.fg-move').last().click();await check(page,k,last.moves.length,result);
   assert.ok(await btn('next').isDisabled());assert.ok(await btn('following').isDisabled());
   for(const [key,w,h] of [['final',1360,870],['laptop',1120,735],['tablet',800,1000],['mobile',390,844],['narrow',320,730]]){
     result.layouts[key]=await capture(page,label+'-'+key,w,h);
   }
   await btn('first').click();await check(page,k,0,result);await selector.selectOption('12');
   await btn('next').click();await btn('next').click();await check(page,12,2,result);
   await page.setViewportSize({width:1360,height:870});
   await page.screenshot({path:path.join(qa,label+'-ep.png')});
   await page.reload({waitUntil:'domcontentloaded'});await check(page,0,0,result);
   if(!offline){
     const pages=[];
     await page.goto(origin+'/#/courses');
     await page.locator('#app a[href="#/first-game"]').first().click();await check(page,0,0,result);
     pages.push('courses');
     for(const key of ['favorites','home','library','review','video','analysis','home']){
       await page.locator('.nav a[href="#/'+key+'"]').first().evaluate(n=>n.click());
       await page.waitForFunction(k=>document.body.dataset.route===k&&document.querySelector('#app').children.length>0,key);
       await page.waitForTimeout(240);
       assert.equal(await page.locator('#app .fg-lesson').count(),0);
       const txt=await page.locator('#app').innerText();
       assert.ok(txt&&!txt.includes('出错了：'),key+' route');
       if(key==='favorites'){
          await page.locator('.coach-library [href="#/first-game"]').click();await check(page,0,0,result);
       }
       if(key==='analysis'){
         await page.getByPlaceholder("完整 FEN").fill(source.chapters.at(-1).fen);
         await page.getByRole('button',{name:'打开',exact:true}).click();
         const original=page.locator('#app .sq img[src^="/static/vendor/pieces/"]');
         await original.first().waitFor();
         assert.equal(await original.count(),32);
         await page.locator('#app .sq[data-sq=e2]').click();
         await page.locator('#app .sq[data-sq=e4]').click();
         await page.locator('#app .sq[data-sq=e4] img[alt=wp]').waitFor();
         result.originalBoardMove="e2e4";
       }
       pages.push(key);
     }
     result.routed=pages;
     // A slow course response must not replace a newer page after the user navigates away.
     let release,start;
     const loaded=new Promise(r=>start=r),delay=new Promise(r=>release=r);
     await page.route('**/first-game/course.zh-CN.json',async r=>{start();await delay;await r.continue();});
     await page.locator('.hero-actions [href="#/first-game"]').click();
     await Promise.race([loaded,new Promise((_,reject)=>setTimeout(()=>reject(Error('no course request')),4000))]);
     await page.locator('.nav [href="#/home"]').first().click();release();
     await page.locator('.hero-actions').waitFor();await page.waitForTimeout(170);
     assert.equal(await page.locator('.fg-lesson').count(),0);result.staleFetchSafe=true;
   }
   assert.deepEqual(refusals,[]);assert.deepEqual(issues,[]);assert.deepEqual(errors,[]);
   result.fileRequests=netlog.length;result.mediaRequests=netlog.filter(s=>/\.(mp4|wav|mp3|webm|ogg)$/i.test(s));
   assert.deepEqual(result.mediaRequests,[]);
   if(offline)assert.ok(netlog.every(s=>s.endsWith('/first-game.html')));
   fs.writeFileSync(path.join(qa,label+'.json'),JSON.stringify(result,null,2));
   console.log(label,'OK',result.scoreMoves,'plies,',result.checkedStates,'states,',result.decodedPieces,'pieces',result.routed||'offline');
 }catch(e){
   console.error(label,JSON.stringify({errors,issues,refusals,checked:result.checkedStates}));
   await page.screenshot({path:path.join(qa,'last-'+label+'.png'),fullPage:true}).catch(()=>{});throw e;
 }finally{await stage.close();}
}
(async()=>{
 try{
   browser=await chromium.launch({executablePath:browserPath,headless:true,args:['--disable-background-networking','--disable-renderer-backgrounding','--disable-background-timer-throttling']});
   if(mode!=='app')await exercise('standalone');
   if(mode!=='standalone'){await backend();await exercise('app');}
 }finally{
   if(browser)await browser.close();
   if(server&&server.exitCode==null){const closed=new Promise(r=>server.once('close',r));server.kill();await closed;}
   const real=fs.realpathSync(fixture);
   if(path.dirname(real)===fs.realpathSync(os.tmpdir())&&/^cc-first-game-[A-Za-z0-9]+$/.test(path.basename(real)))fs.rmSync(real,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
