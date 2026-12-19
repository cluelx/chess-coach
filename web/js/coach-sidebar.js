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
    if (isMoveText(text)) {
      const tryLine=make('button','棋盘回放','btn sm coach-preview');
      tryLine.type='button';
      tryLine.onclick=()=>{
        try {
          if(full&&studio)studio.preview(text);
          else window.AnalysisBoard.open({type:'pgn',pgn:text},'white',{route:location.hash,label:'返回对话'});
        } catch(e){status.textContent=e.message;}
      };
      box.append(tryLine);
    }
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
  const desktop=Boolean(window.chessDesktop?.isDesktop);
  const root=make('aside',null,'coach-sidebar');root.setAttribute('aria-label','AI 教练');root.hidden=true;
  const header=make('header',null,'coach-head');
  const headText=make('div',null,'coach-head-text');
  headText.append(make('h3','AI 教练'),make('p',desktop?'CodeBuddy SDK · 棋局、复盘与训练':'读你当前的棋盘、复盘与题库进度','coach-sub'));
  const expand=make('button','展开页面','btn sm coach-expand'),close=make('button','收起','btn sm coach-close');
  const select=make('select',null,'coach-sessions');select.setAttribute('aria-label','历史教练对话');
  const fresh=make('button','新建对话','btn sm'),rename=make('button','重命名','btn sm'),remove=make('button','删除对话','btn sm');
  const glyph=name=>window.Academy?.icon(name)||document.createDocumentFragment();
  fresh.prepend(glyph('plus'));remove.classList.add('danger');
  const menu=make('details',null,'coach-menu'),menuList=make('div',null,'coach-menu-list');
  menu.append(make('summary','更多','btn sm'),menuList);menuList.append(rename,remove);
  menu.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu.open){menu.open=false;e.stopPropagation();menu.querySelector('summary').focus();}});
  menuList.addEventListener('click',e=>{if(e.target.closest('button'))menu.open=false;});
  document.addEventListener('click',e=>{if(menu.open&&!menu.contains(e.target))menu.open=false;});
  const headActions=make('div',null,'coach-head-actions');headActions.append(expand,close,menu);header.append(headText,headActions);
  const bar=make('div',null,'coach-bar');bar.append(select,fresh);
  const scope=make('select',null,'coach-scope');scope.setAttribute('aria-label','资源范围');for(const [v,t] of [['mixed','本地与互联网'],['local','只使用本地资源']])scope.add(new Option(t,v));
  // 空对话时给起点，而不是一整片空白。
  const welcome=make('div',null,'coach-welcome');
  welcome.append(make('h4','想从哪一步聊起？'),make('p','可以直接在棋盘上试走，再提问。也可以从复盘、训练或学习计划开始。','muted'));
  const chips=make('div',null,'coach-chips');
  for(const [text,meta] of [['这盘棋我在哪一步开始落后？','复盘 · 找关键转折'],['今天 20 分钟练什么？','训练 · 按时间排'],['残局总输，先补哪一块？','训练 · 补短板'],['把我最近的失误归个类','画像 · 失误分类']]){
    const b=make('button',null,'coach-chip');b.append(make('span',text,'coach-chip-text'),make('span',meta,'coach-chip-meta'));chips.append(b);}
  {
    welcome.lastElementChild.textContent='问题、对话、局面和相关工具结果会发给 CodeBuddy，可能消耗账号额度。“本地资料”仅限制检索来源，模型仍需联网。';

  }
  scope.options[1].textContent='只查本地资料（模型联网）';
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
  const photo=make('input'), upload=make('button','识别棋盘','btn sm'), candidates=make('div');
  photo.type='file';photo.accept='image/png,image/jpeg,image/webp';photo.hidden=true;
  upload.type='button';upload.onclick=()=>photo.click();
  photo.onchange=async()=>{
    const file=photo.files[0];photo.value='';
    if(!file)return;
    candidates.replaceChildren();upload.disabled=true;
    try {
      if(file.size>5*1024*1024)throw Error('请使用不超过 5 MiB 的 PNG、JPEG 或 WebP 图片。');
      const data=await new Promise((resolve,reject)=>{
        const reader=new FileReader();
        reader.onload=()=>resolve(reader.result.split(',')[1]);
        reader.onerror=()=>reject(Error('无法读取图片'));
        reader.readAsDataURL(file);
      });
      status.textContent='正在本机识别棋盘…';
      const boards=await api('/api/learning/image',{data});
      if(!boards.length)throw Error('未找到棋盘，请裁剪后重试。');
      status.textContent='请核对棋盘朝向、行棋方和易位权。默认白方走、无易位权。';
      const selectBoard=make('select'), fen=make('input'), open=make('button','校验并打开棋盘','btn sm');
      selectBoard.setAttribute('aria-label','候选棋盘');
      boards.forEach((_,i)=>selectBoard.add(new Option('棋盘 '+(i+1),i)));
      fen.setAttribute('aria-label','核对并编辑 FEN');fen.style.width='100%';
      selectBoard.onchange=()=>{fen.value=boards[selectBoard.selectedIndex].placement+' w - - 0 1';};
      selectBoard.onchange();open.type='button';
      open.onclick=async()=>{
        try {
          const checked=await api('/api/learning/position',{content:fen.value.trim()});
          if(checked.moves.length)throw Error('请输入完整 FEN。');
          window.AnalysisBoard.open({type:'fen',fen:checked.fen},'white',{route:location.hash,label:'返回教练'});
          candidates.replaceChildren();status.textContent='已打开棋盘';
        }catch(error){status.textContent=error.message;}
      };
      const dismiss=make('button','取消','btn sm');dismiss.type='button';
      dismiss.onclick=()=>{candidates.replaceChildren();status.textContent='';};
      candidates.append(selectBoard,fen,open,dismiss);
    }catch(error){status.textContent=error.message;}
    finally{upload.disabled=false;}
  };
  upload.prepend(glyph('photo'));
  send.append(glyph('send'));
  foot.prepend(upload);
  form.append(photo,candidates,input,foot);
  chips.querySelectorAll('button').forEach(b=>{b.type='button';b.onclick=()=>{if(inflight.has(conversationId))return;input.value=b.querySelector('.coach-chip-text').textContent;input.focus();autosize();form.requestSubmit();};});
  input.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();form.requestSubmit();}});
  input.addEventListener('input',autosize);
  root.append(header,bar,notice,thread,jobsHost,auth,meta,form);document.body.append(root);
  const rail=document.querySelector('.academy-rail .rail-tail');
  const toggle=make('button',null,rail?'coach-toggle':'btn primary coach-toggle');
  const caption=make('span','侧栏提问','rail-label');
  root.id='coach-panel';toggle.type='button';toggle.setAttribute('aria-controls',root.id);
  toggle.append(glyph('ask'),caption);
  // A fixed lower-right button covers move controls when a long PV is scrolled.
  // Keep the launcher beside theme & layout, reachable in both rail widths.
  if(rail)rail.insertBefore(toggle,rail.querySelector('#theme-toggle'));else document.body.append(toggle);
  // 窄屏下侧边栏是浮层，遮罩负责点击关闭并把视觉焦点留在抽屉上。
  const backdrop=make('div',null,'coach-backdrop');backdrop.setAttribute('aria-hidden','true');document.body.append(backdrop);
  let conversationId=sessionStorage.getItem('personal-coach-conversation'),runId=null,controller=null,authTimer=null,lastFailedQuestion=null,full=false,returnRoute='#/home',restoreVersion=0;
  let contextRemoved=false;const cDetails=make('details',null,'coach-context-details'),cSummary=make('summary','局面上下文'),cText=make('p',''),cClear=make('button','不附带此局面','btn sm');cClear.type='button';cDetails.append(cSummary,cText,cClear);headText.append(cDetails);
  function activeContext(){const raw=(full&&retainedSnapshot)||window.CoachBridge.snapshot();if(contextRemoved)return {route:location.hash,page:'learning',revision:raw?.revision||0,history:[],ply:0};return raw||{}}
  cClear.onclick=()=>{contextRemoved=!contextRemoved;cClear.textContent=contextRemoved?'重新附带当前局面':'不附带此局面';refreshContext()};
  let retainedSnapshot=null;try{retainedSnapshot=JSON.parse(sessionStorage.getItem('coach-page-context')||'null');returnRoute=sessionStorage.getItem('coach-return-route')||returnRoute;}catch{}
  function captureContext(routeHint){const snapshot=window.CoachBridge.snapshot();if(routeHint&&routeHint!==returnRoute)contextRemoved=false;if(!snapshot.fen&&!snapshot.source_pgn&&routeHint&&!String(retainedSnapshot?.revision||'').startsWith('studio:')&&!/^#\/(agent|coach|learning)(?:[?]|$)/.test(routeHint)){retainedSnapshot=null;sessionStorage.removeItem('coach-page-context')}if(snapshot.fen||snapshot.source_pgn){if(routeHint)snapshot.route=routeHint;retainedSnapshot=snapshot;try{sessionStorage.setItem('coach-page-context',JSON.stringify(snapshot));}catch{}}
    const from=routeHint||location.hash;if(!/^#\/(agent|coach|learning)(?:[?]|$)/.test(from)){returnRoute=from||'#/home';sessionStorage.setItem('coach-return-route',returnRoute);}}
  const inflight=new Map(),cursors=new Map(),finishedRuns=new Set();let pollBusy=false,creating=null,sessionSeq=0;
  function visible(){
    const open=!root.hidden&&!full;
    document.body.classList.toggle('coach-sidebar-open',open);
    toggle.setAttribute('aria-expanded',String(open));toggle.hidden=full;
    caption.textContent=open?'收起教练':'侧栏提问';
    toggle.dataset.tip=open?'收起侧栏教练':'打开侧栏提问';
    toggle.setAttribute('aria-label',toggle.dataset.tip);
  }
  let studio=null,returnAsSidebar=false;
  function retainBoard(value) {
    if(value?.fen!==retainedSnapshot?.fen)contextRemoved=false;retainedSnapshot=value;
    try{sessionStorage.setItem('coach-page-context',JSON.stringify(value))}catch{}
    refreshContext();
  }
  function refreshContext(){const s=activeContext();cText.textContent=contextRemoved?'本轮不附带局面。':s.fen?'FEN：'+s.fen:'没有附带棋局。';
    context.textContent=s&&s.fen?`正在读：当前局面 · ${s.history?.length||s.ply||0} 半步`:'正在读：当前页面';}
  function mount(host){full=!!host;root.classList.toggle('coach-full',full);closeResults();if(host){
      if(window.AcademyStudio)studio ||= AcademyStudio.create(root,retainBoard);
      root.hidden=false;
      if(studio)studio.mount(host,retainedSnapshot);
      else host.replaceChildren(root); // standalone assistant, no board modules mounted
      refreshAuth();
    }else{root.hidden=!returnAsSidebar;returnAsSidebar=false;root.style.height='';if(root.parentElement!==document.body)document.body.append(root);}expand.textContent=full?'返回':'全屏';expand.setAttribute('aria-label',full?'返回原页面':'展开页面');expand.title=full?'回到进入前的页面':'在整页打开教练';visible();refreshContext();
    if(host){let origin;try{origin=JSON.parse(sessionStorage.getItem('academy-media-question')||'null')}catch{}if(origin&&typeof origin.question==='string'&&/^\/tutorial\/[a-f0-9]{24}$/.test(origin.route)){sessionStorage.removeItem('academy-media-question');input.value=origin.question.slice(0,6000);autosize();contextRemoved=true;refreshContext();const backToMedia=make('a','返回视频原段','btn sm');backToMedia.href=origin.route;const previous=headText.querySelector('.academy-video-return');if(previous)previous.remove();backToMedia.classList.add('academy-video-return');headText.append(backToMedia);input.focus();}}
    if(host&&sessionStorage.getItem('coach-merged-notice')==='1'){sessionStorage.removeItem('coach-merged-notice');showNotice('「AI 推荐」已经并入这里：以前的推荐、计划和对话记忆都还在，直接问我下一步练什么就行。');}}
  expand.onclick=()=>{if(full){returnAsSidebar=true;location.hash=returnRoute;}else{captureContext();location.hash='#/agent';}};
  function dismissSide(){
    if(full||root.hidden)return;
    const restore=root.contains(document.activeElement);
    root.hidden=true;visible();
    if(restore)toggle.focus({preventScroll:true});
  }
  toggle.onclick=()=>{
    if(!root.hidden){dismissSide();return;}
    root.hidden=false;visible();refreshAuth();input.focus({preventScroll:true});
  };
  close.onclick=()=>{if(full)location.hash=returnRoute;else dismissSide()};visible();
  backdrop.onclick=dismissSide;
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&!event.defaultPrevented&&!event.isComposing&&!document.querySelector('dialog[open]')&&!event.target.closest?.('dialog'))dismissSide();
  });
  function busy(){const active=inflight.get(conversationId);controller=active?.controller||null;runId=active?.runId||null;send.disabled=!!active||!!creating||form.dataset.pending==='1';stop.disabled=!active;stop.hidden=!active;}
  // 贴底才跟随：用户向上翻历史时，新内容不该把他拽回底部。
  let stickOn=true;
  thread.addEventListener('scroll',()=>{stickOn=thread.scrollHeight-thread.scrollTop-thread.clientHeight<140;},{passive:true});
  let stickFrame=0;
  function stick(){
    if(!stickOn||stickFrame)return;
    stickFrame=requestAnimationFrame(()=>{stickFrame=0;if(stickOn&&!root.hidden)thread.scrollTop=thread.scrollHeight;});
  }
  const jump=make('button','回到最新','btn sm coach-jump');
  jump.type='button';jump.hidden=true;meta.append(jump);jump.onclick=()=>{stickOn=true;stick()};
  thread.addEventListener('scroll',()=>{jump.hidden=stickOn},{passive:true});
  let lastBody=null;
  // 回答不带气泡（读起来像正文），提问带气泡（看得出是谁在说）。
  const bubble=(text,role)=>{
    const msg=make('div',null,'coach-msg '+role);
    if(role!=='assistant'){
      const body=make('div',null,'coach-body');body.textContent=text;
      msg.appendChild(body);log.appendChild(msg);lastBody=body;stickOn=true;stick();return body;
    }
    const avatar=make('img',null,'coach-avatar');avatar.src='/static/favicon.svg?v=2';avatar.alt='教练';msg.appendChild(avatar);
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
  function autosize(){input.style.height='auto';input.style.height=Math.min(200,Math.max(52,input.scrollHeight))+'px';}
  let doneTimer=null;
  function announce(text){status.textContent=text;clearTimeout(doneTimer);doneTimer=setTimeout(()=>{if(status.textContent===text)status.textContent='';},2400);}
  let lastAuthStatus = 'unknown', authRegion = 'cn';
  function renderAuth(data){
    clearTimeout(authTimer);
    lastAuthStatus = data.status;
    authRegion = data.region === 'intl' ? 'intl' : 'cn';
    const waiting=['starting','waiting'].includes(data.status);
    auth.hidden=desktop ? false : ['unknown','verified'].includes(data.status);
    const regionLabel = authRegion === 'intl' ? '国际版' : '国内版';
    authText.textContent=desktop&&data.status==='unknown'?'已就绪 · '+regionLabel+'。首次使用请登录；已有授权可直接提问。':(desktop&&data.status!=='sdk_required'?regionLabel+' · ':'')+(data.message||'');
    reauth.textContent=desktop?(data.status==='sdk_required'?'前往设置':data.status==='unknown'?'登录 CodeBuddy':['verified','authorized'].includes(data.status)?'切换账号':'重新授权'):'重新授权';
    reauth.hidden=waiting;authCancel.hidden=!waiting;authLink.hidden=true;
    if(data.status==='waiting'&&data.auth_url){try{const u=new URL(data.auth_url);if(u.protocol==='https:'){authLink.href=u.href;authLink.hidden=false;}}catch{}}
    retry.hidden=!(lastFailedQuestion&&data.status==='authorized');if(waiting)authTimer=setTimeout(refreshAuth,1000);
  }
  async function refreshAuth(){try{renderAuth(await api('/api/coach-v1/auth'));}catch(e){auth.hidden=false;authText.textContent=e.message;}}
  window.addEventListener('coach-sdk-ready',refreshAuth);
  reauth.onclick=async()=>{
    if(desktop&&lastAuthStatus==='sdk_required'){location.hash='#/settings';return;}
    const reset=false;
    if(!confirm(desktop?(reset?'重新登录会替换本应用的 '+(authRegion==='intl'?'国际版':'国内版')+' CodeBuddy 授权。继续？':'使用自己的 CodeBuddy '+(authRegion==='intl'?'国际版':'国内版')+'账号登录？不会发起模型请求。'):'重新授权会更新本机 CodeBuddy 登录。继续？'))return;
    try{renderAuth(await api('/api/coach-v1/auth/start',{confirmed:true,reset}));}catch(e){status.textContent=e.message;}
  };
  authCancel.onclick=async()=>{try{renderAuth(await api('/api/coach-v1/auth/cancel',{}));}catch(e){status.textContent=e.message;}};retry.onclick=()=>{input.value=lastFailedQuestion||'';input.focus();};
  // The API caps each list at 100. Never discard the active conversation
  // just because a long-time learner has reached the second page.
  const older='__older__';
  let listed=0,moreBusy=false;
  async function sessions(append=false){
    const seq=++sessionSeq;
    const offset=append?listed:0;
    const data=await api('/api/coach/conversations?limit=100'+(offset?'&offset='+offset:''));
    if(seq!==sessionSeq)return;
    const previous=select.selectedOptions[0];
    if(!append)select.replaceChildren(new Option('选择历史对话',''));
    else select.querySelectorAll('[data-continuation]').forEach(n=>n.remove());
    const known=new Set(Array.from(select.options,o=>o.value));
    for(const c of data.items)if(!known.has(c.id)){
      select.add(new Option(c.title||'新对话',c.id));known.add(c.id);
    }
    listed=offset+data.items.length;
    if(conversationId&&!known.has(conversationId)&&data.has_more){
      const active=new Option(previous?.value===conversationId?previous.text:'当前对话（较早）',conversationId);
      active.dataset.continuation='active';select.add(active);
    }
    if(data.has_more&&data.items.length){
      const extra=new Option('载入更早对话 · '+listed+' / '+data.total,older);
      extra.dataset.continuation='older';select.add(extra);
    }
    select.value=conversationId||'';
  }

  function closeResults(){}
  async function restore(){
    const cid=conversationId,seq=++restoreVersion;
    if(!cid){log.replaceChildren();busy();return}
    try{
      const data=await api('/api/coach/conversations/'+cid);
      if(cid!==conversationId||seq!==restoreVersion)return;
      log.replaceChildren();
      let previous='';
      for(const m of data.messages){
        const md=bubble(m.content,m.role);
        if(m.role==='user'){previous=m.content;continue}
        for(const a of md.querySelectorAll('a')){
          const url=m.sources?.[a.getAttribute('href')];
          if(url){a.href=url;a.target='_blank';a.rel='noreferrer noopener'}
          else a.removeAttribute('href');
        }
        for(const card of m.context?.cards||[])Unified.card(md.parentElement,card);
        if(m.context?.metrics?.model){
          const model=md.parentElement.querySelector('.coach-msg-model');
          if(model)model.textContent=m.context.metrics.model;
        }
        if(m.context?.status&&m.context.status!=='completed'){
          const question=previous,again=make('button','重新提问','btn sm');
          again.onclick=()=>{input.value=question;autosize();input.focus()};md.after(again);
        }
        if(!m.context?.run)md.after(make('small','历史对话','muted'));
      }
      if(data.active)watch(cid,data.active);
      else inflight.delete(cid);
      busy();stick();
    }catch(e){status.textContent=e.message;busy()}
  }
  async function watch(cid,id){
    const seq=restoreVersion,active={runId:id};
    inflight.set(cid,active);busy();
    const md=bubble('正在连接教练…','assistant');
    let cursor=0,answer='',progress='正在思考…';
    try{
      while(seq===restoreVersion&&cid===conversationId){
        const r=await api('/api/coach/runs/'+id+'?after='+cursor);
        if(seq!==restoreVersion||cid!==conversationId)return;
        for(const e of r.events){
          cursor=e.seq;
          if(e.type==='delta')answer+=e.text;
          if(e.type==='answer')answer=e.text;
          if(e.type==='search')progress='正在查找公开资料…';
          if(e.type==='skill')progress='正在准备'+({'build-study-plan':'学习安排','find-chess-course':'课程研究','import-chess-course':'视频转课'}[e.name]||'教练工具')+'…';
          if(e.type==='tool')progress=Unified.tool(e.name);
          if(e.type==='result'&&!e.ok)progress='正在核对材料和参数…';
        }
        md.textContent=answer||progress;status.textContent=progress;stick();
        if(!['queued','running','cancel_requested'].includes(r.status)){
          inflight.delete(cid);status.textContent='';busy();
          await Promise.all([sessions(),restore(),refreshAuth()]);return;
        }
        await new Promise(resolve=>setTimeout(resolve,600));
      }
    }catch(e){
      if(cid!==conversationId)return;
      status.textContent='连接中断，任务可能仍在运行。';
      const b=make('button','恢复连接','btn sm');b.onclick=restore;md.append(b);
    }
  }
  fresh.onclick=async()=>{
    if(creating||form.dataset.pending==='1')return;
    const previous=conversationId;
    fresh.disabled=select.disabled=true;send.disabled=true;
    creating=(async()=>{
      try{
        const d=await api('/api/coach/conversations',{});
        if(previous!==conversationId)return false;
        conversationId=d.id;sessionStorage.setItem('personal-coach-conversation',conversationId);
        status.textContent='';jobsHost.replaceChildren();log.replaceChildren();lastBody=null;
        await Promise.all([sessions(),restore()]);return true;
      }catch(e){status.textContent=e.message;return false}
    })();
    try{await creating}finally{creating=null;fresh.disabled=select.disabled=false;busy()}
  };
  rename.onclick=async()=>{if(!conversationId)return;const title=await Academy.ask('会话名称');if(!title?.trim())return;try{await api('/api/coach/conversations/'+conversationId,{title:title.trim()},'PATCH');await sessions();}catch(e){status.textContent=e.message;}};
  remove.onclick=async()=>{if(!conversationId||!confirm('删除当前会话及其历史？用户画像和长期记忆会保留。'))return;try{await api('/api/coach/conversations/'+conversationId+'?confirmed=true',{},'DELETE');conversationId=null;sessionStorage.removeItem('personal-coach-conversation');await sessions();await restore();}catch(e){status.textContent=e.message;}};
  select.onchange=async()=>{
    if(creating||moreBusy)return;
    if(select.value===older){
      select.value=conversationId||'';moreBusy=select.disabled=true;
      try{await sessions(true);announce('已加载更早对话，再次展开即可选择。')}
      catch(e){status.textContent='未能加载更早对话：'+e.message}
      finally{moreBusy=false;select.disabled=!!creating;select.focus()}
      return;
    }
    status.textContent='';jobsHost.replaceChildren();conversationId=select.value||null;if(conversationId)sessionStorage.setItem('personal-coach-conversation',conversationId);else sessionStorage.removeItem('personal-coach-conversation');restore();};

  stop.onclick=async()=>{try{if(runId)await api('/api/coach/runs/'+runId+'/cancel',{})}catch(e){status.textContent=e.message}};
  let pending;
  form.onsubmit=async event=>{
    event.preventDefault();
    const message=input.value.trim();
    if(!message||send.disabled)return;
    const context=activeContext(),cid=conversationId,fen=context.fen||null;
    const ply=context.decision_ply||context.ply;
    const review=Number.isInteger(context.review_id)&&Number.isInteger(ply)&&ply>0?
      {review_id:context.review_id,review_ply:ply}:{};
    const signature=JSON.stringify([message,cid,fen,review,scope.value]);
    if(pending?.signature!==signature)pending={signature,id:crypto.randomUUID()};
    form.dataset.pending='1';busy();status.textContent='正在发送…';
    try{
      const data=await api('/api/coach/messages',{request_id:pending.id,message,conversation_id:cid,fen,...review,online:scope.value!=='local'});
      pending=null;
      if(cid!==conversationId)return;
      conversationId=data.conversation_id;sessionStorage.setItem('personal-coach-conversation',conversationId);
      input.value='';autosize();status.textContent='';lastFailedQuestion=message;
      await Promise.all([sessions(),restore()]);
    }catch(e){status.textContent=e.message}
    finally{form.dataset.pending='0';busy()}
  };
  window.CoachChat={mount,restore,captureContext,renderMarkdown:markdown,draft(text){captureContext(location.hash);input.value=String(text).slice(0,6000);autosize();if(!full)location.hash='#/agent';setTimeout(()=>input.focus(),150);}};
  sessions().then(restore).catch(e=>status.textContent=e.message);refreshAuth();
})();
