const {run,assert,output}=require('./fixture.cjs');
run('decisions',async(s,p)=>{
 await s.route('review','.rv-paste');const h=p.locator('.rv-paste');await h.locator('textarea').fill('[White "Demo A"]\n[Black "Demo B"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0');await h.locator('select').nth(0).selectOption('black');await h.locator('select').nth(1).selectOption('10');
 const request=p.waitForResponse(x=>x.url().endsWith('/api/review'),{timeout:90000});await p.getByRole('button',{name:'开始复盘',exact:true}).click();
 const data=await (await request).json();await p.locator('.academy-decisions').waitFor();
 const expected=data.moves.filter(x=>x.best?.uci&&x.best.uci!==x.uci),box=p.locator('.academy-decisions');
 assert.equal(await box.locator('.training-task').count(),expected.length);await box.getByRole('button',{name:'互动复盘'}).click();
 const dlg=p.getByRole('dialog',{name:'互动复盘'});await dlg.waitFor();assert.ok(!(await dlg.innerText()).includes('实战 '+expected[0].san+'；'));await s.shot('p0','decisions-hidden');
 await dlg.getByRole('button',{name:'揭晓对照'}).click();assert.ok((await dlg.innerText()).includes(expected[0].best.san));await s.shot('p0','decisions-reveal');await dlg.getByRole('button',{name:'返回普通复盘'}).click();
 await box.getByLabel('逐步复盘执子').selectOption('black');await box.getByLabel('逐步对照筛选').selectOption('own');assert.equal(await box.locator('.training-task').count(),expected.filter(x=>x.side==='black').length);output('decisions'+(s.native?'-desktop':''),{moves:data.moves.length,nonfirst:expected.length,legal:true,hiddenThenRevealed:true});
},{native:process.argv.includes('--native')}).catch(e=>{console.error(e.message);process.exitCode=1});
