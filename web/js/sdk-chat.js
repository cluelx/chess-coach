window.mountSdkChat = function(host) {
  host.replaceChildren();
  if(window.sdkChatRoot){host.append(window.sdkChatRoot);return;}
  const root=document.createElement('section');root.className='sdk-workspace';
  root.innerHTML=`<aside class="sdk-side"><div class="sdk-brand">♞ 棋课 <small>学习工作台</small></div><button class="sdk-new">＋ 新对话</button><div class="sdk-side-label">学习空间</div><div class="sdk-active">◌ 学习助手</div><p class="sdk-side-note">从一个问题开始，逐步建立你的棋局理解。</p><div class="sdk-model">● DeepSeek v4.1 Flash</div></aside><div class="sdk-main"><header>学习助手 <span>对话预览 · SDK</span></header><div class="sdk-log" role="log" aria-live="polite"></div><form class="sdk-composer"><textarea aria-label="输入学习问题" placeholder="今天想学什么？也可粘贴视频链接，让我获取完整字幕。" maxlength="8000" rows="3"></textarea><div><small>DeepSeek v4.1 Flash · Enter 发送，Shift + Enter 换行</small><button type="button" class="sdk-stop" hidden>停止</button><button class="sdk-send">发送 ↑</button></div><p class="sdk-status" role="status"></p></form></div>`;
  host.append(root);
  window.sdkChatRoot=root;
  const log=root.querySelector('.sdk-log'),form=root.querySelector('form'),input=root.querySelector('textarea'),send=root.querySelector('.sdk-send'),stop=root.querySelector('.sdk-stop'),status=root.querySelector('.sdk-status');
  let turns=[],controller=null;
  function bubble(role,text){const node=document.createElement('div');node.className='sdk-message '+role;node.textContent=text;log.append(node);node.scrollIntoView({block:'nearest'});return node;}
  // Tutorial pages are produced by a deterministic tool, so the card only surfaces the tool's
  // own numbers and warnings; nothing here is generated text.
  function tutorialCard(result){
    if(!result||!result.url)return null;
    const card=document.createElement('div');card.className='sdk-tutorial-card';
    const head=document.createElement('div');head.className='sdk-tutorial-head';
    const title=document.createElement('strong');title.textContent=result.title||result.video_id||'教程页';
    head.append(title);
    if(result.cache&&result.cache.hit){const tag=document.createElement('em');tag.textContent='缓存';head.append(tag);}
    card.append(head);
    const s=result.stats||{};
    if(s.positions_total!=null){const line=document.createElement('p');line.className='sdk-tutorial-stats';
      line.textContent=`局面 ${s.positions_total}（入选树 ${s.positions_selected??'-'}） · 字幕段 ${s.segments_total??'-'}（有局面 ${s.segments_with_positions??'-'}） · 棋谱树 ${s.trees_total??'-'} 棵（入选 ${s.trees_selected??'-'}）`;
      card.append(line);}
    if(Array.isArray(result.warnings)&&result.warnings.length){const ul=document.createElement('ul');ul.className='sdk-tutorial-warnings';
      for(const text of result.warnings){const li=document.createElement('li');li.textContent=text;ul.append(li);}card.append(ul);}
    const link=document.createElement('a');link.className='sdk-tutorial-link';link.href=result.url;link.target='_blank';link.rel='noopener';link.textContent='打开教程页 ↗';
    card.append(link);
    log.append(card);card.scrollIntoView({block:'nearest'});return card;
  }
  function welcome(){log.innerHTML='<div class="sdk-welcome"><div class="sdk-emblem">♞</div><p>YOUR CHESS COMPANION</p><h1>下一步，学会看懂棋局。</h1><span>提一个问题，我们一起拆解思路。</span><div class="sdk-prompts"></div></div>';for(const text of ['马的捉双有什么特点？','帮我理解牵制与串击','初学者如何制定中局计划？']){const b=document.createElement('button');b.textContent=text;b.onclick=()=>{input.value=text;input.focus();};root.querySelector('.sdk-prompts').append(b);}}
  const monitor=document.createElement('section');monitor.className='sdk-monitor';monitor.hidden=true;
  monitor.innerHTML='<div class="sdk-run-heading"><strong></strong><time>00:00</time></div><div class="sdk-stages"></div><div class="sdk-run-actions"><button type="button">查看执行轨迹</button></div>';
  root.querySelector('.sdk-main').insertBefore(monitor,form);
  let runId=null,started=0,stageStates=new Map();
  const clock=setInterval(()=>{if(controller&&started){const n=Math.floor((Date.now()-started)/1000);monitor.querySelector('time').textContent=String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');}},500);
  function renderStages(){const target=monitor.querySelector('.sdk-stages');target.replaceChildren();for(const [name,item] of stageStates){const row=document.createElement('div');row.className='sdk-stage '+item.state;const elapsed=((item.end||Date.now())-item.start)/1000;row.textContent=(item.state==='completed'?'✓ ':item.state==='running'?'● ':'○ ')+name;const duration=document.createElement('span');duration.textContent=elapsed.toFixed(1)+'s';row.append(duration);target.append(row);}}
  async function showRun(id){
    const dialog=document.createElement('dialog');dialog.className='sdk-run-dialog';
    const close=document.createElement('button');close.textContent='关闭';close.onclick=()=>dialog.close();dialog.append(close);
    const download=document.createElement('a');download.href='/api/sdk/runs/'+id+'/trace.jsonl';download.textContent='导出 JSONL';download.className='sdk-trace-download';dialog.append(download);
    const content=document.createElement('div');dialog.append(content);document.body.append(dialog);dialog.onclose=()=>dialog.remove();dialog.showModal();
    try{const response=await fetch('/api/sdk/runs/'+id+'/trace');if(!response.ok)throw Error('无法读取运行轨迹');const trace=await response.json();const note=document.createElement('p');note.textContent=trace.limitations;content.append(note);const depth=new Map();for(const span of trace.spans){const d=span.parent_span_id?(depth.get(span.parent_span_id)||0)+1:0;depth.set(span.span_id,d);const details=document.createElement('details');details.className='sdk-trace-step';details.style.marginLeft=Math.min(d,4)*18+'px';const title=document.createElement('summary');const labels={task:'用户请求',agent_request:'提交给 Agent',llm_response:'模型响应',tool:'工具调用',agent_result:'最终结果'};title.textContent=(labels[span.kind]||span.kind)+' · '+span.status+(span.input?.name?' · '+span.input.name:'')+(span.latency_ms!=null?' · '+span.latency_ms+' ms':'');const pre=document.createElement('pre');pre.textContent=JSON.stringify(span,null,2);details.append(title,pre);content.append(details);} }catch(error){content.textContent=error.message;}
  }
  monitor.querySelector('button').onclick=()=>{if(runId)showRun(runId);};
  const historyButton=document.createElement('button');historyButton.textContent='运行记录';root.querySelector('.sdk-side').append(historyButton);historyButton.onclick=async()=>{const response=await fetch('/api/sdk/runs');const runs=await response.json();const dialog=document.createElement('dialog');dialog.className='sdk-run-dialog';const close=document.createElement('button');close.textContent='关闭';close.onclick=()=>dialog.close();dialog.append(close);for(const run of runs){const b=document.createElement('button');b.className='sdk-history-row';b.textContent=run.title+' · '+run.status;b.onclick=()=>{dialog.close();showRun(run.id);};dialog.append(b);}if(!runs.length)dialog.append(document.createTextNode('暂无运行记录'));document.body.append(dialog);dialog.onclose=()=>dialog.remove();dialog.showModal();};
  welcome();
  root.querySelector('.sdk-new').onclick=()=>{if(controller){status.textContent='请先停止当前运行，再新建对话';return;}turns=[];runId=null;sessionStorage.removeItem('sdk-active-run');monitor.hidden=true;welcome();};
  stop.onclick=async()=>{if(runId)await fetch('/api/sdk/runs/'+runId+'/stop',{method:'POST'});controller?.abort();};
  async function restoreRun(){
    const saved=sessionStorage.getItem('sdk-active-run');if(!saved)return;
    send.disabled=true;
    try{
      const response=await fetch('/api/sdk/runs/'+saved);if(!response.ok)throw Error('无法恢复上次运行');
      const run=await response.json();runId=saved;started=run.started*1000;const elapsed=Math.floor(run.duration_s||((Date.now()-started)/1000));monitor.querySelector('time').textContent=String(Math.floor(elapsed/60)).padStart(2,'0')+':'+String(elapsed%60).padStart(2,'0');turns=run.history||[];
      log.replaceChildren();for(const turn of turns){bubble('user',turn.user);bubble('assistant',turn.assistant);}
      bubble('user',run.message||run.title);const answer=bubble('assistant',run.output||'');if(run.tutorial_page)tutorialCard(run.tutorial_page);
      monitor.hidden=false;stageStates=new Map();for(const item of run.stages||[]){const old=stageStates.get(item.name)||{start:started+item.elapsed_s*1000};old.state=item.state;if(item.state!=='running')old.end=started+item.elapsed_s*1000;stageStates.set(item.name,old);}renderStages();
      const events=run.events||[];if(!answer.textContent){const last=events.filter(x=>x.type==='answer').pop();if(last)answer.textContent=last.text;}
      if(run.status==='running'){
        controller={abort:()=>{}};stop.hidden=false;status.textContent='运行中，已恢复连接';monitor.querySelector('strong').textContent='正在回答「'+run.title+'」';setTimeout(restoreRun,1500);
      }else{
        controller=null;stop.hidden=true;send.disabled=false;status.textContent=run.status==='completed'?'回答完成':run.error||'运行已停止';monitor.querySelector('strong').textContent='本次运行：'+run.status;
        if(run.status==='completed')turns.push({user:run.message||run.title,assistant:run.output||''});
      }
    }catch(error){controller=null;send.disabled=false;status.textContent=error.message;}
  }
  restoreRun();
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!controller)form.requestSubmit();}};
  form.onsubmit=async e=>{e.preventDefault();const question=input.value.trim();if(!question||controller)return;root.querySelector('.sdk-welcome')?.remove();bubble('user',question);const answer=bubble('assistant','');input.value='';controller=new AbortController();send.disabled=true;stop.hidden=false;status.textContent='正在连接…';monitor.hidden=false;started=Date.now();stageStates=new Map();monitor.querySelector('strong').textContent='正在回答「'+question.slice(0,32)+'」';let complete=false;
    try{const response=await fetch('/api/sdk/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:question,history:turns.slice(-8)}),signal:controller.signal});if(!response.ok)throw Error('请求失败：'+response.status);const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});const lines=buffer.split('\n');buffer=lines.pop();for(const line of lines){if(!line.trim())continue;const event=JSON.parse(line);if(event.type==='run'){runId=event.id;sessionStorage.setItem('sdk-active-run',runId);}if(event.type==='stage'){const item=stageStates.get(event.name)||{start:Date.now()};item.state=event.state;if(event.state==='completed')item.end=Date.now();stageStates.set(event.name,item);renderStages();}if(event.type==='answer')answer.textContent=event.text;if(event.type==='tool_progress'&&event.text)status.textContent=event.text;if(event.type==='tool_started')status.textContent='正在调用工具：'+event.tool;if(event.type==='tool_completed'){status.textContent='工具已完成：'+event.tool+' · '+event.duration_s+'s';if(event.tool==='build_tutorial_page'&&event.result)tutorialCard(event.result);if(event.tool==='open_analysis_board'&&event.result?.session){window.AnalysisBoard.captureReturn();const session=event.result.session;session.return_context={route:location.hash,label:'返回学习助手'};sessionStorage.setItem('cc-analysis-source',JSON.stringify({session}));location.hash='#/analysis';}}if(event.type==='tool_failed')status.textContent='工具失败：'+event.error;if(event.type==='status')status.textContent=event.text;if(event.type==='error')throw Error(event.text);if(event.type==='done')complete=true;}if(done)break;}if(!complete)throw Error('连接中断，回答未完成');turns.push({user:question,assistant:answer.textContent});status.textContent='回答完成';}
    catch(error){status.textContent=error.name==='AbortError'?'已停止生成':error.message;if(!answer.textContent)answer.textContent='本次未取得回答，可重新发送。';}
    finally{for(const item of stageStates.values())if(item.state==='running'){item.state=complete?'completed':'stopped';item.end=Date.now();}renderStages();monitor.querySelector('strong').textContent=complete?'本次运行已完成':'本次运行已结束';controller=null;send.disabled=false;stop.hidden=true;}
  };
};
