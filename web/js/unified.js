/* Unified Coach user-facing surfaces. All actions use persisted server identities. */
(() => {
  'use strict';
  const prefix = '/api/coach';
  const N = (tag, value, css) => {
    const node = document.createElement(tag);
    if (value != null) node.textContent = value;
    if (css) node.className = css;
    return node;
  };
  const rid = encodeURIComponent;
  const params = () => new URLSearchParams(location.hash.split('?')[1] || '');
  const active = node => node.isConnected;
  const line = (...nodes) => {const r = N('div', null, 'unified-actions'); r.append(...nodes); return r;};
  const status = () => {const x = N('p', '', 'muted unified-status'); x.setAttribute('role', 'status'); return x;};
  function error(note, e) {
    note.textContent = e.message || '请求失败，请重试。';
    note.classList.add('unified-error');
  }
  async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
    const res = await fetch(path.startsWith('/api/') ? path : prefix + path, {
      method, cache:'no-store', ...(body === undefined ? {} : {
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
      })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = data.detail;
      const hint = detail?.date ?
        '（' + detail.date + (Number.isInteger(detail.index) ? ' · 第 ' + (detail.index + 1) + ' 项' : '') + '）' : '';
      throw new Error((typeof detail === 'string' ? detail : detail?.message || '请求失败（'+res.status+'）') + hint);
    }
    return data;
  }
  function btn(title, action, note, primary = false) {
    const b = N('button', title, 'btn sm' + (primary ? ' primary' : ''));
    b.type = 'button';
    b.onclick = async () => {
      b.disabled = true;
      if (note) {note.textContent = ''; note.classList.remove('unified-error');}
      try {await action(b);}
      catch(e) {if (note) error(note, e); else console.error('Unified action failed',e);}
      finally {b.disabled = false;}
    };
    return b;
  }
  function link(text,url,css) {
    let destination;
    try {
      if (typeof url !== 'string' || !url) throw new Error();
      const u = new URL(url, location.origin);
      if (!['https:','http:'].includes(u.protocol) || u.username || u.password ||
          (u.origin === location.origin && !(url.startsWith('#/') || url.startsWith('/tutorial/') || url.startsWith('/api/coach/chapters/')))) throw new Error();
      destination = u.origin === location.origin ? url : u.href;
    } catch {return N('span', text+'（链接不可用）', 'muted');}
    const a = N('a',text,css);
    a.href = destination;
    if (/^https?:/.test(destination)) {a.target = '_blank'; a.rel = 'noopener noreferrer';}
    return a;
  }
  function coach(text) {window.CoachChat?.draft(text);}
  const minutes = s => Math.floor(Number(s || 0) / 60) + ':' + String(Number(s || 0)%60).padStart(2,'0');
  const tier = {metadata:'分集已核验', read:'读到正文', discovered:'仅搜索摘要', unavailable:'原站暂不可读'};
  const stages = {pending_confirmation:'待确认',queued:'排队中',running:'转换中',completed:'已生成',interrupted:'已中断',failed:'失败',cancelled:'已取消'};
  const mode = {max:'最多',exact:'恰好',about:'约（±10%）'};
  const dayText = new Intl.DateTimeFormat('zh-CN',{timeZone:'UTC',month:'numeric',day:'numeric',weekday:'short'});
  const dParse = iso => new Date(iso+'T00:00:00Z');
  const add = (iso,n) => new Date(dParse(iso).getTime()+n*864e5).toISOString().slice(0,10);
  const monday = iso => add(iso,-((dParse(iso).getUTCDay()+6)%7));
  const longDate = iso => dayText.format(dParse(iso));
  const supportedDate = x => /^\d{4}-\d{2}-\d{2}$/.test(x||'') && !isNaN(dParse(x).valueOf());
  const route = (key,value) => '#/study-plan' + (key ? '?'+key+'='+rid(value) : '');
  const section = (title,css='card unified-box') => {const s=N('section',null,css); s.append(N('h2',title)); return s;};
  function dialog(title) {
    const d = N('dialog', null, 'unified-dialog card');
    const head = N('header');
    head.append(N('h2',title),btn('关闭',()=>d.close()));
    d.append(head); d.addEventListener('close',()=>d.remove(),{once:true});
    document.body.append(d); d.showModal();
    return d;
  }
  function taskPreview(t) {
    const s = N('article',null,'unified-task'); s.dataset.task = t.id;
    const {kind,goal,minutes:budget,start_s,end_s} = t.input;
    s.append(N('h3',goal),N('p',t.label+' · '+budget+' 分钟','muted'));
    if (kind === 'video') s.append(N('p',minutes(start_s)+'–'+minutes(end_s)+' · '+(t.evidence||''),'muted'));
    if (t.excerpt) s.append(N('p',t.excerpt,'unified-excerpt'));
    return s;
  }
  async function renderDraft(host,id,base) {
    const [d,plan] = await Promise.all([api('/drafts/'+rid(id)),base || api('/plan')]);
    if (!active(host)) return;
    const stale = d.revision !== plan.revision, adopted = d.adopted_revision;
    const note = status();
    host.append(N('p',d.reason),N('p','只有下列日期有草稿。没有列出的日期、任务和进度保持原样。','muted'));
    const details = N('div',null,'unified-draft-days');
    for (const date of Object.keys(d.days).sort()) {
      const day = d.days[date], before = plan.days[date];
      const b = N('details');
      b.append(N('summary',date+' · '+(before ? before.total+' → ' : '')+day.total+' 分钟 · '+mode[day.mode]+day.budget+' 分钟'));
      const old = new Set(before?.tasks.map(t=>t.id)||[]), current = new Set(day.tasks.map(t=>t.id));
      const unchanged = day.tasks.filter(t=>old.has(t.id)).length;
      b.append(N('p', day.tasks.length ? '保留 '+unchanged+' 项 · 新增或调整 '+(current.size-unchanged)+' 项 · 移除 '+(old.size-unchanged)+' 项' : '本日休息，无安排','muted'));
      day.tasks.forEach(t=>b.append(taskPreview(t)));
      details.append(b);
    }
    if(details.childElementCount===1) details.firstElementChild.open=true;
    const actions=line(link('进入学习计划',route(),'btn sm'));
    if (adopted) actions.prepend(N('strong','此草稿已采用（第 '+adopted+' 版）'));
    else if (d.superseded_by) actions.prepend(N('strong',d.superseded_by==='discarded'?'已放弃':'已有更新草稿'));
    else if (stale) actions.prepend(N('strong','执行中的计划已更新，这份草稿不能采用。'));
    else {
      actions.prepend(btn('采用这个计划',async()=>{
        const result=await api('/drafts/'+rid(id)+'/adopt',{});
        actions.replaceChildren(N('strong','已采用 · 第 '+result.revision+' 版'),link('打开当前计划',route(),'btn sm primary'));
        if(location.hash.startsWith('#/study-plan')){
          if(location.hash!==route())location.hash=route();
          else await calendar(document.querySelector('#app .plan-calendar-host'));
        }
      },note,true));
      actions.append(btn('放弃草稿',async()=>{
        await api('/drafts/'+rid(id)+'/discard',{});
        actions.replaceChildren(N('strong','已放弃，当前计划不变'),link('返回计划',route(),'btn sm'));
      },note));
    }
    host.append(actions,note,details);
  }
  function showProgress(node,job){
    const box=N('div',null,'episode-progress');
    const running=['queued','running'].includes(job.status);
    const label=[...new Set([stages[job.status],job.stage].filter(Boolean))].join(' · ');
    box.append(N('span',label));
    if(running){
      const bar=N('progress');bar.setAttribute('aria-label',label);box.append(bar);
    }
    const jump=link('在视频工作台查看 →','#/video?job='+rid(job.id),'btn sm');
    jump.onclick=()=>node.closest('dialog')?.close();
    box.append(jump);node.replaceChildren(box);
  }
  async function episodeBox(host, proposalId) {
    let timer;
    async function paint() {
      const d = await api('/conversions/'+rid(proposalId));
      if (!active(host)) return;
      clearTimeout(timer);
      const note=status();
      const h=N('h3',d.title);
      host.replaceChildren(h,note);
      if(!d.confirmed) host.append(N('p','确认后才开始下载和识谱。原讲解与画面可能未完全对齐。','muted'),
        btn('确认转换选定分集',async()=>{await api('/conversions/'+rid(d.id)+'/confirm',{});await paint();},note,true));
      for (const e of [...d.episodes].sort((a,b)=>a.part-b.part)) {
        const ep=N('div',null,'unified-task');
        ep.dataset.episode=e.part;
        ep.append(N('strong','P'+e.part+' · '+e.title),N('p',minutes(e.duration_s)+(d.confirmed?'':' · 待确认'),'muted'));
        if(d.confirmed && e.id){
          const progress=N('div');ep.append(progress);showProgress(progress,e);
        }
        if(e.error)ep.append(N('p',e.error,'unified-error'));
        const a=line();
        if(e.local_url) a.append(link('查看本地棋谱'+(e.plan_ready?'':'（待复核）'),e.local_url,'btn sm primary'),
                 link('导出注释 PGN','/api/coach/chapters/'+rid(e.chapter)+'/pgn','btn sm'));
        if(d.confirmed && ['failed','interrupted','cancelled','queued','running'].includes(e.status)) {
          const retry = !['queued','running'].includes(e.status);
          a.append(btn(retry?'重试该集':'取消该集',async()=>{
            if(!retry&&!confirm('取消这一集的转换？其他分集不受影响。'))return;
            await api('/episodes/'+rid(e.id)+'/'+(retry?'retry':'cancel'),{});
            await paint();
          },note));
        }
        if(e.warnings?.length) ep.append(N('p','待复核 · '+e.warnings.join('；'),'muted'));
        if(a.childElementCount)ep.append(a); host.append(ep);
      }
      if(d.episodes.some(e=>['queued','running'].includes(e.status))) timer=setTimeout(()=>paint().catch(e=>error(note,e)),3500);
    }
    await paint();
  }
  async function source(r, isFavorite) {
    const row=N('article',null,'unified-task'); const note=status();
    const id=r.resource_id||r.id;
    row.dataset.resource=id;
    const h=N('h3');h.append(link((r.order?r.order+'. ':'')+r.title+' ↗',r.url));
    row.append(h,N('p',[r.author||r.host,tier[r.tier],r.episode_count?r.episode_count+' 集':null].filter(Boolean).join(' · '),'muted'));
    if(r.reason)row.append(N('p',r.reason));
    if(r.limitation)row.append(N('p','证据限制：'+r.limitation,'muted'));
    if(r.error)row.append(N('p',r.error.message||'该资料暂不可读','unified-error'));
    const a=line(btn(r.episode_count?'查看目录与分集':'查看正文依据',()=>resourceDialog(id),note));
    a.append(btn(isFavorite?'取消收藏':'收藏课程',async b=>{
      await api('/favorites/'+rid(id),{},isFavorite?'DELETE':'POST');isFavorite=!isFavorite;
      b.textContent=isFavorite?'取消收藏':'收藏课程';
      note.textContent=isFavorite?'已添加到我的课程':'已取消收藏';
    },note));
    row.append(a,note); return row;
  }
  async function resourceDialog(id) {
    const d=dialog('课程与来源证据'),note=status(), content=N('div'); d.append(note,content);
    let offset=0;
    const chosen=new Set(), more=btn('查看更多',render,note);
    async function render(){
      const r=await api('/resources/'+rid(id)+'?offset='+offset);
      if(!active(d))return;
      if(offset===0) {
        d.insertBefore(N('h3',r.title),content);
        d.insertBefore(line(N('span',tier[r.tier]||'未核实'),link('打开原站 ↗',r.url,'btn sm')),content);
        if(r.restriction||r.error)d.insertBefore(N('p',r.restriction||r.error?.message,'unified-error'),content);
      }
      const group = r.episodes || r.sections || [];
      for(const e of group) {
        if(e.part){
          const item=N('label',null,'unified-resource-part');
          if(r.convertible){
            const check=N('input');check.type='checkbox';check.value=e.part;
            check.onchange=()=>check.checked?chosen.add(e.part):chosen.delete(e.part);
            item.append(check);
          }
          item.append(N('span','P'+e.part+' · '+e.title+' · '+minutes(e.duration_s)));
          content.append(item);
        } else content.append(N('h4',e.heading),N('p',e.text,'unified-excerpt'));
      }
      offset+=group.length; more.hidden=!group.length||offset>=Math.max(r.episode_count||0,r.section_count||0);
      if(!d.contains(more))d.append(more);
      if(r.convertible&&!d.querySelector('[data-convert-selection]')){
        const request=btn('准备转换所选集数',async()=>{
          if(!chosen.size)throw new Error('请先勾选分集。');
          const {id:pid}=await api('/resources/'+rid(id)+'/propose',{parts:[...chosen].sort((a,b)=>a-b)});
          const child=N('section',null,'unified-delivery'); d.append(child);await episodeBox(child,pid);
        },note,true);
        request.dataset.convertSelection='1';d.append(request);
      }
    }
    try {await render();}catch(e){error(note,e);}
  }
  async function card(host, c) {
    if(!c?.id||!['plan','conversion','recommendations'].includes(c.kind))return;
    const box=N('section',null,'unified-delivery'),note=status();box.dataset.kind=c.kind;
    const titles={plan:'学习计划草稿',conversion:'视频转棋谱',recommendations:'已核实的推荐清单'};
    box.append(N('h3',titles[c.kind]),note);host.append(box);
    try {
      if(c.kind==='plan') await renderDraft(box,c.id);
      if(c.kind==='conversion') await episodeBox(box,c.id);
      if(c.kind==='recommendations'){
        const d=await api('/recommendations/'+rid(c.id));
        box.firstChild.textContent='推荐清单 · 第 '+d.version+' 版';
        box.dataset.version=d.version;
        const f=await api('/favorites');
        const ids=new Set(f.items.map(r=>r.resource_id||r.id));
        for(const r of d.items)box.append(await source(r,ids.has(r.resource_id)));
      }
    } catch(e){error(note,e);}
  }
  async function library(root) {
    const current=location.hash, block=section('在线收藏与视频课程');
    const note=status(), panel=N('div');
    const filter=N('select'); filter.setAttribute('aria-label','课程来源筛选');
    [['all','全部新增资料'],['local','本地课程'],['online','在线收藏'],['jobs','转换任务']].forEach(([key,name])=>filter.add(new Option(name,key)));
    const head=line(filter,btn('刷新课程与转换',load,note));
    block.append(head,note,panel);
    const anchor=root.querySelector('.coach-library');
    if(anchor)anchor.after(block);else root.append(block);
    async function load() {
      const [f,j]=await Promise.all([api('/favorites'),api('/conversions')]);
      if(!active(block)||location.hash!==current)return;
      note.textContent='';panel.replaceChildren();
      const tab=filter.value;
      if(['all','online'].includes(tab)){
        panel.append(N('h3','在线收藏'));
        for(const r of f.items)panel.append(await source(r,true));
        if(!f.items.length)panel.append(N('p','在推荐清单收藏课程后，到这里继续学习。','muted'));
      }
      if(['all','local'].includes(tab)){
        panel.append(N('h3','本地课程'));
        const series=new Map();
        for(const item of j.courses) {
          if(!series.has(item.rid))series.set(item.rid,[]);
          series.get(item.rid).push(item);
        }
        for(const items of series.values()){
          const group=N('details');group.open=true;group.append(N('summary',items[0].title+' · 已转换 '+items.length+' 集'));
          for(const c of items.sort((a,b)=>a.part-b.part)){
            const row=N('div',null,'unified-task');
            row.append(N('strong','P'+c.part+(c.plan_ready?'':' · 待复核')),
              line(link('查看本地棋谱',c.local_url,'btn sm primary'),link('原视频 ↗',c.url,'btn sm'),
                link('导出注释 PGN','/api/coach/chapters/'+rid(c.id)+'/pgn','btn sm')));
            group.append(row);
          }
          panel.append(group);
        }
        if(!j.courses.length)panel.append(N('p','还没有转换完成的分集。','muted'));
      }
      if(['all','jobs'].includes(tab)){
        panel.append(N('h3','转换任务'));
        if(!j.items.length)panel.append(N('p','暂无转换任务。','muted'));
        for(const job of j.items){
          const box=N('details'),inner=N('div');box.append(N('summary',job.title+' · '+job.parts.length+' 集'+(job.confirmed?'':' · 待确认')),inner);
          box.addEventListener('toggle',()=>{if(box.open)episodeBox(inner,job.id).catch(e=>error(note,e));});
          panel.append(box);
        }
        for(const c of j.cleanup)panel.append(btn('重试未完成的临时媒体清理',async()=>{
          const result=await api('/cleanup/'+rid(c.token),{});
          if(result.status!=='clean')throw new Error('文件仍被占用或无法安全清理，稍后重试。');
          await load();
        },note));
      }
    }
    filter.onchange=()=>load().catch(e=>error(note,e));
    try{await load();}catch(e){error(note,e);}
  }
  async function planTask(t,done,historical,reload,date) {
    const s=taskPreview(t), note=status(), actions=line();
    const {kind,material,part}=t.input;
    const stamp=done[t.id];
    s.append(N('p',stamp?'已完成 · '+new Date(stamp*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'}):
      historical?'历史版本 · 只读':date<reload.today?'待补学':'待学习',stamp?'unified-done':'muted'));
    function openMaterial(text,local=false){
      if(historical) return link(text,local?t.local_url:t.url,'btn sm');
      return btn(text,async()=>{
        if(kind==='puzzle'){
          const a=await api('/tasks/'+rid(t.id)+'/open',{});
          location.hash='#/task-puzzle?key='+rid(a.key)+'&receipt='+rid(t.id)+'&date='+rid(date);
          return;
        }
        // Keep the externally-opened tab on a user gesture; don't open an unverified destination.
        const tab=local?null:window.open('about:blank','_blank');
        if(tab)tab.opener=null;
        try{
          const a=await api('/tasks/'+rid(t.id)+'/open'+(local?'?local=true':''),{});
          const next=link(local?'继续打开本地棋谱':'前往已核验的原站 ↗',a.url,'btn sm');
          if(!(next instanceof HTMLAnchorElement))throw new Error('返回的学习入口不可用。');
          if(tab)tab.location.replace(next.href);
          else if(local)location.assign(next.href);
          else {actions.append(next);next.focus();}
          if(!stamp&&s.querySelector('[data-task-completion]'))s.querySelector('[data-task-completion]').disabled=false;
          note.textContent=local?'已打开本地棋谱；学完后再登记。':'已发起原站跳转。若页面要求登录、验证或无法阅读，请不要登记完成。';
        }catch(e){if(tab)tab.close();throw e;}
      },note,true);
    }
    actions.append(openMaterial(kind==='puzzle'?'进入练习':kind==='video'?'打开原视频 ↗':'打开正文小节 ↗'));
    if(kind==='video'){
      if(t.conversion){
        const progress=N('div');s.append(progress);showProgress(progress,t.conversion);
      }
      if(t.local_url)actions.append(openMaterial('查看本地棋谱'+(t.plan_ready?'':'（待复核）'),true));
      else if(!historical && !['queued','running','failed','interrupted','cancelled'].includes(t.conversion?.status) && /^https:\/\/www\.bilibili\.com\/video\/BV/.test(t.original_url||'')){
        actions.append(btn('转换为棋谱',async()=>{
          const d=dialog('转换本计划分集'),holder=N('div');d.append(holder);
          const prop=await api('/resources/'+rid(material)+'/propose',{parts:[part]});
          await episodeBox(holder,prop.id);
          d.addEventListener('close',()=>{if(s.isConnected)reload();},{once:true});
        },note));
      }
    }
    if(kind!=='puzzle'&&!stamp&&!historical){
      const complete=btn('我已学完 · 登记',async()=>{
        await api('/tasks/'+rid(t.id)+'/complete',{}); await reload();
      },note);
      complete.disabled=!t.opened;complete.dataset.taskCompletion='1'; actions.append(complete);
    }
    s.append(actions,note); return s;
  }
  const lastDates=new WeakMap(), calendarListeners=new WeakMap();
  async function calendar(root) {
    calendarListeners.get(root)?.abort();
    const listeners=new AbortController();
    calendarListeners.set(root,listeners);
    const q=params(), ver=q.get('version');
    if(q.get('legacy')==='1'||(ver&&!/^[1-9]\d*$/.test(ver))){
      await window.AcademyPlans.render(root,{readOnly:true});
      if(active(root))root.prepend(line(link('返回新学习计划',route(),'btn sm')));
      return;
    }
    const currentHash=location.hash;
    const draftID=q.get('draft');
    const page=N('div',null,'unified-calendar');const note=status();
    const head=section('学习计划','card unified-overview');
    page.append(head,note);root.replaceChildren(page);
    try{
      const current=await api('/plan');
      const data=ver&&Number(ver)!==current.revision ? await api('/plan?version='+rid(ver)) : current;
      if(!active(page)||location.hash!==currentHash)return;
      const history=data.revision!==current.revision;
      const days=Object.keys(data.days).sort(), today=data.today;
      const selectedParam=q.get('date');
      let selected=supportedDate(selectedParam)?selectedParam:lastDates.get(root)||today;
      if(!supportedDate(selected))selected=today;
      let week=monday(selected);
      const reload=()=>calendar(root);reload.today=today;
      const all=days.flatMap(k=>data.days[k].tasks), nDone=all.filter(t=>data.completed[t.id]).length;
      const todayDay=data.days[today], left=todayDay?.tasks.filter(t=>!data.completed[t.id]).reduce((a,t)=>a+t.input.minutes,0)||0;
      const overdue=days.filter(x=>x<today).flatMap(x=>data.days[x].tasks).filter(t=>!data.completed[t.id]).length;
      const next=days.find(x=>x>=today&&data.days[x].tasks.some(t=>!data.completed[t.id]));
      head.append(N('p',data.revision?(history?'历史版本（只读）':'正在执行')+' · 第 '+data.revision+' 版'+(days.length?' · '+days[0]+' 至 '+days.at(-1):''):'尚未采用新计划','muted'));
      head.append(N('strong','今天剩余 '+left+' 分钟 · 已完成 '+nDone+' / '+all.length+' 项'));
      if(overdue&&!history)head.append(N('p',overdue+' 项逾期待补，仍保留原任务。','muted'));
      const toolbar=line();
      head.append(toolbar);
      if(!draftID){
        if(!history)toolbar.append(btn(data.revision?'请教练调整安排':'请教练制定计划',()=>coach(data.revision?'我想调整当前学习计划，先给我看看改动，不要直接采用。具体要求：':'请根据我的水平、目标和时间安排学习计划。'),note));
        if(history)toolbar.append(link('查看正在执行的版本',route(),'btn sm'));
      }
      const archived=await api('/api/academy/plans').catch(()=>null);
      if(archived&&(archived.active||archived.versions?.length))toolbar.append(link('查看旧版学习计划',route('legacy',1),'btn sm'));
      if(!active(page)||location.hash!==currentHash)return;
      if(current.versions.length>1){
        const nav=N('select');nav.setAttribute('aria-label','查看计划版本');
        current.versions.forEach(v=>nav.add(new Option('第 '+v+' 版'+(v===current.revision?' · 当前执行':''),v)));
        nav.value=data.revision;nav.onchange=()=>{location.hash=Number(nav.value)===current.revision?route():route('version',nav.value);};
        toolbar.append(nav);
      }
      const liveCandidates=all.filter(t=>t.evidence_id&&!t.local_url);
      if(liveCandidates.length&&!history){
        let timer;
        const watch=async()=>{
          clearTimeout(timer);
          if(!active(page)||location.hash!==currentHash)return;
          try{
            const jobs=await api('/conversions');
            if(!active(page)||location.hash!==currentHash)return;
            const episodes=new Map(jobs.items.flatMap(j=>j.episodes).filter(e=>e.id).map(e=>[e.evidence_id,e]));
            let running=false;
            for(const task of liveCandidates){
              const e=episodes.get(task.evidence_id);
              if(!e)continue;
              if(e.local_url||e.status!==task.conversion?.status||e.stage!==task.conversion?.stage){
                await reload();return;
              }
              running ||= ['queued','running'].includes(e.status);
            }
            if(running)timer=setTimeout(watch,2500);
          }catch{if(active(page))timer=setTimeout(watch,6500);}
        };
        toolbar.append(btn('刷新本地棋谱状态',reload,note));
        watch();
        document.addEventListener('visibilitychange',()=>{
          if(!active(page)){listeners.abort();return;}
          if(document.visibilityState==='visible'&&location.hash===currentHash)watch();
        },{signal:listeners.signal});
      }
      if(!history&&current.drafts.length)toolbar.append(link('查看草稿（'+current.drafts.length+'）',route('draft',current.drafts[0]),'btn sm primary'));
      if(draftID) {
        const d=section('预览草稿 · 当前安排仍在执行');
        page.append(d);
        if(current.drafts.length>1){
          const sel=N('select');sel.setAttribute('aria-label','切换未采用草稿');
          current.drafts.forEach((id,i)=>sel.add(new Option('草稿 '+(i+1),id)));sel.value=draftID;
          sel.onchange=()=>{location.hash=route('draft',sel.value);}; d.append(sel);
        }
        await renderDraft(d,draftID,current);
        return;
      }
      const weekCard=section('每周安排'); const calendarGrid=N('div',null,'unified-week');
      calendarGrid.setAttribute('aria-label','选择学习日期');
      const title=N('p',null,'muted');const taskPage=section('当天学习任务');
      let paintSeq=0;
      async function paint(focus=false){
        const seq=++paintSeq;lastDates.set(root,selected); picker.value=selected; title.textContent=longDate(week)+' 至 '+longDate(add(week,6));
        calendarGrid.replaceChildren();
        for(let n=0;n<7;n++){
          const date=add(week,n), d=data.days[date], count=d?.tasks.filter(t=>data.completed[t.id]).length||0;
          const b=btn(longDate(date)+(date===today?' · 今天':''),async()=>{selected=date;await paint(true);},note);
          b.setAttribute('aria-pressed',String(date===selected));b.dataset.date=date;
          b.append(N('small',d ? d.tasks.length?d.total+' 分钟 · '+count+'/'+d.tasks.length+' 完成':'休息日':'未安排'));
          b.onkeydown=e=>{
            const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-1,ArrowDown:1}[e.key];if(!step)return;
            e.preventDefault();selected=add(date,step);week=monday(selected);paint(true).catch(err=>error(note,err));
          };
          calendarGrid.append(b);
        }
        const d=data.days[selected], intro=N('h2',longDate(selected)+(selected===today?' · 今天':''));
        const elements=[intro,d?N('p',(d.tasks.length?d.total+' 分钟 · '+mode[d.mode]+d.budget+' 分钟':'休息日，无安排'),'muted'):N('p','这一天没有学习安排。','muted')];
        if(d?.tasks.length)for(const t of d.tasks)elements.push(await planTask(t,data.completed,history,reload,selected));
        if(seq!==paintSeq||!active(page))return;
        taskPage.replaceChildren(...elements);
        const selectedButton=calendarGrid.querySelector('[aria-pressed="true"]');
        if(focus)selectedButton?.focus();
        if(selectedButton&&calendarGrid.scrollWidth>calendarGrid.clientWidth){
          const item=selectedButton.getBoundingClientRect(), extent=calendarGrid.getBoundingClientRect();
          if(item.right>extent.right)calendarGrid.scrollLeft+=item.right-extent.right;
          else if(item.left<extent.left)calendarGrid.scrollLeft-=extent.left-item.left;
        }
      }
      function jump(date){selected=date;week=monday(date);return paint();}
      toolbar.prepend(btn('返回今天',()=>jump(today),note));
      if(left&&!history)toolbar.prepend(btn('去做今天的下一项',async()=>{
        await jump(today);
        const firstPending=todayDay.tasks.find(t=>!data.completed[t.id]);
        const first=taskPage.querySelector('[data-task="'+firstPending.id+'"] .primary');
        if(first)first.focus();
        else taskPage.scrollIntoView({block:'start'});
      },note,true));
      if(next&&next!==today)toolbar.append(btn('跳到下一天待学',()=>jump(next),note));
      const picker=N('input');picker.type='date';picker.setAttribute('aria-label','指定学习日期');picker.value=selected;
      picker.onchange=()=>{if(supportedDate(picker.value))jump(picker.value).catch(e=>error(note,e));};
      weekCard.append(line(btn('上一周',()=>jump(add(selected,-7)),note),btn('下一周',()=>jump(add(selected,7)),note),picker),title,calendarGrid);
      page.append(weekCard,taskPage);
      await paint();
    }catch(e){error(note,e);page.append(btn('重新加载计划',()=>calendar(root),note));}
  }
  async function puzzle(root,open) {
    const q=params(), key=q.get('key'), id=q.get('receipt'), date=q.get('date');
    const s=section('计划练习'),note=status();
    root.replaceChildren(s);
    s.append(N('p','实际完成作答后，才会登记为计划进度。只查看答案不会完成任务。','muted'),note);
    try{
      const task=await api('/tasks/'+rid(id)+'/open',{});
      if(task.key!==key)throw new Error('题目与计划任务不匹配。');
      const p=await api('/api/training/exercise?key='+rid(key));
      if(!active(s))return;
      const start=()=>open(p,{onResult:async r=>{
        if(!r.solved){note.textContent='已保存本次练习记录，尚未完成计划任务。';return;}
        try{
          await api('/tasks/'+rid(id)+'/complete?session_id='+rid(r.session_id),{});
          note.textContent='作答已核验，任务已完成。';
        }catch(e){error(note,e);}
      }});
      s.append(line(btn('开始此题',start,note,true),link('返回原计划',supportedDate(date)?route('date',date):route(),'btn sm')));
      start();
    }catch(e){error(note,e);s.append(link('返回计划',route(),'btn sm'));}
  }
  const progress={
    search_bilibili:'正在查询视频课程', inspect_resource:'正在核验正文和出处', inspect_video:'正在读取实际分集',
    analyse_position:'正在用 Stockfish 核实局面', list_games:'正在加载有关的棋局样本',
    draft_study_plan:'正在核对资源、时间与题号', propose_video_conversion:'正在准备转课确认',
    save_recommendations:'正在保存有序的推荐清单'
  };
  window.Unified = Object.freeze({calendar,puzzle,library,card,tool:name=>(progress[String(name).split('__').at(-1)]||'正在核对学习资料')+'…'});
})();
