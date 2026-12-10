(() => {
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const variant = document.body.dataset.variant;
const names = {a:'专业分析工作台',b:'互动教练',c:'任务式学习',d:'专注复盘'};
const btn = (action,text,cls='') => `<button class="${cls}" data-action="${action}">${text}</button>`;
const game = new Chess(); if(!game.load_pgn(DEMO.pgn)) throw Error('Invalid sample PGN');
const history = game.history({verbose:true}); const replay = new Chess();
const fens = [replay.fen()]; history.forEach(m=>{replay.move(m);fens.push(replay.fen());});
let ply=17, lesson=2, tab=variant==='a'?'engine':'coach', revealed=variant==='a'||variant==='d', mode='main', line=[], lineIndex=0, done=[], feedback='', orientation='white';
const key='chess-coach-design-'+variant;
try { const saved=JSON.parse(localStorage.getItem(key)||'null'); if(saved){ply=saved.ply; lesson=saved.lesson; done=Array.isArray(saved.done)?[...new Set(saved.done.filter(i=>[0,1,2].includes(i)))]:[];} } catch{}
const incoming=Number(new URLSearchParams(location.search).get('ply'));
if(new URLSearchParams(location.search).has('ply')&&Number.isInteger(incoming)&&incoming>=0&&incoming<fens.length) ply=incoming;
if(!Number.isInteger(ply)||ply<0||ply>=fens.length)ply=17;
if(!Number.isInteger(lesson)||!DEMO.lessons[lesson])lesson=2;
const switcher=`<nav class="switcher" aria-label="设计方案"><a href="../index.html">设计集</a>${Object.keys(names).map(v=>`<a data-variant="${v}" class="${v===variant?'active':''}" href="../variant-${v}/">${v.toUpperCase()}</a>`).join('')}</nav>`;
const header=`<header class="top"><a class="brand" href="../index.html"><span class="brand-mark">♞</span> chess-coach <small> / ${names[variant]}</small></a>${switcher}<div class="top-actions">${btn('import','导入样例')}${btn('save','保存进度')}</div></header>`;
const board=`<section class="board-zone" aria-label="棋局回放"><div class="player"><span class="avatar">D</span><div><b>Duke & Count</b><small>黑方 · 本次学习视角</small></div><span class="player-meta">歌剧院对局</span></div><div class="board-frame"><div class="eval-rail"><div id="eval-fill"></div><span id="eval-text"></span></div><div id="board"></div></div><div class="player bottom-player"><span class="avatar white">M</span><div><b>Paul Morphy</b><small>白方 · 1–0</small></div><span id="position-label"></span></div><div class="transport">${btn('first','|‹')}${btn('prev','‹')}<span id="ply-label"></span>${btn('next','›')}${btn('last','›|')}${btn('flip','翻转')}</div><div class="board-context"><span id="mode-label"></span>${btn('reset','返回实战')}</div><div id="feedback" role="status" aria-live="polite"></div></section>`;
const tabs=`<div class="tabs" role="tablist" aria-label="复盘内容">${['summary','coach','engine'].map((t,i)=>`<button role="tab" data-tab="${t}">${['复盘总结','教学解释','引擎分析'][i]}</button>`).join('')}</div><div id="panel" role="tabpanel"></div>`;
const moments=`<div class="section-head"><span>关键学习局面</span><small>3 个</small></div><div id="moments"></div>`;
const moves=`<div class="section-head"><span>实战棋谱</span><small>点击跳转</small></div><div id="moves"></div>`;
const chart=`<div class="chart-head"><span>白方优势 / 模拟评估</span><small>点击曲线定位</small></div><div id="chart"></div>`;
const title=`<div class="page-title"><div><span class="eyebrow">GAME REVIEW / 1858</span><h1>一盘棋，三个值得带走的发现。</h1><p>${DEMO.title} <span>· 17 回合 · 你以黑方视角复盘</span></p></div><span class="sample-tag">离线 Demo · 分析与教学内容为模拟</span></div>`;
let layout='';
if(variant==='a')layout=`<div class="workbench"><aside class="a-left"><div class="eyebrow">ANALYSIS / 01</div><h1>歌剧院对局</h1><p>Morphy · Duke & Count</p>${moments}<div class="side-note">先观察变化，再提炼规律。<br>红箭头：实战<br>绿箭头：建议候选</div></aside><main>${board}${chart}</main><aside class="a-right">${moves}<section class="analysis-panel">${tabs}</section></aside></div>`;
if(variant==='b')layout=`<main class="coach-page">${title}<div class="lesson-strip">${moments}</div><div class="coach-layout">${board}<section class="coach-panel"><div class="coach-identity"><span class="coach-avatar">♝</span><div><b>你的复盘教练</b><small>对比分析 · 模拟教学，非实时 AI</small></div><span class="online-dot"></span></div>${tabs}</section></div><details class="below"><summary>展开完整棋谱与评估</summary>${moves}${chart}</details></main>`;
if(variant==='c')layout=`<main class="quest-page"><div class="quest-heading"><div><span class="eyebrow">REVIEW QUEST / 01</span><h1>把这盘棋，变成你的下一次进步。</h1><p>3 个小挑战 · 不计时 · 可以随时离开，下次继续</p></div><div class="quest-score"><b id="completion"></b><span>学习任务完成</span></div></div><div class="progress-track"><i id="progress"></i></div><div class="quest-layout"><aside class="quest-route"><h2>今天的学习路线</h2>${moments}<p class="side-note">先试走 → 看对比 → 巩固<br>完成一次思考，就前进一步。</p>${btn('restart','重新挑战')}</aside><section>${board}</section><section class="quest-panel">${tabs}</section></div><details class="below"><summary>自由研究这盘棋</summary>${moves}${chart}</details></main>`;
if(variant==='d')layout=`<div class="minimal-shell"><aside class="minimal-nav"><div class="eyebrow">个人棋室</div><h2>复盘笔记</h2><div class="notebook">01 <b>歌剧院对局</b><small>Morphy · 1858</small></div>${moments}<div class="side-note">一步棋，一次思考。<br>保存后可从这里继续。</div></aside><main class="minimal-main"><div class="minimal-heading"><div><span class="eyebrow">复盘 / 歌剧院对局</span><h1>看清下一步。</h1></div>${btn('details','展开分析','detail-toggle')}</div><div class="minimal-layout">${board}<section class="minimal-detail" hidden>${tabs}${moves}${chart}</section></div><div class="quiet-note"><span>当前学习重点</span><b id="quiet-title"></b>${btn('try','在棋盘上试试')}${btn('details','查看对比 →')}</div></main></div>`;
document.body.innerHTML=header+layout+`<footer>同一棋谱 · 同一分析样本 · 纯前端实验 <span>所有评估、建议候选与解释均为演示数据；未运行 Stockfish 或 AI。</span></footer><dialog id="import-dialog"><form method="dialog"><div class="section-head"><h2>导入测试棋局</h2><button aria-label="关闭">×</button></div><p>为公平比较，四套方案只分析同一份样例 PGN。</p><textarea aria-label="样例 PGN" id="pgn-input" rows="10"></textarea><p id="import-error" role="alert"></p><div class="dialog-actions"><button type="button" data-action="fill">填入统一样例</button><button type="button" data-action="load" class="primary">加载样例</button></div></form></dialog><div id="toast" role="status"></div>`;
const boardView = window.designBoard = new Board($('#board'),{fen:fens[ply],pieceBase:'../shared/pieces/',interactive:false,onMove:onMove});
// Add keyboard operation without altering the production board component.
function accessibleBoard(){ $$('#board .sq').forEach(s=>{s.tabIndex=mode==='try'||mode==='practice'?0:-1;s.setAttribute('role','button');s.setAttribute('aria-label',s.dataset.sq+(s.querySelector('img')?' '+s.querySelector('img').alt:' 空格'));s.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();s.click();accessibleBoard();}};}); }
new MutationObserver(()=>{ $$('#board .sq').forEach(s=>{s.tabIndex=mode==='try'||mode==='practice'?0:-1;s.setAttribute('role','button');s.setAttribute('aria-label',s.dataset.sq+(s.querySelector('img')?' '+s.querySelector('img').alt:' 空格'));});}).observe($('#board'),{childList:true,subtree:true});
function notify(message){$('#toast').textContent=message;$('#toast').classList.add('show');clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>$('#toast').classList.remove('show'),3500);}
function current(){return DEMO.lessons[lesson];}
function selectLesson(i){lesson=i;ply=current().ply-1;mode='main';feedback='';revealed=variant==='a'||variant==='d';tab='coach';render();}
function go(n){ply=Math.max(0,Math.min(history.length,n));mode='main';feedback='';const i=DEMO.lessons.findIndex(l=>l.ply===ply||l.ply-1===ply);if(i>=0){lesson=i;revealed=variant==='a'||variant==='d';}render();}
function syncLinks(){ $$('[data-variant]').forEach(a=>a.href=`../variant-${a.dataset.variant}/?ply=${ply}`); }
function render(){
 const l=current();boardView.clearArrow();boardView.setInteractive(mode==='try'||mode==='practice');
 if(mode==='main')boardView.setFen(fens[ply]);
 else if(mode==='try'||mode==='practice')boardView.setFen(fens[l.ply-1]);
 else {const c=new Chess(fens[l.ply-1]);line.slice(0,lineIndex).forEach(s=>c.move(s));boardView.setFen(c.fen());}
 if(mode==='main'&&ply>0)boardView.setLastMove(history[ply-1].from,history[ply-1].to);
 if(revealed&&ply===l.ply-1&&mode==='main'){const c=new Chess(fens[ply]);const actual=c.move(l.actual);c.undo();const best=c.move(l.best);boardView.setArrows([{from:actual.from,to:actual.to,color:'red'},{from:best.from,to:best.to,color:'green'}]);}
 $('#ply-label').textContent=mode==='line'?`${lineIndex} / ${line.length} 变化`:`${ply} / ${history.length} 半步`;
 $('#position-label').textContent=(boardView.turn==='w'?'白方':'黑方')+'行棋';
 $('#mode-label').textContent=mode==='main'?'实战主线 · ← → 键回放':mode==='line'?'对比变化 · 使用 ‹ › 逐步回放':mode==='practice'?'巩固练习 · 同局面重试（模拟）':'试走模式 · 点击棋子，再点击目标格';
 $('#feedback').textContent=feedback;
 const cp=DEMO.evals[ply]||0;$('#eval-text').textContent=mode==='main'?(ply===33?'#':`+${cp.toFixed(1)}`):'—';$('#eval-fill').style.height=(50+Math.min(cp,8)*5)+'%';
 $$('[data-action="first"],[data-action="prev"]').forEach(b=>b.disabled=mode==='line'?lineIndex===0:ply===0);
 $$('[data-action="next"],[data-action="last"]').forEach(b=>b.disabled=mode==='line'?lineIndex===line.length:ply===history.length);
 $('#moments').innerHTML=DEMO.lessons.map((m,i)=>`<button data-lesson="${i}" class="moment ${lesson===i?'selected':''}"><span class="moment-index">${done.includes(i)?'✓':String(i+1).padStart(2,'0')}</span><span><small>${m.label} · ${m.theme}</small><b>${m.title}</b></span><span class="moment-arrow">↗</span></button>`).join('');
 $('#moves').innerHTML=history.map((m,i)=>`${i%2===0?`<span class="move-number">${Math.floor(i/2)+1}.</span>`:''}<button data-ply="${i+1}" class="${ply===i+1&&mode==='main'?'selected':''} ${DEMO.lessons.some(l=>l.ply===i+1)?'mistake':''}">${m.san}${DEMO.lessons.some(l=>l.ply===i+1)?' ?':''}</button>`).join('');
 const points=DEMO.evals.map((v,i)=>`${i*10},${75-v*7}`).join(' ');
 $('#chart').innerHTML=`<svg viewBox="0 0 330 90" preserveAspectRatio="none" aria-hidden="true"><path d="M0 75 H330" stroke="var(--line)"/><polyline points="${points}" fill="none" stroke="var(--accent)" stroke-width="2"/><path d="M${ply*10} 0 V90" stroke="var(--text)" stroke-dasharray="3 3"/></svg><div class="chart-targets">${DEMO.evals.map((v,i)=>`<button data-ply="${i}" aria-label="跳转第 ${i} 半步，模拟评估 ${v}"></button>`).join('')}</div>`;
 $$('[data-tab]').forEach(b=>{b.classList.toggle('active',b.dataset.tab===tab);b.setAttribute('aria-selected',String(b.dataset.tab===tab));});
 renderPanel();if($('#completion')){$('#completion').textContent=done.length+' / 3';$('#progress').style.width=done.length/3*100+'%';}if($('#quiet-title'))$('#quiet-title').textContent=l.title;
 syncLinks();accessibleBoard();
}
function renderPanel(){
 const l=current(), at=ply===l.ply-1||ply===l.ply||mode!=='main';
 let content='';
 if(tab==='summary')content=`<span class="eyebrow">THE TAKEAWAY</span><h2>少追一枚子，多发展一枚子。</h2><p>这盘棋以白方进攻获胜告终。以黑方视角，复盘重点是出子效率、中心安全，以及发起进攻的时机。</p><div class="stat-row"><div><b>17</b><small>回合</small></div><div><b>3</b><small>学习局面</small></div><div><b>${done.length}/3</b><small>已完成</small></div></div><h3>今天带走一个习惯</h3><p>每次动兵进攻之前，先检查：王是否安全？子力是否发展？对手有哪些将军或吃子？</p>${btn('focus','回到当前学习局面','primary')}${btn('next-lesson','下一个学习点 →')}`;
 else if(tab==='engine')content=`<span class="eyebrow">LINE COMPARISON / 模拟</span><h2>把两条路，摆在棋盘上。</h2><small>对应 ${l.label} 行棋前局面 · 回放时自动定位</small><p>预设变化可逐步回放。评估为白方视角，仅供设计比较，未经 Stockfish 验证。</p><div class="line-option"><span class="red-dot"></span><b>实战 ${l.actual}</b><span>+${l.after.toFixed(1)}</span>${btn('actual','回放')}</div><p class="notation">${l.actualLine.join(' · ')}</p><div class="line-option"><span class="green-dot"></span><b>建议候选 ${l.best}</b><span>+${l.before.toFixed(1)}</span>${btn('best','回放')}</div><p class="notation">${l.bestLine.join(' · ')}</p><p class="fine">这里展示固定的合法变化，不提供实时搜索，也不宣称候选是引擎最佳着。</p>${btn('try','试走自己的想法','primary')}`;
 else if(!at)content=`<span class="eyebrow">自由回放 / 第 ${ply} 半步</span><h2>正在浏览实战。</h2><p>此位置没有预设教学解释。返回学习局面，查看对应的实战着与建议候选对比。</p>${btn('focus','回到 '+l.label+' 之前','primary')}`;
 else content=`<div class="lesson-kicker"><span>学习 ${lesson+1} / 3</span><span>${l.theme}</span></div><h2>${l.title}</h2><p class="question">${l.prompt}</p>${revealed?`<div class="explanation"><small>对比分析 · 模拟内容</small><p>${l.why}</p></div><div class="compare-actions">${btn('actual','实战 '+l.actual)}${btn('best','候选 '+l.best)}</div><p class="fine">红色为实战，绿色为候选。点击回放后用棋盘下方 ‹ › 查看后续变化。</p>${btn('practice','巩固：重试这个局面','primary')}${btn('complete','记录收获，下一步 →')}`:`<div class="think-box"><b>先给自己一次思考的机会</b><p>点击棋盘上的黑子，尝试你认为更稳妥的一步。不计时，不扣分。</p></div>${btn('try','我来试一手','primary')}${btn('hint','给我一点提示')}${btn('reveal','查看对比解释')}`}${done.length===3?'<div class="finished"><b>✓ 本盘学习已完成</b><p>三个局面都已记录。保存进度，或自由回放巩固收获。</p></div>':''}`;
 $('#panel').innerHTML=content;
}
function onMove(m){const l=current();if(m.san===l.best){feedback=`✓ ${m.san} 与预设候选一致。观察它如何改善出子，再查看实战对比。`;revealed=true;if(mode==='practice'&&!done.includes(lesson))done.push(lesson);}else{feedback=`你尝试了 ${m.san}，这是合法走法。演示没有实时引擎，无法评价该走法；可以重试或查看预设对比。`;}
 boardView.setInteractive(false);$('#feedback').textContent=feedback;$('#position-label').textContent=(boardView.turn==='w'?'白方':'黑方')+'行棋 · 试走结果';renderPanel();if($('#completion')){$('#completion').textContent=done.length+' / 3';$('#progress').style.width=done.length/3*100+'%';}accessibleBoard();}
