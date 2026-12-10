/* Explicit paid-model acceptance. Run only with user approval and an isolated server. */
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const base=process.env.COACH_TEST_URL||'http://127.0.0.1:8768',out=path.resolve('.tmp/live-coach');fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.COACH_BROWSER||'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'});
 const recommendationsOnly=process.argv.includes('--recommendations-only');
 const previous=recommendationsOnly?JSON.parse(fs.readFileSync(path.join(out,'cases.json'),'utf8')):null;
 const resume=process.argv.includes('--training-only')?JSON.parse(fs.readFileSync(path.join(out,'cases.json'),'utf8')).cases[0]:null;
 const context=await browser.newContext({viewport:{width:1600,height:1050}}),page=await context.newPage();const errors=[],cases=previous?previous.cases:resume?[resume]:[];
 if(resume)await context.addInitScript(id=>sessionStorage.setItem('personal-coach-conversation',id),resume.conversation_id);
 page.on('pageerror',e=>errors.push(e.message));
 const get=async url=>{const r=await context.request.get(base+url);assert(r.ok(),await r.text());return r.json();};
 async function ask(name,question){
  await page.getByLabel('教练问题',{exact:true}).fill(question);
  const previous=await page.locator('.coach-diagnostics pre').textContent();const start=Date.now();
  await page.locator('.coach-sidebar').getByRole('button',{name:'发送',exact:true}).click();
  await page.waitForFunction(()=>!document.querySelector('.coach-sidebar form button.btn.primary').disabled,{},{timeout:130000});
  const status=await page.locator('.coach-status').textContent(),traceText=await page.locator('.coach-diagnostics pre').textContent();
  const messages=await page.locator('.coach-msg.assistant').allTextContents();
  const record={name,elapsed_ms:Date.now()-start,status,answer:messages.at(-1),trace:traceText,context:await page.evaluate(()=>CoachBridge.snapshot()),conversation_id:await page.evaluate(()=>sessionStorage.getItem('personal-coach-conversation'))};
  cases.push(record);fs.writeFileSync(path.join(out,'cases.json'),JSON.stringify({cases,errors},null,2));
  console.log(JSON.stringify({name,elapsed_ms:record.elapsed_ms,status,tools:[...new Set([...traceText.matchAll(/"tool":\s*"([^"]+)"/g)].map(m=>m[1]))]}));
  if(!status.includes('回答完成'))throw Error(name+': '+status);
  return record;
 }
 try{
  if(recommendationsOnly){
   await page.goto(base+'/#/training');await page.getByRole('heading',{name:'任务与进度'}).waitFor();await page.locator('.coach-toggle').click();
   const rec=await ask('recommendation_answer_hygiene','请调用推荐工具推荐两道本地mateIn1练习，给出题目ID、实际解题局面的执棋方和推荐依据。不要给出答案，不要修改训练计划。');
   assert(rec.trace.includes('"tool": "recommend_puzzles"'));assert(!rec.trace.includes('"solution":'));assert(rec.trace.includes('exercise_start_after_setup_move'));
   fs.writeFileSync(path.join(out,'cases.json'),JSON.stringify({cases,errors,passed:true},null,2));
   await page.screenshot({path:path.join(out,'recommendations.png'),fullPage:true});console.log('PASS real recommendations use exercise-start FEN and omit solutions');return;
  }
  let review;
  if(resume)review={id:resume.context.review_id};
  else {const response=await context.request.post(base+'/api/review',{data:{pgn:'[Event "Live Agent acceptance"]\n[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1"]\n\n1. Kh1 Qxe1+ 2. Kh2 *',color:'white',depth:10}});assert(response.ok(),await response.text());review=await response.json();}
  await page.goto(base+'/#/review?review_id='+review.id+'&ply=1');await page.waitForSelector('.coach-pv-line');
  await page.locator('.coach-toggle').click();
  const first=resume||await ask('review_tools_and_board','请先读取当前局面，调用Stockfish分析当前局面，再查询第1半步的复盘对比。简要说明实战着与推荐着的差异并引用真实证据。最后调用受控UI工具，切换到第1半步的推荐PV，定位该PV第1半步。回答简短。');
  for(const name of ['get_current_position','analyze_position','get_review_comparison','request_ui_operation'])assert(first.trace.includes('"tool": "'+name+'"'),name+' missing');
  assert(first.trace.includes('UI 已应用'));assert.equal(first.context.line_role,'recommended_best_response');
  if(!resume){await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:path.join(out,'review.png'),fullPage:true});}
  const planBefore=await get('/api/training/plan');
  const messagesBefore=(await get('/api/coach-v1/conversations/'+first.conversation_id)).messages.length;
  if(resume)await page.waitForFunction(count=>document.querySelectorAll('.coach-msg').length>=count,messagesBefore);
  const second=await ask('multi_turn_training_proposal','继续上一轮：先用一句话回顾刚才第1半步的推荐着。然后查询我的画像、当前训练计划，推荐两道mateIn1题，并调用计划调整工具提出每天2题、3天的一步杀训练计划。不要应用计划，等待我确认。只根据工具证据，回答简短。');
  for(const name of ['get_user_profile','get_training_plan','recommend_puzzles','propose_plan_update'])assert(second.trace.includes('"tool": "'+name+'"'),name+' missing');
  assert.equal(second.conversation_id,first.conversation_id);assert.equal((await get('/api/training/plan')).revision,planBefore.revision);
  assert(await page.locator('.coach-sidebar .training-proposal').count()>0);
  const saved=await get('/api/coach-v1/conversations/'+first.conversation_id);assert.equal(saved.messages.length,messagesBefore+2);
  await page.screenshot({path:path.join(out,'training-proposal.png'),fullPage:true});
  // Cancel while the real model's bounded Stockfish tool is in flight.
  await page.getByRole('button',{name:'新建对话',exact:true}).click();
  await page.getByLabel('教练问题',{exact:true}).fill('请读取当前局面后，立刻调用analyze_position分析，再查询历史相似局面并解释。');
  const start=Date.now();await page.locator('.coach-sidebar').getByRole('button',{name:'发送',exact:true}).click();
  await page.waitForFunction(()=>{const t=document.querySelector('.coach-diagnostics pre').textContent;return t.includes('"tool": "analyze_position"')||!document.querySelector('.coach-sidebar form button.btn.primary').disabled;},{},{timeout:100000});
  const trace=await page.locator('.coach-diagnostics pre').textContent();
  if(await page.locator('.coach-sidebar').getByRole('button',{name:'停止',exact:true}).isEnabled()){
   await page.locator('.coach-sidebar').getByRole('button',{name:'停止',exact:true}).click();
   await page.waitForFunction(()=>!document.querySelector('.coach-sidebar form button.btn.primary').disabled);
  }
  const jobs=(await get('/api/coach-v1/jobs')).items.filter(j=>j.kind==='coach_agent');const latest=jobs[0];
  const cancel={name:'real_cancellation',elapsed_ms:Date.now()-start,status:latest.status,trace:latest.progress,engine_tool_observed:trace.includes('"tool": "analyze_position"')};cases.push(cancel);
  assert.equal(latest.status,'cancelled');assert(cancel.engine_tool_observed);
  assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(out,'cases.json'),JSON.stringify({cases,errors,passed:true},null,2));console.log('PASS real review tools/UI, multi-turn training proposal without writes, and real cancellation');
 }catch(e){fs.writeFileSync(path.join(out,'cases.json'),JSON.stringify({cases,errors,error:String(e),passed:false},null,2));await page.screenshot({path:path.join(out,'failure.png'),fullPage:true});throw e;}
 finally{await context.close();await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
