/* Persistent across SPA routes. Model output is text; only validated commands touch the board. */
(function(){
  const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  const root=make("aside",null,"coach-sidebar");root.setAttribute("aria-label","AI 教练");root.hidden=localStorage.getItem("coach-sidebar-open")!=="true";
  const header=make("header"),title=make("h3","AI 教练"),close=make("button","收起","btn sm");header.append(title,close);
  const select=make("select",null,"coach-sessions"),fresh=make("button","新建对话","btn sm");select.setAttribute("aria-label","历史教练对话");
  const log=make("div",null,"coach-messages");log.setAttribute("aria-live","polite");
  const context=make("p","当前页面上下文会随提问发送。","muted"),status=make("p","DeepSeek Flash · 本地工具","coach-status");status.setAttribute("role","status");
  const diagnostics=make("details",null,"coach-diagnostics"),trace=make("pre");diagnostics.append(make("summary","开发者诊断"),trace);
  const auth=make("div",null,"coach-auth"),authText=make("p"),reauth=make("button","重新授权","btn sm"),authLink=make("a","打开授权页面","btn sm"),authCancel=make("button","取消授权","btn sm"),retry=make("button","恢复上次问题","btn sm");
  auth.hidden=true;authLink.target="_blank";authLink.rel="noopener noreferrer";authLink.referrerPolicy="no-referrer";authLink.hidden=true;authCancel.hidden=true;retry.hidden=true;
  auth.append(authText,reauth,authLink,authCancel,retry);
  const form=make("form"),input=make("textarea"),send=make("button","发送","btn primary"),stop=make("button","停止","btn sm");input.placeholder="询问当前局面、比较两条变化或回顾学习问题…";input.setAttribute("aria-label","教练问题");input.maxLength=6000;stop.type="button";stop.disabled=true;form.append(input,send,stop);
  root.append(header,select,fresh,context,log,status,auth,diagnostics,form);document.body.append(root);
  const toggle=make("button","AI 教练","btn primary coach-toggle");toggle.setAttribute("aria-expanded",String(!root.hidden));document.body.append(toggle);
  const visible=()=>{document.body.classList.toggle("coach-sidebar-open",!root.hidden);toggle.setAttribute("aria-expanded",String(!root.hidden));localStorage.setItem("coach-sidebar-open",String(!root.hidden));};visible();
  toggle.onclick=()=>{root.hidden=!root.hidden;visible();if(!root.hidden)refreshAuth();};close.onclick=()=>{root.hidden=true;visible();};
  let conversationId=sessionStorage.getItem("personal-coach-conversation"),runId=null,controller=null;
  let authTimer=null,lastFailedQuestion=null;
  const bubble=(text,role)=>{const n=make("div",text,"coach-msg "+role);log.append(n);n.scrollIntoView({block:"nearest"});return n;};
  async function fetchJSON(url,opts){const r=await fetch(url,opts);const data=await r.json();if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:JSON.stringify(data.detail||data));return data;}
  function renderAuth(data){
    clearTimeout(authTimer);const busy=["starting","waiting"].includes(data.status);
    auth.hidden=["unknown","verified"].includes(data.status);authText.textContent=data.message;
    reauth.disabled=busy||!!controller;reauth.hidden=busy;authCancel.hidden=!busy;
    authLink.hidden=!(data.status==="waiting"&&data.auth_url);authLink.removeAttribute("href");
    if(!authLink.hidden){try{const url=new URL(data.auth_url);if(url.protocol==="https:")authLink.href=url.href;else authLink.hidden=true;}catch{authLink.hidden=true;}}
    retry.hidden=!(lastFailedQuestion&&data.status==="authorized");
    if(busy)authTimer=setTimeout(refreshAuth,1000);
  }
  async function refreshAuth(){try{renderAuth(await fetchJSON("/api/coach-v1/auth"));}catch(e){clearTimeout(authTimer);auth.hidden=false;authText.textContent="无法读取授权状态："+e.message;reauth.disabled=false;reauth.hidden=false;}}
  reauth.onclick=async()=>{
    if(controller)return;
    if(!confirm("重新授权会更新本机 CodeBuddy SDK/CLI 登录。完成后需手动重新发送问题，不会自动调用模型。继续？"))return;
    reauth.disabled=true;
    try{renderAuth(await fetchJSON("/api/coach-v1/auth/start",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({confirmed:true})}));}catch(e){authText.textContent=e.message;reauth.disabled=false;}
  };
  authCancel.onclick=async()=>{try{renderAuth(await fetchJSON("/api/coach-v1/auth/cancel",{method:"POST"}));}catch(e){authText.textContent=e.message;}};
  retry.onclick=()=>{if(lastFailedQuestion){input.value=lastFailedQuestion;input.focus();status.textContent="问题已恢复。将使用当前页面局面，请确认后点击发送。";}};
  async function sessions(){const data=await fetchJSON("/api/coach-v1/conversations");select.replaceChildren(new Option("选择历史对话",""));for(const c of data.items)select.add(new Option(c.title||"新对话",c.id));select.value=conversationId||"";}
  async function restore(){if(!conversationId)return;try{const c=await fetchJSON("/api/coach-v1/conversations/"+conversationId);log.replaceChildren();for(const m of c.messages)bubble(m.content,m.role);}catch(e){conversationId=null;sessionStorage.removeItem("personal-coach-conversation");status.textContent=e.message;}}
  fresh.onclick=()=>{if(controller){status.textContent="请先停止当前回答。";return;}conversationId=null;sessionStorage.removeItem("personal-coach-conversation");log.replaceChildren();select.value="";};
  select.onchange=()=>{if(controller){select.value=conversationId||"";return;}conversationId=select.value||null;if(conversationId){sessionStorage.setItem("personal-coach-conversation",conversationId);restore();}};
  stop.onclick=async()=>{try{if(runId)await fetchJSON("/api/coach-v1/agent/"+runId+"/cancel",{method:"POST"});}catch(e){status.textContent=e.message;}finally{controller?.abort();}};
  form.onsubmit=async event=>{
    event.preventDefault();const question=input.value.trim();if(!question||controller)return;
    const snapshot=window.CoachBridge.snapshot();let expectedRevision=snapshot.revision;
    context.textContent=snapshot.fen?`复盘 ${snapshot.review_id||"未保存"} · 第 ${snapshot.ply} 半步 · ${snapshot.line_role||"实战主线"}`:"当前页面没有选中棋局。";
    bubble(question,"user");const answer=bubble("正在读取局面…","assistant");input.value="";trace.textContent="";status.textContent="正在调用 DeepSeek Flash…";
    controller=new AbortController();send.disabled=true;stop.disabled=false;select.disabled=true;runId=null;
    let partial="";
    try{
      const response=await fetch("/api/coach-v1/agent",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({message:question,conversation_id:conversationId,context:snapshot}),signal:controller.signal});
      if(!response.ok){const data=await response.json();throw Error(data.detail||"教练请求失败");}
      const reader=response.body.getReader(),decoder=new TextDecoder();let buffer="";
      const handle=item=>{
        if(item.type==="run"){runId=item.run_id;conversationId=item.conversation_id;sessionStorage.setItem("personal-coach-conversation",conversationId);}
        if(item.type==="delta"){partial+=item.text;answer.textContent=partial;}
        if(item.type==="answer"){answer.textContent=item.text;partial="";}
        if(item.type==="diagnostic"){trace.textContent+=JSON.stringify(item.event,null,2)+"\n";if(item.event.tool)status.textContent="工具："+item.event.tool;}
        if(item.type==="ui"){
          if(item.command.action==='propose_plan_update'){
            log.append(window.TrainingPage.proposalCard(item.command.proposal,()=>status.textContent='用户已确认训练计划。'));
            return;
          }
          try{expectedRevision=window.CoachBridge.apply(item.command,expectedRevision);trace.textContent+="UI 已应用："+item.command.action+"\n";}
          catch(e){trace.textContent+="UI 拒绝："+e.message+"\n";status.textContent=e.message;}
        }
        if(item.type==="error"){if(item.error.code==="auth_required"){lastFailedQuestion=question;renderAuth({status:"auth_required",message:item.error.message});}throw Error(item.error.message);}
        if(item.type==="done"){status.textContent="回答完成 · "+item.model;lastFailedQuestion=null;renderAuth({status:"verified",message:"最近一次请求授权有效。"});}
        if(item.type==="cancelled")status.textContent="已取消";
      };
      while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let cut;while((cut=buffer.indexOf("\n"))>=0){const line=buffer.slice(0,cut);buffer=buffer.slice(cut+1);if(line.trim())handle(JSON.parse(line));}}
      buffer+=decoder.decode();if(buffer.trim())handle(JSON.parse(buffer));
    }catch(e){status.textContent=e.name==="AbortError"?"已停止":e.message;if(answer.textContent==="正在读取局面…")answer.textContent=status.textContent;}
    finally{controller=null;send.disabled=false;stop.disabled=true;select.disabled=false;runId=null;reauth.disabled=false;sessions().catch(()=>{});}
  };
  sessions().then(restore).catch(e=>status.textContent=e.message);
  refreshAuth();
})();
