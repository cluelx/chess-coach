/* Actual source / freshly unpacked Electron. Synthetic content, real routes and SQLite. */
'use strict';
const {Run,assert,output}=require('./fixture.cjs');
const native=process.argv.includes('--native');
const s=new Run('agent-iteration-qa',{native});
const results={mode:native?'desktop':'source',checks:[]};
const pass=id=>{results.checks.push(id);console.log('PASS',id);};
(async()=>{
 try {
  await s.launch();const p=s.page;
  await s.route('home','.study-home');
  await p.getByText('其他学习入口',{exact:true}).click();
  for(const [name,hash] of [['棋力 / 棋风 / 开局','#/diagnostics'],['电脑对局','#/play'],['个人开局库','#/repertoire'],
    ['错题和训练记录','#/training'],['本地课程中心','#/academy-courses'],['收藏与课程','#/favorites'],
    ['学习计划','#/study-plan'],['教练成果','#/study-works'],['后台任务','#/background-tasks']]){
    assert.ok(await p.locator('#app a[href="'+hash+'"]').count(),name);
  }
  await s.route('background-tasks','.academy-work');assert.match(await p.locator('#app').innerText(),/没有后台任务/);pass('new user navigation / empty background jobs');
  await s.route('settings','#app form.learning-settings');
  for(const name of ['主教练模型 ID','辅助模型 ID','辅助模型思考档位'])await p.getByLabel(name,{exact:true}).waitFor();
  await p.getByLabel('启用轻量意图识别和自动标题').uncheck();
  await p.getByRole('button',{name:'保存教练模型'}).click();
  await p.getByText(/已保存。新请求使用所选设置/).waitFor();
  assert.equal((await s.call('/api/coach-v1/models')).assistant_enabled,false);pass('settings independently saved');
  await s.route('agent','.coach-full');
  const scope=await p.evaluate(async()=>await CoachResearch.confirmPlan('帮我找几个伦敦体系视频','mixed'));
  assert.deepEqual(scope,{scope:'mixed',plan:''});
  const local=await p.evaluate(async()=>await CoachResearch.confirmPlan('请制定一份两天学习计划','mixed'));
  assert.deepEqual(local,{scope:'mixed',plan:''});
  await p.evaluate(()=>{window.confirmResearch=CoachResearch.confirmPlan('深入研究常见残局教学，分成主要类别','mixed');});
  const dialog=p.getByRole('dialog');await dialog.waitFor();await dialog.getByLabel('修改执行步骤').fill('核对局面，然后给可核验出处。');
  await dialog.getByRole('button',{name:'确认并开始'}).click();
  const research=await p.evaluate(async()=>await window.confirmResearch);
  assert.equal(research.scope,'mixed');assert.match(research.plan,/核对局面/);pass('ordinary requests direct, complex plan stays independent');
  await s.route('first-game?section=8','.fg-lesson');
  await p.getByRole('button',{name:'将本节加入学习计划',exact:true}).click();
  await p.getByRole('link',{name:'查看计划位置'}).waitFor();
  const plan=(await s.call('/api/academy/plans')).active;
  assert.equal(plan.tasks[0].key,'first-game:8');
  await p.getByRole('button',{name:'标记本节学完'}).click();
  await p.getByText(/已同步到 1 个计划任务/).waitFor();
  await p.getByRole('link',{name:'返回对应学习计划'}).click();
  await p.getByRole('button',{name:'回看材料'}).click();
  await p.waitForFunction(()=>document.querySelector('.fg-lesson')?.dataset.section==='8');
  assert.equal((await s.call('/api/academy/plans')).statuses[plan.tasks[0].id].value,'completed');pass('beginner chapter ↔ plan, same completion');
  const doc=await s.call('/api/academy/works',{title:'合成伦敦开局课程',kind:'lesson',
    parts:[{title:'伦敦开局布局',text:'练习白方的典型出子。',san:'d4 d5 Nf3 Nf6 Bf4'},
           {title:'常见回答',text:'观察黑方如何挑战 d4。',san:'d4 d5 Nf3 Nf6 Bf4 c5'}]});
  await s.route('study-works?id='+doc.id+'&version=1&part='+doc.parts[1].id,'.academy-work');
  const section=p.locator('#chapter-'+doc.parts[1].id);
  await section.getByRole('button',{name:'后一步',exact:true}).click();
  const mat='work:'+doc.id+':1:'+doc.parts[1].id;
  await p.waitForFunction(async key=>(await (await fetch('/api/academy/section-progress?key='+encodeURIComponent(key))).json())?.progress?.step===1,mat);
  await p.reload();await section.getByRole('button',{name:'标记本节学完'}).waitFor();
  await section.getByRole('button',{name:'后一步',exact:true}).click();
  await p.waitForFunction(async key=>(await (await fetch('/api/academy/section-progress?key='+encodeURIComponent(key))).json())?.progress?.step===2,mat);
  await p.getByRole('button',{name:'加入学习计划',exact:true}).click();
  const joined=await p.getByRole('button',{name:'撤销这次加入'}).count();if(!joined)await p.getByRole('button',{name:'撤销这次加入'}).waitFor();
  await p.getByRole('button',{name:'撤销这次加入'}).click();
  await p.getByText(/已撤销这次加入/).waitFor();pass('learner work replay restores, one-click schedule and undo');
  await s.route('academy-courses','.guide-grid');
  assert.equal(await p.locator('.guide-card').count(),25);
  const l=p.locator('.guide-card').first();await l.click();
  await p.getByRole('button',{name:'标记本课已完成'}).waitFor();
  await p.getByRole('button',{name:'加入学习计划',exact:true}).click();
  await p.getByRole('link',{name:'查看计划位置'}).waitFor();
  await p.getByRole('button',{name:'标记本课已完成'}).click();
  await p.getByText(/同步.*项计划任务/).waitFor();pass('intermediate original curriculum preserved and linked');
  const video=await s.call('/api/learning-v5/video-resources',{url:'https://youtu.be/ue7iVwKVGXg'});
  await s.route('study-material?id='+video.id,'.learning-resource');
  await p.getByRole('link',{name:'观看原视频'}).waitFor();
  await p.getByRole('button',{name:'转换为本地棋谱'}).click();
  await p.getByText(/当前转换支持 B 站/).waitFor();
  assert.equal((await s.call('/api/coach-v1/jobs')).items.filter(r=>r.kind==='video_tutorial').length,0);pass('non-supported video keeps watch link; no background writes');
  assert.deepEqual(s.errors,[]);
  output('agent-iteration-'+results.mode,{...results,pass:true});await p.screenshot({path:s.folder+'/agent-learning.png'});
 }catch(e){output('agent-iteration-'+results.mode,{...results,pass:false});console.error(e);process.exitCode=1}
 finally{await s.stop()}
})();
