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
  const scope=make('select',null,'coach-scope');scope.setAttribute('aria-label','资源范围');for(const [v,t] of [['mixed','本地与互联网'],['local','只使用本地资源'],['online','只搜索在线资源']])scope.add(new Option(t,v));
  // 空对话时给起点，而不是一整片空白。
  const welcome=make('div',null,'coach-welcome');
  welcome.append(make('h4','想从哪一步聊起？'),make('p','可以直接在棋盘上试走，再提问。也可以从复盘、训练或学习计划开始。','muted'));
  const chips=make('div',null,'coach-chips');
  for(const [text,meta] of [['这盘棋我在哪一步开始落后？','复盘 · 找关键转折'],['今天 20 分钟练什么？','训练 · 按时间排'],['残局总输，先补哪一块？','训练 · 补短板'],['把我最近的失误归个类','画像 · 失误分类']]){
    const b=make('button',null,'coach-chip');b.append(make('span',text,'coach-chip-text'),make('span',meta,'coach-chip-meta'));chips.append(b);}
  if (desktop) {
    welcome.lastElementChild.textContent='问题、对话、局面和相关工具结果会发给 CodeBuddy，可能消耗账号额度。“本地资料”仅限制检索来源，模型仍需联网。';
    scope.options[1].textContent='只查本地资料（模型联网）';
  }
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
  // 资源卡收进一条可折叠摘要：默认只占一行，展开才是条目列表，
  // 完整信息（摘要、质量标记、全部动作）留在各自的功能页面里。
  const RES_KIND={engine:'引擎推演',article:'本地知识',web:'在线网页',video:'在线视频',tutorial:'交互教程',puzzle:'战术练习',game:'历史棋局',opening:'开局参考线路'};
  const libraryButton=make('button','收藏与课程','btn sm');
  menuList.prepend(libraryButton);
  let states={};
  const stateLabels={unseen:'未学习',later:'稍后学习',learning:'学习中',learned:'已学习',review:'需要复习',understood:'已理解',unclear:'未理解'};
  function refreshMarks(id){
    for(const row of document.querySelectorAll('[data-row-id="'+CSS.escape(id)+'"]')){
      const mark=states[id]||{};
      row.querySelector('.coach-mark').textContent=[mark.favorite?'★':'',stateLabels[mark.state]].filter(Boolean).join(' ');
      const favorite=row.querySelector('.coach-star'),select=row.querySelector('.coach-mark-state');
      if(favorite)favorite.textContent=mark.favorite?'取消收藏':'收藏';
      if(select)select.value=mark.state||'unseen';
    }
  }
  function markControls(r,actions){
    const favorite=make('button','收藏','btn sm coach-star');
    const select=make('select',null,'coach-mark-state');select.setAttribute('aria-label','学习状态');
    for(const [v,t] of Object.entries(stateLabels))select.add(new Option(t,v));
    async function update(event){
      favorite.disabled=select.disabled=true;
      try{
        await window.CoachLibrary.mark(r.id,event);
        const mark=states[r.id]??={};
        if(['favorite','unfavorite'].includes(event))mark.favorite=event==='favorite';else mark.state=event;
      }catch(e){status.textContent=e.message;}finally{favorite.disabled=select.disabled=false;refreshMarks(r.id);actions.dispatchEvent(new Event('study-change',{bubbles:true}));}
    }
    favorite.onclick=()=>update(states[r.id]?.favorite?'unfavorite':'favorite');
    select.onchange=()=>update(select.value);
    actions.append(favorite,select);refreshMarks(r.id);
  }
  const profile=make('button','教练记忆','btn sm');menuList.prepend(profile);
  profile.onclick=async()=>{
    menu.open=false;
    try{
      const memories=await api('/api/coach-v1/memories');
      const d=make('dialog',null,'coach-plan'),close=make('button','关闭','btn sm');
      close.onclick=()=>d.close();d.onclose=()=>d.remove();d.setAttribute('aria-label','教练记忆');d.append(close);
      for(const [kind,title] of Object.entries({preference:'学习偏好',goal:'学习目标',important_dialogue:'重要对话'})){
        d.append(make('h3',title));
        for(const m of memories.items.filter(m=>m.kind===kind)){
          const row=make('div'),text=make('p',m.text),change=make('button','修改','btn sm'),del=make('button','删除','btn sm');
          const url='/api/coach-v1/memories/'+m.id;
          change.onclick=async()=>{
            const value=(await Academy.ask('更新记忆',text.textContent))?.trim();if(!value)return;
            try{await api(url,{kind,text:value,confirmed:true},'PUT');text.textContent=value;}catch(e){row.append(make('p',e.message));}
          };
          del.onclick=async()=>{
            if(!confirm('确认删除这条记忆？'+text.textContent))return;
            try{await api(url+'?confirmed=true',{},'DELETE');row.remove();}catch(e){row.append(make('p',e.message));}
          };
          row.append(text,change,del);d.append(row);
        }
      }
      document.body.append(d);d.showModal();
    }catch(e){status.textContent=e.message;}
  };
  libraryButton.onclick=()=>{menu.open=false;location.hash='#/favorites';};
  function renderInterpretation(host,value,original,scopeValue) {
    if(!host||!value?.rewritten)return;
    host.querySelector(':scope > .coach-interpretation')?.remove();
    const details=make('details',null,'coach-interpretation');
    details.append(make('summary','教练如何理解这一问','coach-topic'),make('p',value.deliverable||'直接回答'),
      make('p',value.rewritten));
    if(scopeValue)details.append(make('p',scopeValue==='local'?'只使用本地资源':scopeValue==='online'?'只查在线资料':'本地与互联网','muted'));
    const correct=make('button','纠正理解','btn sm');
    correct.onclick=()=>{
      input.value=(original||value.rewritten)+'\n补充或纠正：'; input.focus();autosize();
    };
    details.append(correct);host.append(details);
  }
  function saveActions(message,ctx,host){
    const save=make('button','收藏回答','btn primary');
    const course=make('button','请教练编写完整课程','btn sm');
    host.append(save);
    if(ctx.position_note)host.append(make('p','棋局库核对 · '+ctx.position_note,'coach-topic'));
    const summary=ctx.research_summary;
    if(summary?.searches?.length||ctx.answer_status==='partial'){
      const more=make('button','继续补查','btn sm');
      more.onclick=()=>{
        const origin=host.closest('.coach-msg');
        const messages=[...log.querySelectorAll('.coach-msg')];
        if(origin&&messages.at(-1)!==origin){showNotice('请在最新一轮补查，或用资料卡片定向追问');return;}
        input.value='再找一些，保留上一轮的精选，补齐遗漏的教学资料。';input.focus();autosize();
      };
      const replace=make('button','换一批资料','btn sm');
      replace.onclick=()=>{input.value='换一批资料，不重复推荐上一轮的选项。';input.focus();autosize();};
      host.append(more,replace);
    }
    if(summary?.searches?.length){
      const panel=make('details');
      panel.append(make('summary','检索范围与阅读记录','coach-topic'));
      if(summary.plan?.topics)panel.append(make('p',summary.plan.topics.join(' · ')));
      for(const x of summary.searches)panel.append(make('p',x.tool+' · '+x.query+(x.matched!=null?' · 返回 '+x.returned+' / 匹配 '+x.matched:'')+' · 新增 '+x.new));
      panel.append(make('p','网页返回内容 '+summary.web_returns+' 项，未保证全文覆盖。'));host.append(panel);
    }
    renderInterpretation(host,ctx.interpretation,ctx.original_question,ctx.resource_scope);
    const items=(ctx.resources||[]).filter(r=>r.tier!=='candidate');
    if(items.length){
      if(!ctx.interpretation||['lesson','research'].includes(ctx.interpretation.intent))host.append(course);
      const edit=make('button','整理为资料集合','btn sm');edit.onclick=()=>store(true,true);host.append(edit);
    }
    const feedback=make('div',null,'learning-actions');feedback.setAttribute('role','status');host.append(feedback);
    async function store(courseMode,edit=false){
      save.disabled=course.disabled=true;
      try{
        const result=await window.CoachLibrary.saveAnswer(message,items,courseMode,{edit});
        if(!result)return;
        const open=make('a',courseMode?'打开资料集合':'查看收藏回答','btn sm');
        open.href=window.CoachLibrary.url(result.id);
        feedback.replaceChildren(make('span',courseMode?'资料集合已保存，不是教学课程。':'回答已收藏。'),open);
      }catch(e){feedback.textContent='未能保存：'+e.message;}
      finally{save.disabled=course.disabled=false;}
    }
    save.onclick=()=>store(false);course.onclick=()=>{
      const names=items.filter(r=>r.tier==='priority'||r.tier==='line').slice(0,8).map(r=>r.title);
      input.value='请据上一份回答编写可回放的完整课程，不要把资料或短线路直接当课。逐节提供目标、讲解、合法示例、活动和检查答案。参考：'+names.join('；');
      input.focus();autosize();showNotice('已准备课程请求；发送后由教练编写。');
    };
  }
  const labels={priority:'优先学习',extra:'其他优质资源',line:'棋谱与推演',mentioned:'回答提及',candidate:'其他候选'};
  const panel=make('aside',null,'coach-results');
  const panelClose=make('button','关闭资料面板','btn sm');
  const panelBody=make('div');
  panel.append(panelClose,panelBody);root.append(panel);panel.hidden=true;
  function closeResults(){panel.hidden=true;panelBody.replaceChildren();root.classList.remove('has-results');}
  panelClose.onclick=closeResults;
  function resGroup(host){
    let g=host.querySelector(':scope > .coach-res-group');if(g)return g;
    g=make('details',null,'coach-res-group');g.open=true;
    const sum=make('summary',null,'coach-res-sum');
    sum.append(make('span','相关资源','coach-res-label'),make('span','','coach-res-count'));
    g.append(sum,make('div',null,'coach-res-list'));
    const foot=host.querySelector('.coach-msg-foot');
    if(foot)host.insertBefore(g,foot);else host.appendChild(g);
    const browse=make('button','在面板查看','btn sm coach-browse');
    browse.onclick=()=>{
      panelBody.replaceChildren();
      const all=Array.from(g.querySelectorAll('.coach-res-item'),row=>row.resource);
      const search=make('input'),type=make('select'),order=make('select'),results=make('div'),filters=make('div',null,'coach-filters');
      search.type='search';search.placeholder='筛选标题、主题、作者';search.setAttribute('aria-label',search.placeholder);
      type.setAttribute('aria-label','资源类型');order.setAttribute('aria-label','排列方式');
      type.add(new Option('全部类型',''));
      for(const k of new Set(all.map(r=>r.kind)))type.add(new Option(RES_KIND[k]||k,k));
      for(const [key,label] of [['','推荐顺序'],['duration','时长从短到长'],['views','播放量从高到低']])order.add(new Option(label,key));
      filters.append(search,type,order);panelBody.append(filters,results);
      function duration(r){
        if(!r.duration)return Infinity;
        const parts=String(r.duration).split(':').map(Number);
        return parts.every(Number.isFinite)?parts.reduce((a,b)=>a*60+b,0):Infinity;
      }
      const draw=()=>{
        results.replaceChildren();
        const term=search.value.trim().toLowerCase();
        const rows=all.filter(r=>(!type.value||r.kind===type.value)&&[r.title,r.line_name,r.topic,r.author,r.reason,r.excerpt].join(' ').toLowerCase().includes(term));
        if(order.value==='duration')rows.sort((a,b)=>duration(a)-duration(b));
        if(order.value==='views')rows.sort((a,b)=>(Number(b.view_count)||0)-(Number(a.view_count)||0));
        if(!rows.length)results.append(make('p','没有符合筛选条件的资料'));
        for(const r of rows)card(r,results);
        results.querySelectorAll('.coach-browse').forEach(n=>n.remove());
      };
      search.oninput=type.onchange=order.onchange=draw;draw();
      panel.hidden=false;root.classList.add('has-results');
    };
    g.after(browse);
    return g;
  }
  function resRefresh(g,kind){
    const kinds=g.kindCounts??=new Map();
    kinds.set(kind,(kinds.get(kind)||0)+1);
    g.rowCount=(g.rowCount||0)+1;
    const parts=[...kinds].map(([k,v])=>k+' '+v);
    g.querySelector('.coach-res-count').textContent=g.rowCount+' 项'+(parts.length?' · '+parts.join('、'):'');
  }
  function card(r,host=lastBody&&lastBody.isConnected?lastBody:log){
    const existing=host.querySelector('[data-row-id="'+CSS.escape(r.id)+'"]');
    if(existing&&(!r.tier||JSON.stringify(existing.resource)===JSON.stringify(r)))return;
    const group=resGroup(host),list=group.querySelector('.coach-res-list');
    if(existing){
      const before=RES_KIND[existing.resource?.kind]||'资源',oldSection=existing.closest('[data-title]');
      if(group.kindCounts){const count=(group.kindCounts.get(before)||1)-1;if(count)group.kindCounts.set(before,count);else group.kindCounts.delete(before);}
      group.rowCount=Math.max(0,(group.rowCount||1)-1);
      existing.remove();if(oldSection&&!oldSection.querySelector('.coach-res-item'))oldSection.remove();
    }
    const kind=RES_KIND[r.kind]||'资源';
    const tier=r.tier||'source';
    const title=tier==='candidate'?'更多候选（未纳入课程或计划）':[r.topic,labels[tier]||'用户与任务资源'].filter(Boolean).join(' · ');
    let section=[...list.children].find(el=>el.dataset.title===title);
    if(!section){
      section=make('details');section.dataset.title=title;
      section.open=!!r.merged||['priority','source'].includes(tier)||(tier==='line'&&!list.querySelector('[data-priority]'));
      if(tier==='priority')section.dataset.priority='1';
      section.append(make('summary',title,'coach-topic'));list.append(section);
    }
    let container=section;
    const timed=['tutorial','video'].includes(r.kind)&&r.source_id&&Number.isFinite(r.start_s);
    if(timed){
      container=[...section.children].find(el=>el.dataset.clipSource===r.source_id);
      if(!container){
        container=make('details');container.dataset.clipSource=r.source_id;
        container.append(make('summary','','coach-topic'));section.append(container);
      }
      container.firstChild.textContent=(r.title||'视频')+' · '+container.children.length+' 个时间点';
    }
    const item=make('details',null,'coach-res-item');item.dataset.kind=kind;
    item.resource=r;item.dataset.rowId=r.id;
    const row=make('summary',null,'coach-res-row');
    row.append(make('span',r.eco||kind,'coach-res-kind'),make('span',r.line_name||r.title||'资源','coach-res-name'));
    row.append(make('small','','coach-mark'));
    if(timed){
      const seconds=Math.floor(r.start_s);
      row.querySelector('.coach-res-name').textContent=Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')+' '+(r.excerpt||r.title||'').slice(0,64);
    }
    if(tier==='priority'&&Number.isInteger(r.recommendation_number)&&r.recommendation_number>0){
      row.querySelector('.coach-res-kind').prepend('第'+r.recommendation_number+'项 · ');
      item.dataset.recommendationNumber=String(r.recommendation_number);
    }
    item.append(row);container.append(item);
    const bundledReading=r.kind==='tutorial'&&/^first-game:\d+$/.test(r.source_id||'')&&/^\/#\/first-game\?section=\d+$/.test(r.local_url||'');
    if(['priority','source'].includes(tier)&&!timed&&(r.kind==='video'||bundledReading))item.open=true;
    refreshMarks(r.id);
    section.firstChild.textContent=title+'（'+(section.children.length-1)+'）';
    const showResource=()=>{
      if(!item.open||item.children.length>1)return;
      const contents=resourceCard(r,{conversationId:()=>conversationId});
      const ask=make('button','询问教练','btn sm');
      ask.onclick=()=>{
        const ref=r.kind==='article'?'文档 ID '+r.source_id:r.url||r.source_url||'资源 ID '+r.id;
        input.value='关于《'+r.title+'》（ '+ref+' ），请根据可读取的原文解释：';
        input.focus();autosize();
      };
      contents.querySelector('.learning-actions').append(ask);
      item.append(contents);
      markControls(r,contents.querySelector('.learning-actions'));
    };
    item.ontoggle=showResource;if(item.open)showResource();
    if(!timed||container.children.length===2)resRefresh(group,kind);if(host===lastBody)stick();
  }
  // 流式节流：每个 token 重建整段 DOM 会持续抖动，长回答尤其明显。
  const streams=new WeakMap();
  function streamInto(host,text){
    if(!host.isConnected)return;
    const queued=streams.get(host);
    if(queued){queued.text=text;return}
    const next={text};streams.set(host,next);
    next.timer=setTimeout(()=>{
      streams.delete(host);if(!host.isConnected)return;
      markdown(host,next.text);stick();
    },90);
  }
  function streamFlush(host,text){
    clearTimeout(streams.get(host)?.timer);streams.delete(host);
    if(host.isConnected){markdown(host,text);stick();}
  }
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
    const reset=!desktop || lastAuthStatus!=='unknown';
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
    const data=await api('/api/coach-v1/conversations?limit=100'+(offset?'&offset='+offset:''));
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
  async function renderJobs(jobs){jobsHost.replaceChildren();for(const j of jobs.filter(x=>x.kind==='video_tutorial'||x===jobs[0]||['running','queued','interrupted'].includes(x.status)||(x.status==='failed'&&x===jobs[0]))){
    const row=make('div',null,'learning-job');row.append(make('p',`${j.kind==='video_tutorial'?'视频教程':'教练回答'} · ${j.status} · ${j.progress?.stage||''}`));
    if(j.kind==='coach_agent'){
      const result=typeof j.result==='string'?JSON.parse(j.result||'{}'):j.result||{},usage=result.usage||{},end=['queued','running'].includes(j.status)?Date.now()/1000:j.updated_at,elapsed=Number.isFinite(end)&&Number.isFinite(j.created_at)?Math.max(0,Math.round(end-j.created_at)):null;const message=(elapsed===null?'耗时未报告':'实际经过 '+elapsed+' 秒')+' · '+(Number.isFinite(usage.input_tokens)&&Number.isFinite(usage.output_tokens)?'已报告 Token：输入 '+usage.input_tokens+' / 输出 '+usage.output_tokens+(result.usage_complete?'':'（部分）'):'Token 未报告')+' · 费用不可用';row.append(make('small',message));}
    if(j.kind==='coach_agent'&&['interrupted','failed'].includes(j.status)){
      const retry=make('button','载入原问题重试','btn sm');
      retry.onclick=()=>{const old=typeof j.input==='string'?JSON.parse(j.input):j.input;input.value=old.message;scope.value=old.resource_scope||'mixed';input.focus();autosize();};
      row.append(retry);
    }
    if(j.kind==='coach_agent'&&Array.isArray(j.progress)){
      const recent=j.progress.filter(x=>x.type==='tool_completed'||x.type==='native_tool_completed').slice(-3);
      const findings=recent.map(e=>({search_opening_knowledge:'标准线路',search_local_tutorials:'教程片段',get_user_evidence:'实战决策',search_local_knowledge:'知识资料',WebSearch:'联网搜索',WebFetch:'网页抓取',organize_materials:'资料分组'}[e.tool]||'查询')+(Number.isInteger(e.output?.returned)?' '+e.output.returned+' 项':''));
      if(findings.length)row.append(make('p','最近完成 · '+findings.join(' → '),'muted'));
    }
    if(j.progress?.message)row.append(make('p',j.progress.message,'muted'));
    if(j.kind==='coach_agent'&&['running','queued'].includes(j.status)){
      const finish=make('button','结束搜索并回答','btn sm');
      finish.onclick=async()=>{try{await api('/api/coach-v1/agent/'+j.id+'/finish',{});status.textContent='已要求停止新检索，正在等待本轮整理。';finish.disabled=true;}catch(e){status.textContent=e.message;}};
      row.append(finish);
    }
    if(['queued','running','cancel_requested'].includes(j.status)){const cancel=make('button','取消任务','btn sm');cancel.onclick=async()=>{try{await api(j.kind==='coach_agent'?'/api/coach-v1/agent/'+j.id+'/cancel':'/api/coach-v1/jobs/'+j.id+'/cancel',{});await poll();}catch(e){status.textContent=e.message;}};row.append(cancel);}
    if(!desktop&&j.kind==='video_tutorial'&&['failed','cancelled','interrupted'].includes(j.status)){const retryJob=make('button','重试','btn sm');retryJob.onclick=async()=>{try{if(!confirm('确认重新检测并继续生成教程？'))return;const x=typeof j.input==='string'?JSON.parse(j.input):j.input;await api('/api/learning-v5/video-jobs',{conversation_id:conversationId,resource_id:x.resource_id,confirmed:true});await poll();}catch(e){status.textContent=e.message;}};row.append(retryJob);}
    if(j.result?.resource)row.append(resourceCard(j.result.resource,{conversationId:()=>conversationId}));jobsHost.append(row);
  }}
  async function restore(maintain=false){
    closeResults();
    const cid=conversationId,version=++restoreVersion;
    if(!cid){log.replaceChildren();jobsHost.replaceChildren();lastBody=null;status.textContent='';busy();return;}
    // A history request started by a previous click must not erase live bubbles.
    const live=inflight.get(cid);
    if(live?.fragment){
      log.replaceChildren(...live.fragment);
      lastBody=live.answer.closest('.coach-body');
      live.repaint();
      status.textContent=live.progress||'正在思考…';
      busy();stick();return;
    }
    try{let offset=0,all=[],c;do{c=await api('/api/coach-v1/conversations/'+cid+'?limit=100&offset='+offset);all.push(...c.messages);offset+=c.messages.length;}while(c.has_more);
      if(cid!==conversationId||version!==restoreVersion||inflight.has(cid))return;
      const preserve=maintain&&!stickOn, top=thread.scrollTop;
      const expanded=maintain?[...log.querySelectorAll('[data-row-id]')].map(n=>[n.dataset.rowId,n.open]):[];
      log.replaceChildren();lastBody=null;for(const m of all){bubble(m.content,m.role);const ctx=typeof m.context==='string'?JSON.parse(m.context):m.context;if(m.role==='assistant')saveActions(m,ctx||{},lastBody);
      if(ctx?.research_plan){
        const d=make('details',null,'coach-res-group');
        d.append(make('summary','已确认的研究计划','coach-topic'),make('pre',ctx.research_plan));lastBody.append(d);
      }
      if(ctx?.answer_status==='partial'&&!m.content.includes('本轮检索已停止'))log.append(make('p','部分回答 · '+ctx.stop_reason,'muted'));for(const r of ctx?.resources||[])card(r);for(const cmd of ctx?.ui_proposals||[])offerUI(cmd,ctx.revision,ctx);}
      if(maintain&&expanded.length){const rows=[...log.querySelectorAll('[data-row-id]')];rows.forEach((n,i)=>{if(expanded[i]?.[0]===n.dataset.rowId&&expanded[i][1]){n.open=true;n.ontoggle?.();}});}
      if(preserve){stickOn=false;thread.scrollTop=top}
      await renderJobs(c.jobs);const latest=c.jobs.find(x=>x.kind==='coach_agent');if(latest)trace.textContent=JSON.stringify(latest.progress,null,2).slice(-60000);busy();
      if(!preserve){stickOn=true;stick()}
    }catch(e){status.textContent=e.message;}
  }
  fresh.onclick=async()=>{
    if(creating||form.dataset.pending==='1')return;
    const previous=conversationId;
    fresh.disabled=select.disabled=true;send.disabled=true;
    creating=(async()=>{
      try{
        const d=await api('/api/coach-v1/conversations',{});
        if(previous!==conversationId)return false;
        conversationId=d.id;sessionStorage.setItem('personal-coach-conversation',conversationId);
        status.textContent='';jobsHost.replaceChildren();log.replaceChildren();lastBody=null;
        await Promise.all([sessions(),restore()]);return true;
      }catch(e){status.textContent=e.message;return false}
    })();
    try{await creating}finally{creating=null;fresh.disabled=select.disabled=false;busy()}
  };
  rename.onclick=async()=>{if(!conversationId)return;const title=await Academy.ask('会话名称');if(!title?.trim())return;try{await api('/api/coach-v1/conversations/'+conversationId,{title:title.trim()},'PATCH');await sessions();}catch(e){status.textContent=e.message;}};
  remove.onclick=async()=>{if(!conversationId||!confirm('删除当前会话及其历史？用户画像和长期记忆会保留。'))return;try{await api('/api/coach-v1/conversations/'+conversationId+'?confirmed=true',{},'DELETE');conversationId=null;sessionStorage.removeItem('personal-coach-conversation');await sessions();await restore();}catch(e){status.textContent=e.message;}};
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
  stop.onclick=async()=>{const active=inflight.get(conversationId);try{if(active?.runId)await api('/api/coach-v1/agent/'+active.runId+'/cancel',{});else{const c=await api('/api/coach-v1/conversations/'+conversationId);for(const j of c.jobs.filter(x=>x.kind==='coach_agent'&&['queued','running'].includes(x.status)))await api('/api/coach-v1/agent/'+j.id+'/cancel',{});}}catch(e){status.textContent=e.message;}};
  function offerUI(cmd,expected,source){
    if(cmd.action==='propose_backfill'){
      const btn=make('button','补算未分析的 '+cmd.game_ids.length+' 盘','btn sm');
      btn.onclick=async()=>{
        if(!confirm('使用 Stockfish 深度 20 补算这些对局并保存？已分析的棋局会跳过。'))return;
        try{await api('/api/coach-v1/history/analyse',{game_ids:cmd.game_ids,confirmed:true,depth:20});btn.disabled=true;btn.textContent='已提交，可在历史分析任务中查看';}catch(e){status.textContent=e.message;}
      };
      lastBody.append(btn);return expected;
    }
    if(cmd.action==='propose_memory'){
      const old=cmd.previous,del=cmd.operation==='delete';
      const box=make('div',null,'card'),btn=make('button',del?'确认删除记忆':old?'确认修改记忆':'确认记住','btn sm');
      if(old)box.append(make('p','当前记录 · '+old.text));
      if(!del)box.append(make('p','拟保存 · '+cmd.text));
      box.append(btn);lastBody.append(box);
      btn.onclick=async()=>{
        const url='/api/coach-v1/memories';
        if(del&&!confirm('确定删除这条长期记忆？原始聊天记录会保留。'))return;
        btn.disabled=true;
        try{
          const rows=(await api(url)).items;
          if(old&&!rows.some(x=>x.id===old.id&&x.revision===old.revision))throw Error('原记忆已修改或删除，请重新提出请求。');
          if(!old&&rows.some(x=>x.text===cmd.text&&x.kind===cmd.kind)){btn.textContent='已记住';return;}
          await api(url+(old?'/'+old.id:'')+(del?'?confirmed=true':''),del?{}:{text:cmd.text,kind:cmd.kind,confirmed:true},del?'DELETE':old?'PUT':'POST');
          btn.textContent=del?'已删除':'已保存';
        }catch(e){btn.disabled=false;status.textContent=e.message;}
      };
      return expected;
    }
    if(cmd.action?.startsWith('propose_'))return applyUI(cmd,expected);
    const b=make('button',cmd.action==='open_analysis_board'?'打开分析棋盘':'在当前棋盘查看','btn sm');
    const origin=source||(full&&retainedSnapshot)||window.CoachBridge.snapshot();
    b.onclick=()=>{try{
      const current=(full&&retainedSnapshot)||window.CoachBridge.snapshot();
      if(current.route!==origin.route||(current.fen??null)!==(origin.fen??null)||(current.review_id??null)!==(origin.review_id??null))throw Error('棋盘来源已变化，请重新提问。');
      applyUI(cmd,expected);}catch(e){status.textContent=e.message;}};
    (lastBody||log).append(b);return expected;
  }
  // A local write can finish while a stale history fetch replaces its DOM. Apply the
  // confirmed receipt to every mounted copy AND replay it when history renders later.
  // The map contains only server-confirmed opaque result IDs and is bounded per page.
  const savedActions=new Map();
  window.addEventListener('coach-library-changed',e=>{if(['unfavorite','deleted'].includes(e.detail?.event)){for(const [key,id] of savedActions)if(key.startsWith('favorite:')&&id===e.detail.id)savedActions.delete(key);}});
  function rememberAction(key,id){
    if(!/^[a-f0-9]{32}$/.test(id||''))return;
    savedActions.set(key,id);if(savedActions.size>256)savedActions.delete(savedActions.keys().next().value);
    for(const e of root.querySelectorAll('[data-confirmed-action]'))if(e.dataset.confirmedAction===key)e.applyConfirmedAction?.(id);
  }
  function bindAction(node,key,serverId,apply){
    node.dataset.confirmedAction=key;node.applyConfirmedAction=apply;
    const id=savedActions.get(key)||serverId;if(/^[a-f0-9]{32}$/.test(id||''))apply(id);
  }
  function applyUI(cmd,expected){
    if(cmd.action==='propose_work'){
      if(/^[a-f0-9]{32}$/.test(cmd.ref)){
        const h=make('section',null,'card coach-artifact'),a=make('a','打开教练成果 · '+cmd.title,'btn primary');
        a.href='#/study-works?id='+cmd.ref+(cmd.version?'&version='+cmd.version:'');h.append(a);
        if(cmd.kind==='lesson'){
          const fav=make('button','收藏课程','btn primary');
          const favoriteLink=id=>{const link=make('a','查看收藏课程','btn sm');link.href=CoachLibrary.url(id);return link;};
          const key='favorite:'+cmd.ref+':'+cmd.version,slot=make('span');
          slot.append(fav);h.append(slot);bindAction(h,key,cmd.favorite_as,id=>slot.replaceChildren(favoriteLink(id)));
          fav.onclick=async()=>{fav.disabled=true;try{
            const saved=await api('/api/academy/works/'+cmd.ref+'/'+cmd.version+'/favorite',{});rememberAction(key,saved.id);CoachLibrary.notifyChange(saved.id,'course');
          }catch(e){fav.disabled=false;status.textContent=e.message}};
          AcademyAssignments.action(h,{kind:'work',ref:cmd.ref,version:cmd.version});
        }
        (lastBody||log).append(h);
      }return expected;}
    if(cmd.action==='propose_curriculum'){
      if(/^[a-f0-9]{32}$/.test(cmd.ref)){
        const h=make('section',null,'card coach-artifact'),entry=make('a','查看计划草稿 · '+cmd.title,'btn sm');
        entry.href='#/study-plan?version='+cmd.ref;
        const note=make('p',null,'muted');note.setAttribute('role','status');
        const adopt=make('button','采用整份学习计划','btn primary');
        function adopted(id){adopt.disabled=true;adopt.dataset.accepted='1';adopt.textContent='已采用';entry.textContent='查看已采用的学习计划';entry.href='#/study-plan?version='+id;note.textContent='已采用，此处保留当时采用的版本。';}
        const key='adopt:'+cmd.ref;bindAction(h,key,cmd.adopted_as,adopted);
        adopt.onclick=async()=>{
          adopt.disabled=true;
          try{
            const result=await api('/api/academy/plans/'+cmd.ref+'/adopt',{confirmed:true,merge:true});rememberAction(key,result.active);note.textContent='已采用，可从首页进入具体任务。';
          }catch(e){note.textContent=e.message;}
          finally{adopt.disabled=adopt.dataset.accepted==='1';}
        };
        for(const t of (cmd.preview||[]))h.append(make('p','第 '+t.day+' 天 · '+t.goal+' · '+t.minutes+' 分钟'));h.append(adopt,entry,note);(lastBody||log).append(h);
      }return expected;}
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
    if(desktop&&lastAuthStatus==='sdk_required'){status.textContent='请先在设置中获取 CodeBuddy。问题会保留在输入框。';return;}
    if(form.dataset.pending==='1')return;
    form.dataset.pending='1';send.disabled=true;
    try {
    if(creating&&!await creating)return;
    const startCid=conversationId;
    const approval=await window.CoachResearch.confirmPlan(question,scope.value);
    if(startCid!==conversationId)return;
    if(!approval||inflight.has(conversationId))return;
    closeResults();
    if(!conversationId){const d=await api('/api/coach-v1/conversations',{});if(startCid!==conversationId)return;conversationId=d.id;sessionStorage.setItem('personal-coach-conversation',conversationId);}
    ++restoreVersion;
    const cid=conversationId,snapshot=activeContext(),active={controller:new AbortController(),runId:null};let expected=snapshot.revision,partial='';inflight.set(cid,active);busy();
    context.textContent=snapshot.fen?`正在读：当前局面 · ${snapshot.history?.length||snapshot.ply||0} 半步`:'正在读：当前页面（未选棋局）';
    form.dataset.pending='';
    bubble(question,'user');const answer=bubble('','assistant'),answerMsg=answer.closest('.coach-msg');answerMsg.classList.add('streaming');
    input.value='';autosize();status.textContent='正在思考…';trace.textContent='';stickOn=true;stick();
    const running=make('details',null,'coach-activity'),summary=make('summary','工具活动'),steps=make('ol');
    running.hidden=true;running.append(summary,steps);answer.before(running);
    // Reattach this conversation, not whichever history the user viewed meanwhile.
    active.answer=answer;active.fragment=[...log.childNodes];active.repaint=()=>{if(partial)streamInto(answer,partial)};
    function handle(item){if(item.type==='run'){active.runId=item.run_id;cursors.set(item.run_id,item.seq||0);busy();}if(item.seq&&active.runId)cursors.set(active.runId,item.seq);
      if(item.type==='delta'){partial+=item.text;streamInto(answer,partial);}
      if(item.type==='answer'){streamFlush(answer,item.text);partial='';answerMsg.classList.remove('streaming');}
      if((item.type==='done'||item.type==='error')&&active.runId){finishedRuns.add(active.runId);if(finishedRuns.size>32)finishedRuns.delete(finishedRuns.values().next().value);}
      if(cid!==conversationId)return;
      if(item.type==='diagnostic'){trace.textContent=(trace.textContent+JSON.stringify(item.event,null,2)+'\n').slice(-60000);const ev=item.event;
        if(ev.type==='interpreting')status.textContent='正在理解你的问题…';
        if(ev.type==='planning')status.textContent='正在拆分研究主题…';
        if(ev.type==='study_plan')status.textContent='研究主题 · '+(ev.plan.topics||[]).join('、');
        if(ev.type==='research_checkpoint')status.textContent='已收集 '+ev.candidates+' 项 · '+ev.next_step;
        if(ev.tool){
          const phase={search_opening_knowledge:'核对标准变例',search_local_knowledge:'检索本地知识',get_knowledge_record:'阅读资料',search_local_tutorials:'查找已有教程',WebSearch:'搜索互联网',WebFetch:'阅读网页',organize_materials:'按知识点整理资料',get_user_evidence:'核对实战证据'};
          status.textContent=(phase[ev.tool]||ev.tool)+(ev.type.endsWith('completed')?' · 已完成':'…');
        }}
      if(item.type==='diagnostic'&&(item.event.tool||['planning','study_plan','research_checkpoint'].includes(item.event.type))){
        const line=status.textContent;active.progress=line;
        if(line&&line!==steps.lastElementChild?.textContent){
          running.hidden=false;steps.append(make('li',line));
          summary.textContent='工具活动 · '+steps.children.length+' 项';
        }
      }
      if(item.type==='interpretation')renderInterpretation(answer.closest('.coach-body'),item.value,question,item.scope);
      if(item.type==='memory_saved')showNotice('已记住偏好 · '+item.text);
      if(item.type==='resource')card(item.resource);
      if(item.type==='ui'){try{expected=offerUI(item.command,expected,snapshot);}catch(e){status.textContent=e.message;}}
      if(item.type==='error'){answerMsg.classList.remove('streaming');status.textContent=item.error.message;if(item.error.code==='auth_required'){lastFailedQuestion=question;renderAuth({status:'auth_required',message:item.error.message});}}
      if(item.type==='done'){answerMsg.classList.remove('streaming');const model=answerMsg.querySelector('.coach-msg-model');if(item.model&&model)model.textContent=item.model;announce('回答完成');if(item.model&&lastAuthStatus==='unknown')void refreshAuth();}
      if(item.type==='cancelled'){answerMsg.classList.remove('streaming');status.textContent='已取消';}
    }
    try{const response=await fetch('/api/coach-v1/agent',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({message:question,conversation_id:cid,context:snapshot,resource_scope:approval.scope,interactive:true,research_plan:approval.plan}),signal:active.controller.signal});
      if(!response.ok){const d=await response.json();throw Error(typeof d.detail==='string'?d.detail:JSON.stringify(d.detail));}
      const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let cut;while((cut=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,cut);buffer=buffer.slice(cut+1);if(line.trim())handle(JSON.parse(line));}}buffer+=decoder.decode();if(buffer.trim())handle(JSON.parse(buffer));
    }catch(e){if(cid===conversationId){
        status.textContent='连接中断或请求失败：'+e.message+'；请先检查任务状态。';
        if(!active.runId&&!input.value){input.value=question;autosize()}
      }}
    finally{inflight.delete(cid);if(active.runId)cursors.delete(active.runId);busy();sessions().catch(()=>{});if(cid===conversationId)await restore(true);}
    } catch(e) {
      status.textContent='未能开始对话：'+e.message;
    } finally {
      if(form.dataset.pending==='1')form.dataset.pending='';busy();
    }
  };
  async function poll(){if(pollBusy||!conversationId)return;pollBusy=true;const cid=conversationId;try{
    const c=await api('/api/coach-v1/conversations/'+cid+'?limit=1');if(cid!==conversationId)return;await renderJobs(c.jobs);
    const active=c.jobs.find(x=>x.kind==='coach_agent'&&!finishedRuns.has(x.id)&&['running','queued'].includes(x.status));
    if(!inflight.has(cid)){
      if(active){send.disabled=true;stop.disabled=false;stop.hidden=false;runId=active.id;
        const d=await api('/api/coach-v1/agent/'+active.id+'/events?after='+(cursors.get(active.id)||0));for(const e of d.events){cursors.set(active.id,e.seq);if(e.type==='resource')card(e.resource);if(e.type==='diagnostic')trace.textContent=JSON.stringify(e.event,null,2);}
      }else{const count=log.querySelectorAll('.coach-msg').length;if(count!==c.total)await restore(true);busy();}
    }
  }catch(e){status.textContent=e.message;}finally{pollBusy=false;}}
  window.CoachChat={mount,restore,captureContext,renderMarkdown:markdown,draft(text){captureContext(location.hash);input.value=String(text).slice(0,6000);autosize();if(!full)location.hash='#/agent';setTimeout(()=>input.focus(),150);}};
  window.addEventListener('coach-library-changed',({detail:{id,event}})=>{
    if(['favorite','unfavorite','deleted'].includes(event)){const mark=states[id]??={};mark.favorite=event==='favorite';refreshMarks(id);}
  });window.addEventListener('learning-jobs-changed',poll);setInterval(()=>{if(!root.hidden)poll();},2000);
  api('/api/learning-v5/library').then(lib=>{states=lib.states;Object.keys(states).forEach(refreshMarks);}).catch(()=>{});
  sessions().then(restore).catch(e=>status.textContent=e.message);refreshAuth();
})();
