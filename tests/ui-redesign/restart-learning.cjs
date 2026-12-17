/* Restart the real application using the same synthetic profile, never the user's DB. */
const {run,assert,output}=require('./fixture.cjs');
const native=process.argv.includes('--native');
run('restart-learning',async(s,p)=>{
 const guard='.academy-help:not([data-mode-detail])';
 await s.route('home');const guide=p.locator(guard);
 await guide.getByRole('button',{name:'切换专业模式',exact:true}).click();await guide.getByRole('button',{name:'知道了',exact:true}).click();
 await p.waitForFunction(async()=>!!(await window.AcademyExperience.read('help','home'))?.seen);
 await s.route('first-game');await p.getByLabel('跳到知识点').selectOption('3');await p.getByRole('button',{name:'下一着',exact:true}).click();
 await p.waitForFunction(async()=>{const x=await window.AcademyExperience.read('position','first-game');return x?.section===3&&x?.step===1});
 await s.stop();await s.launch();const q=s.page;await s.route('home');
 await q.waitForFunction(()=>document.documentElement.dataset.learningMode==='pro'&&document.querySelector('.academy-help:not([data-mode-detail])')&&!document.querySelector('.academy-help:not([data-mode-detail])').open);
 await s.route('first-game');await q.waitForFunction(()=>document.querySelector('.fg-lesson')?.dataset.section==='3'&&document.querySelector('.fg-lesson')?.dataset.ply==='1');
 assert.equal(await q.getByLabel('跳到知识点').inputValue(),'3');output('restart-learning-'+(native?'desktop':'source'),{boots:2,proAfterRestart:true,guideDismissedAfterRestart:true,restoredSection:4,restoredPly:1});
},{native}).catch(e=>{console.error(e.stack);process.exitCode=1});
