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
    const wrongs=make('section',null,'training-section'),status=make('p');
    host.classList.add('training-page');
    host.replaceChildren(status,wrongs);
    status.setAttribute('role','status');
    let refreshVersion=0;
    const safe=fn=>async()=>{try{await fn();}catch(e){status.textContent=e.message;}};
    async function refresh(){
      if(!host.isConnected){currentRefresh=null;return;}const version=++refreshVersion;
      const r=await api('/reviews');
      if(!host.isConnected||version!==refreshVersion)return;
      status.textContent='';
      wrongs.replaceChildren(make('h2','错题与间隔复习'));
      if(!r.items.length)wrongs.append(make('p','完成练习后，会在这里显示复习日程。','muted'));
      const panel=make('details',null,'wrong-book-filter');panel.append(make('summary','筛选错题：主题、来源、时间、错误次数'));wrongs.append(panel);const group=make('div',null,'board-tools'),allRows=[];panel.append(group);const criteria={};for(const [key,title,choices] of [['theme','错题主题',null],['source','错题来源',[['','全部来源'],['lichess','题库'],['personal','个人失误']]],['days','练习时间',[['0','不限'],['7','近七天'],['30','近三十天']]],['count','至少错误次数',null]]){const l=make('label',title),input=make(choices?'select':'input');input.setAttribute('aria-label',title);if(choices)for(const [v,t] of choices)input.add(new Option(t,v));else if(key==='count'){input.type='number';input.min=0;input.value='0'}l.append(input);group.append(l);criteria[key]=input;input.oninput=filterWrong;input.onchange=filterWrong;}
      const tally=make('span','');panel.append(tally);function filterWrong(){let count=0;for(const {row,item} of allRows){const ts=item.last_practice||0,ty=criteria.theme.value.toLowerCase().trim();const match=(!criteria.source.value||item.puzzle_key.startsWith(criteria.source.value+':'))&&(!ty||JSON.stringify(item.puzzle?.themes||item.puzzle?.themes_zh||[]).toLowerCase().includes(ty))&&(!Number(criteria.days.value)||Date.now()/1000-ts<Number(criteria.days.value)*86400)&&(item.error_count||0)>=Number(criteria.count.value||0);row.hidden=!match;if(match)count++}tally.textContent=count+' 道匹配';}
      for(const item of r.items){const row=make('div',null,'training-task');allRows.push({row,item});row.append(make('span',`${item.puzzle?.origin.kind==='personal'?'个人复盘':item.puzzle_key} · 错误着法 ${item.error_count||0} 次 · 复习失误 ${item.lapses} 次 · 连续独立完成 ${item.streak} 次 · ${item.state==='archived'?'已归档':new Date(item.due_at*1000).toLocaleString()}`));
        if(item.available){const start=make('button','再练一次','btn sm');start.onclick=()=>openPuzzle(item.puzzle,{onResult:()=>refresh().catch(e=>status.textContent=e.message)});row.append(start);}else row.append(make('span','来源已失效，历史仍保留'));
        if(item.available){const analyse=make('button','分析棋盘','btn sm');analyse.onclick=()=>window.AnalysisBoard.open({type:'puzzle',puzzle_id:item.puzzle_key.startsWith('personal:')?item.puzzle_key:item.puzzle_key.replace('lichess:','')},'white',{route:location.hash,label:'返回错题'});row.append(analyse);}
        const manage=make('button',item.state==='archived'?'恢复复习':'归档','btn sm');manage.onclick=safe(async()=>{if(!confirm('确认修改这道题的复习状态？'))return;await api('/reviews/state',{puzzle_key:item.puzzle_key,state:item.state==='archived'?'learning':'archived',confirmed:true});await refresh();});row.append(manage);wrongs.append(row);}filterWrong();
    }
    currentRefresh=()=>refresh().catch(e=>status.textContent=e.message);
    await currentRefresh();
  }};
})();
