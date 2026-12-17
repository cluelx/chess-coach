'use strict';
/* Verify using the packaged app's settings page. Never press confirm on a login. */
const { _electron } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const args = process.argv.slice(2);
const version=fs.readFileSync(path.join(__dirname,'..','VERSION'),'utf8').trim();
const executablePath = path.resolve(args[0]);
const qa = fs.mkdtempSync(path.join(path.resolve(args[1]), 'codebuddy-smoke-'));
const known = path.resolve(args[2]); // disposable verified Python environment
const expected = path.join(known, 'Lib', 'site-packages', 'codebuddy_agent_sdk');
const profile = path.join(qa, '用户 数据');
const fake = path.join(qa, '不可执行环境', 'Lib', 'site-packages', 'codebuddy_agent_sdk');
const suspiciousCli = path.join(qa, 'cli');
const marker = path.join(qa, 'SHOULD_NOT_EXECUTE');
fs.mkdirSync(profile);
fs.mkdirSync(fake, { recursive: true });
fs.mkdirSync(suspiciousCli);
fs.writeFileSync(path.join(fake, '_version.py'), '__version__ = "0.3.303"\n');
fs.writeFileSync(path.join(fake, '__init__.py'), 'raise RuntimeError("not an official SDK")\n');
fs.writeFileSync(path.join(suspiciousCli, 'codebuddy.cmd'), '@echo WRONG > "' + marker + '"\r\n');
const env = { ...process.env, HOME: qa, USERPROFILE: qa, APPDATA: qa, LOCALAPPDATA: qa,
  VIRTUAL_ENV: known, CHESS_COACH_DEFAULT_PROVIDER:'api', CODEBUDDY_CODE_PATH: path.join(suspiciousCli, 'codebuddy.cmd') };
