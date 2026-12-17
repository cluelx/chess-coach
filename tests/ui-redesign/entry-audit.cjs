/* Observational P0 journey through the untouched V2 entry points; fixtures only. */
'use strict';
const {run,assert,output,delay}=require('./fixture.cjs');
(async()=>{
 const result={};
 for(const kind of ['zero','learner','intermediate']){
  await run('p0-'+kind,async(s,p)=>{
   const r=result[kind]={},button=(name,root=p)=>root.getByRole('button',{name,exact:true}).first();
   r.puzzles=s.health.puzzles;r.engine=s.health.engine;assert.equal(r.puzzles,34745);
   const prefs=await s.call('/api/learning-v5/preferences');r.empty=!(prefs.revision>0);
   await s.shot('p0',kind+'-home');
   if(kind==='zero'){
    await button('暂时跳过').click(); await p.getByRole('link',{name:'国际象棋入门',exact:true}).first().click();
    await p.waitForFunction(()=>location.hash==='#/first-game'&&document.querySelector('#app')?.innerText.includes('棋'));
    await delay(300);r.lesson=await p.locator('#app').innerText();r.lesson=r.lesson.slice(0,170);
    const buttons=p.locator('#app button:visible');r.lessonControls=(await buttons.allTextContents()).slice(0,30);
    const next=p.getByRole('button',{name:/下一步|下一着|前进/}).first();if(await next.count()&&await next.isEnabled())await next.click();
    await s.shot('p0','zero-lesson');await s.route('home');
    r.computerEntry=await p.getByRole('link',{name:/电脑对局|与电脑下棋/}).count();r.plan=!!(await s.call('/api/training/plan')).plan;
   }else if(kind==='learner'){
    await p.getByLabel('学习目标',{exact:true}).fill('减少漏子');await button('下一步').click();
    await p.getByLabel('每天可投入分钟数').fill('25');await button('下一步').click();await button('保存并查看学习建议').click();
    await button('预览初始训练计划').waitFor();r.saved=(await s.call('/api/learning-v5/preferences')).answers.minutes_per_day;r.planBefore=!!(await s.call('/api/training/plan')).plan;
    await button('预览初始训练计划').click();await p.locator('.training-proposal').waitFor();r.proposal=await p.locator('.training-proposal').innerText();await s.shot('p0','learner-plan');
    await s.route('practice');await p.getByRole('button',{name:/开始/}).first().click();const d=p.getByRole('dialog',{name:'战术练习'});await d.waitFor();await p.waitForFunction(()=>window.__cc?.expect());
    r.puzzleControls=(await d.getByRole('button').allTextContents()).map(x=>x.trim());r.canRestart=r.puzzleControls.some(x=>/从头|重新开始/.test(x));await s.shot('p0','learner-puzzle');
   }else{
    await s.route('review','.rv-paste');const h=p.locator('.rv-paste'),pgn='[White "Demo A"]\n[Black "Demo B"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0';
    await h.locator('textarea').fill(pgn);await h.locator('select').nth(0).selectOption('black');await h.locator('select').nth(1).selectOption('10');
    const resp=p.waitForResponse(x=>x.url().endsWith('/api/review'),{timeout:90000});await button('开始复盘').click();
    const d=await (await resp).json();await p.locator('.rv-workbench').waitFor();
    r.engine=d.engine.used;r.halfmoves=d.moves.length;r.nonfirst=d.moves.filter(m=>m.best?.uci&&m.best.uci!==m.uci).map(m=>({played:m.san,best:m.best.san,tag:m.tag}));
    r.momentCount=await p.locator('.rv-moment').count();r.interactiveReview=await p.getByRole('button',{name:/互动复盘/}).count();await s.shot('p0','intermediate-review');
   }
   r.scriptErrors=s.errors;output('learning-p0',result);console.log(kind,JSON.stringify(r).slice(0,380));
  });
 }
})().catch(e=>{console.error(e.message);process.exitCode=1});
