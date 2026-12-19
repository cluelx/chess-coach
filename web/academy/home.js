/* Daily desk. Every exercise, level, plan and result comes from existing endpoints. */
(() => {
  const {node:n, icon, button} = Academy;
  const href=(url,title,cls='')=>{const a=n('a',cls,title);a.href=url;return a};
  function line(id,url,title,subtitle) {
    const a=href(url,'','desk-link'),text=n('span');
    text.append(n('strong','',title),n('small','',subtitle));
    a.append(icon(id),text,icon('next'));return a;
  }
  function desk(root,{boot,api,onLevel,openPuzzle}) {
    const view=n('section','home study-home');
    const head=n('header','desk-heading'), calendar=n('time','desk-date');
    const now=new Date();
    calendar.dateTime=now.toLocaleDateString('sv-SE');
    calendar.textContent=now.toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'});
    head.append(n('h1','','学习首页'),calendar);
    const spread=n('div','desk-spread'), sheet=n('div','desk-board'), boardHost=n('div','desk-position');
    const caption=n('div','desk-caption'), identifier=n('span'),prev=button('prev','上一道推荐',()=>draw(index-1),true),
      next=button('next','下一道推荐',()=>draw(index+1),true),counter=n('span','desk-count');
    caption.append(identifier,prev,counter,next);
    sheet.append(boardHost,caption);
    const feature=n('section','desk-feature'), mark=n('div','desk-bookmark');
    mark.append(icon('note'),n('span','','推荐练习'));
    const heading=n('h2','','读取今日练习…'),detail=n('p','desk-detail'),description=n('p','desk-reason');
    heading.setAttribute('aria-live','polite');
    const start=button('arrow','开始解题',()=>{
      if(!puzzles[index]||document.querySelector('.training-puzzle-overlay'))return;
      openPuzzle(puzzles[index],{next:puzzles.length>1?()=>start.click():null,onResult:result=>{
        if(!view.isConnected)return;
        if(result.stats)stats(result.stats);
        if(puzzles.length>1)draw(index+1);
      }});
    });
    start.disabled=true;start.classList.add('primary','desk-start');start.append(start.querySelector('svg'));
    const action=n('div','desk-actions');
    action.append(start,href('#/practice','按档练习','desk-text-link'));
    feature.append(mark,heading,detail,description,action);
    const total=n('section','desk-progress');
    const progressTitle=n('div','desk-progress-title');
    const row=n('div','desk-numbers');
    const plan=href('#/study-plan','我的学习计划','desk-plan');
    plan.append(icon('next'));
    progressTitle.append(n('h3','','练习记录'),plan);
    const target=n('div','desk-goal');
    total.append(progressTitle,row,target);
    const stats=data=>{
      row.replaceChildren();
      for(const [name,value] of [['今天已练',data.today_attempts],['今日答对',data.today_correct],['累计练习',data.attempts]]){
        const stat=n('div');stat.append(n('span','',name),n('b','',Number(value||0).toLocaleString()),n('small','',' 题'));row.append(stat);
      }
    };
    stats(boot.stats);
    const resume=n('section','desk-resume');
    const review=line('review','#/review','导入对局复盘','粘贴 PGN，或从棋谱平台导入');
    const again=line('courses','#/courses','国际象棋教程','按主题查看规则、开局和战术');
    resume.append(review,again);
    const right=n('div','desk-notes');
    right.append(feature,total,resume);
    spread.append(sheet,right);
    const band=n('nav','desk-paths');
    band.setAttribute('aria-label','继续学习');
    for(const [id,url,t] of [['note','#/first-game','国际象棋入门'],['courses','#/academy-courses','本地课程中心'],['agent','#/agent','问教练'],['openings','#/openings','经典开局'],['video','#/video','视频识谱'],['training','#/study-plan','我的学习计划'],['library','#/library','题库筛选']]){
      const a=href(url,t);a.prepend(icon(id));band.append(a);
    }
    const lower=n('section','desk-controls'),levels=n('details','desk-levels'),summary=n('summary');
    const current=boot.levels.find(item=>item.id===boot.learner.level);
    summary.append(n('strong','','练习档位'),n('span','',(current?.name||'未选')+' · '+(current?.rating||[]).join('–')),icon('next'));
    const choices=n('div','desk-choices');
    for(const level of boot.levels){
      const b=n('button','desk-level');b.type='button';
      b.setAttribute('aria-pressed',String(level.id===boot.learner.level));
      b.append(n('b','',level.name),n('small','',level.sub),n('span','',level.desc),n('small','','难度 '+level.rating.join('–')));
      b.onclick=async()=>{
        if(level.id===boot.learner.level){levels.open=false;return}
        for(const cell of choices.children)cell.disabled=true;
        try{await onLevel(level)} finally{for(const cell of choices.children)cell.disabled=false}
      };
      choices.append(b);
    }
    levels.append(summary,choices);
    const direction=n('div');direction.dataset.homeDirection='1';
    lower.append(levels,direction);
    view.append(head,spread,band,lower);root.append(view);AcademyExperience.desk(view).catch(e=>AcademyExperience.err(view,e));
    let puzzles=[],index=0;
    function draw(num) {
      index=(num+puzzles.length)%puzzles.length;
      const item=puzzles[index];
      const game=new Chess(item.fen);
      const last=item.pre&&game.move({from:item.pre.slice(0,2),to:item.pre.slice(2,4),promotion:item.pre[4]||'q'});
      const side=game.turn()==='w'?'白':'黑';
      const board=new Board(boardHost,{fen:game.fen(),interactive:false,orientation:side==='白'?'white':'black'});
      if(last)board.setLastMove(last.from,last.to);
      boardHost.dataset.puzzle=item.id;
      const why=item.recommendation||{};
      mark.lastChild.textContent=why.due?'到期复习':why.wrong?'错题回顾':'推荐练习';
      heading.textContent='轮到'+side+'方走';
      detail.textContent=[item.rating==null?'难度未标定':'难度 '+item.rating, item.origin?.kind==='personal'?'来自个人复盘':'Lichess 战术题'].join('  ·  ');
      description.textContent=why.specific_tactical_evidence||why.due||why.wrong?why.explanation:'先观察对手刚走的一步，再找出最佳应对。';
      start.disabled=false;
      identifier.textContent=(item.origin?.kind==='personal'?'个人复习题':'题号 '+item.id);
      counter.textContent=(index+1)+' / '+puzzles.length;prev.disabled=next.disabled=puzzles.length<2;
      boardHost.classList.remove('pending');caption.hidden=false;
    }
    caption.hidden=true;boardHost.classList.add('pending');
    function empty(message){
      boardHost.classList.remove('pending');
      boardHost.replaceChildren(icon('library'),n('p','',message));
      heading.textContent='暂时没有推荐题';description.textContent='可以调整练习档位，或从题库选择主题。';
      start.hidden=true;action.prepend(href('#/library','打开题库','btn primary'));
    }
    api('/api/training/recommendations?mode=mixed&limit=5').then(data=>{
      if(!view.isConnected)return;
      puzzles=data.items||[];
      if(puzzles.length)draw(0);else empty(data.empty_reason||'当前档位暂无匹配题目。');
    }).catch(()=>empty('未能读取练习。请检查本地题库。'));
    api('/api/review/saved').then(data=>{
      const last=data.items?.[0];if(!view.isConnected||!last)return;
      review.replaceWith(line('review','#/review?review_id='+last.id+'&ply='+last.ply,'继续上次复盘',
        (last.headers?.White||'白方')+' vs '+(last.headers?.Black||'黑方')+' · 第 '+last.ply+' 手'));
    }).catch(()=>{review.querySelector('small').textContent='复盘记录暂不可用，仍可以导入新对局'});
    LearningSystem.home(root); // First-run questionnaire remains independent of the curriculum summary.
    api('/api/coach/plan').then(async plan=>{
      if(plan.revision){
        if(!view.isConnected)return;
        const tasks=Object.values(plan.days).flatMap(d=>d.tasks),done=tasks.filter(t=>plan.completed[t.id]).length;
        target.append(href('#/study-plan','学习计划 · 已完成 '+done+' / '+tasks.length));
        if(again.isConnected)again.replaceWith(line('training','#/study-plan','继续当前计划','第 '+plan.revision+' 版'));
        return;
      }
      const data=await api('/api/academy/plans');
      if(!view.isConnected)return;
      const current=data.active;
      if(current){
        const tasks=current.tasks||[],finished=tasks.filter(t=>data.statuses?.[t.id]?.value==='completed').length;
        const bar=n('progress');bar.max=Math.max(tasks.length,1);bar.value=finished;bar.setAttribute('aria-label','学习计划进度');
        target.append(n('span','',current.title),bar,n('span','',finished+' / '+tasks.length));
        if(again.isConnected)again.replaceWith(line('training','#/study-plan?version='+current.id,'继续当前计划',current.title));
      }else if(data.draft){target.append(href('#/study-plan?version='+data.draft.id,'查看待采用计划：'+data.draft.title));}
    }).catch(()=>{target.append(href('#/study-plan','学习计划暂不可用，打开重试'));});
    api('/api/learning-v5/library?limit=1').then(data=>{
      const item=data.items?.[0];if(!view.isConnected||!item||!again.isConnected||!/^[a-f0-9]{32}$/.test(item.id))return;
      again.replaceWith(line('favorites','#/favorites/'+item.id,'最近收藏与课程',item.title));
    }).catch(()=>{});
  }
  window.StudyDesk={render:desk};
})();
