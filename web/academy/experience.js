/* Shared navigation, durable learner preferences, and optional diagnostic experiences. */
(()=>{
'use strict';
const n=(tag,text,cls)=>Object.assign(document.createElement(tag),{textContent:text??'',className:cls||''});
const button=(label,fn)=>{const b=n('button',label,'btn sm');b.type='button';b.onclick=async()=>{try{await fn(b)}catch(e){err(b.closest('section,main,dialog')||document.querySelector('#app'),e)}};return b;};
const link=(name,url)=>Object.assign(n('a',name,'btn sm'),{href:url});
const err=(root,e)=>{let out=root.querySelector('.experience-error');if(!out){out=n('p',null,'experience-error feedback show bad');out.setAttribute('role','alert');root.append(out)}out.textContent=e.message||String(e);};
async function api(url,data,method){const r=await fetch('/api/academy'+url,{method:method||(data?'POST':'GET'),headers:{'content-type':'application/json'},body:data?JSON.stringify(data):undefined});const x=await r.json();if(!r.ok)throw Error(typeof x.detail==='string'?x.detail:'学习记录暂不可用 ('+r.status+')');return x;}
const read=async(k,id)=>(await api('/notes/'+k+'/'+encodeURIComponent(id))).value;
const save=(k,id,value)=>api('/notes/'+k+'/'+encodeURIComponent(id),{value},'PUT');
const page=(root,title,lead)=>{root.replaceChildren();const section=n('section',null,'academy-work academy-deck');section.append(n('h1',title),n('p',lead,'lead'));root.append(section);return section};
const routes={home:'从「继续学习」开始，或向私人教练提一个问题。',agent:'只问当前问题即可。查看计划与转换视频都需要你确认。',library:'先选主题或难度。做错可继续，查看答案不会记为完成。',practice:'先看轮到哪方，再点击或拖动棋子。',training:'已完成的题目仍在原计划中，点击题号可以重做。',review:'粘贴 PGN 后，在逐步对照中查看双方非一选，或先自己尝试。','first-game':'点击棋谱切换局面；按左右方向键切换步骤。',courses:'任选一章，从当前着法开始。','game-import':'导入 PGN 后区分执黑和执白，再开始复盘。',play:'选难度和执子方；从开局或合法 FEN 都能开始。',video:'先看原片，需要棋谱时再主动转换。',openings:'从典型局面开始，学会一条变化再练习。'};
let mode='simple';function applyDensity(root){document.documentElement.dataset.learningMode=mode;for(const e of root.querySelectorAll('details[data-mode-detail]'))e.open=mode==='pro';}
async function after(root,route){
 if(!root.isConnected)return;
 const [pref,help]=await Promise.all([read('view','density'),read('help',route.replace(/[^\w-]/g,'')||'home')]);
 if(!root.isConnected)return;mode=pref?.mode==='pro'?'pro':'simple';document.documentElement.dataset.learningMode=mode;
 if(!routes[route])return;const box=n('details',null,'academy-help'),sum=n('summary','本页指南'),p=n('p',routes[route]);
 box.open=!help?.seen;box.append(sum,p,button('知道了',async()=>{box.open=false;await save('help',route,{seen:true})}),button(mode==='pro'?'切换简洁模式':'切换专业模式',async b=>{mode=mode==='pro'?'simple':'pro';await save('view','density',{mode});applyDensity(root);b.textContent=mode==='pro'?'切换简洁模式':'切换专业模式'}));root.append(box);const detail=n('details',null,'academy-help');detail.dataset.modeDetail='1';detail.append(n('summary','专业信息与记录'),link('查看实际训练样本','#/growth'),link('查看棋局分析','#/review'),link('查看学习版本','#/study-plan'));root.append(detail);applyDensity(root);
}
function ask(text){window.CoachChat?.draft(text);}
async function desk(host){
 const welcome=n('section',null,'desk-progress academy-deck');
 welcome.append(n('h2','今天学什么'),n('p','有计划就直接打开今天的具体任务；没有计划也可以从课程或练习开始。'));
 const buttons=n('nav');buttons.append(link('国际象棋入门','#/first-game'),link('私人教练','#/agent'),link('学习计划','#/study-plan'));
 buttons.children[1].classList.add('primary');
 const more=n('details',null,'desk-more');more.append(n('summary','其他学习入口'));
 for(const [name,items] of [
  ['自选诊断',[['棋力 / 棋风 / 开局','#/diagnostics'],['错题和训练记录','#/training']]],
  ['棋盘与实战',[['电脑对局','#/play'],['个人开局库','#/repertoire'],['复盘','#/review']]],
  ['学习资料',[['本地课程中心','#/academy-courses'],['收藏与课程','#/favorites'],['视频工作台','#/video']]],
  ['进度与成果',[['成长记录','#/growth'],['教练成果','#/study-works'],['后台任务','#/background-tasks']]]
 ]){const group=n('section');group.append(n('h3',name));const nav=n('nav');for(const [text,href] of items)nav.append(link(text,href));group.append(nav);more.append(group);}
 welcome.append(buttons,more);host.prepend(welcome);
 const x=await read('position','first-game');
 if(!welcome.isConnected)return;
 if(x?.section!=null)buttons.firstChild.textContent='继续入门课 · 第 '+(x.section+1)+' 节';
 try{await window.AcademyPlans?.home(welcome);}
 catch{
  if(!welcome.isConnected)return;
  const notice=n('p','暂时读不到学习计划。仍可继续课程或练习，也可以从上方直接打开计划。','muted');
  notice.setAttribute('role','status');welcome.append(notice);
 }
}
async function diagnostics(root){
 const out=page(root,'自选诊断','棋力、偏好和开局建议相互独立。短诊断只是初步线索，不是等级分。');
 const base=await LearningSystem.api('/api/learning-v5/summary');const amount=base.categories?.items?.reduce((s,x)=>s+(x.samples||0),0)||0;
 out.append(n('p','自评：'+(base.preferences.answers.level||'尚未填写')+'；已有阶段统计样本：'+amount+'。可先看实战记录，也可直接尝试。'),link('跳过诊断，返回首页','#/home'));
 const holder=n('section',null,'card');const buttons=n('nav');out.append(buttons,holder);
 let diagnosticGeneration=0;async function show(type){
  const gen=++diagnosticGeneration;holder.replaceChildren();const old=await read('diagnosis',type);if(gen!==diagnosticGeneration)return;if(old)holder.append(n('p','上次结果：'+old.summary));
  if(type==='openings'){const recent=await read('diagnosis','style'),pref=recent?.summary||'',closed=pref.includes('稳健占中');holder.append(n('h3','开局建议'),n('p',closed?'你的短测选择了稳健占中，建议先试伦敦体系；也可以改选意大利开局。':pref?'短测有开放中心或主动出子的线索，可先试意大利开局；这只是可调整的建议。':'暂无偏好诊断，以下是易上手的起点，并非根据你棋谱推断。'),link('进入执白推荐',closed?'#/repertoire?line=london':'#/repertoire?line=italian'),link('执黑应对 1.e4','#/repertoire?line=classical'),link('执黑应对 1.d4','#/repertoire?line=queens'),n('p','执白可从意大利开局学习出子和中心，替代选择是伦敦体系。执黑应对 1.e4 可用 1...e5；应对 1.d4 可用 1...d5。不是对你棋力的测量。'),link('看典型局面','#/repertoire'));return;}
  const style=type==='style',initial=new Chess().fen(),fens=style?[initial,'rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2']:['7k/8/5KQ1/8/8/8/8/8 w - - 0 1','6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1'];
  let decision=null;if(!style){try{decision=await LearningSystem.api('/api/training/exercise?key=lichess:009wR');const g=new Chess(decision.fen);if(decision.pre){const m=decision.pre;g.move({from:m.slice(0,2),to:m.slice(2,4),promotion:m[4]})}if(decision.solution?.length>=3)fens.push(g.fen());else decision=null;}catch{decision=null}}
  if(gen!==diagnosticGeneration)return;let i=0,correct=0,hints=0,themes=[];const start=performance.now(),h=n('h3'),board=n('div'),status=n('p'),controls=n('div',null,'academy-actions');holder.append(h,board,status,controls);
  function turn(){
   h.textContent=(style?'棋风选择':'棋力小测')+' '+(i+1)+'/'+fens.length;status.textContent=style?'两种选择都合理，只记录偏好。':'请试着一步将死黑王。';controls.replaceChildren();
   async function accept(value){
    if(style)themes.push(value);else if(value)correct++;
    i++;if(i<fens.length){turn();return}const summary=style?'选择记录：'+themes.join('、')+'（2 个局面，不能据此定型）':'正确 '+correct+'/'+fens.length+'，提示 '+hints+' 次，仅作初步线索';await save('diagnosis',type,{summary,samples:i,correct:style?null:correct,hints,seconds:Math.round((performance.now()-start)/1000),source:'optional-diagnostic'});holder.replaceChildren(n('h3','已保存诊断'),n('p',summary),link('返回首页','#/home'));
   }
   const calc=!style&&i===2&&decision,solution=calc?decision.solution:[];let cursor=0;if(calc)status.textContent='计算题：找出连续的强制着法，完成将死。';const b=new Board(board,{fen:fens[i],orientation:fens[i].split(' ')[1]==='b'?'black':'white',interactive:!style,onMove:mv=>{if(calc&&mv.from+mv.to+(mv.promotion||'')===solution[cursor]&&cursor+1<solution.length){const reply=solution[++cursor];b.chess.move({from:reply.slice(0,2),to:reply.slice(2,4),promotion:reply[4]});cursor++;b.render();if(cursor<solution.length){status.textContent='对方已应对。再找你的一步。';return}}const ok=b.chess.in_checkmate();b.setInteractive(false);accept(ok).catch(e=>err(holder,e));}});
   if(style){for(const [key,u] of (i===0?[['开放中心','e2e4'],['稳健占中','d2d4']]:[['主动出子','g1f3'],['先巩固中心','d2d3']]))controls.append(button(key,async()=>{await accept(key)}));}
   else controls.append(button('提示',()=>{hints++;status.textContent=i===0?'用后贴近底线，白王保护后。':i===1?'借助车控制底线。':'检查将军、吃子以及对方的强制应手。'}));
   controls.append(link('暂时跳过','#/home'));
  }turn();
 }
 for(const [id,name] of [['strength','棋力小测'],['style','棋风偏好'],['openings','开局建议']])buttons.append(button(name,()=>show(id)));holder.append(n('p','选择上方任一项开始。'));
}
async function jobs(root){
 const h=page(root,'后台任务','视频处理和教练请求独立于当前页面。离开页面不取消任务。');
 h.append(link('返回学习首页','#/home'),link('视频工作台','#/video'),link('打开私人教练','#/agent'));
 const list=n('div');h.append(list);
 async function draw(){
   const raw=await LearningSystem.api('/api/coach-v1/jobs');
   if(!list.isConnected)return;
   list.replaceChildren();for(const row of (Array.isArray(raw)?raw:raw.items||[])){
     const item=n('section',null,'card');item.append(n('h2',row.kind==='video_tutorial'?'视频转换':row.kind==='coach_agent'?'教练回复':row.kind||'学习任务'),n('p',row.status));
     if(row.kind==='video_tutorial')item.append(link('到视频工作台','#/video'));
     else if(row.kind==='coach_agent')item.append(link('到教练查看','#/agent'));
     list.append(item);
   }if(!list.childNodes.length)list.append(n('p','目前没有后台任务。'));
 }
 h.append(button('刷新任务',draw));await draw();
}
window.AcademyExperience={jobs,n,button,link,err,api,read,save,page,after,desk,diagnostics,ask};
})();
