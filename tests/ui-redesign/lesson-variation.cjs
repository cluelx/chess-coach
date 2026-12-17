const {run,assert,output}=require('./fixture.cjs');
run('lesson-variation',async(s,p)=>{
 await s.route('first-game');await p.getByLabel('跳到知识点').selectOption('3');const base=await p.locator('.fg-lesson').getAttribute('data-fen');await p.getByText('棋盘辅助与术语',{exact:true}).click();await p.getByLabel('棋类术语').selectOption('吃过路兵');await p.getByText(/只有紧接着这一步有机会过路吃/).waitFor();await p.getByRole('button',{name:'试走变化'}).click();
 const dlg=p.getByRole('dialog',{name:'试走课程变化'});const u=await p.evaluate(f=>new Chess(f).moves({verbose:true})[0],base);
 await dlg.getByLabel('教学标注').selectOption('attacked');await dlg.getByText(/几何攻击线/).waitFor();await dlg.getByLabel('教学标注').selectOption('none');for(const sq of [u.from,u.to])await dlg.locator('[data-sq="'+sq+'"]').click();await dlg.getByText(u.san,{exact:true}).waitFor();
 await dlg.getByRole('button',{name:'翻转'}).click();await dlg.getByRole('button',{name:'返回原课程'}).click();assert.equal(await p.locator('.fg-lesson').getAttribute('data-fen'),base);await s.shot('experience','course-return');output('course-variation'+(s.native?'-desktop':''),{baseRestored:true,legalMove:u.san,glossary:true,flipped:true});
},{native:process.argv.includes('--native')}).catch(e=>{console.error(e.stack);process.exitCode=1});
