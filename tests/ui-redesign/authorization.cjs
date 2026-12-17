/* Ordinary run.py / Electron UI and seed; ONLY auth + model transports are simulated.
 * All intercepted in the renderer, forbidden in the network layer. No URL is opened. */
'use strict';
const {suite,assert,delay}=require('./suite.cjs');
suite('authorization',async({s,p,pass,capture,metrics,observe,native})=>{
 let escaped=0,answer=false;
 const root=p.locator('.coach-sidebar'),launch=p.locator('.coach-toggle'),box=p.getByLabel('教练问题',{exact:true});
 const b=(name,host=root)=>host.getByRole('button',{name,exact:true}).first();
 const auth=b('重新授权'),link=root.getByRole('link',{name:'打开授权页面'}),cancel=b('取消授权'),send=b('发送');
 const state=()=>p.evaluate(()=>qaCounters);
 await p.route(/\/api\/coach-v1\/(?:agent$|auth\/(?:start|cancel)$)/,route=>{escaped++;return route.abort()});
 await p.route('https://example.invalid/**',route=>{escaped++;return route.abort()});
 p.on('dialog',d=>answer?d.accept():d.dismiss());
 if(native)await s.electron.evaluate(({dialog})=>{dialog.showMessageBoxSync=()=>1});
 await s.route('analysis','.analysis-form');await b('从初始局面开始',p).click();await p.locator('.analysis-board-layout').waitFor();
 await p.evaluate(()=>{
   const real=window.fetch.bind(window);
   window.qaAuth={region:'cn',status:'unknown',message:'本机界面验收'};
   window.qaCounters={starts:0,cancels:0,requests:0};
   window.fetch=async(url,init={})=>{
     const path=new URL(url,location.href).pathname;
     if(path==='/api/coach-v1/auth')return Response.json(window.qaAuth);
     if(path==='/api/coach-v1/auth/start'){
       const input=JSON.parse(init.body);
       if(!input.confirmed)throw Error('no approval');
       window.qaCounters.starts++;
       window.qaAuth={region:'cn',status:'waiting',message:'测试：等待完成授权',auth_url:'https://example.invalid/authorize'};
       return Response.json(window.qaAuth);
     }
     if(path==='/api/coach-v1/auth/cancel'){
       window.qaCounters.cancels++;window.qaAuth={region:'cn',status:'cancelled',message:'测试：已取消'};
       return Response.json(window.qaAuth);
     }
     if(path==='/api/coach-v1/agent'){
       const packets=++window.qaCounters.requests===1?[{type:'error',error:{code:'auth_required',message:'测试：授权已失效'}}]:[{type:'answer',text:'本地验收响应'},{type:'done',model:'simulation'}];
       return new Response(packets.map(x=>JSON.stringify(x)).join('\n')+'\n',{headers:{'Content-Type':'application/x-ndjson'}});
     }
     return real(url,init);
   };
 });
 await launch.focus();await launch.press('Enter');await root.waitFor();assert.ok(await box.evaluate(e=>document.activeElement===e));await delay(150);
 assert.deepEqual(await state(),{starts:0,cancels:0,requests:0});
 await box.press('Escape');await root.waitFor({state:'hidden'});assert.ok(await launch.evaluate(e=>document.activeElement===e));
 await launch.click();await b('新建对话').click();await observe('ready',()=>send.isEnabled());
 await root.locator('.coach-scope').selectOption('local');
 await box.fill('请说明这一步。');await send.click();await auth.waitFor();
 await auth.click();assert.equal((await state()).starts,0);assert.ok(await link.isHidden());
 pass('侧栏键盘打开及焦点返回；模拟登录失效，用户拒绝确认后未发起登录');
 answer=true;if(native)await s.electron.evaluate(({dialog})=>{dialog.showMessageBoxSync=()=>0});
 await auth.click();await link.waitFor();assert.equal(await link.getAttribute('href'),'https://example.invalid/authorize');
 await capture('waiting');
 await cancel.click();await auth.waitFor();assert.equal((await state()).cancels,1);assert.ok(await link.isHidden());
 await auth.click();await link.waitFor();
 await p.evaluate(()=>{window.qaAuth={status:'authorized',region:'cn',message:'测试：已授权，请手动发送原问题'}});
 await b('恢复上次问题').click({timeout:5000});assert.equal(await box.inputValue(),'请说明这一步。');assert.equal((await state()).requests,1);
 await send.click();await observe('manual retry',async()=>(await state()).requests===2);
 await observe('after',()=>send.isEnabled());
 assert.deepEqual(await state(),{starts:2,cancels:1,requests:2});assert.equal(escaped,0);
 metrics.simulated=await state();metrics.realProviderAttempts=escaped;
 pass('模拟授权确认、等待、取消、再次授权、恢复问题、手动发送；页面未跳到第三方');
 await b('收起').click();await root.waitFor({state:'hidden'});assert.ok(await launch.evaluate(e=>document.activeElement===e));
 const revision=await p.evaluate(()=>CoachBridge.snapshot().revision);
 for(const square of ['e2','e4'])await p.locator('.analysis-left [data-sq="'+square+'"]').first().click();
 await observe('context changed',()=>p.evaluate(rev=>CoachBridge.snapshot().revision!==rev,revision));
 const stale=await p.evaluate(old=>{try{CoachBridge.apply({action:'jump_ply',ply:0},old);return false}catch{return true}},revision);
 assert.ok(stale);assert.equal(await p.evaluate(()=>CoachBridge.snapshot().history.at(-1)),'e2e4');
 pass('旧位置指令拒绝，现有试走未被覆盖');
});
