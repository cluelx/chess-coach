(function(){
  const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  async function api(path,body,method){const r=await fetch("/api/coach-v1"+path,body?{method:method||"POST",headers:{"content-type":"application/json"},body:JSON.stringify(body)}:method?{method}:{});const j=await r.json();if(!r.ok)throw Error(typeof j.detail==="string"?j.detail:JSON.stringify(j.detail||j));return j;}
  window.CoachProfile={async render(host){
    host.replaceChildren();host.classList.add("profile-page");host.append(make("h1","棋谱库与记忆"));
    const status=make("p","正在读取本地数据…");status.setAttribute("role","status");host.append(status);
    const memory=make('section',null,'profile-section profile-notes');
    const history=make('section',null,'profile-section game-shelf');
    const jobs=make('div',null,'batch-state');
    status.className='room-status';
    host.append(history,memory);
    const safe=fn=>async(event)=>{
      const button=event?.currentTarget;
      if(button?.disabled)return;
      if(button)button.disabled=true;
      try{await fn();}catch(e){status.textContent=e.message;}
      finally{if(button)button.disabled=button===analyse&&runningIds.size>0;}
    };
    let current=null,revision=0;
    async function refresh(){
      const version=++revision,result=await api("/profile");
      if(version!==revision||!host.isConnected)return;
      current=result;
      status.textContent=current.games.length+' 盘棋局 · 已分析 '+current.games.filter(g=>g.analysed).length+' 盘';
      renderMemories();renderGames();
    }
    // Keep the editor across job polling and history imports; a refresh must not erase a draft.
    const savedMemories=make("div");
    memory.append(make("h2","长期记忆"));
      const kind=make("select"),text=make("textarea"),save=make("button","确认保存记忆","btn primary");
      for(const [id,label]of [["preference","学习偏好"],["goal","学习目标"],["important_dialogue","重要对话"]])kind.add(new Option(label,id));
      kind.setAttribute('aria-label','长期记忆类型');text.setAttribute('aria-label','记忆内容');
      text.placeholder="明确填写希望教练记住的内容；聊天不会自动写入长期记忆。";
      memory.append(make("p","保存学习目标和偏好，供教练在后续对话中参考。","muted"),kind,text,save,savedMemories);save.onclick=safe(async()=>{if(!text.value.trim())return;if(!confirm("将这段内容保存为长期记忆？"))return;const draft=text.value;await api("/memories",{kind:kind.value,text:draft,confirmed:true});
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
    const batch=make('details',null,'batch-import'),tools=make('div',null,'board-tools');
    tools.append(player,preview,importButton,sync);
    batch.append(make('summary','批量导入 PGN'),file,pgn,tools,importStatus);
    const filters=make('div',null,'shelf-tools'),query=make('input'),filter=make('select');
    query.type='search';query.placeholder='搜索棋手或赛事';query.setAttribute('aria-label',query.placeholder);
    filter.setAttribute('aria-label','分析状态');
    for(const [k,t] of [['all','全部棋局'],['wait','未分析'],['done','已分析']])filter.add(new Option(t,k));
    query.oninput=filter.onchange=renderGames;
    analyse.textContent='批量分析未分析棋局';
    filters.append(query,filter,analyse);
    gameList.className='game-list';
    history.append(batch,filters,jobs,gameList);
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
      if(!confirm("将当前档案已保存的完整复盘纳入棋谱库？重复棋局不会重复统计。"))return;
      invalidate();const version=editVersion;
      const result=await api("/history/sync",{confirmed:true});
      if(version===editVersion)showImport("同步完成",result);
      await refresh();
    });
    let runningIds=new Set();
    function renderGames(){
      if(!current)return;
      const table=make('table'),head=table.createTHead().insertRow(),body=table.createTBody();
      for(const title of ['对手','执方','结果','分析状态','操作'])head.append(make('th',title));
      for(const g of current.games){
        const h=g.headers,white=g.player==='white',busy=runningIds.has(g.id);
        if(filter.value!=='all' && !!g.analysed!==(filter.value==='done'))continue;
        if(![h.White,h.Black,h.Event].join(' ').toLowerCase().includes(query.value.trim().toLowerCase()))continue;
        const result={'1-0':white?'胜':'负','0-1':white?'负':'胜','1/2-1/2':'和'}[h.Result]||'—';
        const row=body.insertRow();
        for(const text of [h[white?'Black':'White']||'未知棋手',white?'白':'黑',result])row.insertCell().textContent=text;
        const state=busy?'分析中':g.analysed?'已分析 · 深度 '+g.analysis_depth:'未分析';
        row.insertCell().append(make('span',state,busy?'in-progress':g.analysed?'analysed':'muted'));
        const actions=row.insertCell();
        if(g.review_id){
          const link=make('a','查看复盘');link.href='#/review?review_id='+g.review_id;actions.append(link);
        }
        if(!busy){
          const run=make('button',g.analysed?'重新分析':'开始分析','btn sm');
          run.onclick=()=>start([g.id],!!g.analysed);actions.append(run);
        }
        const open=make('button','分析棋盘','btn sm');
        open.onclick=safe(async()=>{const r=await fetch('/api/analysis-board/source/history/'+g.id);
      if(!r.ok)throw Error("暂时无法打开历史棋局，请重试。");
      const session=await r.json();if(!host.isConnected)return;session.return_context={route:location.hash,source_id:g.id,label:'返回历史棋局'};sessionStorage.setItem('cc-analysis-source',JSON.stringify({session}));location.hash='#/analysis';});
        actions.append(open);
      }
      gameList.replaceChildren(body.rows.length?table:make('p',current.games.length?'没有符合筛选条件的棋局。':'还没有棋局。展开上方批量导入，或纳入已有复盘。','muted'));
    }
    async function start(ids,force=false){if(!ids.length){status.textContent="没有待分析棋局";return;}if(!confirm(`运行 ${ids.length} 盘 Stockfish 按设置深度分析？可能耗时，可在本页取消。`))return;try{submitted=(await api("/history/analyse",{game_ids:ids,depth:(await fetch("/api/analysis-board/settings").then(r=>r.json())).review_depth,confirmed:true,force})).id;await refreshJobs();}catch(e){status.textContent=e.message;}}
    // A PGN import can be committed before its asynchronous list refresh has rendered.
// Snapshot the authoritative history at the user's click, then confirm that exact batch.
    analyse.onclick=safe(async()=>{
      const latest=await api("/profile");if(!host.isConnected)return;
      await start(latest.games.filter(g=>!g.analysed).slice(0,20).map(g=>g.id));
    });
    let timer,submitted;
    async function refreshJobs(){
      clearTimeout(timer);
      const {items}=await api('/jobs');
      if(!jobs.isConnected)return;
      jobs.replaceChildren();runningIds.clear();
      for(const j of items){
        if(j.id===submitted&&['failed','interrupted','cancelled'].includes(j.status)){
          jobs.append(make('p',j.status==='cancelled'?'已取消本批分析。':'分析未完成，请检查引擎设置后重试。'));
        }
        if(j.kind!=='history_analysis'||!['queued','running','cancel_requested'].includes(j.status))continue;
        const ids=JSON.parse(j.input).game_ids;
        const done=j.progress?.done||0;
        ids.slice(done).forEach(id=>runningIds.add(id));
        const cancel=make('button','取消分析','btn sm');
        cancel.onclick=safe(async()=>{await api('/jobs/'+j.id+'/cancel',{});await refreshJobs();});
        jobs.append(make('span','本批分析进度 · '+done+' / '+ids.length+' 盘'),cancel);
      }
      analyse.disabled=runningIds.size>0;
      if(runningIds.size)timer=setTimeout(()=>{if(jobs.isConnected)refreshJobs().catch(e=>status.textContent=e.message)},1800);
      await refresh();
    }
    try{await refreshJobs();}catch(e){status.textContent=e.message;}
  }};
})();
