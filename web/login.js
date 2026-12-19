const start=document.querySelector('#start'),go=document.querySelector('#go'),info=document.querySelector('#state');
const endpoint='/api/coach-v1/auth';
let timer;
async function refresh(begin=false){
  clearTimeout(timer);
  start.disabled=true;
  try{
    const r=await fetch(endpoint+(begin?'/start':''),begin?{method:'POST',headers:{'Content-Type':'application/json'},body:'{"confirmed":true}'}:{});
    const data=await r.json();
    if(!r.ok)throw new Error(data.detail);
    const busy=['waiting','starting'].includes(data.status);
    const done=['authorized','verified'].includes(data.status);
    info.textContent=done?'已完成授权，可以关闭此页。':data.message;
    go.hidden=!(data.auth_url&&busy);
    if(!go.hidden)go.href=data.auth_url;
    start.hidden=!go.hidden||done;
    start.disabled=busy;
    if(busy)timer=setTimeout(refresh,1200);
  }catch(e){info.textContent=e.message;start.disabled=false;}
}
start.onclick=()=>refresh(true);
refresh();
