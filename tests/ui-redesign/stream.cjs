/* Deliberately simulated NDJSON transport. exercising long-form rendering and timing only.
 * Runs alongside (not in place of) the local tool/persistence integration in coach.cjs. */
const {suite,assert,delay}=require('./suite.cjs');
suite('stream',async({s,p,pass,capture,observe,metrics,native})=>{
 const btn=(name,host=p)=>host.getByRole('button',{name,exact:true}).first();
 // Double guard: the renderer feeds local synthetic bytes. A real POST is forbidden.
 let attempted=0;await p.route('**/api/coach-v1/agent',r=>{attempted++;return r.abort()});
 await p.route('**/api/coach-v1/auth/start',r=>{attempted++;return r.abort()});
 await s.route('agent','.coach-full');
 const root=p.locator('.coach-sidebar'),input=p.getByLabel('教练问题',{exact:true}),thread=root.locator('.coach-thread'),answer=root.locator('.coach-msg.assistant .coach-markdown').last(),send=btn('发送',root);
 await btn('新建对话',root).click();await observe('created',()=>send.isEnabled());
 await p.locator('.coach-scope').selectOption('local');
 const text='分析这段棋谱的中心控制。';
 const auth=async status=>{await p.evaluate(st=>{window.testStatus=st;window.dispatchEvent(new Event('coach-sdk-ready'))},status);await delay(300)};
 await p.evaluate(()=>{
   const original=window.fetch.bind(window);
   window.testRequests=0;window.testStatus='verified';
   window.fetch=async(url,opt)=>{
     const path=new URL(url,location.href).pathname;
     if(path==='/api/coach-v1/auth')return Response.json({status:testStatus,region:'cn',message:'测试：'+testStatus});
     if(path!=='/api/coach-v1/agent')return original(url,opt);
     window.testRequests++;
     const fixture=new ReadableStream({start(c){window.outputStream=c}});
     return new Response(fixture,{headers:{'Content-Type':'application/x-ndjson'}});
   };
   window.emit=(packets,finish=false)=>{
     const bytes=new TextEncoder().encode(packets.map(x=>JSON.stringify(x)).join('\n')+'\n');
     // Split the first multi-byte character across transport chunks.
     const cut=bytes.findIndex(x=>x>=128)+1;
     if(cut>0)outputStream.enqueue(bytes.slice(0,cut));
     outputStream.enqueue(bytes.slice(cut));if(finish)outputStream.close();
   };
 });
 const emit=(events,finish=false)=>p.evaluate(([packets,stop])=>window.emit(packets,stop),[events,finish]);
 await auth('verified');await input.fill(text);await input.press('Shift+Enter');assert.ok((await input.inputValue()).includes('\n'));
 await input.press('Enter');await observe('transport',()=>p.evaluate(()=>window.testRequests===1));
 await input.fill('这是正在起草的追问');await input.press('Enter');assert.equal(await input.inputValue(),'这是正在起草的追问');assert.ok(await send.isDisabled());
 const header='## 先看中心\n\n**关键思路**：出子时争夺中心。\n\n| 着法 | 意图 |\n| --- | --- |\n| 1. e4 | 占据中心 |\n| 1... e5 | 对称应对 |\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5\n\n';
 await emit([{type:'diagnostic',event:{type:'tool_started',tool:'search_opening_knowledge'}},{type:'diagnostic',event:{type:'tool_completed',tool:'search_opening_knowledge'}},{type:'delta',text:header}]);
 const activity=p.locator('.coach-activity');await activity.locator('summary').click();
 await answer.locator('table').waitFor();assert.equal(await answer.locator('tbody tr').count(),2);assert.match(await activity.innerText(),/核对标准变例 · 已完成/);
 await answer.locator('.coach-preview').click();assert.equal(await p.locator('.studio-move').count(),6);
 await p.locator('.studio-move').last().click();assert.match(await p.locator('.studio-index').innerText(),/6/);
 await capture('stream-table');pass('模拟 NDJSON：分段 UTF-8、Shift+Enter、回车发送、防连发、工具状态、Markdown 表格及棋谱回放');
 const safeTest='<em>这是普通文字</em>\n\n';
 const longCN='在开局阶段，先保证王的安全，再考虑如何突破中心。'.repeat(162)+'\n\n';
 const longEN='InternationalChessAcademy'.repeat(181)+'\n\n';
 const code='\x60\x60\x60text\n'+'English-token-'.repeat(145)+'\n\x60\x60\x60\n\n';
 const paragraph='### 复盘要点\n\n- 先理解这步棋的目的。\n- 再找对方可能的应手。\n\n';
 const block=safeTest+longCN+longEN+code+paragraph.repeat(30);
 await emit([{type:'delta',text:block}]);await answer.locator('pre').waitFor();
 await observe('pinned',()=>thread.evaluate(t=>t.scrollHeight-t.scrollTop-t.clientHeight<12));
 assert.equal(await answer.locator('em').count(),0);assert.ok((await answer.innerText()).includes('<em>'));
 await thread.evaluate(el=>el.scrollTop=0);await btn('回到最新').waitFor();await delay(180);
 const more=Array.from({length:45},(_,i)=>({type:'delta',text:paragraph+i+'\n\n'}));
 await emit(more);await delay(320);
 assert.equal(await thread.evaluate(t=>t.scrollTop),0);
 metrics.size=await thread.evaluate(t=>({width:t.clientWidth,scroll:t.scrollWidth,height:t.scrollHeight}));
 assert.ok(metrics.size.height>7500);assert.ok(metrics.size.scroll<=metrics.size.width+1);
 await capture('reading-history');await answer.locator('pre').scrollIntoViewIfNeeded();await p.locator('#theme-toggle').click();await capture('wide-code');
 await btn('回到最新').click();await observe('pin again',()=>thread.evaluate(t=>t.scrollHeight-t.scrollTop-t.clientHeight<12));
 await emit([{type:'ui',command:{action:'propose_memory',kind:'preference',text:'先看对方威胁。'}}]);
 const remember=btn('确认记住');await remember.waitFor();assert.equal((await s.call('/api/coach-v1/memories')).items.length,0);
 await remember.click();await btn('已保存').waitFor();assert.equal((await s.call('/api/coach-v1/memories')).items.length,1);
 const full=header+block+more.map(x=>x.text).join('');metrics.characters=full.length;
 await emit([{type:'answer',text:full},{type:'done',model:'QA'}]);
 assert.equal(await answer.getAttribute('data-raw'),full);await capture('pinned');
 await p.evaluate(()=>window.outputStream.close());await observe('completed',()=>send.isEnabled());
 pass('长中文/无空格英文/超宽代码、向上读时不跳底、回到最新、文本安全、明确确认后写入隔离记忆');
 await input.fill('请说明这一步。');await send.click();await observe('second',()=>p.evaluate(()=>testRequests===2));
 await emit([{type:'error',error:{code:'auth_required',message:'测试：请在登录后重试。'}}],true);
 await btn('重新授权').waitFor();await capture('auth-required');await auth('authorized');await btn('恢复上次问题').click();
 assert.equal(await input.inputValue(),'请说明这一步。');assert.equal(await p.evaluate(()=>testRequests),2);assert.equal(attempted,0);
 pass('模拟授权失效与恢复原问题，不自动重试、不外发');
});
