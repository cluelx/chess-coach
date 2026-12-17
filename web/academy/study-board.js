/* Non-destructive exploration for teaching pages. No engine hints on assessments. */
(()=>{
 const {n,button,link,ask}=AcademyExperience;
 const terms={'将军':'对方下一步可以吃到王，必须立即应将。','将死':'王被将军，且没有任何合法应对，双方不再继续走棋。','逼和':'轮到走的一方没有合法着，但王没有被将军，因此和棋。','吃过路兵':'对方兵刚从原位走两格，与你的兵并排时，只有紧接着这一步有机会过路吃。','易位':'王与车都没走过；中间无子。王不能被将军，也不能穿过或落到受攻击格。','升变':'兵到对方底线必须变成同色后、车、象或马。','SAN':'棋谱记号：N 马、B 象、R 车、Q 后、K 王；x 表示吃，+ 将军，# 将死。'};
 function tools(host,fenRead,titleRead,contextExtra){
  const shell=n('section',null,'academy-help'),details=n('details');details.append(n('summary','棋盘辅助与术语'));const small=n('p');const term=n('select');term.setAttribute('aria-label','棋类术语');for(const t of Object.keys(terms))term.add(new Option(t,t));term.onchange=()=>small.textContent=terms[term.value];term.onchange();details.append(term,small);
  const explore=button('试走变化',()=>{const start=fenRead();const d=n('dialog',null,'academy-rehearse'),stage=n('div',null,'academy-review-board'),line=n('p'),note=n('p','临时变化，不覆盖课程。Shift + 点击起点、终点可画箭头。'),bar=n('div',null,'academy-actions');d.setAttribute('aria-label','试走课程变化');d.append(n('h2',titleRead()),stage,line,note,bar);document.body.append(d);let arrows=[],from=null;const board=new Board(stage,{fen:start,interactive:true,onMove:()=>{line.textContent=board.chess.history().join(' ');board.setArrows(arrows);}});stage.addEventListener('click',e=>{if(!e.shiftKey)return;const sq=e.target.closest('[data-sq]')?.dataset.sq;if(!sq)return;e.stopImmediatePropagation();if(from){arrows.push({from,to:sq,color:'green'});board.setArrows(arrows);from=null}else from=sq},true);
   const dismiss=()=>{if(d.open)d.close()};window.addEventListener('hashchange',dismiss);d.onclose=()=>{window.removeEventListener('hashchange',dismiss);d.remove()};
   bar.append(button('撤回一步',()=>{board.undo();board.render();line.textContent=board.chess.history().join(' ')}),button('翻转',()=>board.setOrientation(board.orientation==='white'?'black':'white')),button('清除标记',()=>{arrows=[];board.setArrows([])}),button('返回原课程',()=>d.close()));d.showModal();
  });details.append(explore,button('询问本节局面',()=>ask('关于「'+titleRead()+'」，请只解释我选的术语「'+term.value+'」，结合当前局面 FEN：'+fenRead()+'。'+(contextExtra?.()||''))));shell.append(details);host.append(shell);
 }
 window.AcademyStudyBoard={tools,terms};
})();