const oldProfile = path.join(profile, 'data', 'codebuddy-profile');
fs.mkdirSync(oldProfile,{recursive:true});
fs.writeFileSync(path.join(oldProfile, 'fixture.txt'), 'old-preview marker (not credentials)');
for(const k of Object.keys(env)) {
  if(/^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_(?!CODE_PATH)|GH_TOKEN|GITHUB_TOKEN|CHESS_COACH_GITHUB_TOKEN)/i.test(k)) delete env[k];
  if(k.toLowerCase()==='path')env[k]=suspiciousCli+';'+env[k];
}
let app, page; const errors=[];
function log(...x){console.log('[ok]',...x);}
async function boot() {
  app=await _electron.launch({executablePath,env,args:['--user-data-dir='+profile,'--disable-background-networking'],timeout:60000});
  page=await app.firstWindow({timeout:60000});
  page.on('pageerror',e=>errors.push(e.message));
  const actual=await app.evaluate(({app,BrowserWindow})=>{
    BrowserWindow.getAllWindows().forEach(w=>w.hide());
    return [app.isPackaged,app.getVersion(),app.getPath('userData')];
  });
  assert.deepEqual(actual,[true,version,profile]);
  await page.waitForFunction(()=>window.chessDesktop?.isDesktop && document.querySelector('#app')?.textContent?.length>15,
    null,{timeout:50000});
}
async function visit(hash, css) {
  await page.evaluate(h=>{location.hash=h;},hash);
  await page.locator(css).first().waitFor({state:'attached',timeout:20000});
}
async function sdk() {
  return await page.evaluate(async()=>{const r=await fetch('/api/desktop/codebuddy/status');if(!r.ok)throw Error(r.status);return r.json();});
}
async function selectFolder(sdkPath) {
  await app.evaluate(({dialog},source)=>{
    dialog.showOpenDialog=async(_win,options)=>{
      if (!options.properties.includes('openDirectory')) throw new Error('Unexpected picker');
      return {canceled:false,filePaths:[source]};
    };
  },sdkPath);
  await page.getByText('选择已安装的 SDK 文件夹',{exact:true}).click();
}
async function checkLogin(label) {
  await visit('#/agent','.coach-sidebar');
  const button=page.locator('.coach-auth').getByText('登录 CodeBuddy',{exact:true});
  await button.waitFor({state:'visible'});
  const question = new Promise((resolve,reject)=>{
    page.once('dialog',async d=>{try{const text=d.message();await d.dismiss();resolve(text);}catch(e){reject(e);}});
    button.click().catch(reject);
  });
  assert.ok((await question).includes(label));
}
async function main() {
  await boot();
  await visit('#/settings','.learning-settings');
  await page.getByText(/已找到并复用本机 SDK/).waitFor({state:'visible',timeout:30000});
  const data=await sdk();
  assert.equal(data.source,'local');assert.equal(data.selection,'auto');assert.equal(data.region,'cn');
  assert.equal(data.install_dir,expected);assert.equal(data.executable,path.join(expected,'bin','codebuddy-headless.exe'));
  assert.equal(await page.getByText('下载并安装 CodeBuddy',{exact:true}).isVisible(),false);
  assert.ok((await page.locator('.learning-settings').innerText()).includes(expected));
  assert.ok(!fs.existsSync(path.join(profile,'data','codebuddy-runtime','0.3.303','sdk.whl')));
  log('actual packaged app detects and reuses installed Python SDK without downloading; domestic migration default');
  await app.evaluate(({shell})=>{shell.openPath=async value=>{globalThis.__qaOpened=value;return '';};});
  await page.getByText('打开 SDK 文件夹',{exact:true}).click();
  const opened = await app.evaluate(async()=>{
    for(let j=0;j<50 && !globalThis.__qaOpened;j++) await new Promise(resolve=>setTimeout(resolve,100));
    return globalThis.__qaOpened;
  });
  assert.equal(opened,expected);
  await page.getByText('重新检测本机 SDK',{exact:true}).click();
  await page.getByText(/仅检测到 CLI/).first().waitFor({state:'visible',timeout:30000});
  assert.match(await page.getByText(/仅检测到 CLI/).first().innerText(),/codebuddy\.cmd/);
  assert.ok(!fs.existsSync(marker));
  log('opens active folder; PATH-only CLI diagnosed without execution');
  await selectFolder(known);
  await page.getByText('恢复自动选择',{exact:true}).waitFor({state:'visible'});
  assert.equal((await sdk()).selection,'local');
  await selectFolder(path.resolve(fake,'..','..','..'));
  await page.getByText(/未通过官方 SHA256 校验|缺文件或不可读取/).waitFor({state:'visible',timeout:25000});
  assert.equal((await sdk()).install_dir,expected);
  log('native directory picker keeps explicit verified selection and rejects altered Python source');
  await checkLogin('国内版');
  await visit('#/settings','.learning-settings');
  await page.getByLabel('CodeBuddy 登录地区').selectOption('intl');
  await page.waitForFunction(async()=> (await (await fetch('/api/desktop/codebuddy/status')).json()).region==='intl');
  await checkLogin('国际版');
  await app.close();app=null;
  await boot();
  await visit('#/settings','.learning-settings');
  await page.getByText(/已找到并复用本机 SDK/).waitFor({state:'visible',timeout:30000});
  assert.equal(await page.getByLabel('CodeBuddy 登录地区').inputValue(),'intl');
  assert.equal((await sdk()).selection,'local');
  assert.equal(fs.readFileSync(path.join(oldProfile,'fixture.txt'),'utf8'),'old-preview marker (not credentials)');
  assert.ok(!fs.existsSync(marker));
  const unauthorized=await page.evaluate(async()=>(await fetch('/api/desktop/codebuddy/config',
    {method:'POST',headers:{'Content-Type':'application/json'},body:'{"region":"cn"}'})).status);
  assert.equal(unauthorized,403);
  assert.deepEqual(errors,[]);
  log('local source and explicit international choice persist across restart; old profile untouched and unprivileged write blocked');
  console.log('WINDOWS',version,'CODEBUDDY UI PASSED');
}
main().catch(async e=>{
  console.error(e.stack);
  if(page&&!page.isClosed())await page.screenshot({path:path.join(qa,'error.png')}).catch(()=>{});
  process.exitCode=1;
}).finally(async()=>{if(app)await app.close();});
