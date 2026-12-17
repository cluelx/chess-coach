/* A complete first visit and return visit, no model requests. All answers through the production puzzle widget. */
const {suite,assert,delay}=require('./suite.cjs');
suite('study',async({s,p,pass,capture,metrics,observe,native})=>{
 const btn=(name,host=p)=>host.getByRole('button',{name,exact:true}).first(),label=name=>p.getByLabel(name,{exact:true}).first();
 const dialog=p.getByRole('dialog',{name:'战术练习'}),hint=btn('提示',dialog);
 let confirms=true;
 if(native)await s.electron.evaluate(({dialog})=>{dialog.showMessageBoxSync=()=>0});
 p.on('dialog',d=>confirms?d.accept():d.dismiss());
 async function ready(){await dialog.waitFor();await observe('puzzle ready',()=>hint.isEnabled());assert.ok(await dialog.evaluate(el=>el.contains(document.activeElement)));
  const side=await p.evaluate(()=>__cc.fen().split(' ')[1]==='w'?'白方':'黑方');assert.equal(await dialog.locator('h2').first().innerText(),side+'走');
 }
 async function move(u){
  const result=p.waitForResponse(r=>/\/api\/training\/sessions\/[^/]+\/move$/.test(new URL(r.url()).pathname));
  for(const square of [u.slice(0,2),u.slice(2,4)])await dialog.locator('[data-sq="'+square+'"]').click();
  if(u[4])await dialog.locator('.promo button').nth('qrbn'.indexOf(u[4])).click();
  const r=await result;assert.ok(r.ok());const body=await r.json();
  if(body.status==='active')await observe('ready',()=>hint.isEnabled());else await dialog.locator('.exercise-answer').waitFor();return body;
 }
 async function solve(){
   for(let i=0;i<20;i++){
    const u=await p.evaluate(()=>__cc.expect());assert.match(u,/^[a-h]\d[a-h]\d/);const next=await move(u);
    if(next.status!=='active')return next;
   }
   throw Error('fixture unexpectedly long');
 }
 await label('自评水平（可选）').fill('初学者');await label('学习目标').fill('减少一步漏杀，先看对方威胁');
 await btn('下一步').click();await label('每天可投入分钟数').fill('15');
 await btn('上一步').click();assert.equal(await label('学习目标').inputValue(),'减少一步漏杀，先看对方威胁');await btn('下一步').click();await btn('下一步').click();
 await label('常用执白开局').fill('意大利开局');await btn('保存并查看学习建议').click();await btn('预览初始训练计划').click();
 await p.locator('.training-proposal').first().waitFor();assert.equal((await s.call('/api/learning-v5/preferences')).answers.minutes_per_day,15);
 assert.ok(!(await s.call('/api/training/plan')).plan);pass('新用户三步问卷、数据回填、保存，预览草案不生效');
 await s.route('training','.training-form');
 const inputs=p.locator('.training-form input');
 for(const [i,value] of ['练习一步杀','1','2','mateIn1','400','1600'].entries())await inputs.nth(i).fill(value);
 await btn('预览计划').click();
 await p.locator('.training-proposal').filter({hasText:'练习一步杀'}).waitFor();
 await capture('preview');assert.ok(!(await s.call('/api/training/plan')).plan);
 if(!native){confirms=false;await btn('确认应用计划').click();assert.ok(!(await s.call('/api/training/plan')).plan);confirms=true}
 await btn('确认应用计划').click();
 await btn('练习此任务').waitFor();
 const plan=await s.call('/api/training/plan');assert.equal(plan.plan.config.daily_count,1);assert.equal(plan.progress.target,2);
 await capture('daily');
 const query=p.waitForResponse(r=>r.url().includes('/api/training/recommendations')&&r.url().includes('mateIn1'));
 await btn('练习此任务').click();await query;
 const first=p.locator('.training-page .quiz-item').first();await btn('开始',first).click();await ready();
 const solved=await solve();assert.ok(solved.correct);await dialog.getByText(/独立完成，已记录/).waitFor();
 await dialog.locator('.exercise-answer summary').click();await capture('solved');
 await btn('关闭',dialog).click();await dialog.waitFor({state:'hidden'});
 await observe('plan progress',async()=>(await s.call('/api/training/plan')).progress.completed===1);
 pass('确认计划、按任务实时取题、实走验证、参考走法、1/2 进度');
 await btn('再练一次').click();await ready();await hint.click();await dialog.getByText(/提示已记录/).waitFor();await capture('hint');
 const assisted=await solve();assert.ok(!assisted.correct);assert.equal((await s.call('/api/training/plan')).progress.completed,1);
 await btn('关闭',dialog).click();await btn('归档').click();await btn('恢复复习').waitFor();await btn('恢复复习').click();await btn('归档').waitFor();
 await p.locator('.training-diagnostics summary').click();await p.locator('.training-diagnostics pre').first().waitFor();
 pass('提示后做对不重复计分，短间隔、归档、恢复与训练诊断');
 await s.route('library?theme=mateIn1','.puzzle-row');assert.equal(await label('战术主题').inputValue(),'mateIn1');
 const rows=p.locator('.puzzle-row'),status=p.locator('.room-status');
 const filter=async()=>{await btn('筛选').click();await observe('filter applied',async()=>await btn('筛选').isEnabled()&&!/正在/.test(await status.innerText()))};
 await label('开局标签').fill('no-such-test-opening-814');await filter();assert.equal(await rows.count(),0);await capture('empty-results');
 await label('开局标签').fill('');await label('最低难度').fill('500');await label('最高难度').fill('1300');
 await label('做题状态').selectOption('new');await filter();assert.ok(await rows.count()>1);
 const ratings=await rows.locator('strong').allInnerTexts();assert.ok(ratings.every(r=>{const v=Number(r.match(/\d+/)?.[0]);return v>=500&&v<=1300}));
 if(await btn('下一批').isVisible()){const before=await rows.count();await btn('下一批').click();await observe('paged',async()=>await rows.count()>before)}
 const ids=await rows.locator('small').allInnerTexts();metrics.filtered=ids.length;assert.equal(new Set(ids).size,ids.length);
 await rows.first().click();await ready();
 const key=await p.evaluate(()=>__cc.id);
 const bad=await p.evaluate(()=>new Chess(__cc.fen()).moves({verbose:true}).filter(m=>!m.promotion).map(m=>m.from+m.to).find(x=>x!==__cc.expect()));
 assert.ok(bad);const wrong=await move(bad);assert.ok(!wrong.move_correct);
 await dialog.getByText(/不是这一步/).waitFor();await capture('mistake');
 assert.ok(!(await solve()).correct);await btn('下一题').click();await ready();assert.notEqual(await p.evaluate(()=>__cc.id),key);
 await p.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
 await label('做题状态').selectOption('seen');await filter();
 const history=await s.call('/api/training/history');metrics.history=history.items.slice(0,5).map(x=>[x.status,x.errors,x.hints,x.correct]);
 assert.ok(history.items.some(x=>x.errors>0&&x.correct===0));assert.ok(history.items.some(x=>x.hints>0&&x.correct===0));
 pass('筛选、开局搜索空态、难度/进度、分页去重、错误反馈、下一题与 Esc 退出');
 await btn('清空').click();await rows.first().waitFor();
 await s.route('practice');const quiz=p.locator('.quiz-item');metrics.practiceList=await quiz.count();
 await capture('practice');await s.route('courses','.course-index');
 const course=p.locator('.course-index');assert.ok(await course.locator('a[href^="#/library?theme"]').count()>0);
 const archive=course.locator('.archive-shelf');
 if(native){assert.equal(await archive.locator('.archive-note').count(),3);assert.equal(await archive.locator('a').count(),0)}
 else assert.equal(await archive.locator('a').count(),3);
 const boot=await s.call('/api/bootstrap');metrics.published=boot.tutorials_published;
 if(!boot.tutorials_published){await s.route('lesson/unpublished');assert.match(await p.locator('#app').innerText(),/下架/)}
 const openings=await s.call('/api/openings');metrics.openings=openings.length;assert.ok(openings.length>0);
 await s.route('openings','.opening-preview');await p.locator('.opening-shelf a[href^="#/openings/"]').first().click();await p.locator('.opening-detail').waitFor();
 const moves=p.locator('.variation-notes button'),last=moves.last();await last.click();assert.equal(await last.getAttribute('aria-pressed'),'true');
 const player=p.locator('.learning-player');await btn('上一步',player).click();assert.equal(await last.getAttribute('aria-pressed'),'false');
 await btn('下一步',player).click();await btn('重头看',player).click();assert.ok(await btn('上一步',player).isDisabled());
 const chooser=label('选择变化');if(await chooser.locator('option').count()>1)await chooser.selectOption({index:1});
 await btn('下一步',player).click();await capture('opening');
 pass('无课时状态与授权条件、外部课程入口、开局变化切换、直达和逐手回放');
 await p.locator('#theme-toggle').click();await s.route('home','.home-direction-box');
 assert.match(await p.locator('.home-direction-box').innerText(),/减少一步漏杀/);await capture('return-to-study');
 const profile=await s.call('/api/coach-v1/profile');assert.ok(profile.training.attempts>=3);pass('回到学习中心：目标和训练记录保留，画像获得真实练习证据');
});
