/* A move's reference line must be legal in its pre-move position. */
(()=>{
 const el=(t,txt,cls)=>Object.assign(document.createElement(t),{textContent:txt??'',className:cls||''});
 const btn=(name,fn)=>{const b=el('button',name,'btn sm');b.type='button';b.onclick=fn;return b;};
 const uciMove=(c,u)=>typeof u==='string'&&/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(u)?c.move({from:u.slice(0,2),to:u.slice(2,4),promotion:u[4]}):null;
 function inspect(m){
  const c=new Chess(m.fen);if(c.game_over())return {state:'终局，无合法着'};
  if(!m.best?.uci)return {state:m.engine_before?'没有可用推荐':'未分析或无引擎数据'};
  const b=uciMove(c,m.best.uci);if(!b)return {state:'推荐不适用于走前局面'};
  return {state:'ready',san:b.san,match:m.uci===m.best.uci};
 }
 function create(res,jump){
  const box=el('section',null,'card academy-decisions'),title=el('h3','逐步对照'),controls=el('div',null,'board-tools'),list=el('div'),empty=el('p',null,'muted');
  const filter=el('select'),side=el('select');
  for(const [v,n] of [['all','双方所有非一选'],['own','仅自己'],['errors','仅失误']])filter.add(new Option(n,v));
  side.add(new Option('我执白方','white'));side.add(new Option('我执黑方','black'));side.value=res.player==='black'?'black':'white';side.setAttribute('aria-label','逐步复盘执子');filter.setAttribute('aria-label','逐步对照筛选');
  const rows=res.moves.map((m,i)=>({m,i,ref:inspect(m)}));
  function exercise(candidates,idx=0,blind=true){
   if(!candidates.length)return;let board,revealed=false;const dlg=el('dialog',null,'academy-rehearse'),head=el('h2'),boardHost=el('div',null,'academy-review-board'),note=el('p'),controls=el('div',null,'board-tools');
   dlg.setAttribute('aria-label','互动复盘');note.setAttribute('role','status');
   const selected=candidates[idx],m=selected.m,uc=m.best.uci,player=m.side==='black'?'黑':'白';head.textContent='第 '+(selected.i+1)+' 半步 · '+player+'方走';note.textContent='从实战走前的局面试一手，再看对照。';
   function show(guess){
    if(revealed)return;revealed=true;board.setFen(m.fen);board.setInteractive(false);board.setArrows([{from:uc.slice(0,2),to:uc.slice(2,4),color:'green'},{from:m.uci.slice(0,2),to:m.uci.slice(2,4),color:'blue'}]);
    note.textContent=(guess?(guess===uc?'你的选择与引擎一致。':'你的选择不同。'):'')+'实战 '+m.san+'；引擎一选 '+selected.ref.san+'。'+(m.best?.pv?.length?'参考变化：'+m.best.pv.join(' '):'');
   }
   board=new Board(boardHost,{fen:m.fen,orientation:m.side==='black'?'black':'white',interactive:true,onMove:mv=>show(mv.from+mv.to+(mv.promotion||''))});
   controls.append(btn('揭晓对照',()=>show(null)),btn('再试本步',()=>{dlg.close();exercise(candidates,idx,true)}),btn('下一处',()=>{dlg.close();exercise(candidates,(idx+1)%candidates.length,true)}),btn('返回普通复盘',()=>dlg.close()));
   dlg.append(head,boardHost,note,controls);document.body.append(dlg);dlg.onclose=()=>{dlg.remove();window.removeEventListener('hashchange',dismiss)};function dismiss(){if(dlg.open)dlg.close()}window.addEventListener('hashchange',dismiss);dlg.showModal();if(!blind)show();
  }
  let current=[];function draw(){current=rows.filter(({m,ref})=>ref.state==='ready'&&!ref.match&&(filter.value!=='own'||m.side===side.value)&&(filter.value!=='errors'||['inaccuracy','mistake','blunder'].includes(m.tag)));
   list.replaceChildren();for(const r of current){const line=el('div',null,'training-task');line.append(btn((r.i+1)+'. '+r.m.san+' · 一选 '+r.ref.san,()=>{jump(r.i);exercise(current,current.indexOf(r),false)}));list.append(line)}
   const gaps=rows.filter(r=>r.ref.state!=='ready').length;empty.textContent=(current.length?current.length+' 个可对照步骤。':'此筛选下没有非一选。')+(gaps?' '+gaps+' 步缺少合法引擎一选，不标为错误。':'')+' 非一选不一定是失误。';}
  filter.onchange=side.onchange=draw;controls.append(filter,side,btn('互动复盘',()=>exercise(current)));box.append(title,controls,empty,list);draw();return box;
 }
 window.AcademyReviewDecisions={create,inspect};
})();
