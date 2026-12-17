/* Opt-in remote verification of the real UI -> SDK -> DeepSeek path.
 * Only synthetic test prompts and a public-standard FEN are sent. Never dump
 * raw responses, auth headers, tokens, provider errors or app logs. */
'use strict';
const {Run,fs,path,assert,output,temp}=require('./fixture.cjs');
const {execFileSync}=require('node:child_process');
const native=process.argv.includes('--native');
assert.ok(process.argv.includes('--authorized-live'),'This test sends three real SDK requests. Requires direct approval.');
const scope=native?'desktop':'source', model='deepseek-v4.1-flash';
const s=new Run('live-'+scope,{native});
const standardProfile=path.join(temp,'live-approved-'+scope);
const profile=path.resolve(process.env.ACADEMY_LIVE_PROFILE||standardProfile);
const config=process.env.ACADEMY_SDK_LOCAL;
assert.ok(config&&path.isAbsolute(config),'Set ACADEMY_SDK_LOCAL to the official matching codebuddy_agent_sdk package folder');
s.profile=profile;
s.db=path.join(profile,native?'database/chess_coach.db':'qa.db');
const receipt={scope,model,transport:'real CodeBuddy Agent SDK; no mocks',profile:'isolated test profile',cases:[]};
const write=()=>output('live-deepseek-'+scope+(process.argv.includes('--learning-intents')?'-intents':''),receipt);

function prepare(){
 const stamp=path.join(profile,'.academy-live-fixture');
 if(profile!==standardProfile){
  assert.equal(path.basename(profile),'live-approved-'+scope);
  assert.equal(fs.readFileSync(stamp,'utf8'),'private-academy live QA\n');
 }
 fs.mkdirSync(profile,{recursive:true});
 if(!fs.existsSync(stamp)){
  assert.deepEqual(fs.readdirSync(profile),[],'Refuse to use a preexisting unmarked profile');
  fs.writeFileSync(stamp,'private-academy live QA\n',{flag:'wx'});
 }
 assert.equal(fs.realpathSync(profile),profile,'Refuse a redirected profile');
 fs.mkdirSync(path.join(profile,'data'),{recursive:true});
 for(const name of ['HOME','USERPROFILE','APPDATA','LOCALAPPDATA'])s.env[name]=profile;
 if(native){
  const prefs=path.join(profile,'data','codebuddy-preferences.json');
  if(!fs.existsSync(prefs))fs.writeFileSync(prefs,JSON.stringify({source:'local',local_path:config,region:'cn'}),{flag:'wx'});
 }else{
  if(process.argv.includes('--source-existing-login')){
   // Explicitly approved use of the project's normal SDK account is separate
   // from the application database; keep APPDATA and HOME only for the SDK.
   for(const k of ['USERPROFILE','APPDATA','LOCALAPPDATA']){
    assert.ok(path.isAbsolute(process.env[k]||''),'Windows account location not available: '+k);
    s.env[k]=process.env[k];
   }
   s.env.HOME=process.env.HOME||s.env.USERPROFILE;
   receipt.authorization='ordinary source SDK login lookup; no credentials copied';
  }else{
   s.env.CODEBUDDY_CONFIG_DIR=path.join(profile,'codebuddy-cn');
   s.env.CODEBUDDY_INTERNET_ENVIRONMENT='internal';
   fs.mkdirSync(s.env.CODEBUDDY_CONFIG_DIR,{recursive:true});
  }
  s.env.CODEBUDDY_DISABLE_AUTO_MEMORY='1';
 }
 receipt.commit=execFileSync('git',['rev-parse','HEAD'],{cwd:require('./fixture.cjs').root,encoding:'utf8',windowsHide:true}).trim();
 write();
}

