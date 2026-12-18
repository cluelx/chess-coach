/* Opt-in. Uses existing SDK authorization in a marked fixture, synthetic prompts only. */
'use strict';
const {Run,assert,output,fs,path,temp,root}=require('./fixture.cjs');
const {execFileSync}=require('node:child_process');
const native=process.argv.includes('--native');
assert.ok(process.argv.includes('--authorized-live'),'Needs permission to call the real provider.');
const scenario=process.argv.find(a=>a.startsWith('--journey='))?.slice(10),round=process.argv.find(a=>a.startsWith('--round='))?.slice(8)||'1';
assert.ok(['opening','plan','video','basic','london','position'].includes(scenario)&&['1','2'].includes(round));
const attempt=(process.argv.find(a=>a.startsWith('--attempt='))||'').slice(10);assert.ok(!attempt||/^[a-z0-9-]{1,24}$/.test(attempt));
const mode=native?'desktop':'source',label='repair-'+mode+'-'+scenario+'-'+round+(attempt?'-'+attempt:''),s=new Run(label,{native});
const receipt={mode,commit:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(),cases:[]};
const log=()=>output(label,receipt);
const localSDK=process.env.ACADEMY_SDK_LOCAL;
(async()=>{
 try{
  if(native){
    const profile=path.resolve(process.env.ACADEMY_LIVE_PROFILE||path.join(temp,'live-approved-desktop'));
    const stamp=path.join(profile,'.academy-live-fixture');
    assert.equal(path.basename(profile),'live-approved-desktop');
    assert.equal(fs.readFileSync(stamp,'utf8'),'private-academy live QA\n');assert.equal(fs.realpathSync(profile),profile);
    // The model account is shared, not learning records. Each execution keeps
    // its own truly new native DB. Do not read/copy/export credential bytes.
    const data=path.join(s.profile,'data'),auth=path.join(profile,'data','codebuddy-profile-cn');
    assert.ok(fs.existsSync(auth)&&fs.realpathSync(auth)===auth);
    const privateLink=path.join(data,'codebuddy-profile-cn');
    assert.ok(!fs.existsSync(privateLink)&&path.dirname(privateLink)===data);
    fs.symlinkSync(auth,privateLink,'junction');s.testAuthLink={privateLink,auth};
    const prefs=JSON.parse(fs.readFileSync(path.join(profile,'data','codebuddy-preferences.json'),'utf8'));
    assert.equal(prefs.region,'cn');assert.equal(prefs.source,'local');
    assert.ok(typeof prefs.local_path==='string'&&path.isAbsolute(prefs.local_path)&&fs.existsSync(prefs.local_path));
    fs.writeFileSync(path.join(data,'codebuddy-preferences.json'),JSON.stringify({source:'local',region:'cn',local_path:prefs.local_path}),{flag:'wx'});
    receipt.freshNativeProfile=true;
  }else{
    assert.ok(process.env.ACADEMY_LIVE_PROFILE,'a marked isolated authentication profile is required');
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
  const c=p.locator('.coach-sidebar'),sender=c.getByRole('button',{name:'发送',exact:true}),input=p.getByLabel('教练问题',{exact:true});
  await c.getByRole('button',{name:'新建对话',exact:true}).click();
  await p.evaluate(()=>{
    window.actualCoach=[];
    const publicResourceUrl=raw=>{try{const u=new URL(raw);if(!['http:','https:'].includes(u.protocol)||u.username||u.password)return '';const part=u.searchParams.get('p');u.search='';u.hash='';if(['www.bilibili.com','bilibili.com','m.bilibili.com'].includes(u.hostname)&&/^[1-9][0-9]{0,4}$/.test(part||''))u.searchParams.set('p',part);return u.href}catch{return ''}};
    const fetchNow=window.fetch.bind(window);
    window.fetch=async(request,init)=>{
      const response=await fetchNow(request,init);
      if(new URL(request,location.href).pathname!=='/api/coach-v1/agent')return response;
      const body=JSON.parse(init.body),record={scope:body.resource_scope,research:!!body.research_plan,
        fen:body.context?.fen||null,started:performance.now(),http:response.status,deltas:0,native:0,rids:[],ended:false};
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
              if(e.type==='diagnostic'&&['tool_started','tool_failed','draft_replay','curation_finalizer','teaching_finalizer','plan_finalizer','auxiliary_title','error'].includes(e.event.type)){
                (record.trace??=[]).push({stage:e.event.type,name:e.event.tool,status:e.event.status,reason:(e.event.reason||e.event.error?.message||'').slice(0,260),elapsed:e.event.wall_ms});
              }
              if(e.type==='answer')record.answer=e.text?.slice(0,2200);
              if(e.type==='delta')record.stream=((record.stream||'')+(e.text||e.delta||'')).slice(0,2400);
              if(e.type==='ui')(record.artifacts??=[]).push({action:e.command?.action,ref:e.command?.ref,title:e.command?.title,version:e.command?.version});
              if(e.type==='diagnostic'&&e.event.type==='native_tool_started'&&e.event.tool==='WebSearch')record.native++;
              if(e.type==='resource'){record.rids=record.rids.filter(r=>r.id!==e.resource.id);record.rids.push({id:e.resource.id,kind:e.resource.kind,tier:e.resource.tier,title:e.resource.title,reason:e.resource.reason,topic:e.resource.topic,url:publicResourceUrl(e.resource.url||''),rank:e.resource.recommendation_number,source:e.resource.source});}
              if(e.type==='delta'){record.deltas++;record.first??=Math.round(performance.now()-record.started)}
              if(e.type==='done'){record.model=e.model;record.elapsedMs=Math.round(performance.now()-record.started);record.ended=true;}
              if(e.type==='error'){record.error=e.error?.code||'error';record.elapsedMs=Math.round(performance.now()-record.started);record.ended=true;}
            }
          }
        }finally{record.elapsedMs=Math.round(performance.now()-record.started);record.ended=true}
      })();
      return response;
    };
  });
  async function ask(id,text,scope,expected,confirmSteps=''){
    const i=receipt.cases.length;
    await c.locator('.coach-scope').selectOption(scope);
    receipt.pending=id;log();await input.fill(text);const readyStart=Date.now();await sender.click({timeout:20000});
    const sendReadyMs=Date.now()-readyStart;
    if(confirmSteps){
      const dlg=p.getByRole('dialog');await dlg.waitFor();
      await dlg.getByLabel('修改执行步骤').fill(confirmSteps);
      assert.equal(await p.evaluate(()=>actualCoach.length),i,'real request started before research confirmation');
      await dlg.getByRole('button',{name:'确认并开始',exact:true}).click();
    }
    // Confirmed research has a 360 s application budget; let the UI report its own terminal result.
    await p.waitForFunction(i=>window.actualCoach[i]?.ended,i,{timeout:confirmSteps?400000:235000});
    const {started,...r}=await p.evaluate(i=>window.actualCoach[i],i);
    receipt.cases.push({id,sendReadyMs,...r});delete receipt.pending;log();
    if(r.model!=='deepseek-v4.1-flash')throw Error(r.error||'real_model_not_verified');
    assert.equal(r.http,200);assert.equal(r.scope,scope);assert.equal(r.research,!!confirmSteps);
    if(expected)assert.equal(r.intent,expected);
    console.log('PASS',mode,id,r.elapsedMs+' ms',r.aux?.status||'no-aux',r.native+' searches');
    return r;
  }
  const agent=async()=>{await s.route('agent','.coach-full');};
  const newChat=async()=>{await c.getByRole('button',{name:'新建对话',exact:true}).click();};
  const checked=async(name)=>{await s.capture(path.join(s.folder,name+'.png'));};
  if(['opening','basic','london'].includes(scenario)){
    const topic={opening:'斯堪的纳维亚防御',basic:'如何识别对方没有保护的棋子',london:'伦敦体系'}[scenario];
    const msg=round==='1'?'我想学习'+topic+'，请教我。':'我希望有一堂适合初学者的'+topic+'课。最好能边看棋盘边做个小练习。';
    const out=await ask('lesson',msg,'local','lesson');const work=out.artifacts?.find(x=>x.action==='propose_work');assert.ok(work?.ref,'no actual teaching draft');
    await c.getByRole('link',{name:/打开教练成果/}).last().click();
    const course=(await s.call('/api/academy/works/'+work.ref)).doc;receipt.sections=[];
    for(const [i,part] of course.parts.entries()){
      const box=p.locator('#chapter-'+part.id);await box.scrollIntoViewIfNeeded();const text=await box.innerText();
      assert.ok(part.objective&&part.activity&&part.check&&text.includes(part.objective)&&text.includes(part.activity));
      if(i===0){await box.evaluate(el=>el.scrollIntoView({block:'start'}));await checked('lesson-overview');}
      await box.getByText('展开核对答案',{exact:true}).click();
      if(part.san){const next=box.getByRole('button',{name:'后一步',exact:true});for(const _ of part.san.split(/\s+/).filter(Boolean))await next.click();}
      receipt.sections.push({title:part.title,objective:part.objective,explanation:part.text,example:part.example,san:part.san,fen:part.fen,activity:part.activity,check:part.check});log();await checked('section-'+(i+1));
    }
    await agent();await c.getByRole('button',{name:'收藏课程',exact:true}).last().click();
    await c.getByRole('link',{name:'查看收藏课程',exact:true}).last().waitFor();
    await c.getByRole('button',{name:/^(加入学习计划|创建学习安排并加入)$/}).last().click();
    await c.getByRole('link',{name:/查看计划位置/}).last().waitFor();await checked('saved-and-scheduled');
    await s.route('home','.home-direction');await agent();await c.getByRole('link',{name:'查看收藏课程',exact:true}).last().waitFor();receipt.favoriteSurvivesNavigation=true;
    receipt.pedagogy='Await independent review of recorded chapters';
  }else if(scenario==='plan'){
    await s.route('home','.home-direction');
    const level=p.getByLabel('当前水平',{exact:true});
    // The new-learner panel is loaded after the home shell, while an existing
    // learner gets an edit button. Wait for an actual control before opening it.
    await p.waitForFunction(()=>document.querySelector('.home-direction-box [aria-label="当前水平"]')||
      [...document.querySelectorAll('.home-direction-box button')].some(b=>b.textContent==='设置学习需求'));
    const box=p.locator('.home-direction-box');
    if(!await box.evaluate(n=>n.open))await box.locator('summary').click();
    if(!await level.isVisible())await box.getByRole('button',{name:'设置学习需求'}).click();
    await level.waitFor();
    await level.selectOption('从零开始');await p.getByLabel('学习目标',{exact:true}).fill('一星期练习辨认威胁');
    await p.getByLabel('每天可投入分钟数').fill('20');await p.getByRole('button',{name:'保存学习档案'}).click();
    await p.getByRole('button',{name:'请教练为我制定计划'}).click();
    await p.waitForFunction(()=>document.body.dataset.route==='agent');
    assert.ok((await input.inputValue()).includes('20'),'invitation loses saved minutes');receipt.invitedFromSavedProfile=true;
    const msg=round==='1'?'我是刚入门的棋手，每天可以花20分钟。请给我排一个七天学习计划，从识别威胁开始，需要可操作的任务。':'我想每晚花二十分钟，用一星期把基础打牢。能不能把看课、练题和下一盘棋搭配起来，给我一份能直接用的安排？';
    const out=await ask('first-plan',msg,'local','plan');const ref=out.artifacts?.find(x=>x.action==='propose_curriculum')?.ref;assert.ok(ref,'no executable draft');
    const draft=await s.call('/api/academy/plans/'+ref);receipt.plan=draft.tasks.map(t=>({day:t.day,minutes:t.minutes,title:t.material.title,key:t.key,goal:t.goal,difficulty:t.material.rating??null}));
    for(const t of receipt.plan.filter(t=>t.key.startsWith('puzzle:')))assert.ok(Number.isInteger(t.difficulty)&&t.difficulty<=800,'first-week learner must get accessible puzzles, not arbitrary IDs');
    assert.equal(new Set(draft.tasks.map(t=>t.day)).size,7);assert.ok(draft.tasks.every(t=>t.material?.route&&t.goal));
    await c.getByRole('button',{name:'采用整份学习计划',exact:true}).last().click();await c.getByRole('link',{name:'查看已采用的学习计划',exact:true}).last().waitFor();await checked('adopted');
    const active=(await s.call('/api/academy/plans')).active;assert.ok(active?.tasks?.length);
    await s.route('home','.home-direction');const onward=p.getByRole('button',{name:/^继续：/}).first();await onward.waitFor();
    const firstTask=active.tasks.filter(t=>t.day===1)[0];assert.ok(firstTask);
    await onward.click();await p.waitForFunction(()=>document.body.dataset.route!=='home'||document.querySelector('.desk-progress a[target=_blank]'));
    receipt.openedTodayFromHome={material:firstTask.material.title,route:await p.evaluate(()=>location.hash)};
    await agent();
    const q=await ask('revise-day-two','第二天只有十分钟，帮我只调整第二天，别重做其他六天。','local','plan');const revision=q.artifacts?.find(x=>x.action==='propose_curriculum');assert.ok(revision,'no revision');
    const changed=(await s.call('/api/academy/plans/'+revision.ref)).tasks;
    const fingerprint=rows=>rows.filter(t=>t.day!==2).sort((a,b)=>a.id.localeCompare(b.id)).map(t=>[t.id,t.key,t.day,t.minutes,t.goal]);
    assert.deepEqual(fingerprint(draft.tasks),fingerprint(changed),'unrequested changes outside day two');
    assert.equal(changed.filter(t=>t.day===2).reduce((total,t)=>total+t.minutes,0),10);
    const previous=c.getByRole('link',{name:'查看已采用的学习计划',exact:true}).first();await previous.waitFor();
    assert.ok((await previous.getAttribute('href')).includes(active.id),'adoption receipt lost when history is re-opened');
    await c.getByRole('button',{name:'采用整份学习计划',exact:true}).last().click();
    await p.waitForFunction(()=>document.querySelectorAll('.coach-full button[data-accepted="1"]').length>=2);
    const revisionActive=(await s.call('/api/academy/plans')).active;assert.deepEqual(fingerprint(active.tasks),fingerprint(revisionActive.tasks));
    assert.equal(revisionActive.tasks.filter(t=>t.day===2).reduce((total,t)=>total+t.minutes,0),10);
    receipt.revisionAdopted=true;receipt.historicalAdoptionPreserved=true;receipt.unrequestedDaysUnchanged=true;
  }else if(scenario==='video'){
    const out=await ask('ordinary-web','帮我找些适合入门的伦敦体系视频，用途和推荐理由标清楚。','mixed','video');
    const picks=out.rids.filter(x=>x.kind==='video'&&x.tier==='priority');assert.ok(out.native>0&&picks.length>=3&&picks.length<=10&&picks.every(x=>x.url&&x.reason&&x.topic));
    const ord=picks.slice().sort((a,b)=>a.rank-b.rank);
    assert.deepEqual(ord.map(x=>x.rank),ord.map((_,i)=>i+1));
    for(const [i,row] of ord.entries()){
      const marker=(i+1)+'. ['+row.title.replace(/\[/g,'〔').replace(/\]/g,'〕')+']';
      assert.ok(out.answer.includes(marker),'chat ranking must agree with the numbered resource cards');
      const actual=p.locator('[data-row-id="'+row.id+'"][data-recommendation-number="'+(i+1)+'"]').last();await actual.waitFor();
    }
    // Capture the real visible recommendation cards, not the conversation's autoscrolled footer.
    await c.locator('[data-row-id="'+ord[0].id+'"]').last().evaluate(el=>el.scrollIntoView({block:'center'}));
    await checked('shortlist');
    const swap=await ask('keep-second','第二个不错，其他换一批。','mixed');const after=swap.rids.filter(x=>x.tier==='priority');assert.ok(after.some(x=>x.id===picks[1].id));assert.ok(after.some(x=>!picks.some(y=>y.id===x.id)),'no genuinely new replacement');assert.ok(!after.some(x=>picks.filter((_,i)=>i!==1).some(y=>x.id===y.id)),'repeated removed IDs');
    const more=await ask('more','在已有的之外再找几部，避免重复。','mixed');const local=await ask('local-only','现在仅用本地资料介绍基础残局，不要联网。','local');assert.equal(local.native,0);assert.ok((local.answer||'').includes('将死')&&/逼和|逼成和棋|无子可动|无合法(?:着法|走法).{0,12}和棋/.test(local.answer||''),'actual local lesson evidence must reach the user, not an empty budget warning');
    assert.ok(local.rids.some(x=>x.tier==='priority'&&x.kind==='tutorial'),'missing actionable local reading');const localCard=c.locator('[data-row-id="'+local.rids.find(x=>x.tier==='priority'&&x.kind==='tutorial').id+'"]').last();await localCard.waitFor();if(!await localCard.evaluate(e=>e.open))await localCard.locator(':scope > summary').click();
    const readLink=localCard.getByRole('link',{name:'打开交互教程'});await readLink.waitFor();const destination=await readLink.getAttribute('href');assert.match(destination,/#\/first-game\?section=(9|10|13)$/);await readLink.click();
    await p.waitForURL(destination);await p.locator('.fg-identity').waitFor();await checked('local-reading');receipt.openedLocalReading=new URL(destination).hash;
    const seen=new Set([...picks,...after].map(x=>x.id));assert.ok(more.rids.some(x=>x.tier==='priority'&&!seen.has(x.id)),'no distinct new recommendation');
  }else{
    await s.route('analysis','.analysis-board-page');
    await p.getByLabel('来源类型',{exact:true}).selectOption('pgn');
    await p.getByLabel('PGN 棋谱或棋谱树',{exact:true}).fill('[Event "Isolated QA"]\n\n1. e4 e5 2. Nf3 *');
    await p.locator('.analysis-form').getByRole('button',{name:'打开',exact:true}).click();
    const panel=p.locator('.analysis-board-layout');await panel.waitFor();
    for(let n=0;n<3;n++)await panel.getByRole('button',{name:'前进',exact:true}).click();
    if(!await c.isVisible())await p.locator('.coach-toggle').click();
    const out=await ask('specific-position','根据分析棋盘，白方刚走出的马攻击哪一枚黑兵？说明两个格子就好，不要计划或课程。','local');
    assert.equal(out.fen?.split(' ')[0],'rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R');
    assert.match((out.answer||out.stream||''),/e5/i);receipt.importedPGN=true;
    assert.ok(['position','answer'].includes(out.intent)&&!out.artifacts?.length);
    const status=c.locator('.learning-job small').first();await status.waitFor();
    await p.waitForFunction(()=>[...document.querySelectorAll('.learning-job small')].some(e=>/实际经过\s+[1-9]\d*\s+秒/.test(e.textContent)),null,{timeout:12000});
    receipt.visibleElapsed=status?await status.innerText():'';
    await checked('short-answer');
    const detailed=await ask('research-from-game','请深入研究这局棋白方的开局发展：只用本地资料，对照一种常见选择，指出哪项是棋盘事实、哪项是判断。不要给我排学习计划。','local',null,'核对当前 PGN 与实存局面，比较一步发展选择；若证据不足说明，不联网。');
    assert.equal(detailed.fen,out.fen);assert.equal(detailed.native,0);
    const reports=[];for(const w of detailed.artifacts||[])if(w.action==='propose_work'&&w.ref){
      const v=(await s.call('/api/academy/works/'+w.ref)).doc;
      reports.push(...v.parts.map(p=>[p.title,p.text,p.example,p.check].filter(Boolean).join(' ')));
    }
    const substance=[detailed.answer||detailed.stream||'',...reports].join('\n');
    // In the observed position g1 is VACANT after Nf3. A textual list containing
    // g1 as a friendly occupied square is not acceptable even if the core short answer is right.
    for(const line of substance.split('\n'))if(/白马\s*(?:在)?\s*f3|f3\s*白马/.test(line)&&!/假设|如果|若|变例|替代/.test(line))assert.ok(!/(?:[a-h][1-8][、，,和与及]\s*)*g1\s*(?:[、，,和与及]\s*[a-h][1-8]\s*)*(?:是|均为|都是|全是)\s*(?:己方|白方)的?(?:棋子|子力|兵)/.test(line),'wrong current-board occupancy: knight left g1');
    assert.ok(substance.length>=60&&/f3|e5|三步马/i.test(substance)&&/对照|比较|相比|另一|改走|选择|替代|Bc4|Nc3|d4|f4/i.test(substance),
      'no material board-based research and comparison delivered');
    receipt.researchEvidence=substance.slice(0,5200);assert.ok(!detailed.artifacts?.some(x=>x.action==='propose_curriculum'));
    await checked('research-reviewed');
  }
  receipt.pass=true;log();
 }catch(e){receipt.pass=false;receipt.failedStage=receipt.pending||receipt.cases.at(-1)?.id||'startup';receipt.failure=receipt.cases.at(-1)?.error||e.name;receipt.detail=require('./fixture.cjs').clean(e.message||'').slice(0,370);log();
  console.error(mode,'not accepted:',receipt.failedStage,receipt.failure);process.exitCode=1;
 }finally{try{await s.stop()}finally{const l=s.testAuthLink;if(l&&fs.lstatSync(l.privateLink).isSymbolicLink()&&fs.realpathSync(l.privateLink)===l.auth)fs.unlinkSync(l.privateLink)}}
})();
