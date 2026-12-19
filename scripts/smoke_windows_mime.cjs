'use strict';
// Exercise the actual ZIP extraction with disposable profiles, no account/model calls.
const { _electron } = require('playwright-core');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const executablePath = path.resolve(process.argv[2]);
const qa = path.resolve(process.argv[3]);
fs.mkdirSync(qa, {recursive:true});
const report = {runs:[]};
async function run(name) {
  const profile = path.join(qa, name);
  fs.mkdirSync(profile, {recursive:true});
  const env = {...process.env, APPDATA:profile, LOCALAPPDATA:profile};
  for (const key of Object.keys(env)) {
    if (/^(CHESS_COACH_|OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|ELECTRON_)/i.test(key)) delete env[key];
  }
  const app = await _electron.launch({executablePath, cwd:qa, env,
    args:['--user-data-dir='+profile, '--disable-background-networking'], timeout:60000});
  const result = {profile:name, scripts:[], routes:[], errors:[]};
  try {
    const page = await app.firstWindow({timeout:60000});
    page.on('pageerror', e=>result.errors.push(e.message));
    page.on('console', m=>{if(m.type()==='error' && /MIME|Refused to execute/.test(m.text())) result.errors.push(m.text());});
    await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>w.hide()));
    await page.waitForURL(/^http:\/\/127\.0\.0\.1:/, {timeout:60000});
    // Reload after installing listeners so startup failures cannot be missed.
    await page.reload();
    await page.locator('#app .study-home').waitFor({timeout:60000});
    result.version = await app.evaluate(({app})=>app.getVersion());
    assert.equal(result.version,'2.2.2');
    result.scripts = await page.evaluate(async()=>Promise.all(
      [...document.scripts].filter(s=>s.src).map(async s=>{
        const r=await fetch(s.src);
        return {path:new URL(s.src).pathname,status:r.status,type:r.headers.get('content-type'),
          nosniff:r.headers.get('x-content-type-options'),bytes:(await r.text()).length};
      })
    ));
    assert.ok(result.scripts.length>20);
    for(const s of result.scripts) {
      assert.equal(s.status,200,s.path);
      assert.match(s.type,/^(text|application)\/javascript\b/,s.path);
      assert.equal(s.nosniff,'nosniff',s.path);
      assert.ok(s.bytes>0,s.path);
    }
    for(const [route, selector] of [
      ['library','.puzzle-row'], ['analysis','.board'],
      ['settings','.learning-settings'], ['first-game','.fg-board .board'],
      ['home','.study-home']
    ]) {
      await page.evaluate(r=>{location.hash='#/'+r;},route);
      await page.locator('#app '+selector).first().waitFor({timeout:30000});
      result.routes.push(route);
    }
    await page.screenshot({path:path.join(qa,name+'.png')});
    assert.deepEqual(result.errors,[]);
    report.runs.push(result);
    console.log('[ok]', name, result.scripts.length+' scripts', result.routes.join(', '));
  } finally { await app.close(); }
}
(async()=>{
  await run('fresh-profile');
  await run('中文 空格 用户目录');
  fs.writeFileSync(path.join(qa,'mime-smoke.json'),JSON.stringify(report,null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
