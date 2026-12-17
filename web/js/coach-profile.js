(function(){
  const labels={opening:"开局",middlegame:"中局",endgame:"残局",tactics:"战术",strategy:"战略",decision_habits:"决策习惯"};
  const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  async function api(path,body,method){const r=await fetch("/api/coach-v1"+path,body?{method:method||"POST",headers:{"content-type":"application/json"},body:JSON.stringify(body)}:method?{method}:{});const j=await r.json();if(!r.ok)throw Error(typeof j.detail==="string"?j.detail:JSON.stringify(j.detail||j));return j;}
  window.CoachProfile={async render(host){
    host.replaceChildren();host.classList.add("profile-page");host.append(make("h1","画像与长期记忆"),make("p","统计候选保留原始棋局和失误证据；至少三个不同棋局的重复证据才形成弱点候选。","lead"));
    const status=make("p","正在读取本地数据…");status.setAttribute("role","status");host.append(status);
    const imported=make("section",null,"profile-import");
    window.GameImport.mount(imported, null, () => refresh());
    const metrics=make("div",null,"profile-grid"),memory=make("section",null,"card"),history=make("section",null,"card"),search=make("section",null,"card"),jobs=make("section",null,"card");status.className="room-status";
    const outline=make("div",null,"profile-outline");
    for(const [node,cls] of [[memory,'profile-notes'],[history,'profile-history'],[search,'profile-search'],[jobs,'profile-jobs']]){
      node.className='profile-section '+cls;
    }
    outline.append(memory,imported);
    host.append(metrics,outline,history,search,jobs);
    const safe=fn=>async(event)=>{
      const button=event?.currentTarget;
      if(button?.disabled)return;
      if(button)button.disabled=true;
      try{await fn();}catch(e){status.textContent=e.message;}
      finally{if(button)button.disabled=false;}
    };
    const evidenceLink=(item,title)=>{const a=make("a",title||`第 ${item.ply} 半步 · ${item.loss_cp??"未知"} 厘兵损失`,"evidence");a.href="#/review?review_id="+item.review_id+"&ply="+item.ply;const row=make('span');row.append(a);const board=make('button','分析棋盘','btn sm');board.onclick=()=>window.AnalysisBoard.openReference('review',item.review_id,item.ply||0,{route:location.hash,label:'返回画像证据'});row.append(board);return row;};
    let current=null,revision=0;
    async function refresh(){
      const version=++revision,result=await api("/profile");
      if(version!==revision||!host.isConnected)return;
      current=result;metrics.replaceChildren();
      const reviewIds=new Map(current.games.map(g=>[g.id,g.review_id]));
      for(const metric of current.metrics){const card=make("section",null,"profile-measure");card.dataset.signal=metric.status;card.append(make("h3",labels[metric.name]),make("p",{candidate:"重复弱点候选",insufficient_evidence:"证据不足",no_repeated_signal:"暂无重复信号"}[metric.status]),make("p",`${metric.samples} 个可评估决策 · ${metric.games} 盘 · ${metric.affected_games} 盘出现问题 · 置信度 ${metric.confidence}（启发式）`));
        const details=make("details");details.append(make("summary",`证据与更新时间（${metric.evidence.length}）`),make("p",metric.updated_at?new Date(metric.updated_at*1000).toLocaleString():"尚无分析证据"));
        for(const e of metric.evidence){const id=reviewIds.get(e.game_id);if(id)details.append(evidenceLink({...e,review_id:id}));else details.append(make("p",e.position_id));}card.append(details);metrics.append(card);}
      status.textContent=`${current.games.length} 盘去重棋局 · ${current.practice.n} 次练习 · ${current.training?.unassisted_correct||0} 次独立完成（新版逐步校验，旧记录为客户端上报）`;
      renderMemories();renderGames();
    }
    // Keep the editor across job polling and history imports; a refresh must not erase a draft.
    const savedMemories=make("div");
    memory.append(make("h2","用户确认的长期记忆"));
      const kind=make("select"),text=make("textarea"),save=make("button","确认保存记忆","btn primary");
      for(const [id,label]of [["preference","学习偏好"],["goal","学习目标"],["important_dialogue","重要对话"]])kind.add(new Option(label,id));
      kind.setAttribute('aria-label','长期记忆类型');text.setAttribute('aria-label','记忆内容');
      text.placeholder="明确填写希望教练记住的内容；聊天不会自动写入长期记忆。";
      memory.append(make("p","只有你确认的内容才会保存，与上方统计推断分开。","muted"),kind,text,save,savedMemories);save.onclick=safe(async()=>{if(!text.value.trim())return;if(!confirm("将这段内容保存为长期记忆？"))return;const draft=text.value;await api("/memories",{kind:kind.value,text:draft,confirmed:true});
        if(text.value===draft)text.value="";
        await refresh();
      });
    function renderMemories(){
      savedMemories.replaceChildren();
      for(const m of current.memories){const row=make("div",null,"profile-memory"),value=make("p",m.text),edit=make("button","修改","btn sm"),remove=make("button","删除","btn sm danger");row.append(value,edit,remove);savedMemories.append(row);
        edit.onclick=safe(async()=>{const v=await Academy.ask("修改长期记忆",m.text);if(v===null||!v.trim())return;if(!confirm("确认更新这条记忆？"))return;await api("/memories/"+m.id,{kind:m.kind,text:v,confirmed:true},"PUT");await refresh();});
        remove.onclick=safe(async()=>{if(!confirm("删除这条记忆及其修订历史？"))return;await api("/memories/"+m.id+"?confirmed=true",null,"DELETE");await refresh();});}
    }
    const pgn=make("textarea"),file=make("input"),player=make("select"),preview=make("button","预览 PGN","btn sm"),importButton=make("button","确认导入","btn primary"),importStatus=make("div",null,"history-preview"),gameList=make("div"),analyse=make("button","分析未分析棋局","btn sm"),sync=make("button","纳入已有复盘","btn sm");
    file.type="file";file.accept=".pgn,.txt";file.setAttribute("aria-label","批量 PGN 文件");file.onchange=async()=>{
      const input=file.files[0];if(!input)return;
      invalidate();const version=editVersion;
      if(input.size>2_000_000){importStatus.textContent="每批最大 2 MB，请选择较小的文件。";return}
      preview.disabled=true;
      try{const value=await input.text();if(version===editVersion)pgn.value=value}
      catch{if(version===editVersion)importStatus.textContent="无法读取，请重选 PGN 文件。"}
      finally{if(version===editVersion)preview.disabled=false}
    };
    player.add(new Option("本批均为我执白","white"));player.add(new Option("本批均为我执黑","black"));pgn.placeholder="粘贴多盘PGN（每批至多100盘，执棋颜色不同请分批导入）";pgn.maxLength=2_000_000;importButton.disabled=true;
    player.setAttribute("aria-label","批量导入执子方");
    pgn.setAttribute("aria-label","多盘 PGN");
    importStatus.setAttribute("role","status");
    history.append(make("h2","历史棋局：去重导入与增量分析"),file,pgn,player,preview,importButton,sync,importStatus,analyse,gameList);
    let editVersion=0,lastPreview=null;
    function invalidate(){
      ++editVersion;
      importButton.disabled=true;preview.disabled=false;lastPreview=null;
      importStatus.replaceChildren();
    }
    pgn.oninput=invalidate;player.onchange=invalidate;
    function showImport(label,result){
      const summary=make("p",label+" · "+(result.new===undefined?"已导入 "+result.imported:"可新增 "+result.new)
        +" 盘 · 重复 "+result.duplicates+" 盘 · 异常 "+(result.errors?.length||0)+" 条");
      const detail=make("details");detail.append(make("summary","查看详细结果"),make("pre",JSON.stringify(result,null,2)));
      importStatus.replaceChildren(summary,detail);
    }
    preview.onclick=async()=>{
      if(preview.disabled)return;
      invalidate();
      const version=editVersion,body={pgn:pgn.value,player:player.value};
      preview.disabled=true;importStatus.textContent="正在检查棋谱…";
      try{
        const data=await api("/history/preview",body);
        if(version!==editVersion)return;
        showImport("预览",data);
        if(data.new>0){lastPreview=body;importButton.disabled=false;}
      }catch(e){if(version===editVersion)importStatus.textContent=e.message;}
      finally{if(version===editVersion)preview.disabled=false;}
    };
    importButton.onclick=async()=>{
      if(!lastPreview||importButton.disabled)return;
      if(lastPreview.pgn!==pgn.value||lastPreview.player!==player.value){invalidate();importStatus.textContent="内容已变化，请重新预览。";return;}
      if(!confirm("导入已预览的棋局？只建立历史索引，不自动运行引擎。"))return;
      const body=lastPreview;invalidate();const version=editVersion;
      importStatus.textContent="正在建立历史索引…";
      try{
        const result=await api("/history/import",{...body,confirmed:true});
        if(version===editVersion)showImport("导入完成",result);
        await refresh();
      }catch(e){if(version===editVersion)importStatus.textContent=e.message;}
    };
    sync.onclick=safe(async()=>{
      if(!confirm("将当前档案已保存的完整复盘纳入画像？重复棋局不会重复统计。"))return;
      invalidate();const version=editVersion;
      const result=await api("/history/sync",{confirmed:true});
      if(version===editVersion)showImport("同步完成",result);
      await refresh();
    });
    function renderGames(){gameList.replaceChildren();for(const g of current.games){const row=make("p",`${g.headers.White||"白方"} vs ${g.headers.Black||"黑方"} · ${g.analysed?"已分析（深度 "+g.analysis_depth+"）":"尚未分析"}`);if(g.review_id)row.append(" ",evidenceLink({review_id:g.review_id,ply:0},"打开复盘"));else if(!g.analysed){const b=make("button","分析此盘","btn sm");b.onclick=()=>start([g.id]);row.append(b);}if(g.analysed){const redo=make('button','按当前设置重新分析','btn sm');redo.onclick=()=>start([g.id],true);row.append(redo);}const open=make('button','分析棋盘','btn sm');open.onclick=safe(async()=>{const r=await fetch('/api/analysis-board/source/history/'+g.id);
      if(!r.ok)throw Error("暂时无法打开历史棋局，请重试。");
      const session=await r.json();if(!host.isConnected)return;session.return_context={route:location.hash,source_id:g.id,label:'返回历史棋局'};sessionStorage.setItem('cc-analysis-source',JSON.stringify({session}));location.hash='#/analysis';});row.append(open);gameList.append(row);}}
    async function start(ids,force=false){if(!ids.length){status.textContent="没有待分析棋局";return;}if(!confirm(`运行 ${ids.length} 盘 Stockfish 按设置深度分析？可能耗时，可在任务列表取消。`))return;try{await api("/history/analyse",{game_ids:ids,depth:(await fetch("/api/analysis-board/settings").then(r=>r.json())).review_depth,confirmed:true,force});await refreshJobs();}catch(e){status.textContent=e.message;}}
    // A PGN import can be committed before its asynchronous list refresh has rendered.
// Snapshot the authoritative history at the user's click, then confirm that exact batch.
    analyse.onclick=safe(async()=>{
      const latest=await api("/profile");if(!host.isConnected)return;
      await start(latest.games.filter(g=>!g.analysed).slice(0,20).map(g=>g.id));
    });
    const searchInput=make("input"),phase=make("select"),searchButton=make("button","检索历史局面","btn sm"),searchResults=make("div");searchInput.placeholder="开局名、战术或失误标签";phase.add(new Option("全部阶段",""));for(const key of ["opening","middlegame","endgame"])phase.add(new Option(labels[key],key));
    phase.setAttribute('aria-label','棋局阶段');searchInput.setAttribute('aria-label','检索关键词');searchResults.setAttribute('role','status');
    search.append(make("h2","历史相似局面"),searchInput,phase,searchButton,searchResults);
    searchButton.onclick=safe(async()=>{const ctx=window.CoachBridge.snapshot(),r=await api("/history/search",{fen:ctx.fen||null,query:searchInput.value,phase:phase.value||null});searchResults.replaceChildren();
      if(!r.items.length)searchResults.append(make("p","没有找到匹配的历史局面。","muted"));
      const ids=new Map(current.games.map(g=>[g.id,g.review_id]));for(const p of r.items){const id=ids.get(p.game_id);searchResults.append(id?evidenceLink({...p,review_id:id},`${p.opening} · 第 ${p.ply} 半步 · 结构分 ${p.score}`):make("p",`${p.opening} · ${p.id}（尚未分析）`));}if(!r.items.length)searchResults.append(make("p","没有符合条件的历史局面。"));});
    let timer;
    async function refreshJobs(){if(!host.isConnected){clearTimeout(timer);return;}const r=await api("/jobs");if(!host.isConnected)return;jobs.replaceChildren(make("h2","任务与开发者诊断"));let running=false;
      if(!r.items.length)jobs.append(make("p","尚无后台分析记录。","muted"));
      for(const j of r.items){const row=make("div"),label=make("p",`${j.kind} · ${j.status}`),detail=make("details"),pre=make("pre",JSON.stringify(j,null,2),"profile-diagnostics");detail.append(make("summary","输入、进度、错误与结果"),pre);row.append(label,detail);jobs.append(row);
        if(j.kind==="history_analysis"&&["queued","running","cancel_requested"].includes(j.status)){running=true;const cancel=make("button","取消","btn sm");cancel.onclick=safe(async()=>{await api("/jobs/"+j.id+"/cancel",{});await refreshJobs();await refresh();});row.append(cancel);}
        if(j.kind==="history_analysis"&&["failed","interrupted","cancelled"].includes(j.status)){const retry=make("button","重试（需确认）","btn sm");retry.onclick=()=>start(JSON.parse(j.input).game_ids);row.append(retry);}}
      clearTimeout(timer);if(running)timer=setTimeout(()=>{if(host.isConnected)refreshJobs().then(()=>host.isConnected&&refresh()).catch(e=>status.textContent=e.message)},1500);
    }
    try{await refresh();await refreshJobs();}catch(e){status.textContent=e.message;}
  }};
})();