function startLine(which){ply=current().ply-1;mode='line';line=current()[which+'Line'];lineIndex=1;revealed=true;feedback='';render();}
const actions={
 first:()=>mode==='line'?(lineIndex=0,render()):go(0),last:()=>mode==='line'?(lineIndex=line.length,render()):go(history.length),
 prev:()=>mode==='line'?(lineIndex=Math.max(0,lineIndex-1),render()):go(ply-1),next:()=>mode==='line'?(lineIndex=Math.min(line.length,lineIndex+1),render()):go(ply+1),
 flip:()=>{orientation=orientation==='white'?'black':'white';boardView.setOrientation(orientation);accessibleBoard();},reset:()=>{mode='main';feedback='';render();},
 focus:()=>selectLesson(lesson),'next-lesson':()=>selectLesson((lesson+1)%3),
 try:()=>{ply=current().ply-1;mode='try';feedback='';render();},practice:()=>{ply=current().ply-1;mode='practice';revealed=false;feedback='请在同一局面重新走出建议候选。本 Demo 未匹配外部题库。';render();},
 hint:()=>{feedback=current().hint;$('#feedback').textContent=feedback;},reveal:()=>{revealed=true;mode='main';ply=current().ply-1;render();},actual:()=>startLine('actual'),best:()=>startLine('best'),
 complete:()=>{if(!done.includes(lesson))done.push(lesson);if(done.length<3)selectLesson([0,1,2].find(i=>!done.includes(i)));else{tab='coach';render();}notify(done.length===3?'本盘 3 个学习任务已完成。记得保存进度。':'已记录这条学习收获。');},
 restart:()=>{done=[];selectLesson(0);notify('已开始新的挑战；点击保存后覆盖旧进度。');},
 save:()=>{try{localStorage.setItem(key,JSON.stringify({ply,lesson,done}));notify('已保存到此浏览器，下次打开本方案可继续。');}catch{notify('浏览器不允许本地存储，未能保存。');}},
 details:()=>{const p=$('.minimal-detail');p.hidden=!p.hidden;$('.minimal-layout').classList.toggle('expanded',!p.hidden);$('.detail-toggle').textContent=p.hidden?'展开分析':'收起分析';},
 import:()=>{$('#pgn-input').value=DEMO.pgn;$('#import-error').textContent='';$('#import-dialog').showModal();},fill:()=>{$('#pgn-input').value=DEMO.pgn;},
 load:()=>{const c=new Chess();try{if(!c.load_pgn($('#pgn-input').value)||c.history().join(' ')!==history.map(m=>m.san).join(' '))throw Error();}catch{$('#import-error').textContent='此 Demo 仅提供统一样例的分析，请点击“填入统一样例”。';return;}done=[];selectLesson(2);$('#import-dialog').close();notify('统一样例已加载。三个学习局面已就绪。');}
};
document.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.action)actions[b.dataset.action]?.();if(b.dataset.lesson!==undefined)selectLesson(Number(b.dataset.lesson));if(b.dataset.ply!==undefined)go(Number(b.dataset.ply));if(b.dataset.tab){tab=b.dataset.tab;if(tab==='engine')revealed=true;render();}});
document.addEventListener('keydown',e=>{if(e.target.closest('textarea,input,dialog')||e.target.closest('[role="button"]'))return;if(e.key==='ArrowLeft'){e.preventDefault();actions.prev();}if(e.key==='ArrowRight'){e.preventDefault();actions.next();}});
render();
window.demoState=()=>({ply,lesson,mode,fen:boardView.fen,done:[...done],lineIndex});
})();
