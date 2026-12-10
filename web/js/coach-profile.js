(function(){
  const labels={opening:"开局",middlegame:"中局",endgame:"残局",tactics:"战术",strategy:"战略",decision_habits:"决策习惯"};
  const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  async function api(path,body,method){const r=await fetch("/api/coach-v1"+path,body?{method:method||"POST",headers:{"content-type":"application/json"},body:JSON.stringify(body)}:method?{method}:{});const j=await r.json();if(!r.ok)throw Error(typeof j.detail==="string"?j.detail:JSON.stringify(j.detail||j));return j;}
  window.CoachProfile={async render(host){
    host.replaceChildren();host.classList.add("profile-page");host.append(make("h1","画像与长期记忆"),make("p","统计候选保留原始棋局和失误证据；至少三个不同棋局的重复证据才形成弱点候选。","lead"));
    const status=make("p","正在读取本地数据…");status.setAttribute("role","status");host.append(status);
    window.GameImport.mount(host, null, () => refresh());
    const metrics=make("div",null,"profile-grid"),memory=make("section",null,"card"),history=make("section",null,"card"),search=make("section",null,"card"),jobs=make("section",null,"card");host.append(metrics,memory,history,search,jobs);
    const safe=fn=>async()=>{try{await fn();}catch(e){status.textContent=e.message;}};
    const evidenceLink=(item,title)=>{const a=make("a",title||`第 ${item.ply} 半步 · ${item.loss_cp??"未知"} 厘兵损失`,"evidence");a.href="#/review?review_id="+item.review_id+"&ply="+item.ply;const row=make('span');row.append(a);const board=make('button','分析棋盘','btn sm');board.onclick=()=>window.AnalysisBoard.openReference('review',item.review_id,item.ply||0,{route:location.hash,label:'返回画像证据'});row.append(board);return row;};
    let current=null;
    async function refresh(){
      current=await api("/profile");metrics.replaceChildren();
      const reviewIds=new Map(current.games.map(g=>[g.id,g.review_id]));
      for(const metric of current.metrics){const card=make("section",null,"card");card.append(make("h3",labels[metric.name]),make("p",{candidate:"重复弱点候选",insufficient_evidence:"证据不足",no_repeated_signal:"暂无重复信号"}[metric.status]),make("p",`${metric.samples} 个可评估决策 · ${metric.games} 盘 · ${metric.affected_games} 盘出现问题 · 置信度 ${metric.confidence}（启发式）`));
        const details=make("details");details.append(make("summary",`证据与更新时间（${metric.evidence.length}）`),make("p",metric.updated_at?new Date(metric.updated_at*1000).toLocaleString():"尚无分析证据"));
        for(const e of metric.evidence){const id=reviewIds.get(e.game_id);if(id)details.append(evidenceLink({...e,review_id:id}));else details.append(make("p",e.position_id));}card.append(details);metrics.append(card);}
      status.textContent=`${current.games.length} 盘去重棋局 · ${current.practice.n} 次练习 · ${current.training?.unassisted_correct||0} 次独立完成（新版逐步校验，旧记录为客户端上报）`;
      renderMemories();renderGames();
    }
    function renderMemories(){
      memory.replaceChildren(make("h2","用户确认的长期记忆"));
      const kind=make("select"),text=make("textarea"),save=make("button","确认保存记忆","btn primary");
      for(const [id,label]of [["preference","学习偏好"],["goal","学习目标"],["important_dialogue","重要对话"]])kind.add(new Option(label,id));
      text.placeholder="明确填写希望教练记住的内容；聊天不会自动写入长期记忆。";
      memory.append(kind,text,save);save.onclick=safe(async()=>{if(!text.value.trim())return;if(!confirm("将这段内容保存为长期记忆？"))return;await api("/memories",{kind:kind.value,text:text.value,confirmed:true});await refresh();});
      for(const m of current.memories){const row=make("div",null,"profile-memory"),value=make("p",m.text),edit=make("button","修改","btn sm"),remove=make("button","删除","btn sm");row.append(value,edit,remove);memory.append(row);
        edit.onclick=safe(async()=>{const v=prompt("修改长期记忆",m.text);if(v===null||!v.trim())return;if(!confirm("确认更新这条记忆？"))return;await api("/memories/"+m.id,{kind:m.kind,text:v,confirmed:true},"PUT");await refresh();});
        remove.onclick=safe(async()=>{if(!confirm("删除这条记忆及其修订历史？"))return;await api("/memories/"+m.id+"?confirmed=true",null,"DELETE");await refresh();});}
    }
    const pgn=make("textarea"),file=make("input"),player=make("select"),preview=make("button","预览 PGN","btn sm"),importButton=make("button","确认导入","btn primary"),importStatus=make("pre"),gameList=make("div"),analyse=make("button","分析未分析棋局","btn sm"),sync=make("button","纳入已有复盘","btn sm");
    file.type="file";file.accept=".pgn,.txt";file.setAttribute("aria-label","批量 PGN 文件");file.onchange=async()=>{if(file.files[0]){if(file.files[0].size>2_000_000){status.textContent="每批最大2MB";return;}pgn.value=await file.files[0].text();}};
    player.add(new Option("本批均为我执白","white"));player.add(new Option("本批均为我执黑","black"));pgn.placeholder="粘贴多盘PGN（每批至多100盘，执棋颜色不同请分批导入）";pgn.maxLength=2_000_000;importButton.disabled=true;
    history.append(make("h2","历史棋局：去重导入与增量分析"),file,pgn,player,preview,importButton,sync,importStatus,analyse,gameList);
    const invalidate=()=>{importButton.disabled=true;};pgn.oninput=invalidate;player.onchange=invalidate;
    preview.onclick=safe(async()=>{const data=await api("/history/preview",{pgn:pgn.value,player:player.value});importStatus.textContent=JSON.stringify(data,null,2);importButton.disabled=data.new===0;});
    importButton.onclick=safe(async()=>{if(!confirm("导入已预览的棋局？只建立历史索引，不自动运行引擎。"))return;const r=await api("/history/import",{pgn:pgn.value,player:player.value,confirmed:true});importStatus.textContent=JSON.stringify(r,null,2);importButton.disabled=true;await refresh();});
    sync.onclick=safe(async()=>{if(!confirm("将当前档案已保存的完整复盘纳入画像？重复棋局不会重复统计。"))return;importStatus.textContent=JSON.stringify(await api("/history/sync",{confirmed:true}),null,2);await refresh();});
    function renderGames(){gameList.replaceChildren();for(const g of current.games){const row=make("p",`${g.headers.White||"白方"} vs ${g.headers.Black||"黑方"} · ${g.analysed?"已分析（深度 "+g.analysis_depth+"）":"尚未分析"}`);if(g.review_id)row.append(" ",evidenceLink({review_id:g.review_id,ply:0},"打开复盘"));else if(!g.analysed){const b=make("button","分析此盘","btn sm");b.onclick=()=>start([g.id]);row.append(b);}if(g.analysed){const redo=make('button','按当前设置重新分析','btn sm');redo.onclick=()=>start([g.id],true);row.append(redo);}const open=make('button','分析棋盘','btn sm');open.onclick=async()=>{const session=await fetch('/api/analysis-board/source/history/'+g.id).then(r=>r.json());session.return_context={route:location.hash,source_id:g.id,label:'返回历史棋局'};sessionStorage.setItem('cc-analysis-source',JSON.stringify({session}));location.hash='#/analysis';};row.append(open);gameList.append(row);}}
    async function start(ids,force=false){if(!ids.length){status.textContent="没有待分析棋局";return;}if(!confirm(`运行 ${ids.length} 盘 Stockfish 按设置深度分析？可能耗时，可在任务列表取消。`))return;try{await api("/history/analyse",{game_ids:ids,depth:(await fetch("/api/analysis-board/settings").then(r=>r.json())).review_depth,confirmed:true,force});await refreshJobs();}catch(e){status.textContent=e.message;}}
    analyse.onclick=()=>start(current.games.filter(g=>!g.analysed).slice(0,20).map(g=>g.id));
    const searchInput=make("input"),phase=make("select"),searchButton=make("button","检索历史局面","btn sm"),searchResults=make("div");searchInput.placeholder="开局名、战术或失误标签";phase.add(new Option("全部阶段",""));for(const key of ["opening","middlegame","endgame"])phase.add(new Option(labels[key],key));
    search.append(make("h2","历史相似局面"),searchInput,phase,searchButton,searchResults);
    searchButton.onclick=safe(async()=>{const ctx=window.CoachBridge.snapshot(),r=await api("/history/search",{fen:ctx.fen||null,query:searchInput.value,phase:phase.value||null});searchResults.replaceChildren();const ids=new Map(current.games.map(g=>[g.id,g.review_id]));for(const p of r.items){const id=ids.get(p.game_id);searchResults.append(id?evidenceLink({...p,review_id:id},`${p.opening} · 第 ${p.ply} 半步 · 结构分 ${p.score}`):make("p",`${p.opening} · ${p.id}（尚未分析）`));}if(!r.items.length)searchResults.append(make("p","没有符合条件的历史局面。"));});
    let timer;
    async function refreshJobs(){if(!host.isConnected){clearTimeout(timer);return;}const r=await api("/jobs");jobs.replaceChildren(make("h2","任务与开发者诊断"));let running=false;
      for(const j of r.items){const row=make("div"),label=make("p",`${j.kind} · ${j.status}`),detail=make("details"),pre=make("pre",JSON.stringify(j,null,2),"profile-diagnostics");detail.append(make("summary","输入、进度、错误与结果"),pre);row.append(label,detail);jobs.append(row);
        if(j.kind==="history_analysis"&&["queued","running","cancel_requested"].includes(j.status)){running=true;const cancel=make("button","取消","btn sm");cancel.onclick=safe(async()=>{await api("/jobs/"+j.id+"/cancel",{});await refreshJobs();await refresh();});row.append(cancel);}
        if(j.kind==="history_analysis"&&["failed","interrupted","cancelled"].includes(j.status)){const retry=make("button","重试（需确认）","btn sm");retry.onclick=()=>start(JSON.parse(j.input).game_ids);row.append(retry);}}
      clearTimeout(timer);if(running)timer=setTimeout(()=>refreshJobs().then(refresh).catch(e=>status.textContent=e.message),1500);
    }
    try{await refresh();await refreshJobs();}catch(e){status.textContent=e.message;}
  }};
})();
