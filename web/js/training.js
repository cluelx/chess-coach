/* Reuse the existing puzzle modal; only training data and plan controls live here. */
(function(){
  let currentRefresh=null;
  window.addEventListener('training-plan-updated',()=>currentRefresh?.());
  const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  async function api(path,body,method='POST',keepalive=false){const r=await fetch('/api/training'+path,body===undefined?{}:{method,headers:{'content-type':'application/json'},body:JSON.stringify(body),keepalive});const j=await r.json();if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:JSON.stringify(j.detail));return j;}
  window.TrainingTracker={
    start(puzzle,taskId){return api('/sessions',{puzzle_key:puzzle.training_key||'lichess:'+puzzle.id,task_id:taskId||null,learning_v2:true});},
    action(id,kind,uci=null,requestId=crypto.randomUUID()){return api('/sessions/'+id+'/'+kind,{request_id:requestId,uci},'POST',kind==='abandon');},
    requestId:()=>crypto.randomUUID()
  };
  function proposalCard(proposal,onApplied){
    const card=make('section',null,'card training-proposal');const config=proposal.config;
    card.append(make('h3','训练计划调整草案'),make('p',config.goal),make('p',`${config.days} 天 · 每天 ${config.daily_count} 道独立完成 · 难度 ${config.rating_min}–${config.rating_max}`),make('p','主题：'+(config.themes.join('、')||'基础混合')),
      make('p',proposal.reason?.summary||'根据本地训练证据提出，尚未应用。','muted'));
    const apply=make('button','确认应用计划','btn primary');apply.type='button';card.append(apply);
    apply.onclick=async()=>{if(!confirm('确认采用这个版本的训练计划？旧版本和练习历史会保留。'))return;apply.disabled=true;
      try{await api('/plan',{config,base_revision:proposal.base_revision,confirmed:true});card.append(make('p','计划已应用。'));onApplied?.();window.dispatchEvent(new Event('training-plan-updated'));}
      catch(e){card.append(make('p',e.message,'feedback show bad'));apply.disabled=false;}};
    return card;
  }
  window.TrainingPage={proposalCard,async render(host,openPuzzle){
    host.replaceChildren();host.classList.add('training-page');const params=new URLSearchParams(location.hash.split('?')[1]||'');const reviewId=Number(params.get('review_id'))||null;
    host.append(make('h1','个性化训练'),make('p','复用本地战术题和个人已验证失误。题目独立完成、提示与错误分别记录；训练进步与实战表现分开观察。','lead'));
    const status=make('p','读取训练证据中…');status.setAttribute('role','status');host.append(status);
    const goalSection=make('section',null,'card'),progress=make('section',null,'card'),suggestion=make('div'),practice=make('section',null,'card'),wrongs=make('section',null,'card'),history=make('section',null,'card'),diagnostics=make('details',null,'training-diagnostics');diagnostics.append(make('summary','开发者诊断：依据、历史计划、复习日程与逐步答案'));
    const layout=make("div",null,"training-layout");
    goalSection.className="training-goal";progress.className="training-status";
    status.className="room-status";
    for(const node of [practice,wrongs,history])node.className="training-section";
    const right=make("section",null,"training-track");
    right.append(progress,suggestion);layout.append(goalSection,right);
    host.append(layout,practice,wrongs,history,diagnostics);
    const resourceTasks=make('section',null,'training-section');host.append(resourceTasks);window.LearningSystem?.renderTasks(resourceTasks);
    const resourceId=params.get('resource_id');if(resourceId&&window.LearningSystem){try{const selected=await window.LearningSystem.api('/api/learning-v5/resources/'+encodeURIComponent(resourceId)+'/exercise');if(host.isConnected)openPuzzle(selected,{onResult:()=>window.LearningSystem.renderTasks(resourceTasks)});}catch(e){status.textContent=e.message;}}
    const goal=make('input'),daily=make('input'),days=make('input'),themes=make('input'),lo=make('input'),hi=make('input'),preview=make('button','预览计划','btn sm');
    goal.setAttribute('aria-label','训练目标');goal.maxLength=500;daily.type=days.type=lo.type=hi.type='number';daily.min=days.min='1';daily.max='30';days.max='28';lo.min=hi.min='0';lo.max=hi.max='4000';themes.placeholder='多个主题用英文逗号分隔，可留空';
    preview.classList.add('primary');
    const fields=make('div',null,'training-form');for(const [label,input]of [['训练目标',goal],['每天独立完成题数',daily],['计划天数',days],['主题标签',themes],['难度下限',lo],['难度上限',hi]]){const l=make('label',label);l.append(input);fields.append(l);}goalSection.append(make('h2','训练目标与计划'),fields,preview);
    const controls=make('div',null,'board-tools'),filter=make('select'),mode=make('select'),min=make('input'),max=make('input'),find=make('button','更新推荐','btn sm'),items=make('div',null,'quiz-list');filter.setAttribute('aria-label','练习主题');mode.setAttribute('aria-label','练习来源');min.type=max.type='number';min.placeholder='难度下限（可选）';max.placeholder='难度上限（可选）';min.setAttribute('aria-label','推荐难度下限');max.setAttribute('aria-label','推荐难度上限');
    for(const [key,title]of [['mixed','画像与混合推荐'],['due','到期复习'],['wrong','错题'],['personal','个人复盘题']])mode.add(new Option(title,key));controls.append(filter,mode,min,max,find);practice.append(make('h2',reviewId?'本盘针对性练习':'练习推荐'),controls,items);
    let data=null,editing=false,activeTask=null,refreshVersion=0,listVersion=0,previewPending=false;
    const safe=fn=>async()=>{try{await fn();}catch(e){status.textContent=e.message;}};
    async function list(){
      const version=++listVersion;items.replaceChildren(make('p','正在为当前条件选题…','muted'));
      let query=new URLSearchParams({mode:mode.value,limit:'10'});if(filter.value)query.set('themes',filter.value);if(min.value)query.set('rating_min',min.value);if(max.value)query.set('rating_max',max.value);if(reviewId)query.set('review_id',reviewId);
      const rec=await api('/recommendations?'+query);if(version!==listVersion||!host.isConnected)return;items.replaceChildren();
      if(!rec.items.length)items.append(make('p',rec.empty_reason,'muted'));
      for(const p of rec.items){const row=make('div',null,'quiz-item');row.append(make('span',p.origin.kind==='personal'?'个人复盘':'Lichess','idx'),make('div',`${p.rating===null?'未标定难度':'难度 '+p.rating} · ${p.themes.slice(0,3).join(' / ')}\n${p.recommendation.explanation}`,'meta'));const b=make('button','开始','btn sm');b.onclick=()=>openPuzzle(p,{taskId:activeTask,onResult:()=>refresh().catch(e=>status.textContent=e.message)});row.append(b);items.append(row);}
    }
    find.onclick=safe(async()=>{activeTask=null;await list();});filter.onchange=()=>{activeTask=null;};mode.onchange=()=>{activeTask=null;};
    function renderPlan(){
      progress.replaceChildren(make('h2','任务与进度'));
      if(!data.plan){progress.append(make('p','尚未创建正式计划。可以直接练习，或先预览并确认计划。'));return;}
      progress.append(make('p',data.plan.goal),make('p',`${data.progress.completed} / ${data.progress.target} 道独立完成 · 版本 ${data.revision}${data.progress.carried_completed?' · 保留 '+data.progress.carried_completed+' 道已完成进度':''}`));
      const today=new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'});
      for(const t of data.tasks){const row=make('div',null,'training-task');row.append(make('span',`${t.day} · ${t.theme||'混合'} · ${t.completed}/${t.target} · ${t.status==='completed'?'已完成':'待完成'}`));
        if(t.status!=='completed'&&t.day<=today){const b=make('button','练习此任务','btn sm');b.onclick=safe(async()=>{activeTask=t.id;mode.value='mixed';filter.value=t.theme||'';min.value=data.plan.config.rating_min;max.value=data.plan.config.rating_max;await list();practice.scrollIntoView({block:'start'});});row.append(b);}const seen=new Set();for(const a of t.attempts||[]){if(seen.has(a.puzzle_key))continue;seen.add(a.puzzle_key);const revisit=make('button',a.puzzle_key+' · '+(a.status==='viewed'?'已看解答':a.correct?'独立完成':a.status==='completed'?'辅助完成':'有练习记录')+' · 重做','btn sm');revisit.onclick=()=>openPuzzle(a.puzzle,{onResult:()=>refresh()});row.append(revisit);}progress.append(row);}
    }
    async function refresh(){
      if(!host.isConnected){currentRefresh=null;return;}const version=++refreshVersion;
      const [p,r,h]=await Promise.all([api('/plan'),api('/reviews'),api('/history?limit=30')]);if(!host.isConnected||version!==refreshVersion)return;data=p;
      if(activeTask&&!p.tasks.some(t=>t.id===activeTask&&t.status==='pending'))activeTask=null;
      status.textContent=`${p.summary.attempts} 次练习 · ${p.summary.unique_puzzles} 道题 · ${p.summary.unassisted_correct} 次独立完成 · 近期 ${p.summary.recent_samples} 次独立完成率 ${p.summary.recent_accuracy===null?'暂无样本':Math.round(p.summary.recent_accuracy*100)+'%'}`;
      if(!editing){const c=p.plan?.config||p.suggestion.config;goal.value=c.goal;daily.value=c.daily_count;days.value=c.days;themes.value=c.themes.join(',');lo.value=c.rating_min;hi.value=c.rating_max;}
      renderPlan();if(!editing&&!previewPending)suggestion.replaceChildren(proposalCard(p.suggestion,()=>refresh()));
      wrongs.replaceChildren(make('h2','错题与间隔复习'));
      if(!r.items.length)wrongs.append(make('p','完成练习后，会在这里显示复习日程。','muted'));
      const panel=make('details',null,'wrong-book-filter');panel.append(make('summary','筛选错题：主题、来源、时间、错误次数'));wrongs.append(panel);const group=make('div',null,'board-tools'),allRows=[];panel.append(group);const criteria={};for(const [key,title,choices] of [['theme','错题主题',null],['source','错题来源',[['','全部来源'],['lichess','题库'],['personal','个人失误']]],['days','练习时间',[['0','不限'],['7','近七天'],['30','近三十天']]],['count','至少错误次数',null]]){const l=make('label',title),input=make(choices?'select':'input');input.setAttribute('aria-label',title);if(choices)for(const [v,t] of choices)input.add(new Option(t,v));else if(key==='count'){input.type='number';input.min=0;input.value='0'}l.append(input);group.append(l);criteria[key]=input;input.oninput=filterWrong;input.onchange=filterWrong;}
      const tally=make('span','');panel.append(tally);function filterWrong(){let count=0;for(const {row,item} of allRows){const ts=item.last_practice||0,ty=criteria.theme.value.toLowerCase().trim();const match=(!criteria.source.value||item.puzzle_key.startsWith(criteria.source.value+':'))&&(!ty||JSON.stringify(item.puzzle?.themes||item.puzzle?.themes_zh||[]).toLowerCase().includes(ty))&&(!Number(criteria.days.value)||Date.now()/1000-ts<Number(criteria.days.value)*86400)&&(item.error_count||0)>=Number(criteria.count.value||0);row.hidden=!match;if(match)count++}tally.textContent=count+' 道匹配';}
      for(const item of r.items){const row=make('div',null,'training-task');allRows.push({row,item});row.append(make('span',`${item.puzzle?.origin.kind==='personal'?'个人复盘':item.puzzle_key} · 错误着法 ${item.error_count||0} 次 · 复习失误 ${item.lapses} 次 · 连续独立完成 ${item.streak} 次 · ${item.state==='archived'?'已归档':new Date(item.due_at*1000).toLocaleString()}`));
        if(item.available){const start=make('button','再练一次','btn sm');start.onclick=()=>openPuzzle(item.puzzle,{onResult:()=>refresh().catch(e=>status.textContent=e.message)});row.append(start);}else row.append(make('span','来源已失效，历史仍保留'));
        if(item.available){const analyse=make('button','分析棋盘','btn sm');analyse.onclick=()=>window.AnalysisBoard.open({type:'puzzle',puzzle_id:item.puzzle_key.startsWith('personal:')?item.puzzle_key:item.puzzle_key.replace('lichess:','')},'white',{route:location.hash,label:'返回错题'});row.append(analyse);}
        const manage=make('button',item.state==='archived'?'恢复复习':'归档','btn sm');manage.onclick=safe(async()=>{if(!confirm('确认修改这道题的复习状态？'))return;await api('/reviews/state',{puzzle_key:item.puzzle_key,state:item.state==='archived'?'learning':'archived',confirmed:true});await refresh();});row.append(manage);wrongs.append(row);}filterWrong();
      history.replaceChildren(make('h2','重复练习历史'));
      if(!h.items.length)history.append(make('p','完成第一道题后，可在这里查看用时、提示和每步记录。','muted'));
      for(const s of h.items){const detail=make('details');const outcome=s.status==='abandoned'?'中途退出':s.correct?'独立完成':s.status==='active'?'练习中':'有错误或使用提示';detail.append(make('summary',`${new Date(s.started_at*1000).toLocaleString()} · ${s.puzzle_key} · ${outcome} · ${s.ms??0} ms`));const text=make('pre',JSON.stringify({errors:s.errors,hints:s.hints,error_types:s.error_types,result:s.result},null,2));detail.append(text);detail.addEventListener('toggle',()=>{if(detail.open&&!detail.dataset.loaded){detail.dataset.loaded='true';api('/sessions/'+s.id+'/history').then(x=>detail.append(make('pre',JSON.stringify(x,null,2)))).catch(e=>detail.append(make('p',e.message)));}});history.append(detail);}
      await list();
    }
    for(const field of [goal,daily,days,themes,lo,hi])field.oninput=()=>{editing=true;suggestion.replaceChildren(make('p','目标已修改，请先预览，再确认应用。','muted'));};
    preview.onclick=safe(async()=>{
      previewPending=true;preview.disabled=true;suggestion.replaceChildren(make('p','正在预览所填目标…','muted'));
      for(const field of [goal,daily,days,themes,lo,hi])field.disabled=true;
      try{const proposal=await api('/plan/preview',{goal:goal.value,daily_count:Number(daily.value),days:Number(days.value),themes:themes.value.split(',').map(x=>x.trim()).filter(Boolean),rating_min:Number(lo.value),rating_max:Number(hi.value)});suggestion.replaceChildren(proposalCard(proposal,()=>{editing=false;refresh();}));}
      finally{previewPending=false;preview.disabled=false;for(const field of [goal,daily,days,themes,lo,hi])field.disabled=false;}
    });
    diagnostics.addEventListener('toggle',()=>{if(diagnostics.open)api('/diagnostics').then(d=>{diagnostics.querySelector('pre')?.remove();diagnostics.append(make('pre',JSON.stringify(d,null,2)));}).catch(e=>status.textContent=e.message);});
    currentRefresh=()=>{editing=false;refresh().catch(e=>status.textContent=e.message);};
    try{const meta=await api('/meta');filter.add(new Option('全部主题',''));for(const t of meta.themes)filter.add(new Option(t,t));await refresh();}catch(e){status.textContent=e.message;}
  }};
})();
