/* Daily desk. Every exercise, level, plan and result comes from existing endpoints. */
(() => {
  const {node:n, icon} = Academy;
  const href=(url,title,cls='')=>{const a=n('a',cls,title);a.href=url;return a};
  function line(id,url,title,subtitle) {
    const a=href(url,'','desk-link'),text=n('span');
    text.append(n('strong','',title),n('small','',subtitle));
    a.append(icon(id),text,icon('next'));return a;
  }
  function desk(root,{api,openPuzzle,boot,onLevel}) {
    const view=n('section','home study-home');
    const head=n('header','desk-heading'), calendar=n('time','desk-date');
    const now=new Date();
    calendar.dateTime=now.toLocaleDateString('sv-SE');
    calendar.textContent=now.toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'});
    head.append(n('h1','','今天，想从哪里开始？'),calendar);
    const spread=n('div','daily-layout'),nav=n('nav','daily-links'),sheet=n('section','daily-sheet');
    nav.setAttribute('aria-label','学习入口');
    nav.append(line('agent','#/agent','AI 教练','找课程、导入课程、制定计划'),
      line('training','#/training','学习计划','继续今天的任务，复习错题'),
      line('library','#/review?import=1','棋局导入','粘贴 PGN 或同步平台对局'),
      line('review','#/review','复盘分析','回看对局，找出关键转折'));
    const left=n('div','daily-left'),direction=n('div');
    direction.dataset.homeDirection='';
    left.append(nav,direction);
    spread.append(left,sheet);view.append(head,spread);root.append(view);
    LearningSystem.home(left);
    AcademyExperience.desk(left);
    const level=n('select'),label=n('label','daily-level','练习档位');
    for(const l of boot.levels)level.add(new Option(l.name+' · '+l.rating.join('–'),l.id,false,l.id===boot.learner.level));
    level.onchange=async()=>{
      level.disabled=true;
      try{await onLevel(boot.levels.find(l=>String(l.id)===level.value));}
      finally{level.disabled=false;level.value=boot.learner.level;}
    };
    label.append(level);left.querySelector('.desk-more').append(label);
    sheet.textContent='正在读取每日一题…';
    api('/api/training/daily').then(({day,puzzle})=>{
      if(!view.isConnected)return;
      sheet.replaceChildren();sheet.dataset.day=day;sheet.dataset.puzzle=puzzle.id;
      openPuzzle(puzzle,{inline:sheet});
    }).catch(()=>{
      sheet.replaceChildren(n('p','','每日一题暂不可用。'),href('#/library','打开题库','btn'));
    });
  }
  window.StudyDesk={render:desk};
})();
