/* Deterministic home-plan failure and recovery; no calls leave loopback. */
'use strict';
const {suite,assert}=require('./suite.cjs');

suite('plan-offline',async({s,p,pass,capture})=>{
  await s.route('openings','.opening-shelf');
  const endpoint='**/api/academy/plans';
  let aborted=0;
  await p.route(endpoint,r=>{aborted++;return r.abort('internetdisconnected');});
  try{
    await s.route('home','.study-home');
    const home=p.locator('.study-home');
    await home.getByRole('status').filter({hasText:/暂时读不到学习计划/}).waitFor();
    assert.ok(aborted>0);
    assert.deepEqual(s.errors,[],'isolated plan read must not escape the home page');
    assert.equal(await home.getByRole('link',{name:'学习计划',exact:true}).getAttribute('href'),'#/study-plan');
    await capture('plan-unavailable');
    pass('首页计划读取断网：显示降级提示，课程、练习和计划入口仍可用');
  }finally{await p.unroute(endpoint);}
  const settled=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/academy/plans'&&r.status()===200);
  await p.locator('.study-home').getByRole('link',{name:'学习计划',exact:true}).click();
  await p.locator('#app .academy-work').waitFor();
  await settled;
  assert.deepEqual(s.errors,[]);
  pass('恢复连接后从首页进入真实学习计划，不产生未处理异常');
},{seed:false});