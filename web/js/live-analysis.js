/* Shared real-time controller: one client, one current position, one PV. */
window.LiveAnalysis = function ({host, position, onResult, onPending=()=>{}, active = () => host.isConnected}) {
  const make = (tag, text) => {const n=document.createElement(tag); n.textContent=text; return n;};
  const start=make('button','启动引擎'), stop=make('button','停止'), resume=make('button','继续');
  const depth=make('input',''); depth.type='number';depth.min=1;depth.max=40;depth.value=30;depth.setAttribute('aria-label','实时目标深度');
  const status=make('span','引擎关闭'); host.classList.add('board-tools');
  for(const b of [start,stop,resume]) {b.className='btn sm';b.type='button';}
  host.append(start,stop,resume,depth,status);
  const client=crypto.randomUUID(); let generation=0, session=null, timer=null, enabled=false, disposed=false;
  let sequence=0;
  fetch('/api/analysis-board/settings').then(r=>r.json()).then(s=>depth.value=s.realtime_depth).catch(()=>{});
  async function post(path,body={}) {const r=await fetch('/api/analysis-board'+path,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error(await r.text());return r.json();}
  function cancel() {clearTimeout(timer);timer=null;const old=session;session=null;if(old)post('/realtime/'+old+'/stop').catch(()=>{});}
  async function analyse() {
    const g=++generation; cancel();onPending(); if(!enabled||disposed||!active())return;
    status.textContent='搜索中…';
    try {
      const p=position();
      const data=await post('/realtime/start',{...p,client_id:client,request_id:++sequence,target:Number(depth.value)});
      if(g!==generation||disposed||!active()) {if(data.session_id)post('/realtime/'+data.session_id+'/stop').catch(()=>{});return;}
      session=data.session_id;
      async function poll() {
        const id=session;if(!id||g!==generation)return;
        if(!active()){destroy();return;}
        try {
          const r=await fetch('/api/analysis-board/realtime/'+id);const d=await r.json();
          if(g!==generation||session!==id||!active())return;
          if(d.latest?.status==='ok')onResult(d.latest,p);
          status.textContent=d.error||`深度 ${d.last_depth}/${d.target} · ${d.state}`;
          if(['done','error','cancelled'].includes(d.state)||d.status==='missing')return;
          timer=setTimeout(poll,180);
        }catch(e){if(g===generation)status.textContent=e.message;}
      }
      poll();
    }catch(e){if(g===generation)status.textContent=e.message;}
  }
  start.onclick=()=>{enabled=true;analyse();};
  stop.onclick=()=>{enabled=false;++generation;cancel();status.textContent='已停止，保留当前结果';};
  resume.onclick=()=>{enabled=true;analyse();};depth.onchange=()=>{if(enabled)analyse();};
  function destroy(){disposed=true;enabled=false;++generation;cancel();observer.disconnect();}
  const observer=new MutationObserver(()=>{if(!host.isConnected)destroy();});observer.observe(document.body,{childList:true,subtree:true});
  return {changed:analyse,destroy,start:()=>start.click(),stop:()=>stop.click(),get enabled(){return enabled;}};
};
