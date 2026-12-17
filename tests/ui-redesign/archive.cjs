/* Prior local favourites and retired/restricted routes. Disposable profile, self-authored text. */
'use strict';
const {suite,assert,delay}=require('./suite.cjs');
suite('archive',async({s,p,pass,capture,native,observe,metrics})=>{
 const btn=(name,host=p)=>host.getByRole('button',{name,exact:true}).first();
 const boot=await s.call('/api/bootstrap'),start=await p.evaluate(()=>new Chess().fen());
 const raw={id:'qa-old-1',title:'旧版资料 · 在两翼出子以前',summary:'一边出子，一边争夺中心。看看这两种回应有何不同。',fen:start,moves:[{san:'e4',comment:'第一步，控制中心。'},{san:'e5',comment:'黑方也占领中心。'}],practice:'#/openings/four',pgn:'1. e4 e5 *',draft:'试着用自己的话解释第一步。',review:{played:'e2e4',recommended:'d2d4'}};
 const scan={id:'qa-old-2',title:'旧版资料 · 识图修订',placement:start.split(' ')[0],positions:[{fen:start,moves:[{san:'Nf3'}]},{fen:start,moves:[{san:'Nc3'}]}]};
 if(native){for(const x of [raw,scan])assert.ok((await s.call('/api/learning/favorites',x)).ok)}
 else await p.evaluate(items=>localStorage.setItem('chess-coach-learning-v1',JSON.stringify(Object.fromEntries(items.map(i=>[i.id,i])))),[raw,scan]);
 const read=()=>native?s.call('/api/learning/favorites'):p.evaluate(()=>JSON.parse(localStorage.getItem('chess-coach-learning-v1')));
 const list=async index=>{
   await s.route('favorites');const old=p.getByText('旧版资料收藏',{exact:true});await old.click();
   const row=p.locator('article.learning-card').filter({hasText:index===1?raw.title:scan.title});
   await btn('打开学习',row).click();await p.locator('.learning-material').waitFor();
 };
 await list(1);
 const ex=p.locator('.learning-player').first();
 await btn('下一步',ex).click();await ex.getByText(/第一步，控制中心/).waitFor();await btn('e5',ex).click();await ex.getByText(/黑方也占领/).waitFor();
 await capture('local-text');
 await btn('重头看',ex).click();assert.ok(await btn('上一步',ex).isDisabled());
 const draft=p.getByLabel('可编辑讲解草稿');await draft.fill('中心格在 d4、e4、d5 和 e5。');await btn('保存文案').click();
 await observe('draft persisted',async()=>(await read())[raw.id].draft.includes('d5'));
 await btn('在分析棋盘打开').click();await p.locator('.analysis-board-layout').waitFor();await btn('前进').click();
 assert.deepEqual(await p.evaluate(()=>CoachBridge.snapshot().history),['e2e4']);await btn('返回打开位置').click();await draft.waitFor();assert.match(await draft.inputValue(),/d5/);
 await p.reload();await draft.waitFor();assert.match(await draft.inputValue(),/d5/);pass('旧版资料收藏真实存储、着法与注释、编辑保存、分析回跳及刷新');
 await list(2);await p.locator('#theme-toggle').click();
 const placement=p.getByLabel('棋子摆放字段');await placement.fill('8');await btn('更新摆放').click();await p.getByText(/请输入有效的 8 行/).waitFor();assert.equal((await read())[scan.id].placement,scan.placement);
 await placement.fill(scan.placement);await btn('校正方向').click();const flipped=await placement.inputValue();assert.notEqual(flipped,scan.placement);
 await btn('更新摆放').click();await observe('image saved',async()=>(await read())[scan.id].placement===flipped);
 await p.reload();await placement.waitFor();assert.equal(await placement.inputValue(),flipped);
 await capture('placement');pass('旧版截图来源、识图字段校验、方向修正和再次打开');
 await s.route('material/missing-test-id');assert.match(await p.locator('#app').innerText(),/无法打开/);
 assert.equal(boot.tutorials_published,false);await s.route('lesson/qa-unpublished');assert.match(await p.locator('#app').innerText(),/暂时下架/);
 await p.locator('#app a[href="#/library"]').click();await p.locator('.puzzle-row').first().waitFor();
 await s.route('courses/1','.course-index');await p.locator('#app a[href="#/first-game"]').first().click();await p.locator('.fg-board .board').waitFor();
 pass('失效资料、未发布课时、旧档位链接及入门课入口');
});
