/* Original curriculum handbook. Board/chess.js handle rendering and legality. */
(function(){
"use strict";
const base='#/academy-courses', prefix='cc-academy-v1', E=(t,cl,tx)=>{const n=document.createElement(t);if(cl)n.className=cl;if(tx!=null)n.textContent=tx;return n},btn=(s,f,cl='btn')=>{let n=E('button',cl,s);n.type='button';n.onclick=f;return n},link=(s,url,cl='btn')=>{let a=E('a',cl,s);a.href=url;return a};
let items,progress={},chain=Promise.resolve(),queries={q:'',g:'全部',l:'全部'},offline=Boolean(window.FIELD_GUIDE_DATA);
const state=d=>progress[d.id]||{scene:0,step:-1,done:false,solved:false};
function announce(host,text){const p=host.querySelector('.guide-status');if(p)p.textContent=text}
async function request(path,opts){const r=await fetch('/api/academy-courses/progress'+path,opts);if(!r.ok)throw Error(r.status);return r.json()}
async function init(){if(!items){items=offline?window.FIELD_GUIDE_DATA:await(await fetch('/static/field-guide/courses.json')).json()}await chain.catch(()=>{});if(offline){try{progress=JSON.parse(localStorage.getItem(prefix)||'{}')}catch{progress={}}}else progress=await request('');}
function save(host,d,delta){
 const s={...state(d),...delta,updated:Date.now()};progress[d.id]=s; // -1 is chapter starting position; encode offset on server.
 const payload={scene:s.scene,step:s.step+1,done:s.done,solved:s.solved};
 chain=chain.catch(()=>{}).then(async()=>{if(offline)localStorage.setItem(prefix,JSON.stringify(progress));else return await request('/'+encodeURIComponent(d.id),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})}).then(r=>announce(host,r?.updated_plan_tasks?'已保存并同步 '+r.updated_plan_tasks+' 项计划任务':'已保存到本机')).catch(()=>announce(host,'未能保存进度。可继续学习；请检查本地服务后重试。'));
}
function select(label,list,val,fn){let l=E('label','guide-filter',label),s=E('select');s.setAttribute('aria-label',label);for(const v of list){let o=E('option','',v);s.append(o)}s.value=val;s.onchange=()=>fn(s.value);l.append(s);return l}
function box(tag='section'){return E(tag,'guide-panel')}
function center(host){
 const hdr=E('header','guide-hero');hdr.append(E('small','','私人棋院  /  本地课程'),E('h1','','课程中心'),E('p','','先学一个问题，再到棋盘上试一步。每节都可独立回看。'));host.append(hdr);
 const done=items.filter(d=>state(d).done).length,active=items.filter(d=>state(d).updated&&!state(d).done).sort((a,b)=>state(b).updated-state(a).updated)[0],next=active||items.find(d=>!state(d).done&&(!d.need||progress[d.need]?.done))||items.find(d=>!state(d).done);
 let bar=box();bar.append(E('strong','','已完成 '+done+' / '+items.length+' 课'));if(next)bar.append(link((active?'继续学习：':'推荐下一课：')+next.title,base+'/'+next.id));else bar.append(E('p','','本期已学完。你可以随时重做任意一课。'));host.append(bar);
 const filters=E('section','guide-filters'),ll=E('label','guide-filter','查找课程'),input=E('input');input.type='search';input.value=queries.q;input.placeholder='试试：伦敦、Caro-Kann、一步杀';ll.append(input);filters.append(ll,select('主题',['全部',...new Set(items.map(d=>d.group))],queries.g,v=>{queries.g=v;draw()}),select('难度',['全部','零基础','入门','入门进阶'],queries.l,v=>{queries.l=v;draw()}));host.append(filters);
 const count=E('p','guide-count'),grid=E('div','guide-grid');host.append(count,grid);
 function draw(){grid.replaceChildren();const q=queries.q.trim().toLowerCase();let shown=items.filter(d=>(queries.g==='全部'||queries.g===d.group)&&(queries.l==='全部'||queries.l===d.difficulty)&&[d.title,d.keywords,d.goal].join(' ').toLowerCase().includes(q));count.textContent='找到 '+shown.length+' 课';
  if(!shown.length){grid.append(E('p','','没有匹配的课程。换个关键词，或清除筛选。'),btn('清除筛选',()=>{queries={q:'',g:'全部',l:'全部'};host.replaceChildren();center(host)}));return}
  shown.forEach(d=>{let a=link('',base+'/'+d.id,'guide-card');a.dataset.lesson=d.id;a.append(E('small','',d.group+' · '+d.difficulty+(d.num?' · 有独立成片':'')),E('h3','',d.title),E('p','',d.goal),E('span','',state(d).done?'✓ 已完成':state(d).updated?'继续上次位置 →':'开始学习 →'));grid.append(a)})}
 input.oninput=()=>{queries.q=input.value;draw()};draw();
 if(!offline){const old=box();old.append(E('strong','','旧版入口与经典阅读'),E('p','','既有导读、收藏及材料保留原位置；未附或未核验的原片不计入本期课程。'),link('原版入门播放器','#/first-game'),link('收藏与课程','#/favorites'));host.append(old)}
}
function detail(host,d){
 let s=state(d),si=Math.min(s.scene,d.scenes.length-1),idx=Math.min(s.step,d.scenes[si].rows.length-1),mode='study',returnTo=null,solvedNow=false,auto=false;
 const head=E('header','guide-hero');head.append(link('← 课程中心',base,'guide-back'),E('small','',d.group+'  /  '+d.difficulty),E('h1','',d.title),E('p','',d.goal));host.append(head);
 const nav=E('nav','guide-tabs');nav.setAttribute('aria-label','章节与分支');host.append(nav);
 const area=E('section','guide-study'),bd=box(),side=box(),slot=E('div','guide-board'),meta=E('p','guide-count'),lesson=E('div');bd.append(slot,meta);area.append(bd,side);host.append(area);
 const board=new Board(slot,{pieceBase:window.FIELD_GUIDE_PIECES?(k=>window.FIELD_GUIDE_PIECES[k]):'/static/first-game/pieces/',onMove:(mv,from,to)=>answer(mv,from,to)});side.append(lesson);
 const status=E('div','guide-status');status.setAttribute('role','status');host.append(status);
 function setScene(i,k=-1,persist=true){if(i!==si&&returnTo===null)returnTo={si,idx};si=i;idx=k;mode='study';solvedNow=false;if(persist)save(host,d,{scene:si,step:idx});paint()}
 function move(k){idx=k;mode='study';save(host,d,{scene:si,step:idx});paint()}
 function marks(r){return r?.marks||[]}
 function finish(){if(!state(d).done){save(host,d,{done:true});paint()}else setScene(0,-1);}
 function answer(mv,a,b){if(mode!=='quiz')return;
  if(d.exercise.uci.includes(a+b+(mv.promotion||''))){solvedNow=true;board.setInteractive(false);board.setLastMove(a,b);save(host,d,{solved:true});feedback('正确。'+d.exercise.feedback)}
  else {board.setFen(d.exercise.fen);feedback('这步合法，但没有满足本题的目标。换一步，或展开提示。')}}
 function feedback(msg){const a=lesson.querySelector('.guide-feedback');if(a)a.textContent=msg}
 function startQuiz(){mode='quiz';solvedNow=false;paint()}
 function reset(){returnTo=null;setScene(0,-1)}
 function paint(){
 const sc=d.scenes[si],r=idx<0?null:sc.rows[idx];nav.replaceChildren();
 d.scenes.forEach((a,i)=>{const b=btn((i+1)+' · '+a.title,()=>setScene(i),'guide-tab');b.setAttribute('aria-current',String(i===si&&mode==='study'));b.dataset.scene=i;nav.append(b)});
 let test=mode==='quiz';const fen=test?d.exercise.fen:r?.fen||sc.fen;board.setInteractive(test&&!solvedNow);board.setFen(fen);
 const mk=test?[]:marks(r),u=!test&&r?.uci;board.setLastMove(u?.slice?.(0,2)||null,u?.slice?.(2,4)||null);board.setMarks(mk.filter(m=>!m.includes('>')));board.setArrows(mk.filter(m=>m.includes('>')).map(m=>({from:m.slice(0,2),to:m.slice(3),color:'green'})));
 slot.dataset.fen=fen;slot.dataset.node=test?'exercise':r?.id||sc.id;meta.textContent=(fen.split(' ')[1]==='w'?'白方':'黑方')+'走 · '+(test?'局面选择练习':sc.title+' · '+(idx+1)+' / '+sc.rows.length);
 lesson.replaceChildren();if(test){let p=E('p','guide-feedback','点起点、终点，或直接拖动棋子。');p.setAttribute('role','status');let h=E('details'),summary=E('summary','','查看参考解答');h.append(summary,E('p','',d.exercise.answers.join(' / ')+'。'+d.exercise.feedback));lesson.append(E('small','','迁移练习'),E('h2','',d.exercise.question),p,h,btn('重新尝试',startQuiz),btn('回到讲解',()=>{mode='study';paint()}));return}
 lesson.append(E('small','','棋谱手记 · '+(idx<0?'起始位置':'局面 '+(idx+1))),E('h2','',r?.label||sc.title),E('p','guide-body',r?.text||'先看看轮谁走，再往下一步。'+(d.num==='01'?' 每章都是独立摆例。':'')));
 const list=E('div','guide-plies');sc.rows.forEach((v,i)=>{const b=btn(v.san?(v.movement+(v.side==='white'?'.':'…')+' '+v.san):'观察',()=>move(i),'guide-ply');b.dataset.ply=i;b.setAttribute('aria-current',String(i===idx));list.append(b)});lesson.append(list);
 const ctr=E('div','guide-actions'),prev=btn('← 上一步',()=>move(idx-1)),next=btn('下一步 →',()=>move(idx+1));prev.disabled=idx<0;next.disabled=idx>=sc.rows.length-1;ctr.append(prev,next,btn('本课重置',reset));if(si!==0||returnTo){ctr.append(btn('返回主线',()=>{let x=returnTo||{si:0,idx:-1};returnTo=null;setScene(x.si,x.idx);returnTo=null}))}lesson.append(ctr);
 lesson.append(btn('在棋盘上练一手',startQuiz),btn(state(d).done?'重新学习（保留完成记录）':'标记本课已完成',finish));if(!offline&&window.AcademyAssignments){AcademyAssignments.action(lesson,{kind:'field-guide',ref:d.id});AcademyAssignments.read('field-guide:'+d.id).then(x=>{if(lesson.isConnected&&x.plan)lesson.append(link('返回对应学习计划',x.plan.route));}).catch(()=>{});}if(d.next)lesson.append(link('下一课：'+items.find(x=>x.id===d.next).title,base+'/'+d.next,'guide-back'));if(d.relatedPuzzle)lesson.append(E('small','','配套题库：Lichess '+d.relatedPuzzle.exercise+' · 变换局面练习已内置。'));
 }
 paint();
}
window.FieldGuide={mount:async(host,id)=>{host.replaceChildren();host.classList.add('field-guide');try{await init();if(!offline){for(const v of Object.values(progress))v.step--}if(!host.isConnected)return;let d=items.find(x=>x.id===id);if(!id)center(host);else if(d)detail(host,d);else host.append(E('h2','','没有找到这门课'),link('返回课程中心',base))}catch(e){host.replaceChildren(E('p','','课程或学习进度暂时无法加载。请重新打开本地服务；个人数据未被清除。'),btn('重试',()=>window.FieldGuide.mount(host,id)))}}};
})();