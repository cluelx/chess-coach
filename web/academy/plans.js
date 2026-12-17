(()=>{
'use strict';
const {n,button,link,api,page,err,ask}=AcademyExperience;
const qs=()=>new URLSearchParams(location.hash.split('?')[1]||'');const order=(a,b)=>a.day-b.day;const kind={course:'课程',opening:'开局',video:'视频',article:'文章',web:'网页',game:'棋谱',knowledge:'本地知识',puzzle:'谜题',personal:'个人失误',play:'电脑实战',review:'复盘',assessment:'阶段验收'};
const statusOf=(d,t)=>d.statuses[t.id]?.value||'pending';const states={pending:'待学习',completed:'已完成',skipped:'已跳过'};
const resumeTask=(id,tid)=>{sessionStorage.setItem('academy-task',JSON.stringify({id,tid}))};
const taskContext=()=>{try{return JSON.parse(sessionStorage.getItem('academy-task')||'null')}catch{return null}};
const back=()=>link('返回原计划','#/study-plan'+(taskContext()?'?version='+taskContext().id:''));
const taskAction=(ctx,value,receipt='')=>api('/plans/'+ctx.id+'/tasks/'+ctx.tid,{value,receipt});
async function openTask(v,t,note){
 const m=await api('/plans/'+v.id+'/tasks/'+t.id);if(!m.ready){note.textContent=m.reason;return}
 resumeTask(v.id,t.id);const url=m.route;
 if(url.startsWith('#/')){location.hash=url;return}const u=new URL(url);if(!['https:','http:'].includes(u.protocol))throw Error('链接不可安全打开');
 note.replaceChildren(n('span','网络可达性需实际打开确认，进度不会自动增加。'),Object.assign(link('打开原始链接',u.href),{target:'_blank',rel:'noopener noreferrer'}));
}
async function home(host){const d=await api('/plans');if(!host.isConnected||!d.active)return;const v=d.active,t=v.tasks.slice().sort(order).find(t=>statusOf(d,t)==='pending');const note=n('p',v.title+' · '+v.tasks.filter(t=>statusOf(d,t)==='completed').length+'/'+v.tasks.length+' 已完成');host.append(note);if(t)host.append(button('继续：'+t.goal+' · '+t.minutes+' 分钟',()=>openTask(v,t,note)));}
async function render(root){
 const d=await api('/plans'),rid=qs().get('version'),v=rid?await api('/plans/'+encodeURIComponent(rid)):d.draft||d.active;const host=page(root,'我的学习计划','草稿不影响正在执行的任务。旧版本和完成记录可以回看。');const nav=n('nav');host.append(nav);
 nav.append(button('请教练制定计划',()=>ask('请根据我的目标和可用时间，用具体材料制定混合学习计划。')),link('旧版训练记录','#/training'),link('单项学习资源','#/learning-plan'));
 if(d.active)nav.append(link('正在执行','#/study-plan?version='+d.active.id));if(d.draft)nav.append(link('最新草稿','#/study-plan?version='+d.draft.id));
 if(!v){host.append(n('p','尚未采用计划。可以先读入门课，或请教练按目标制定。'),link('先学入门课','#/first-game'));return;}
 const current=d.active?.id===v.id,draft=d.draft?.id===v.id;
 host.append(n('h2',v.title),n('p','版本 '+v.revision+' · '+(current?'执行中':draft?'待确认草稿':'历史只读')+' · '+v.tasks.length+' 项任务'));
 const note=n('p');note.setAttribute('role','status');host.append(note);
 if(draft){const old=new Map((d.active?.tasks||[]).map(t=>[t.id,t]));const unchanged=v.tasks.filter(t=>JSON.stringify(t)===JSON.stringify(old.get(t.id))).length;
  host.append(n('p','采用前核对：保留 '+unchanged+' 项，新建或调整 '+(v.tasks.length-unchanged)+' 项；旧版留存。'),button('确认采用整份计划',async b=>{b.disabled=true;await api('/plans/'+v.id+'/adopt',{confirmed:true});await render(root)}));}
 const filters=n('select');filters.setAttribute('aria-label','任务状态筛选');for(const [k,l] of [['all','全部任务'],...Object.entries(states)])filters.add(new Option(l,k));host.append(filters);
 const rows=n('div');host.append(rows);function draw(){rows.replaceChildren();let day=null;for(const t of v.tasks.slice().sort(order)){
  const state=statusOf(d,t);if(filters.value!=='all'&&filters.value!==state)continue;
  if(t.day!==day){day=t.day;rows.append(n('h3','第 '+day+' 天'))}
  const s=n('section',null,'card');s.append(n('h4',t.goal),n('p',(kind[t.material.kind]||t.material.kind)+' · '+t.material.title+' · '+t.minutes+' 分钟 · '+states[state]));const info=n('p',t.material.network||'');s.append(info);
  s.append(button(state==='completed'?'回看材料':'打开具体材料',()=>openTask(v,t,info)));
  if(current&&state!=='completed'){
   if(!['puzzle','personal','play'].includes(t.material.kind))s.append(button('确认学完',async()=>{const x=await api('/plans/'+v.id+'/tasks/'+t.id);if(!x.ready){info.textContent=x.reason;return}await taskAction({id:v.id,tid:t.id},'completed');await render(root)}));
   s.append(button(state==='skipped'?'恢复待学':'跳过此项',async()=>{await taskAction({id:v.id,tid:t.id},state==='skipped'?'pending':'skipped');await render(root)}));}
  rows.append(s);
 }}filters.onchange=draw;draw();
 if(draft||current)host.append(button('编辑、替换或重排任务',async()=>edit(host,v,d)));const history=n('details');history.append(n('summary','历史版本（'+d.versions.length+'）'));for(const x of d.versions)history.append(link('v'+x.revision+' '+x.title,'#/study-plan?version='+x.id));host.append(history);
}
async function edit(host,v,d){const pool=(await api('/catalog')).items;const dialog=n('dialog',null,'academy-rehearse');document.body.append(dialog);dialog.onclose=()=>dialog.remove();const form=n('div',null,'academy-work'),tasks=v.tasks.map(t=>({...t}));dialog.append(n('h2','编辑下一版草稿'),form);function draw(){form.replaceChildren();tasks.forEach((t,i)=>{const row=n('section');const field=(title,element)=>{const l=n('label',title);l.append(element);row.append(l);return element};for(const k of ['day','minutes','goal']){const x=field({day:'第几天',minutes:'分钟',goal:'目标'}[k],n('input'));x.value=t[k];if(k!=='goal')x.type='number';x.onchange=()=>t[k]=k==='goal'?x.value:Number(x.value)}
 const src=field('具体材料',n('select'));for(const r of pool)src.add(new Option(r.title,r.key));src.value=t.key;src.onchange=()=>t.key=src.value;row.append(button('上移',()=>{if(i){[tasks[i-1],tasks[i]]=[tasks[i],tasks[i-1]];draw()}}),button('移除此项',()=>{tasks.splice(i,1);draw()}));form.append(row)});
 form.append(button('增加一项',()=>{tasks.push({key:pool[0].key,day:1,minutes:5,goal:'学习并复述材料要点'});draw()}),button('保存新草稿',async()=>{const x=await api('/plans',{title:v.title,base_revision:d.revision,tasks:tasks.map(({id,key,day,minutes,goal})=>({id,key,day,minutes,goal}))});dialog.close();location.hash='#/study-plan?version='+x.id}),button('不更改，返回',()=>dialog.close()));}draw();dialog.showModal();}
async function puzzle(root,openPuzzle){const key=qs().get('key'),p=await LearningSystem.api('/api/training/exercise?key='+encodeURIComponent(key));const host=page(root,'计划练习','固定题目身份：'+key+'。只查看解答不会完成任务。');const ctx=taskContext();const status=n('p');const start=()=>openPuzzle(p,{onResult:async result=>{try{if(result.solved&&ctx){const task=await api('/plans/'+ctx.id+'/tasks/'+ctx.tid);if(task.puzzle_key===key)await taskAction(ctx,'completed',result.session_id)}status.textContent=result.solved?'已完成，可回到原计划。':'记录已保留，尚未完成。'}catch(e){err(host,e)}}});host.append(back(),button('开始此题',start),status);start();}
async function material(root){const id=qs().get('id');const x=await LearningSystem.api('/api/learning-v5/resources/'+encodeURIComponent(id));const host=page(root,'学习材料',x.title||'');host.append(LearningSystem.resourceCard(x),back());}
async function growth(root){const d=await api('/plans'),h=await LearningSystem.api('/api/training/history?limit=100'),host=page(root,'学习成长','练习成绩和实战表现分别统计。');
 host.append(n('h2','近期练习'),n('p','来自最近 '+h.items.length+' 次尝试，重复题只按首次完成记录一次。'));const first=new Map();for(const r of h.items.slice().reverse()){if(r.status==='completed'&&!first.has(r.puzzle_key))first.set(r.puzzle_key,r)}
 host.append(n('p','首次独立 '+[...first.values()].filter(a=>a.correct).length+'；辅助完成 '+[...first.values()].filter(a=>!a.correct).length),link('查看逐题尝试与错题','#/training'),link('查看实战与复盘','#/review'),link('查看历史计划','#/study-plan'));for(const v of d.versions)host.append(link('版本 '+v.revision+'：'+v.title,'#/study-plan?version='+v.id));}
window.AcademyPlans={home,render,puzzle,material,growth,back,taskContext,taskAction};
})();
