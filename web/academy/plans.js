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
 if(url.startsWith('#/')){location.hash=url;return}if(/^\/tutorial\/[a-f0-9]{24}(?:[?#].*)?$/.test(url)){location.assign(url);return}const u=new URL(url);if(!['https:','http:'].includes(u.protocol))throw Error('链接不可安全打开');
 note.replaceChildren(n('span','网络可达性需实际打开确认，进度不会自动增加。'),Object.assign(link('打开原始链接',u.href),{target:'_blank',rel:'noopener noreferrer'}));
}
async function home(host){const d=await api('/plans');if(!host.isConnected||!d.active)return;const v=d.active,day=Math.max(1,Math.floor((Date.parse(d.today)-Date.parse(v.start))/86400000)+1),today=v.tasks.filter(t=>t.day===day),pending=v.tasks.slice().sort(order).filter(t=>statusOf(d,t)==='pending'),t=pending.find(t=>t.day===day)||pending[0];const note=n('p',v.title+' · '+v.tasks.filter(t=>statusOf(d,t)==='completed').length+'/'+v.tasks.length+' 已完成');host.append(note,n('p','第 '+day+' 天 · '+today.reduce((a,t)=>a+t.minutes,0)+' 分钟'+(today.length?'':' · 今天没有已安排任务')));for(const task of today)host.append(n('div',task.goal+' · '+states[statusOf(d,task)]+' · '+task.minutes+' 分钟'));if(t)host.append(button('继续：'+t.goal+' · '+t.minutes+' 分钟',()=>openTask(v,t,note)));}
async function render(root,{readOnly=false}={}){
 const d=await api('/plans'),rid=qs().get('version'),v=rid?await api('/plans/'+encodeURIComponent(rid)):d.draft||d.active;const host=page(root,'我的学习计划','草稿不影响正在执行的任务。旧版本和完成记录可以回看。');const nav=n('nav');host.append(nav);
 if(!readOnly)nav.append(button('请教练制定计划',()=>ask('请根据我的目标和可用时间，用具体材料制定混合学习计划。')));
 nav.append(link('训练设置与历史','#/training?legacy=1'),link('单项学习资源','#/learning-plan'),link('课程与收藏','#/favorites'));
 if(d.active)nav.append(link('正在执行','#/study-plan?version='+d.active.id));if(d.draft)nav.append(link('最新草稿','#/study-plan?version='+d.draft.id));
 if(!v){host.append(n('p','尚未采用计划。可以先读入门课，或请教练按目标制定。'),link('先学入门课','#/first-game'));return;}
 const elapsed=Math.max(1,Math.floor((Date.parse(d.today)-Date.parse(v.start))/86400000)+1);const overdue=v.tasks.filter(t=>t.day<elapsed&&statusOf(d,t)==='pending');const current=d.active?.id===v.id,draft=d.draft?.id===v.id;if(!readOnly&&current&&overdue.length)host.append(n('p','待补学 '+overdue.length+' 项。原任务仍保留，可补学、跳过或重新安排。'),button('请教练调整积压任务',()=>ask('请只调整我执行中计划的积压任务。保留已完成内容及其他任务，先展示改动，不要直接采用。')));
 host.append(n('h2',v.title),n('p','版本 '+v.revision+' · '+(readOnly?'旧版存档 · 只读':current?'执行中':draft?'待确认草稿':'历史只读')+' · '+v.tasks.length+' 项任务'));
 const note=n('p');note.setAttribute('role','status');host.append(note);
 if(draft&&!readOnly){const old=new Map((d.active?.tasks||[]).map(t=>[t.id,t]));const unchanged=v.tasks.filter(t=>JSON.stringify(t)===JSON.stringify(old.get(t.id))).length;
  host.append(n('p','采用前核对：保留 '+unchanged+' 项，新建或调整 '+(v.tasks.length-unchanged)+' 项；旧版留存。'),button('确认采用整份计划',async b=>{b.disabled=true;const accepted=await api('/plans/'+v.id+'/adopt',{confirmed:true,merge:true});location.hash='#/study-plan?version='+accepted.active;await render(root)}));}
 const filters=n('select');filters.setAttribute('aria-label','任务状态筛选');for(const [k,l] of [['all','全部任务'],...Object.entries(states)])filters.add(new Option(l,k));host.append(filters);
 const rows=n('div');host.append(rows);function draw(){rows.replaceChildren();let day=null,stage=null;for(const t of v.tasks.slice().sort(order)){
  const state=statusOf(d,t);if(filters.value!=='all'&&filters.value!==state)continue;
  if(t.stage&&stage!==t.stage){stage=t.stage;rows.append(n('h2',stage))}if(t.day!==day){day=t.day;rows.append(n('h3','第 '+day+' 天'+(day===elapsed?' · 今天':day<elapsed?' · 可回顾或补学':'')))}
  const s=n('section',null,'card');s.append(n('h4',t.goal),n('p',(kind[t.material.kind]||t.material.kind)+' · '+t.material.title+' · '+t.minutes+' 分钟 · '+states[state]));const when=d.statuses[t.id]?.when; const info=n('p',when?'实际完成：'+new Date(when*1000).toLocaleString('zh-CN'):t.material.network||'');s.append(info);
  s.append(button(state==='completed'?'回看材料':'打开具体材料',()=>openTask(v,t,info)));
  if(!readOnly&&current&&state!=='completed'){
   if(!['puzzle','personal','play'].includes(t.material.kind)&&(!t.material.completion?.length||t.key.startsWith('course:')))s.append(button('确认学完',async()=>{const x=await api('/plans/'+v.id+'/tasks/'+t.id);if(!x.ready){info.textContent=x.reason;return}await taskAction({id:v.id,tid:t.id},'completed');await render(root)}));
   s.append(button(state==='skipped'?'恢复待学':'跳过此项',async()=>{await taskAction({id:v.id,tid:t.id},state==='skipped'?'pending':'skipped');await render(root)}));}
  rows.append(s);
 }}filters.onchange=draw;draw();
 if(!readOnly&&(draft||current))host.append(button('编辑、替换或重排任务',async()=>edit(host,v,d)));const history=n('details');history.append(n('summary','历史版本（'+d.versions.length+'）'));for(const x of d.versions)history.append(link('v'+x.revision+' '+x.title,'#/study-plan?version='+x.id));host.append(history);
}
async function edit(host,v,d){const pool=(await api('/catalog')).items;const dialog=n('dialog',null,'academy-rehearse');document.body.append(dialog);dialog.onclose=()=>dialog.remove();const form=n('div',null,'academy-work'),tasks=v.tasks.map(t=>({...t}));dialog.append(n('h2','编辑下一版草稿'),form);function draw(){form.replaceChildren();tasks.forEach((t,i)=>{const row=n('section');const field=(title,element)=>{const l=n('label',title);l.append(element);row.append(l);return element};for(const k of ['stage','day','minutes','goal']){const x=field({stage:'阶段目标',day:'第几天',minutes:'分钟',goal:'目标'}[k],n('input'));x.value=t[k]||'';if(k==='day'||k==='minutes')x.type='number';x.onchange=()=>t[k]=x.type==='number'?Number(x.value):x.value}
 const src=field('具体材料',n('select'));for(const r of pool)src.add(new Option(r.title,r.key));src.value=t.key;src.onchange=()=>t.key=src.value;row.append(button('上移',()=>{if(i){[tasks[i-1],tasks[i]]=[tasks[i],tasks[i-1]];draw()}}),button('移除此项',()=>{tasks.splice(i,1);draw()}));form.append(row)});
 form.append(button('增加一项',()=>{tasks.push({key:pool[0].key,day:1,minutes:5,goal:'学习并复述材料要点'});draw()}),button('保存新草稿',async()=>{const x=await api('/plans',{title:v.title,base_revision:d.revision,tasks:tasks.map(({id,key,stage,day,minutes,goal})=>({id,key,stage,day,minutes,goal}))});dialog.close();location.hash='#/study-plan?version='+x.id}),button('不更改，返回',()=>dialog.close()));}draw();dialog.showModal();}
async function puzzle(root,openPuzzle){const key=qs().get('key'),p=await LearningSystem.api('/api/training/exercise?key='+encodeURIComponent(key));const host=page(root,'计划练习','固定题目身份：'+key+'。只查看解答不会完成任务。');const ctx=taskContext();const status=n('p');const start=()=>openPuzzle(p,{onResult:async result=>{try{if(result.solved&&ctx){const task=await api('/plans/'+ctx.id+'/tasks/'+ctx.tid);if(task.puzzle_key===key)await taskAction(ctx,'completed',result.session_id)}status.textContent=result.solved?'已完成，可回到原计划。':'记录已保留，尚未完成。'}catch(e){err(host,e)}}});host.append(back(),button('开始此题',start),status);start();}
async function material(root){const id=qs().get('id');if(id?.startsWith('kbdoc:')){const host=page(root,'本地知识','本页阅读不会自动标记完成。'),frame=n('iframe');frame.title='本地知识原文';frame.setAttribute('sandbox','');frame.style.cssText='width:100%;height:65vh;border:0';frame.src='/api/learning-v5/knowledge/'+encodeURIComponent(id.slice(6));host.append(frame,back());return}const x=await LearningSystem.api('/api/learning-v5/resources/'+encodeURIComponent(id));const host=page(root,'学习材料',x.title||'');host.append(LearningSystem.resourceCard(x),back());}
async function growth(root){const [g,d]=await Promise.all([api('/growth'),api('/plans')]),host=page(root,'学习成长','练习记录与实战样本分开，不用重做抬高首次表现。');const p=g.practice,m=g.games;
 host.append(n('h2','学习日历'),n('p','累计 '+g.active_days+' 个学习日；连续 '+g.streak+' 天（按北京时间）。'),n('h2','首次练习与重做'),n('p','独立完成 '+p.independent+'；辅助完成 '+p.assisted+'；首次未完成 '+p.first_incomplete+'。共 '+p.distinct+' 道不同题，'+p.repeated+' 次重练。'),link('追溯逐题记录与错题','#/training'),n('h2','实战样本'),n('p','导入 '+m.imported+' 盘，其中已分析 '+m.analysed+'；另有 '+m.computer+' 盘已保存电脑实战。不推算未经验证的棋力变化。'),link('查看我的对局','#/game-import'),link('查看教练成果与资料','#/favorites'),link('查看历史计划','#/study-plan'));
 const names={puzzle:'答题',position:'课程进度',game:'电脑实战',import:'导入棋谱',adopt:'采用计划',task:'任务变更',diagnosis:'可选诊断',resource:'资料学习',saved:'收藏资料',practice:'开局训练',reading:'阅读'};if(!g.calendar.length)host.append(n('p','尚无学习日期。读一节入门课或做一题开始记录。'),link('先学第一节','#/first-game'));
 for(const r of g.calendar){const line=n('details');line.append(n('summary',r.day+' · '+Object.keys(r.sources).map(k=>names[k]||k).join('、')),n('p',Object.entries(r.sources).map(([k,v])=>(names[k]||k)+'：'+v).join('；')));host.append(line)}if(g.milestones.length)host.append(n('h2','小里程碑'),n('p',g.milestones.join(' · ')));return;
}
window.AcademyPlans={home,render,puzzle,material,growth,back,taskContext,taskAction};
})();
