const {run,assert,output,delay}=require('./fixture.cjs');
run('learning-entry',async(s,p)=>{
 await p.getByLabel('当前水平').selectOption('从零开始');await p.getByLabel('学习目标',{exact:true}).fill('学会将军');await p.getByLabel('每天可投入分钟数').fill('25');
 await p.getByRole('button',{name:'保存学习档案'}).click();await p.getByRole('button',{name:'请教练为我制定计划'}).waitFor();
 assert.equal((await s.call('/api/training/plan')).plan,null);assert.ok(!s.requests.some(([m,u])=>m==='POST'&&u.includes('/agent')));await s.shot('experience','entry');
 await p.getByRole('link',{name:'先自由探索'}).click();await p.locator('.fg-lesson[data-section]').waitFor();await p.getByLabel('跳到知识点').selectOption('3');await p.getByRole('button',{name:'下一着',exact:true}).click();
 await p.waitForFunction(()=>document.querySelector('.fg-lesson')?.dataset.ply==='1');await delay(180);await p.reload();await p.waitForFunction(()=>document.querySelector('.fg-lesson')?.dataset.section==='3'&&document.querySelector('.fg-lesson')?.dataset.ply==='1');await s.shot('experience','restored-lesson');
 await s.route('diagnostics');await p.getByRole('button',{name:'棋风偏好'}).click();await p.getByRole('button',{name:'开放中心'}).click();await p.getByRole('button',{name:'先巩固中心'}).click();await p.getByText('已保存诊断').waitFor();
 assert.equal((await s.call('/api/academy/notes/diagnosis/style')).value.correct,null);await s.route('home');const guide='.academy-help:not([data-mode-detail])',g=p.locator(guide);await g.waitFor();await g.getByRole('button',{name:'切换专业模式'}).click();await g.getByRole('button',{name:'知道了'}).click();
 await p.reload();await p.waitForFunction(()=>document.documentElement.dataset.learningMode==='pro');assert.equal(await p.locator(guide).getAttribute('open'),null);output('onboarding-experience'+(s.native?'-desktop':''),{checks:9,autoCalled:false,autoPlan:false,section:3,step:1,styleWasNotScored:true,persistentDensity:'pro'});
},{native:process.argv.includes('--native')}).catch(e=>{console.error(e.stack);process.exitCode=1});
