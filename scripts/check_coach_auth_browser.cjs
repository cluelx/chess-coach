/* Offline sidebar acceptance. Every API is intercepted; no SDK or model calls. */
const {chromium}=require('playwright');
const fs=require('node:fs');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.COACH_BROWSER||'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1280,height:850}}),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    let state={status:'unknown',message:'等待真实请求确认'},starts=0,models=0,cancels=0,accept=false;
    page.on('dialog',dialog=>accept?dialog.accept():dialog.dismiss());
    await page.route('http://coach.test/**',async route=>{
      const url=new URL(route.request().url()),path=url.pathname;
      let data;
      if(path==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><html lang="zh"><meta charset="utf-8"><title>授权回归</title><body><p>离线授权回归</p><link rel="stylesheet" href="/sidebar.css"><script>window.CoachBridge={snapshot:()=>({route:"#/review",revision:"r",ply:2,fen:"test-fen"})}</script><script src="/sidebar.js"></script></body></html>'});
      if(path==='/sidebar.css')return route.fulfill({contentType:'text/css',body:fs.readFileSync('web/coach-sidebar.css','utf8')});
      if(path==='/sidebar.js')return route.fulfill({contentType:'application/javascript',body:fs.readFileSync('web/js/coach-sidebar.js','utf8')});
      if(path==='/api/coach-v1/auth')data=state;
      else if(path==='/api/coach-v1/auth/start'){starts++;state={status:'waiting',message:'请打开授权页面',auth_url:'https://example.com/authorize'};data=state;}
      else if(path==='/api/coach-v1/auth/cancel'){cancels++;state={status:'cancelled',message:'已取消'};data=state;}
      else if(path==='/api/coach-v1/conversations')data={items:[]};
      else if(path==='/api/coach-v1/agent'){
        models++;
        const events=models===1?[{type:'error',error:{code:'auth_required',message:'登录已失效'}}]:[{type:'answer',text:'离线测试回答'},{type:'done',model:'mock-only'}];
        return route.fulfill({contentType:'application/x-ndjson',body:events.map(x=>JSON.stringify(x)).join('\n')+'\n'});
      }else throw Error('Unexpected network request: '+path);
      await route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
    });
    await page.goto('http://coach.test/');
    await page.locator('.coach-toggle').click();
    assert.equal(starts,0);assert.equal(models,0);
    await page.getByLabel('教练问题').fill('解释当前局面');
    await page.getByRole('button',{name:'发送',exact:true}).click();
    const reauth=page.getByRole('button',{name:'重新授权',exact:true});await reauth.waitFor();
    await reauth.click();assert.equal(starts,0); // Confirmation dismissed.
    accept=true;await reauth.click();
    const link=page.getByRole('link',{name:'打开授权页面'});await link.waitFor();
    assert.equal(await link.getAttribute('href'),'https://example.com/authorize');
    assert.equal(models,1);
    await page.getByRole('button',{name:'取消授权',exact:true}).click();await reauth.waitFor();assert.equal(cancels,1);
    await reauth.click();await link.waitFor();
    state={status:'authorized',message:'授权已完成，请手动发送问题'};
    await page.getByRole('button',{name:'恢复上次问题'}).click({timeout:5000});
    assert.equal(await page.getByLabel('教练问题').inputValue(),'解释当前局面');
    assert.equal(models,1);assert.equal(starts,2);
    await page.getByRole('button',{name:'发送',exact:true}).click();
    await page.waitForFunction(()=>document.querySelector('.coach-status').textContent.includes('回答完成'));
    assert.equal(await page.locator('.coach-auth').isVisible(),false);
    assert.deepEqual(errors,[]);
    console.log('PASS: no automatic login/model probe; auth error; confirmation; authorization link; cancellation; manual retry; success clears warning; no browser errors');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
