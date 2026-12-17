'use strict';
const {suite,assert,fs,path,delay,root}=require('./suite.cjs');
suite('navigation',async({s,p,pass,capture,metrics,native})=>{
 const dataset=key=>s.page.evaluate(k=>document.documentElement.dataset[k],key);
 const link=key=>p.locator('#nav [data-nav="'+key+'"]');
 const current=async key=>{await link(key).and(p.locator('[aria-current=page]')).waitFor();assert.equal(await p.locator('#nav [aria-current=page]').count(),1)};
 if(!native){
  await p.keyboard.press('Tab');
  const active=()=>p.evaluate(()=>document.activeElement.id);
  assert.equal(await active(),'skip-navigation');assert.ok(await p.evaluate(()=>getComputedStyle(document.activeElement).outlineStyle!=='none'));
  await p.keyboard.press('Enter');assert.equal(await active(),'app');pass('Tab 聚焦指示与跳入主内容');
 }
 for(const page of ['agent','training','library','favorites','analysis','review','video','profile','settings','home']){
  await link(page).click();await current(page);
  await p.waitForFunction(id=>document.body.dataset.route===id&&document.getElementById('app').innerText.length>3,page);
  await delay(180);assert.equal(new URL(p.url()).hash,'#/'+page);
 }
 pass('十项左栏真实点击、选中状态与地址一致');
 await link('agent').click();await p.locator('.studio').waitFor();await link('library').click();await current('library');
 await p.goBack();await current('agent');await p.goForward();await current('library');await p.reload();await current('library');
 await p.locator('.puzzle-row').first().waitFor();pass('后退、前进、刷新及深链接');
 await p.locator('#nav-toggle').click();await delay(300);assert.equal(await dataset('nav'),'narrow');
 await link('training').hover();await p.locator('.rail-tooltip:visible').waitFor();assert.match(await p.locator('.rail-tooltip').innerText(),/训练计划/);
 await p.keyboard.press('Escape');await p.locator('.rail-tooltip').waitFor({state:'hidden'});
 await p.locator('#theme-toggle').click();await p.reload();await current('library');
 assert.equal(await dataset('nav'),'narrow');assert.equal(await dataset('theme'),'dark');await capture('rail');
 pass('图标模式、Tooltip、Esc、暗色和折叠刷新保持');
 await p.locator('.coach-toggle').click();await p.locator('.coach-menu>summary').click();
 const more=p.locator('.coach-menu');assert.ok(await more.evaluate(e=>e.open));await p.keyboard.press('Escape');
 assert.ok(!await more.evaluate(e=>e.open));assert.ok(await more.locator(':scope>summary').evaluate(e=>document.activeElement===e));
 await p.locator('.coach-expand').click();await current('agent');await p.locator('.coach-expand').click();await current('library');
 if(await p.locator('.coach-close').isVisible())await p.locator('.coach-close').click();
 pass('教练侧栏与全屏共享入口，菜单关闭和焦点归还');
 for(const target of ['learning','coach?legacy=1'])await s.route(target,'.studio');
 await s.route('agent','.studio');const grip=p.locator('.studio-grip');await grip.focus();await p.keyboard.press('ArrowRight');
 assert.equal(await grip.getAttribute('aria-valuenow'),'50');await p.reload();await p.locator('.studio').waitFor();
 assert.equal(await grip.getAttribute('aria-valuenow'),'50');
 await p.getByRole('button',{name:'放大棋盘'}).click();await p.reload();await p.locator('.studio[data-focus=board]').waitFor();
 await p.getByRole('button',{name:'恢复布局'}).click();assert.equal(await grip.getAttribute('aria-valuenow'),'48');
 pass('两条旧教练路由合并；分栏和焦点模式刷新保持');
 const chapters=JSON.parse(fs.readFileSync(path.join(root,'web','first-game','course.zh-CN.json'))).chapters;
 for(const route of ['home','favorites','courses']){
   await s.route(route);await p.locator('#app a[href="#/first-game"]').first().click();
   await p.locator('.fg-board .board').waitFor();await current('favorites');
 }
 const lesson=p.locator('.fg-lesson'),board=lesson.locator('.board');
 let plies=0,arrows=0,err=0,marks=0;
 for(const [j,ch] of chapters.entries()){
   await p.locator('.fg-chapters').selectOption(String(j));
   for(const [i,state] of [ch,...ch.moves].entries()){
     if(i){await p.locator('.fg-move[data-step="'+i+'"]').click();plies++}
     assert.equal(await lesson.getAttribute('data-fen'),state.fen);assert.equal(await lesson.getAttribute('data-ply'),String(i));
     assert.equal(await lesson.locator('.fg-body').textContent(),i?state.comment:state.note);
     const errors=await board.evaluate((b,arrows)=>{
       const heads=Array.from(b.querySelectorAll('polygon'));return heads.map((e,i)=>{
        const pos=e.points[0],tip=new DOMPoint(pos.x,pos.y).matrixTransform(e.getScreenCTM());
        const rect=b.querySelector('[data-sq="'+arrows[i].to+'"]').getBoundingClientRect();
        return Math.hypot(tip.x-rect.x-rect.width/2,tip.y-rect.y-rect.height/2);
       });
     },state.arrows||[]);
     assert.equal(errors.length,state.arrows?.length||0);
     err=Math.max(err,...errors);arrows+=errors.length;marks+=await board.locator('.mark').count();
   }
   if([0,11,14].includes(j))await capture('lesson-'+(j+1));
 }
 metrics.course={chapters:chapters.length,plies,arrows,marks,maxTipError:err};
 assert.equal(chapters.length,15);assert.equal(plies,37);assert.ok(arrows>0&&err<1.1);assert.ok(marks>0);
 assert.ok(await p.locator('.fg-next').isDisabled());await p.locator('.fg-reset').click();
 assert.equal(await lesson.getAttribute('data-ply'),'0');await p.locator('.fg-board').focus();
 for(const key of ['ArrowRight','ArrowRight','ArrowLeft'])await p.keyboard.press(key);
 assert.equal(await lesson.getAttribute('data-ply'),'1');await p.keyboard.press('Home');
 assert.equal(await lesson.getAttribute('data-ply'),'0');await p.locator('.fg-next').click();
 assert.equal(await lesson.getAttribute('data-ply'),'1');await p.locator('.fg-prev').click();assert.equal(await lesson.getAttribute('data-ply'),'0');
 pass('入门课程三入口，15 节 37 手逐局面、解说、标记和箭头对齐，键盘与末页状态');
 await s.route('settings','.display-preferences');
 await p.locator('button[data-display=palette][value=walnut]').click();
 await p.locator('button[data-display=pieces][value=classic]').click();
 await p.locator('button[data-display=coords][value=hide]').click();
 if(!await p.locator('.display-transfer').evaluate(d=>d.open))await p.locator('.display-transfer summary').click();
 const code=await p.getByLabel('当前外观方案码').inputValue();
 await p.getByLabel('要恢复的外观方案码').fill('CC2-999999-99');await p.getByRole('button',{name:'应用方案'}).click();
 assert.match(await p.locator('.display-transfer [role=status]').innerText(),/不正确/);
 assert.equal(await p.getByLabel('当前外观方案码').inputValue(),code);pass('无效方案码不会部分写入偏好');
 await s.stop();await s.launch();
 const dark=(await dataset('theme'))==='dark';metrics.persistsAutomatically=dark;
 assert.ok(dark,'Theme must be restored after a real process restart');
 assert.equal(await dataset('nav'),'narrow');assert.equal(await dataset('palette'),'walnut');
 assert.equal(await dataset('pieces'),'classic');assert.equal(await dataset('coords'),'hide');
 if(native){
  assert.equal((await s.page.evaluate(()=>chessDesktop.saveAppearance('file:///bad'))).ok,false);
  const valid=await s.page.evaluate(()=>chessDesktop.saveAppearance('CC2-111211-57'));
  assert.equal(valid.ok,true);
  await s.stop();await s.launch();
  assert.deepEqual(await s.page.evaluate(()=>[Academy.prefs.split,Academy.prefs.focus]),[57,'chat']);
 }
 pass('重启后自动恢复主题、侧栏、棋盘、棋子和坐标，桌面额外检查分栏和完整方案');
 await s.page.locator('#nav-toggle').click();assert.equal(await dataset('nav'),'wide');pass('导航展开可恢复');
});
