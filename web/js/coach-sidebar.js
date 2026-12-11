/* Persistent across SPA routes. Model output is text; only validated commands touch the board. */
(function(){
  const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  // Sanitized Markdown: every value is inserted through textContent.  Raw HTML
  // is never parsed, and links are restricted to http(s).
  // 走法文本识别：模型常把 1. e4 d5 2. exd5 … 写成整段或代码块，统一样式。
  const MOVE_TOKEN=/^(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|O-O(?:-O)?|0-0(?:-0)?|e\.p\.)$/;
  const isMoveText=t=>{if(!t||t.length>900)return false;
    const nums=(t.match(/\d+\.{1,3}/g)||[]).length;if(nums<3)return false;
    const rest=t.replace(/\d+\.{1,3}/g," ").trim().split(/\s+/);if(rest.length<6)return false;
    return rest.every(x=>MOVE_TOKEN.test(x));};
  const moveBlock=text=>{const box=make("div",null,"coach-moves");
    String(text).replace(/\s+/g," ").split(/(?=\d+\.{1,3})/).forEach(part=>{const t=part.trim();if(!t)return;
      const m=t.match(/^(\d+\.{1,3})\s*([\s\S]*)$/);const span=make("span",null,"mv");
      if(m){span.append(make("b",m[1]),document.createTextNode(m[2].trim()));}else span.textContent=t;
      box.appendChild(span);});
    return box;};

  const markdown=(host,text)=>{
    host.replaceChildren();host.classList.add("coach-markdown");
    host.dataset.raw=text==null?"":String(text);
    const lines=String(text==null?"":text).replace(/\r\n?/g,"\n").split("\n");
    const inline=(parent,value)=>{
      const pattern=/(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\*[^*\n]+\*|_[^_\n]+_|\[[^\]\n]+\]\(https?:\/\/[^)\s]+\))/g;
      let last=0,match;
      const addText=v=>{if(v)parent.appendChild(document.createTextNode(v));};
      while((match=pattern.exec(value))){
        addText(value.slice(last,match.index));const token=match[0];last=match.index+token.length;
        if(token.startsWith("**")||token.startsWith("__"))parent.appendChild(make("strong",token.slice(2,-2)));
        else if(token.startsWith("`"))parent.appendChild(make("code",token.slice(1,-1)));
        else if(token.startsWith("*")||token.startsWith("_"))parent.appendChild(make("em",token.slice(1,-1)));
        else{const parts=token.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);if(parts)parent.appendChild(make("a",parts[1]));else addText(token);
          if(parts){try{const u=new URL(parts[2]);if(u.protocol==="https:"||u.protocol==="http:")parent.lastChild.href=u.href;}catch{}}
        }
      }
      addText(value.slice(last));
    };
    const blockStart=line=>/^(#{1,6}\s|```|>\s?|[-*+]\s+|\d+\.\s+|\|.*\|$)/.test(line||"");
    let i=0;
    while(i<lines.length){
      const line=lines[i];
      if(!line.trim()){i++;continue;}
      // 分隔线：回答里常用 --- 分节
      if(/^([-*_])\1{2,}$/.test(line.trim())){host.appendChild(make("hr"));i++;continue;}
      if(/^```/.test(line)){
        const buf=[];i++;
        while(i<lines.length&&!/^```/.test(lines[i]))buf.push(lines[i++]);
        if(i<lines.length)i++;
        const body=buf.join("\n").trim();
        if(isMoveText(body)){host.appendChild(moveBlock(body));continue;}
        const code=make("code");code.textContent=body;const pre=make("pre");pre.appendChild(code);host.appendChild(pre);continue;
      }
      const heading=line.match(/^(#{1,6})\s+(.*)$/);
      if(heading){const h=make("h"+Math.min(6,heading[1].length));inline(h,heading[2]);host.appendChild(h);i++;continue;}
      if(/^>\s?/.test(line)){
        const quote=make("blockquote");const buf=[];
        while(i<lines.length&&/^>\s?/.test(lines[i]))buf.push(lines[i++].replace(/^>\s?/,""));
        const qp=make("p");inline(qp,buf.join(" "));quote.appendChild(qp);host.appendChild(quote);continue;
      }
      if(/^[-*+]\s+/.test(line)){
        const items=[];while(i<lines.length&&/^[-*+]\s+/.test(lines[i]))items.push(lines[i++].replace(/^[-*+]\s+/,""));
        const list=make("ul");items.forEach(t=>{const li=make("li");inline(li,t);list.appendChild(li);});
        // 检索/工具日志（getUserEvidence: ok …）折叠起来，正文只留结论。
        const isTrace=items.length>=3&&items.every(t=>/^[a-zA-Z][a-zA-Z0-9_]{2,}[:：]\s?/.test(t));
        if(isTrace){const box=make("details",null,"coach-trace");box.append(make("summary","本轮检索过程 · "+items.length+" 步"),list);host.appendChild(box);}
        else host.appendChild(list);
        continue;
      }
      // 连续走法（1. e4 d5 2. exd5 …）单独成块，否则会被当成有序列表吃掉编号。
      if(/^\d+\.\s/.test(line)&&(line.match(/\d+\.\s/g)||[]).length>=3&&!/[\u4e00-\u9fa5]/.test(line)){
        const buf=[];
        while(i<lines.length&&/^\d+\.\s/.test(lines[i])&&(lines[i].match(/\d+\.\s/g)||[]).length>=2&&!/[\u4e00-\u9fa5]/.test(lines[i]))buf.push(lines[i++]);
        host.appendChild(moveBlock(buf.join(" ")));continue;
      }
      if(/^\d+\.\s+/.test(line)){
        const list=make("ol");
        while(i<lines.length&&/^\d+\.\s+/.test(lines[i])){const li=make("li");inline(li,lines[i++].replace(/^\d+\.\s+/,""));list.appendChild(li);}
        host.appendChild(list);continue;
      }
      if(/^\|.*\|$/.test(line)&&i+1<lines.length&&/^\|?[\s:|-]+\|?$/.test(lines[i+1])&&/-/.test(lines[i+1])){
        const split=row=>row.replace(/^\||\|$/g,"").split("|").map(cell=>cell.trim());
        const table=make("table"),head=make("thead"),body=make("tbody");
        const hrow=make("tr");split(line).forEach(cell=>{const th=make("th");inline(th,cell);hrow.appendChild(th);});head.appendChild(hrow);
        i+=2;
        while(i<lines.length&&/^\|.*\|$/.test(lines[i])){const tr=make("tr");split(lines[i]).forEach(cell=>{const td=make("td");inline(td,cell);tr.appendChild(td);});body.appendChild(tr);i++;}
        table.append(head,body);
        const wrap=make("div",null,"coach-table-wrap");wrap.appendChild(table);host.appendChild(wrap);continue;
      }
      const para=make("p"),buf=[];
      while(i<lines.length&&lines[i].trim()&&!blockStart(lines[i]))buf.push(lines[i++]);
      if(!buf.length)buf.push(lines[i++]);
      inline(para,buf.join(" "));host.appendChild(para);
    }
  };
  window.CoachMarkdown=markdown;
  const {api,resourceCard}=window.LearningSystem;
  const root=make('aside',null,'coach-sidebar');root.setAttribute('aria-label','AI 教练');root.hidden=true;
  const header=make('header',null,'coach-head');
  const headText=make('div',null,'coach-head-text');
  headText.append(make('h3','AI 教练'),make('p','读你当前的棋盘、复盘与题库进度','coach-sub'));
  const expand=make('button','展开页面','btn sm coach-expand'),close=make('button','收起','btn sm coach-close');
  const select=make('select',null,'coach-sessions');select.setAttribute('aria-label','历史教练对话');
  const fresh=make('button','新建对话','btn sm'),rename=make('button','重命名','btn sm'),remove=make('button','删除对话','btn sm');
  const menu=make('details',null,'coach-menu'),menuList=make('div',null,'coach-menu-list');
  menu.append(make('summary','更多','btn sm'),menuList);menuList.append(rename,remove);
  menuList.addEventListener('click',e=>{if(e.target.closest('button'))menu.open=false;});
  document.addEventListener('click',e=>{if(menu.open&&!menu.contains(e.target))menu.open=false;});
  const headActions=make('div',null,'coach-head-actions');headActions.append(expand,close,menu);header.append(headText,headActions);
  const bar=make('div',null,'coach-bar');bar.append(select,fresh);
  const scope=make('select',null,'coach-scope');scope.setAttribute('aria-label','资源范围');for(const [v,t] of [['mixed','本地优先，按需联网'],['local','只使用本地资源'],['online','只搜索在线资源']])scope.add(new Option(t,v));
  // 空对话时给起点，而不是一整片空白。
  const welcome=make('div',null,'coach-welcome');
  welcome.append(make('p','从一句话开始','coach-welcome-eyebrow'),make('h4','今天想练什么？'),make('p','我会先看你当前的棋盘、最近的复盘和题库进度，再回答。','muted'));
  const chips=make('div',null,'coach-chips');
  for(const [text,meta] of [['这盘棋我在哪一步开始落后？','复盘 · 找关键转折'],['今天 20 分钟练什么？','训练 · 按时间排'],['残局总输，先补哪一块？','训练 · 补短板'],['把我最近的失误归个类','画像 · 失误分类']]){
    const b=make('button',null,'coach-chip');b.append(make('span',text,'coach-chip-text'),make('span',meta,'coach-chip-meta'));chips.append(b);}
  welcome.append(chips);
  const log=make('div',null,'coach-messages');
  const thread=make('div',null,'coach-thread');thread.append(welcome,log);
  new MutationObserver(()=>{welcome.hidden=log.children.length>0;}).observe(log,{childList:true});
  const jobsHost=make('div',null,'coach-job-list'),status=make('p','','coach-status'),context=make('p','正在读：当前页面','coach-context-chip');status.setAttribute('role','status');
  headText.append(context);
  // 旧「AI 推荐」入口合并提示，只在从 #/coach 跳过来时出现一次。
  const notice=make('p',null,'coach-notice');notice.hidden=true;notice.setAttribute('role','status');let noticeTimer=null;
  function showNotice(text){notice.textContent=text;notice.hidden=false;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>{notice.hidden=true;},20000);}
  const diagnostics=make('details',null,'coach-diagnostics'),trace=make('pre'),dataTrace=make('pre');diagnostics.append(make('summary','开发者诊断'),dataTrace,trace);
  menuList.append(diagnostics);
  diagnostics.addEventListener('toggle',()=>{if(diagnostics.open)api('/api/learning-v5/diagnostics').then(d=>dataTrace.textContent=JSON.stringify(d,null,2)).catch(e=>dataTrace.textContent=e.message);});
  const auth=make('div',null,'coach-auth'),authText=make('p'),reauth=make('button','重新授权','btn sm'),authLink=make('a','打开授权页面','btn sm'),authCancel=make('button','取消授权','btn sm'),retry=make('button','恢复上次问题','btn sm');
  auth.hidden=true;authLink.target='_blank';authLink.rel='noopener noreferrer';authLink.hidden=true;authCancel.hidden=true;retry.hidden=true;auth.append(authText,reauth,authLink,authCancel,retry);
  const meta=make('div',null,'coach-meta');meta.append(status);
  const form=make('form',null,'coach-composer'),input=make('textarea'),send=make('button','发送','btn primary'),stop=make('button','停止','btn sm');
  input.placeholder='问棋局、练什么，或让我整理这盘复盘…';input.setAttribute('aria-label','教练问题');input.maxLength=6000;stop.type='button';stop.disabled=true;
  const foot=make('div',null,'coach-composer-foot');foot.append(scope,make('span','Enter 发送 · Shift+Enter 换行','coach-hint'),stop,send);
  form.append(input,foot);
  chips.querySelectorAll('button').forEach(b=>{b.type='button';b.onclick=()=>{if(inflight.has(conversationId))return;input.value=b.querySelector('.coach-chip-text').textContent;input.focus();autosize();form.requestSubmit();};});
  input.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();form.requestSubmit();}});
  input.addEventListener('input',autosize);
  root.append(header,bar,notice,thread,jobsHost,auth,meta,form);document.body.append(root);
  const toggle=make('button','AI 教练','btn primary coach-toggle');document.body.append(toggle);
  // 窄屏下侧边栏是浮层，遮罩负责点击关闭并把视觉焦点留在抽屉上。
  const backdrop=make('div',null,'coach-backdrop');backdrop.setAttribute('aria-hidden','true');document.body.append(backdrop);
  let conversationId=sessionStorage.getItem('personal-coach-conversation'),runId=null,controller=null,authTimer=null,lastFailedQuestion=null,full=false,returnRoute='#/home',restoreVersion=0;
  let retainedSnapshot=null;try{retainedSnapshot=JSON.parse(sessionStorage.getItem('coach-page-context')||'null');returnRoute=sessionStorage.getItem('coach-return-route')||returnRoute;}catch{}
  function captureContext(routeHint){const snapshot=window.CoachBridge.snapshot();if(snapshot.fen||snapshot.source_pgn){if(routeHint)snapshot.route=routeHint;retainedSnapshot=snapshot;try{sessionStorage.setItem('coach-page-context',JSON.stringify(snapshot));}catch{}}
    const from=routeHint||location.hash;if(!from.startsWith('#/agent')&&!from.startsWith('#/learning')){returnRoute=from||'#/home';sessionStorage.setItem('coach-return-route',returnRoute);}}
  const inflight=new Map(),cursors=new Map();let pollBusy=false;
  function visible(){document.body.classList.toggle('coach-sidebar-open',!root.hidden&&!full);toggle.setAttribute('aria-expanded',String(!root.hidden));toggle.hidden=full;}
  // 全屏态撑满视口剩余高度：靠 JS 量，比写死 calc 更稳（顶栏在窄屏会换行）。
  function fit(){if(!full)return;const top=root.getBoundingClientRect().top+window.scrollY;root.style.height=Math.max(420,Math.round(window.innerHeight-top-16))+'px';}
  window.addEventListener('resize',()=>{if(full)fit();});
  function refreshContext(){const s=(full&&retainedSnapshot)||window.CoachBridge.snapshot();
    context.textContent=s&&s.fen?`正在读：当前局面 · ${s.history?.length||s.ply||0} 半步`:'正在读：当前页面';}
  function mount(host){full=!!host;root.classList.toggle('coach-full',full);if(host){host.append(root);root.hidden=false;fit();}else{root.hidden=true;root.style.height='';if(root.parentElement!==document.body)document.body.append(root);}expand.textContent=full?'返回':'全屏';expand.title=full?'回到进入前的页面':'在整页打开教练';visible();refreshContext();
    if(host&&sessionStorage.getItem('coach-merged-notice')==='1'){sessionStorage.removeItem('coach-merged-notice');showNotice('「AI 推荐」已经并入这里：以前的推荐、计划和对话记忆都还在，直接问我下一步练什么就行。');}}
  expand.onclick=()=>{if(full)location.hash=returnRoute;else{captureContext();location.hash='#/agent';}};
  toggle.onclick=()=>{root.hidden=!root.hidden;visible();if(!root.hidden)refreshAuth();};close.onclick=()=>{if(full)location.hash=returnRoute;else{root.hidden=true;visible();}};visible();
  backdrop.onclick=()=>{if(full)return;root.hidden=true;visible();};
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!root.hidden&&!full){root.hidden=true;visible();}});
  function busy(){const active=inflight.get(conversationId);controller=active?.controller||null;runId=active?.runId||null;send.disabled=!!active;stop.disabled=!active;stop.hidden=!active;}
  // 贴底才跟随：用户向上翻历史时，新内容不该把他拽回底部。
  let stickOn=true;
  thread.addEventListener('scroll',()=>{stickOn=thread.scrollHeight-thread.scrollTop-thread.clientHeight<140;},{passive:true});
  function stick(){if(!stickOn)return;requestAnimationFrame(()=>{thread.scrollTop=thread.scrollHeight;});}
  let lastBody=null;
  // 回答不带气泡（读起来像正文），提问带气泡（看得出是谁在说）。
  const bubble=(text,role)=>{
    const msg=make('div',null,'coach-msg '+role);
    if(role!=='assistant'){
      const body=make('div',null,'coach-body');body.textContent=text;
      msg.appendChild(body);log.appendChild(msg);lastBody=body;stickOn=true;stick();return body;
    }
    msg.appendChild(make('span','♞','coach-avatar'));
    const body=make('div',null,'coach-body');
    const md=make('div');markdown(md,text||'');
    const foot=make('div',null,'coach-msg-foot');
    const copy=make('button','复制','coach-copy');copy.type='button';
    copy.onclick=()=>{const raw=md.dataset.raw||'';
      const done=ok=>{copy.textContent=ok?'已复制':'复制失败';copy.classList.toggle('done',ok);setTimeout(()=>{copy.textContent='复制';copy.classList.remove('done');},1600);};
      if(navigator.clipboard?.writeText)navigator.clipboard.writeText(raw).then(()=>done(true),()=>done(false));else done(false);};
    foot.append(copy,make('span','','coach-msg-model'));
    body.append(md,foot);msg.appendChild(body);log.appendChild(msg);lastBody=body;stickOn=true;stick();
    return md;
  };
  // 资源卡收进一条可折叠摘要：默认只占一行，展开才是条目列表，
  // 完整信息（摘要、质量标记、全部动作）留在各自的功能页面里。
  const RES_KIND={article:'本地知识',web:'在线网页',video:'在线视频',tutorial:'交互教程',puzzle:'战术练习',game:'历史棋局',opening:'开局参考线路'};
  function resGroup(host){
    let g=host.querySelector(':scope > .coach-res-group');if(g)return g;
    g=make('details',null,'coach-res-group');
    const sum=make('summary',null,'coach-res-sum');
    sum.append(make('span','相关资源','coach-res-label'),make('span','','coach-res-count'));
    g.append(sum,make('div',null,'coach-res-list'));
    const foot=host.querySelector('.coach-msg-foot');
    if(foot)host.insertBefore(g,foot);else host.appendChild(g);
    return g;
  }
  function resRefresh(g){
    const rows=[...g.querySelectorAll('.coach-res-item')];
    const kinds=new Map();rows.forEach(n=>kinds.set(n.dataset.kind,(kinds.get(n.dataset.kind)||0)+1));
    const parts=[...kinds].map(([k,v])=>k+' '+v);
    g.querySelector('.coach-res-count').textContent=rows.length+' 项'+(parts.length?' · '+parts.join('、'):'');
  }
  function card(r){if(log.querySelector(`[data-resource-id="${CSS.escape(r.id)}"]`))return;
    const host=lastBody&&lastBody.isConnected?lastBody:log;
    const group=resGroup(host),list=group.querySelector('.coach-res-list');
    const kind=RES_KIND[r.kind]||(r.content_type==='praxis'?'引擎证据':'资源');
    const item=make('details',null,'coach-res-item');item.dataset.kind=kind;
    const row=make('summary',null,'coach-res-row');
    row.append(make('span',kind,'coach-res-kind'),make('span',r.title||'资源','coach-res-name'));
    item.append(row,resourceCard(r,{conversationId:()=>conversationId}));
    list.appendChild(item);resRefresh(group);stick();}
  // 流式节流：每个 token 重建整段 DOM 会持续抖动，长回答尤其明显。
  let streamTimer=null,streamText='',streamHost=null;
  function streamInto(host,text){streamHost=host;streamText=text;if(streamTimer)return;
    streamTimer=setTimeout(()=>{streamTimer=null;if(streamHost)markdown(streamHost,streamText);stick();},90);}
  function streamFlush(host,text){clearTimeout(streamTimer);streamTimer=null;streamHost=null;markdown(host,text);stick();}
  function autosize(){input.style.height='auto';input.style.height=Math.min(200,Math.max(52,input.scrollHeight))+'px';}
  let doneTimer=null;
  function announce(text){status.textContent=text;clearTimeout(doneTimer);doneTimer=setTimeout(()=>{status.textContent='';},2400);}
  function renderAuth(data){clearTimeout(authTimer);const waiting=['starting','waiting'].includes(data.status);auth.hidden=['unknown','verified'].includes(data.status);authText.textContent=data.message||'';reauth.hidden=waiting;authCancel.hidden=!waiting;authLink.hidden=true;
    if(data.status==='waiting'&&data.auth_url){try{const u=new URL(data.auth_url);if(u.protocol==='https:'){authLink.href=u.href;authLink.hidden=false;}}catch{}}
    retry.hidden=!(lastFailedQuestion&&data.status==='authorized');if(waiting)authTimer=setTimeout(refreshAuth,1000);
  }
  async function refreshAuth(){try{renderAuth(await api('/api/coach-v1/auth'));}catch(e){auth.hidden=false;authText.textContent=e.message;}}
  reauth.onclick=async()=>{if(!confirm('重新授权会更新本机 CodeBuddy 登录。继续？'))return;try{renderAuth(await api('/api/coach-v1/auth/start',{confirmed:true}));}catch(e){status.textContent=e.message;}};
  authCancel.onclick=async()=>{try{renderAuth(await api('/api/coach-v1/auth/cancel',{}));}catch(e){status.textContent=e.message;}};retry.onclick=()=>{input.value=lastFailedQuestion||'';input.focus();};
  async function sessions(){const d=await api('/api/coach-v1/conversations?limit=100');select.replaceChildren(new Option('选择历史对话',''));for(const c of d.items)select.add(new Option(c.title||'新对话',c.id));select.value=conversationId||'';}
  async function renderJobs(jobs){jobsHost.replaceChildren();for(const j of jobs.filter(x=>x.kind==='video_tutorial'||['running','queued','interrupted'].includes(x.status))){
    const row=make('div',null,'learning-job');row.append(make('p',`${j.kind==='video_tutorial'?'视频教程':'教练回答'} · ${j.status} · ${j.progress?.stage||''}`));
    if(j.progress?.message)row.append(make('p',j.progress.message,'muted'));
    if(['queued','running','cancel_requested'].includes(j.status)){const cancel=make('button','取消任务','btn sm');cancel.onclick=async()=>{try{await api(j.kind==='coach_agent'?'/api/coach-v1/agent/'+j.id+'/cancel':'/api/coach-v1/jobs/'+j.id+'/cancel',{});await poll();}catch(e){status.textContent=e.message;}};row.append(cancel);}
    if(j.kind==='video_tutorial'&&['failed','cancelled','interrupted'].includes(j.status)){const retryJob=make('button','重试','btn sm');retryJob.onclick=async()=>{try{if(!confirm('确认重新检测并继续生成教程？'))return;const x=typeof j.input==='string'?JSON.parse(j.input):j.input;await api('/api/learning-v5/video-jobs',{conversation_id:conversationId,resource_id:x.resource_id,confirmed:true});await poll();}catch(e){status.textContent=e.message;}};row.append(retryJob);}
    if(j.result?.resource)row.append(resourceCard(j.result.resource,{conversationId:()=>conversationId}));jobsHost.append(row);
  }}
  async function restore(){const cid=conversationId,version=++restoreVersion;if(!cid){log.replaceChildren();jobsHost.replaceChildren();busy();return;}
    try{let offset=0,all=[],c;do{c=await api('/api/coach-v1/conversations/'+cid+'?limit=100&offset='+offset);all.push(...c.messages);offset+=c.messages.length;}while(c.has_more);
      if(cid!==conversationId||version!==restoreVersion)return;log.replaceChildren();lastBody=null;for(const m of all){bubble(m.content,m.role);const ctx=typeof m.context==='string'?JSON.parse(m.context):m.context;for(const r of ctx?.resources||[])card(r);for(const cmd of ctx?.ui_proposals||[])if(['propose_plan_update','propose_resource_task','propose_video_task'].includes(cmd.action))applyUI(cmd,null);}
      await renderJobs(c.jobs);const latest=c.jobs.find(j=>j.kind==='coach_agent');if(latest)trace.textContent=JSON.stringify(latest.progress,null,2).slice(-60000);busy();stickOn=true;stick();
    }catch(e){status.textContent=e.message;}
  }
  fresh.onclick=async()=>{try{const d=await api('/api/coach-v1/conversations',{});conversationId=d.id;sessionStorage.setItem('personal-coach-conversation',conversationId);await sessions();await restore();}catch(e){status.textContent=e.message;}};
  rename.onclick=async()=>{if(!conversationId)return;const title=prompt('会话名称');if(!title?.trim())return;try{await api('/api/coach-v1/conversations/'+conversationId,{title:title.trim()},'PATCH');await sessions();}catch(e){status.textContent=e.message;}};
  remove.onclick=async()=>{if(!conversationId||!confirm('删除当前会话及其历史？用户画像和长期记忆会保留。'))return;try{await api('/api/coach-v1/conversations/'+conversationId+'?confirmed=true',{},'DELETE');conversationId=null;sessionStorage.removeItem('personal-coach-conversation');await sessions();await restore();}catch(e){status.textContent=e.message;}};
  select.onchange=()=>{conversationId=select.value||null;if(conversationId)sessionStorage.setItem('personal-coach-conversation',conversationId);else sessionStorage.removeItem('personal-coach-conversation');restore();};
  stop.onclick=async()=>{const active=inflight.get(conversationId);try{if(active?.runId)await api('/api/coach-v1/agent/'+active.runId+'/cancel',{});else{const c=await api('/api/coach-v1/conversations/'+conversationId);for(const j of c.jobs.filter(x=>x.kind==='coach_agent'&&['queued','running'].includes(x.status)))await api('/api/coach-v1/agent/'+j.id+'/cancel',{});}}catch(e){status.textContent=e.message;}};
  function applyUI(cmd,expected){
    if(cmd.action==='propose_plan_update'){log.append(window.TrainingPage.proposalCard(cmd.proposal,()=>status.textContent='已确认训练计划。'));return expected;}
    if(cmd.action==='propose_resource_task'){log.append(resourceCard(cmd.proposal.resource,{conversationId:()=>conversationId,proposal:cmd.proposal}));return expected;}
    if(cmd.action==='propose_video_task'){card(cmd.resource);return expected;}
    if(cmd.action==='open_analysis_board'){
      if(window.CoachBridge.snapshot().revision!==expected&&!(full&&retainedSnapshot?.revision===expected))throw Error('局面已变化，拒绝旧的打开棋盘操作');
      window.AnalysisBoard.captureReturn();sessionStorage.setItem('cc-analysis-source',JSON.stringify({source:cmd.source,session:cmd.session,orientation:cmd.orientation,return_context:cmd.return_context}));
      if(location.hash==='#/analysis')window.AnalysisBoard.render(document.querySelector('#app'));else location.hash='#/analysis';return expected;
    }
    return window.CoachBridge.apply(cmd,expected);
  }
  form.onsubmit=async event=>{
    event.preventDefault();const question=input.value.trim();if(!question||inflight.has(conversationId))return;
    if(!conversationId){const d=await api('/api/coach-v1/conversations',{});conversationId=d.id;sessionStorage.setItem('personal-coach-conversation',conversationId);}
    const cid=conversationId,snapshot=(full&&retainedSnapshot)||window.CoachBridge.snapshot(),active={controller:new AbortController(),runId:null};let expected=snapshot.revision,partial='';inflight.set(cid,active);busy();
    context.textContent=snapshot.fen?`正在读：当前局面 · ${snapshot.history?.length||snapshot.ply||0} 半步`:'正在读：当前页面（未选棋局）';
    bubble(question,'user');const answer=bubble('','assistant'),answerMsg=answer.closest('.coach-msg');answerMsg.classList.add('streaming');
    input.value='';autosize();status.textContent='正在思考…';trace.textContent='';stickOn=true;stick();
    function handle(item){if(item.type==='run'){active.runId=item.run_id;cursors.set(item.run_id,item.seq||0);busy();}if(item.seq&&active.runId)cursors.set(active.runId,item.seq);
      if(item.type==='delta'){partial+=item.text;streamInto(answer,partial);}
      if(item.type==='answer'){streamFlush(answer,item.text);partial='';answerMsg.classList.remove('streaming');}
      if(cid!==conversationId)return;
      if(item.type==='diagnostic'){trace.textContent=(trace.textContent+JSON.stringify(item.event,null,2)+'\n').slice(-60000);if(item.event.tool)status.textContent='工具：'+item.event.tool;}
      if(item.type==='resource')card(item.resource);
      if(item.type==='ui'){try{expected=applyUI(item.command,expected);}catch(e){status.textContent=e.message;}}
      if(item.type==='error'){answerMsg.classList.remove('streaming');status.textContent=item.error.message;if(item.error.code==='auth_required'){lastFailedQuestion=question;renderAuth({status:'auth_required',message:item.error.message});}}
      if(item.type==='done'){answerMsg.classList.remove('streaming');const model=answerMsg.querySelector('.coach-msg-model');if(item.model&&model)model.textContent=item.model;announce('回答完成');}
      if(item.type==='cancelled'){answerMsg.classList.remove('streaming');status.textContent='已取消';}
    }
    try{const response=await fetch('/api/coach-v1/agent',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({message:question,conversation_id:cid,context:snapshot,resource_scope:scope.value}),signal:active.controller.signal});
      if(!response.ok){const d=await response.json();throw Error(typeof d.detail==='string'?d.detail:JSON.stringify(d.detail));}
      const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let cut;while((cut=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,cut);buffer=buffer.slice(cut+1);if(line.trim())handle(JSON.parse(line));}}buffer+=decoder.decode();if(buffer.trim())handle(JSON.parse(buffer));
    }catch(e){if(cid===conversationId)status.textContent='连接中断或请求失败：'+e.message+'；服务端状态将自动恢复。';}
    finally{inflight.delete(cid);busy();sessions().catch(()=>{});if(cid===conversationId)await restore();}
  };
  async function poll(){if(pollBusy||!conversationId)return;pollBusy=true;const cid=conversationId;try{
    const c=await api('/api/coach-v1/conversations/'+cid+'?limit=1');if(cid!==conversationId)return;await renderJobs(c.jobs);
    const active=c.jobs.find(x=>x.kind==='coach_agent'&&['running','queued'].includes(x.status));
    if(!inflight.has(cid)){
      if(active){send.disabled=true;stop.disabled=false;runId=active.id;
        const d=await api('/api/coach-v1/agent/'+active.id+'/events?after='+(cursors.get(active.id)||0));for(const e of d.events){cursors.set(active.id,e.seq);if(e.type==='resource')card(e.resource);if(e.type==='diagnostic')trace.textContent=JSON.stringify(e.event,null,2);}
      }else{const count=log.querySelectorAll('.coach-msg').length;if(count!==c.total)await restore();busy();}
    }
  }catch(e){status.textContent=e.message;}finally{pollBusy=false;}}
  window.CoachChat={mount,restore,captureContext};window.addEventListener('learning-jobs-changed',poll);setInterval(()=>{if(!root.hidden)poll();},2000);
  sessions().then(restore).catch(e=>status.textContent=e.message);refreshAuth();
})();
