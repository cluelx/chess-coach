/* Real puzzle visibility, branched analysis, two-line review and local Decode. No SDK. */
'use strict';
const {suite,assert,delay}=require('./suite.cjs');
suite('trees',async({s,p,pass,capture,metrics,observe,native})=>{
 p.on('dialog',d=>d.accept());
 if(native)await s.electron.evaluate(({dialog})=>{dialog.showMessageBoxSync=()=>0});
 const btn=(name,host=p)=>host.getByRole('button',{name,exact:true}).first(),field=name=>p.getByLabel(name,{exact:true}).first();
 const snap=()=>p.evaluate(()=>{const c=CoachBridge.snapshot();return {fen:c.fen,history:c.history,ply:c.ply,line:c.line_role,id:c.review_id}});
 const load=async(type,text)=>{
   const form=p.locator('.analysis-form');if(!await form.isVisible())await btn('加载其他棋谱').click();
   await field('来源类型').selectOption(type);await field(type==='puzzle'?'本地题目 ID':'PGN 棋谱或棋谱树').fill(String(text));
   const wait=p.waitForResponse(x=>x.url().endsWith('/api/analysis-board/session'));
   await btn('打开',form).click();const r=await wait;assert.ok(r.ok(),(await r.text()).slice(0,80));
   const obj=await r.json();await observe('input loaded',async()=>await form.isHidden());return obj;
 };
 await s.route('analysis','.analysis-form');
 const puzzle=(await s.call('/api/practice?count=1')).puzzles[0],hidden=await load('puzzle',puzzle.id);
 assert.equal(hidden.source.solution_visibility,'hidden');assert.ok(!hidden.solution);assert.equal(Object.keys(hidden.nodes).length,1);
 await p.getByText(/未揭示：/).waitFor();assert.equal((await snap()).fen,hidden.source.fen);await capture('hidden');
 const show=p.waitForResponse(x=>x.url().endsWith('/api/analysis-board/reveal'));await btn('查看解法并分析').click();const shown=await (await show).json();
 assert.equal(shown.source.solution_visibility,'revealed');assert.ok(shown.solution.length);
 await p.getByText(/已由用户明确揭示/).waitFor();await btn('前进').click();assert.deepEqual((await snap()).history,[shown.solution[0]]);await capture('revealed');
 pass('真实种子库题目：会话初始不含解答、明确确认后才可前进');
 const data=await p.evaluate(()=>{
   const nodes={r:{fen:new Chess().fen(),children:[]}};
   function grow(id,chess,depth){
     if(depth===0)return;
     const next=chess.moves().filter(m=>!/[+#]/.test(m));let k=0;
     for(const move of next.slice(-3)){
       const child='n'+id+(++k),c=new Chess(chess.fen());c.move(move);nodes[id].children.push(child);nodes[child]={san:move,children:[]};grow(child,c,depth-1);
     }
   }
   grow('r',new Chess(),5);
   return {root_id:'r',nodes};
 });
 const branched=await load('tree',JSON.stringify(data));
 const n=Object.keys(data.nodes).length;metrics.nodes=n;assert.equal(n,364);
 const a=p.locator('.variation-tree-node');await observe('all nodes',async()=>(await a.count())===n);
 await a.last().click();const leaf=await snap();assert.equal(leaf.history.length,5);
 await p.keyboard.press('ArrowLeft');assert.equal((await snap()).history.length,4);
 await p.keyboard.press('ArrowRight');assert.equal((await snap()).history.length,5);
 await p.locator('#theme-toggle').click();await capture('branches');
 await btn('Decode 当前变化').click();await p.getByText('Decode 完成',{exact:true}).first().waitFor({timeout:90000});
 await p.getByText(/已保存 6 个局面/).first().waitFor();await p.getByText('概念及变化',{exact:true}).click();
 assert.match(await p.locator('.analysis-board-page details[open] pre').last().innerText(),/concepts/);
 await capture('branch-concepts');pass('364 节点多分支棋谱树、首尾与键盘、当前 6 局面 Decode 明细');
 const game=await s.call('/api/review',{pgn:'[Event "Integration fixture"]\n[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1"]\n\n1. Kh1 Qxe1+ 2. Kh2 *',color:'white',depth:10});
 assert.ok(game.engine.used);await s.route('review?review_id='+game.id+'&ply=1','.rv-workbench');
 await observe('first turn',async()=>(await snap()).id===game.id);
 const before=await snap(),modal=p.locator('dialog.var-overlay[open]'),opener=btn('查看完整变化');
 await opener.click();await modal.waitFor();assert.ok(await modal.evaluate(n=>n.matches(':modal')&&n.contains(document.activeElement)));
 await p.keyboard.press('ArrowLeft');assert.match(await modal.locator('.pos').innerText(),/^0 \//);
 await p.keyboard.press('ArrowRight');assert.match(await modal.locator('.pos').innerText(),/^1 \//);
 assert.deepEqual(await snap(),before);
 await btn('第一步',modal).click();await btn('自动',modal).click();await observe('autoplay',async()=>parseInt(await modal.locator('.pos').innerText())>=1);
 await btn('最后一步',modal).click();assert.ok(await btn('下一步',modal).isDisabled());await capture('variation');
 await p.keyboard.press('Escape');assert.ok(await modal.isHidden());assert.ok(await opener.evaluate(n=>document.activeElement===n));assert.deepEqual(await snap(),before);
 pass('完整变化弹窗：焦点、首尾、方向键不串主线、自动回放、禁用、Esc 返回原按钮');
 const wait=p.waitForResponse(x=>x.url().endsWith('/api/analysis/explain-move'),{timeout:100000});
 await btn('Decode 这个转折点').click();const r=await wait;assert.ok(r.ok(),(await r.text()).slice(0,90));
 const pv=p.locator('.coach-pv-line');await pv.first().waitFor({timeout:30000});assert.equal(await pv.count(),2);
 await btn('下一步',pv.nth(1)).click();const after=await snap();
 assert.notEqual(before.fen,after.fen);assert.equal(after.line,'recommended_best_response');await capture('two-lines');
 await p.keyboard.press('ArrowRight');assert.equal((await snap()).line,null);
 await s.route('analysis','.analysis-board-page');await s.route('review?review_id='+game.id+'&ply=1','.rv-workbench');
 await pv.first().waitFor({timeout:30000});assert.equal(await pv.count(),2);
 const key=p.locator('.coach-pv-key-nodes .coach-key-node');metrics.keyNodes=await key.count();assert.ok(metrics.keyNodes>=1);
 await key.first().click();assert.ok((await snap()).line);await capture('key-node');
 pass('显式 Decode，两条主变化、推荐线联动主盘、键盘回主线、重进已缓存证据与关键节点');
});
