/* One authorized public Bilibili episode. No cookies or auth. Test with the real browser/workbench/sidecar. */
'use strict';
const {Run,assert,output,delay}=require('./fixture.cjs');
assert.ok(process.argv.includes('--authorized-media'),'Needs permission for metadata and authorized public content.');
const native=process.argv.includes('--native'),s=new Run('agent-video-public',{native});
const result={scope:native?'desktop':'source',episode:'BV1LE411P73j p1',steps:[]};
(async()=>{
 try{
   await s.launch();
   const item=await s.call('/api/learning-v5/video-resources',{url:'https://m.bilibili.com/video/BV1LE411P73j?p=1'});
   assert.match(item.url,/^https:\/\/www\.bilibili\.com\/video\/BV1LE411P73j\?p=1$/);
   const again=await s.call('/api/learning-v5/video-resources',{url:'https://bilibili.com/video/BV1LE411P73j?spm_id_from=placeholder'});
   assert.equal(item.id,again.id);
   await s.route('study-material?id='+item.id,'.learning-resource');
   const p=s.page, start=p.getByRole('button',{name:'转换为本地棋谱'});
   await start.click();
   const panel=p.getByRole('dialog',{name:'确认转换为本地棋谱'});
   const outcome=p.locator('.learning-resource [role=status]');
   await p.waitForFunction(()=>!document.querySelector('.learning-resource button:disabled')||
      document.querySelector('dialog[open][aria-label="确认转换为本地棋谱"]'),null,{timeout:20000});
   assert.equal((await s.call('/api/coach-v1/jobs')).items.filter(x=>x.kind==='video_tutorial').length,0);
   result.steps.push('stable-id / no-job-before-confirmation');
   if(!await panel.isVisible()){
     result.blocker=(await outcome.innerText()).replace(/https?:\/\/\S+/g,'[url]').slice(0,150);
     return;
   }
   const retain=panel.getByRole('checkbox',{name:/保留本地视频/});assert.ok(await retain.isChecked());await retain.uncheck();
   await panel.getByRole('button',{name:'取消',exact:true}).click();
   assert.equal((await s.call('/api/coach-v1/jobs')).items.filter(x=>x.kind==='video_tutorial').length,0);
   result.steps.push('actual public-fenshot-preflight / cancel creates nothing');
   await start.click();await panel.waitFor({timeout:20000});
   await panel.getByRole('button',{name:'开始转换',exact:true}).click();
   await outcome.getByRole('link',{name:'打开视频工作台'}).click();
   const visible=s.page.locator('.media-history article[data-job-id]');
   await visible.first().waitFor();
   const jobs=(await s.call('/api/coach-v1/jobs')).items.filter(x=>x.kind==='video_tutorial');
   assert.equal(jobs.length,1);const input=typeof jobs[0].input==='string'?JSON.parse(jobs[0].input):jobs[0].input;assert.equal(input.keep_video,true,'the user confirmed retained local playback');const id=jobs[0].id;result.steps.push('confirmed one real job visible in desktop workbench');
   for(let i=0;i<160;i++){
     const row=(await s.call('/api/coach-v1/jobs')).items.find(x=>x.id===id);
     result.lastStatus=row.status;
     if(row.status==='failed'){result.blocker=(await s.page.locator('[data-job-id="'+id+'"] p').last().innerText()).slice(0,145);break;}
     if(row.status==='completed'){
       const card=s.page.locator('[data-job-id="'+id+'"]');
       const open=card.getByRole('link',{name:'打开交互教程'});await open.waitFor();
       assert.match(await open.getAttribute('href'),/^\/tutorial\/[0-9a-f]{24}$/);
       const filename=await open.getAttribute('href');
       const site=await p.evaluate(async u=>(await fetch(u)).status,filename);
       assert.equal(site,200);
       let tutorial=p;
       if((await open.getAttribute('target'))==='_blank'){
         const next=p.context().waitForEvent('page',{timeout:15000});await open.click();tutorial=await next;
       }else await open.click();
       await tutorial.waitForURL('**'+filename);const board=tutorial.locator('#board'),video=tutorial.locator('#player video');
       await board.waitFor();await video.waitFor();await tutorial.waitForFunction(()=>document.querySelector('#player video')?.readyState>=1);
       const before=await board.innerHTML();await tutorial.getByRole('button',{name:'下一个局面'}).click();
       await tutorial.waitForFunction(old=>document.querySelector('#board').innerHTML!==old,before);
       const href=await tutorial.locator('#video-link').getAttribute('href');assert.ok(href?.includes('BV1LE411P73j'));
       await s.capture(s.folder+'/public-tutorial-linked.png',false,tutorial);
       result.steps.push('real recognition; workbench link opened tutorial, playable media and next board');result.pass=true;break;
     }
     await delay(1500);
   }
 }catch(e){result.blocker=e.name;console.error(e.name,e.message.slice(0,160));}
 finally{output('agent-iteration-media-'+result.scope,result);await s.stop();console.log(JSON.stringify(result));if(!result.pass)process.exitCode=1;}
})();