async function test(){
 prepare();
 await s.launch();
 const auth=await s.call('/api/coach-v1/auth');
 receipt.authBefore={status:auth.status,region:auth.region};
 if(native){
  const info=await s.call('/api/desktop/info'), sdk=await s.call('/api/desktop/codebuddy/status');
  receipt.packVersion=info.version;receipt.sdk={ready:sdk.ready,source:sdk.source,version:sdk.version,region:sdk.region};
  assert.ok(sdk.ready,'verified CodeBuddy SDK is not available');
  assert.equal(sdk.region,'cn');
 }else{
  receipt.sdk={version:execFileSync(s.env.ACADEMY_PYTHON,['-B','-c','import codebuddy_agent_sdk as sdk; print(sdk.__version__)'],{env:s.env,encoding:'utf8',windowsHide:true}).trim(),region:'cn'};
 }
 write();
 const p=s.page;
 await s.route('agent','.coach-full');
 const coach=p.locator('.coach-sidebar'), button=(label,host=coach)=>host.getByRole('button',{name:label,exact:true}).first();
 const input=p.getByLabel('教练问题',{exact:true});
 await button('新建对话').click();
 await coach.locator('.coach-scope').selectOption('local');
 await p.evaluate(()=>{
  // Observe a clone only; body, fetch options and response are passed through.
  const nativeFetch=window.fetch.bind(window);
  window.academyLive=[];
  window.fetch=async(request,init)=>{
   const url=new URL(typeof request==='string'||request instanceof URL?request:request.url,location.href);
   if(url.origin!==location.origin||url.pathname!=='/api/coach-v1/agent')return nativeFetch(request,init);
   const t=performance.now(),body=JSON.parse(init.body);
   const row={requestedScope:body.resource_scope,fen:body.context?.fen||null,conversation:body.conversation_id||null,
    deltas:0,chunks:0,firstDelta:null,elapsedMs:null,finished:false};
   window.academyLive.push(row);
   const response=await nativeFetch(request,init);
   row.http=response.status;
   row.contentType=response.headers.get('Content-Type');
   if(!response.ok){row.finished=true;return response}
   void (async()=>{
    const reader=response.clone().body.getReader(),decoder=new TextDecoder();
    let buffer='';
    try{
     while(true){
      const {value,done}=await reader.read();
      if(done)break;
      row.chunks++;
      buffer+=decoder.decode(value,{stream:true});
      let i;
      while((i=buffer.indexOf('\n'))!==-1){
       const line=buffer.slice(0,i);buffer=buffer.slice(i+1);if(!line)continue;
       const e=JSON.parse(line),at=Math.round(performance.now()-t);
       if(e.type==='run')row.conversation=e.conversation_id;
       if(e.type==='delta'){row.deltas++;row.firstDelta??=at}
       if(e.type==='done'){row.model=e.model;row.elapsedMs=at;row.terminal='done'}
       if(e.type==='error'){row.errorCode=e.error?.code||'unknown';row.elapsedMs=at;row.terminal='error'}
       if(e.type==='event'&&e.event?.type==='sdk_usage'){
         row.sdkUsageReported=true;
         const usage=e.event.usage;
         row.tokenCounts=Object.fromEntries(Object.entries(usage||{}).filter(([k,v])=>/^(input_tokens|output_tokens|cache_read_input_tokens|cache_creation_input_tokens)$/.test(k)&&Number.isInteger(v)));
       }
      }
     }
    }catch(_){row.streamFailed=true}
    finally{row.finished=true}
   })();
   return response;
  };
 });
 let number=0,conversation;
 async function ask(id,message,{answer,fen}={}){
  receipt.pending=id;write();const index=number++;
  await input.fill(message);
  await button('发送').click();
  await p.waitForFunction(i=>window.academyLive[i]?.finished,index,{timeout:150000});
  const seen=await p.evaluate(i=>window.academyLive[i],index);
  const {conversation:cid,fen:actualFen,...measurements}=seen;
  const test={id,...measurements,sameConversation:!conversation||cid===conversation,contextReached:fen?actualFen===fen:null,passed:false};
  receipt.cases.push(test);write();
  assert.equal(seen.http,200,'agent request HTTP '+seen.http);
  assert.equal(seen.terminal,'done','model ended: '+seen.errorCode);
  assert.match(seen.contentType,/application\/x-ndjson/);
  assert.equal(seen.model,model);
  assert.equal(seen.requestedScope,'local');
  assert.ok(test.sameConversation,'follow-up lost the application conversation');
  assert.ok(!fen||test.contextReached,'FEN from the analysis board did not reach the Agent');
  assert.ok(!seen.streamFailed);
  if(id==='first')assert.ok(seen.deltas>0&&seen.firstDelta<seen.elapsedMs,'no progressive text before completion');
  conversation??=cid;assert.ok(conversation);
  const history=await s.call('/api/coach-v1/conversations/'+conversation);
  const saved=history.messages.filter(x=>x.role==='assistant').at(-1);
  const job=history.jobs.filter(x=>x.kind==='coach_agent'&&x.status==='completed').at(-1);
  const payload=typeof job?.result==='string'?JSON.parse(job.result):job?.result;
  assert.equal(payload?.model,model);
  assert.ok(saved&&payload?.answer_status==='complete');
  assert.ok(answer.test(saved.content),'answer did not prove the expected synthetic context');
  const answerCard=coach.locator('.coach-msg.assistant .coach-markdown').last();
  await answerCard.waitFor();
  assert.ok((await answerCard.innerText()).trim().length>0);
  delete receipt.pending;test.passed=true;test.answerChars=saved.content.length;write();
  console.log(scope,id,'PASS',seen.elapsedMs+' ms,',seen.deltas,'deltas');
 }
 await ask('first','这是新会话。请只答测试代号：象轮七。',{answer:/象轮七/});
 await ask('follow-up','请先原样复述我上一轮指定的测试代号，再用一句话回答马能否越过其他棋子。',{answer:/象轮七[\s\S]*(越|跳|跨)/});
 await s.route('analysis','.analysis-board-page');
 const fen='7k/8/5KQ1/8/8/8/8/8 w - - 0 1';
 await p.getByLabel('来源类型',{exact:true}).selectOption('fen');
 await p.getByLabel('FEN 局面',{exact:true}).fill(fen);
 await button('打开',p.locator('.analysis-form')).click();
 await p.locator('.analysis-board-layout').waitFor();
 if(!await coach.isVisible())await p.locator('.coach-toggle').click();
 await coach.locator('.coach-scope').selectOption('local');
 await ask('board-context','根据这个分析棋盘，白方一步将死。只给 SAN 和记号，再说是哪种棋子走的。',{fen,answer:/Qg7\s*#/i});
 if(process.argv.includes('--learning-intents')){
  await s.route('agent','.coach-full');await coach.locator('.coach-scope').selectOption('local');
  await ask('mixed-plan','我是刚入门的新手，每天有25分钟。为我制定两天混合学习计划。两天内共安排四项不同材料：入门课的将军章节、固定战术题、意大利开局视频、示范棋谱。请保存为可执行草稿，不要采用。',{answer:/计划|草稿/});
  const orig=await s.call('/api/academy/plans');const draft=orig.draft;assert.ok(draft&&draft.tasks.length>=4);const mix=[...new Set(draft.tasks.map(t=>t.material.kind))];assert.ok(mix.includes('video')&&mix.includes('puzzle')&&mix.includes('course')&&mix.includes('game'));assert.notEqual(orig.active?.id,draft.id);
  for(const t of draft.tasks){const r=await s.call('/api/academy/plans/'+draft.id+'/tasks/'+t.id);assert.ok(r.ready)}
  receipt.plan={days:[...new Set(draft.tasks.map(t=>t.day))],kinds:mix,adopted:false,materialRoutesResolved:true};write();
  await ask('explain-day','这个计划第二天为什么这样排？用两句话解释，不要重新生成计划。',{answer:/第.?二天|第二日|复习|巩固|实战|视频|棋谱/});
  assert.equal((await s.call('/api/academy/plans')).revision,orig.revision);
  await ask('adjust','调整计划：只将第二天移到第三天，原任务和其他安排都不要改。请给全计划的新草稿供我比较。',{answer:/计划|草稿|第三天/});
  const next=(await s.call('/api/academy/plans')).draft;assert.notEqual(next?.id,draft.id);assert.ok(!next.tasks.some(t=>t.day===2));const kept=draft.tasks.filter(t=>t.day===1);assert.ok(kept.length&&kept.every(t=>next.tasks.some(x=>x.id===t.id&&x.day===1&&x.key===t.key)));receipt.plan.retainedFirstDay=kept.length;write();
  const oldWorks=(await s.call('/api/academy/works')).items.length;
  await ask('video-links','找两个伦敦体系视频。我只想看真实原站链接，请不要转换视频。',{answer:/bilibili\.com\/video\/BV/i});
  assert.equal((await s.call('/api/academy/works')).items.length,oldWorks);
  await ask('opening-tutorial','我想学伦敦体系，请为我创建分章节开局教程草稿，含从标准初始局面开始的一条合法主线，不要修改学习计划。',{answer:/伦敦|教程/});
  const works=(await s.call('/api/academy/works')).items;assert.ok(works.length>oldWorks);const w=await s.call('/api/academy/works/'+works[0].ref);
  assert.ok(w.doc.parts.length>=2&&w.doc.parts.some(x=>x.san)&&w.index.active===0);receipt.work={sections:w.doc.parts.length,validatedSAN:true,adopted:false};write();
 }
 const status=await s.call('/api/coach-v1/auth');
 assert.equal(status.status,'verified');
 receipt.authAfter=status.status;receipt.pass=true;write();
}
(async()=>{
 try{await test()}
 catch(e){
   // Only selected safe diagnostics. Strings from the provider are never copied.
   receipt.pass=false;
   receipt.failureType=e.name;
   receipt.failedStage=receipt.pending||receipt.cases.at(-1)?.id||'setup-or-authorization';
   write();
   console.error(scope,'live verification incomplete:',receipt.failedStage,receipt.cases.at(-1)?.errorCode||receipt.failureType);
   process.exitCode=1;
 }finally{await s.stop()}
})();
