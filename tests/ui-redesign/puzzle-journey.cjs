/* Run --baseline on untouched V2; same gestures on the candidate. */
const {run,assert,output,delay}=require('./fixture.cjs');
const old=process.argv.includes('--baseline');
run('p0-multi',async(s,p)=>{
 const r={},btn=(x,h=p)=>h.getByRole('button',{name:x,exact:true}).first();
 await s.route('training','.training-form');if(s.native)await s.electron.evaluate(({dialog})=>{dialog.showMessageBoxSync=()=>0});p.on('dialog',d=>d.accept());
 const inputs=p.locator('.training-form input');for(const [i,v]of ['分步训练','1','1','mateIn2','400','2100'].entries())await inputs.nth(i).fill(v);
 await btn('预览计划').click();await p.locator('.training-proposal').filter({hasText:'分步训练'}).waitFor();await btn('确认应用计划').click();const listed=p.waitForResponse(x=>x.url().includes('recommendations?')&&x.url().includes('mateIn2'));await btn('练习此任务').click();await listed;await delay(350);
 await btn('开始',p.locator('.quiz-item').first()).click();const dialog=p.getByRole('dialog',{name:'战术练习'});await dialog.waitFor();
 const ready=()=>p.waitForFunction(()=>window.__cc?.expect()&&![...document.querySelectorAll('dialog button')].find(b=>b.textContent==='提示')?.disabled);
 await ready();r.id=await p.evaluate(()=>__cc.id);
 async function move(u){const res=p.waitForResponse(x=>x.url().endsWith('/move'));for(const sq of [u.slice(0,2),u.slice(2,4)])await dialog.locator('[data-sq="'+sq+'"]').click();if(u[4])await dialog.locator('.promo button').nth('qrbn'.indexOf(u[4])).click();return (await res).json();}
 let d=await move(await p.evaluate(()=>__cc.expect()));assert.equal(d.status,'active');await ready();
 const fen=await p.evaluate(()=>__cc.fen());const bad=await p.evaluate(()=>new Chess(__cc.fen()).moves({verbose:true}).map(m=>m.from+m.to+(m.promotion||'')).find(x=>x!==__cc.expect()));
 assert.equal((await move(bad)).move_correct,false);await ready();r.retained=await p.evaluate(()=>__cc.fen())===fen;
 await s.shot('p0','multi-wrong-'+(old?'baseline':'candidate'));r.restartButton=await btn('从头重做',dialog).count();
 for(let i=0;i<8;i++){d=await move(await p.evaluate(()=>__cc.expect()));if(d.status!=='active')break;await ready();}
 r.outcome=d.status;await btn('关闭',dialog).click();await p.reload();await p.locator('.training-status').waitFor();const plan=await s.call('/api/training/plan');
 r.credited=plan.progress.completed;r.planListsIdentity=(await p.locator('.training-status').innerText()).includes(r.id);r.taskId=plan.tasks[0].id;
 output('multi-'+(old?'baseline':'candidate')+(s.native?'-desktop':''),r);console.log(JSON.stringify(r));
 assert.equal(r.retained,true);assert.equal(r.outcome,'completed');assert.equal(r.credited,old?0:1);assert.equal(r.planListsIdentity,!old);assert.equal(r.restartButton,old?0:1);
},{native:process.argv.includes('--native'),sourceRoot:old?require('path').join(process.env.ACADEMY_QA,'v2-source'):undefined}).catch(e=>{console.error(e.message);process.exitCode=1});
