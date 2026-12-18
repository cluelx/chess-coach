/* Opt-in. Uses existing SDK authorization in a marked fixture, synthetic prompts only. */
'use strict';
const {Run,assert,output,fs,path,temp,root}=require('./fixture.cjs');
const {execFileSync}=require('node:child_process');
const native=process.argv.includes('--native');
assert.ok(process.argv.includes('--authorized-live'),'Needs permission to call the real provider.');
const mode=native?'desktop':'source',s=new Run('agent-iteration-live-'+mode,{native});
const receipt={mode,commit:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(),cases:[]};
const log=()=>output('agent-iteration-live-'+mode,receipt);
const localSDK=process.env.ACADEMY_SDK_LOCAL;
(async()=>{
 try{
  if(native){
    const profile=path.resolve(process.env.ACADEMY_LIVE_PROFILE||path.join(temp,'live-approved-desktop'));
    const stamp=path.join(profile,'.academy-live-fixture');
    assert.equal(path.basename(profile),'live-approved-desktop');
    assert.equal(fs.readFileSync(stamp,'utf8'),'private-academy live QA\n');assert.equal(fs.realpathSync(profile),profile);
    s.profile=profile;s.db=path.join(profile,'database','chess_coach.db');
    for(const key of ['HOME','USERPROFILE','APPDATA','LOCALAPPDATA'])s.env[key]=profile;
    const prefs=path.join(profile,'data','codebuddy-preferences.json');
    if(!fs.existsSync(prefs))fs.writeFileSync(prefs,JSON.stringify({source:'local',local_path:localSDK,region:'cn'}),{flag:'wx'});
  }else{
    for(const key of ['USERPROFILE','APPDATA','LOCALAPPDATA'])s.env[key]=process.env[key];
    s.env.HOME=process.env.HOME||s.env.USERPROFILE;
    // After the owner signs in within the isolated native app, reuse that
    // account directory in place, not by extracting or copying credentials.
    if(process.env.ACADEMY_LIVE_PROFILE){
      const approved=path.resolve(process.env.ACADEMY_LIVE_PROFILE);
      assert.equal(path.basename(approved),'live-approved-desktop');
      assert.equal(fs.readFileSync(path.join(approved,'.academy-live-fixture'),'utf8'),'private-academy live QA\n');
      assert.equal(fs.realpathSync(approved),approved);
      const configuration=path.join(approved,'data','codebuddy-profile-cn');
      assert.equal(fs.realpathSync(configuration),configuration);
      s.env.CODEBUDDY_CONFIG_DIR=configuration;
      s.env.HOME=configuration;
      s.env.USERPROFILE=configuration;
      s.env.CODEBUDDY_INTERNET_ENVIRONMENT='internal';
    }
    s.env.CODEBUDDY_DISABLE_AUTO_MEMORY='1';
  }
  log();await s.launch();const p=s.page;
  const auth=await s.call('/api/coach-v1/auth');receipt.authBefore={status:auth.status,region:auth.region};log();
  await s.route('agent','.coach-full');
  const c=p.locator('.coach-full'),sender=c.getByRole('button',{name:'发送',exact:true}),input=p.getByLabel('教练问题',{exact:true});
  await c.getByRole('button',{name:'新建对话',exact:true}).click();
  await p.evaluate(()=>{
    window.actualCoach=[];
    const fetchNow=window.fetch.bind(window);
    window.fetch=async(request,init)=>{
      const response=await fetchNow(request,init);
      if(new URL(request,location.href).pathname!=='/api/coach-v1/agent')return response;
      const body=JSON.parse(init.body),record={scope:body.resource_scope,research:!!body.research_plan,
        started:performance.now(),http:response.status,deltas:0,native:0,rids:[],ended:false};
      actualCoach.push(record);if(!response.ok){record.ended=true;return response;}
      void (async()=>{
        const reader=response.clone().body.getReader(),decoder=new TextDecoder();let buffer='';
        try {
          for(;;){
            const x=await reader.read();if(x.done)break;buffer+=decoder.decode(x.value,{stream:true});
            let cut;while((cut=buffer.indexOf('\n'))>=0){
              const l=buffer.slice(0,cut);buffer=buffer.slice(cut+1);if(!l)continue;const e=JSON.parse(l);
              if(e.type==='diagnostic'&&e.event.type==='auxiliary'){
                const v=e.event;record.aux={status:v.status,model:v.actual_model,elapsedMs:v.wall_ms,tokens:v.tokens};
              }
              if(e.type==='interpretation'){record.intent=e.value.intent;}
              if(e.type==='diagnostic'&&e.event.type==='native_tool_started'&&e.event.tool==='WebSearch')record.native++;
              if(e.type==='resource')record.rids.push({kind:e.resource.kind,tier:e.resource.tier,source:e.resource.source});
              if(e.type==='delta'){record.deltas++;record.first??=Math.round(performance.now()-record.started)}
              if(e.type==='done')record.model=e.model;
              if(e.type==='error')record.error=e.error?.code||'error';
            }
          }
        }finally{record.elapsedMs=Math.round(performance.now()-record.started);record.ended=true}
      })();
      return response;
    };
  });
  async function ask(id,text,scope,expected){
    const i=receipt.cases.length;
    await c.locator('.coach-scope').selectOption(scope);
    receipt.pending=id;log();await input.fill(text);await sender.click();
    await p.waitForFunction(i=>window.actualCoach[i]?.ended,i,{timeout:150000});
    const {started,...r}=await p.evaluate(i=>window.actualCoach[i],i);
    receipt.cases.push({id,...r});delete receipt.pending;log();
    if(r.model!=='deepseek-v4.1-flash')throw Error(r.error||'real_model_not_verified');
    assert.equal(r.http,200);assert.equal(r.scope,scope);assert.equal(r.research,false);
    if(expected)assert.equal(r.intent,expected);
    console.log('PASS',mode,id,r.elapsedMs+' ms',r.aux?.status||'no-aux',r.native+' searches');
    return r;
  }
  const online=await ask('video-web','找 3 个伦敦体系国际象棋的视频，请使用联网搜索，优先真正的视频原站链接，按用途给出简短推荐理由；不要转换和建课程。','mixed','video');
  assert.ok(online.native>0,'ordinary request did not actually search the web');
  assert.ok(online.rids.some(x=>x.kind==='video'&&x.tier==='priority'),'no verified-source curated video');
  const titles=await s.call('/api/coach-v1/conversations');
  const cid=await p.evaluate(()=>sessionStorage.getItem('personal-coach-conversation'));
  receipt.shortTitle=(titles.items.find(x=>x.id===cid)?.title?.length||100)<45;
  assert.ok(receipt.shortTitle&&online.aux?.model==='deepseek-v4.1-flash');
  const local=await ask('same-chat-local','那些视频先保留。这轮只用本地资料，给我几项残局入门内容；要标明是不是历史内容，不要说是今天联网找到的。','local');
  assert.equal(local.native,0);
  const opening=await ask('opening-lesson','我想学习伦敦体系开局。请给我创建分章节开局教程草稿，至少两章，有合法可回放 SAN。不要采用、不要修改学习计划。','local','lesson');
  const works=(await s.call('/api/academy/works')).items;
  assert.ok(works.some(x=>x.value.kind==='lesson'));
  receipt.works=works.length;receipt.pass=true;log();
 }catch(e){receipt.pass=false;receipt.failedStage=receipt.pending||receipt.cases.at(-1)?.id||'startup';receipt.failure=receipt.cases.at(-1)?.error||e.name;log();
  console.error(mode,'not accepted:',receipt.failedStage,receipt.failure);process.exitCode=1;
 }finally{await s.stop()}
})();
