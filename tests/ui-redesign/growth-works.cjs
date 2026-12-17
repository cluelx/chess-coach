const {run,assert,output}=require('./fixture.cjs');
run('learning-growth-works',async(s,p)=>{
 const b=(name,h=p)=>h.getByRole('button',{name,exact:true}).first();
 await s.route('growth');await p.getByText('尚无学习日期。读一节入门课或做一题开始记录。').waitFor();
 await s.route('first-game');await p.getByLabel('跳到知识点').selectOption('9');await p.waitForTimeout(350);await s.route('growth');await p.getByText(/累计 1 个学习日；连续 1 天/).waitFor();
 const draft=await s.call('/api/academy/works',{kind:'lesson',title:'伦敦回放',parts:[{title:'出子',text:'先出黑格象。',san:'d4 d5 Bf4'},{title:'后续计划',text:'先巩固中心。'}]});
 await s.route('study-works?id='+draft.id);await b('后一步').click();await p.getByRole('heading',{name:'出子'}).waitFor();await b('修改此节').click();await p.getByLabel('章节解说').fill('先出黑格象，避免把它关在自己的兵链里。');await b('保存局部修改为草稿').click();await p.getByText(/版本 2 · 草稿或历史版本，改动 1 节/).waitFor();await b('确认采用这版成果').click();await p.getByText(/版本 2 · 已采用/).waitFor();await p.reload();await p.getByText(/版本 2 · 已采用/).waitFor();
 const hist=await s.call('/api/academy/works/'+draft.id+'?version=1');assert.equal(hist.doc.parts[0].text,'先出黑格象。');const stale=await p.evaluate(async x=>(await fetch('/api/academy/works',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({work_id:x.id,base:1,title:x.title,kind:x.kind,parts:x.parts})})).status,draft);assert.equal(stale,409);
 const invalid=await p.evaluate(async()=>(await fetch('/api/academy/works',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({title:'QA',kind:'lesson',parts:[{title:'非法',text:'不得接受',san:'e5'}]})})).status);assert.equal(invalid,422);await s.shot('experience','versions');output('growth-works'+(s.native?'-desktop':''),{calendar:true,replay:true,partialEdit:true,history:true,adoption:true,persistence:true,conflict:stale,illegal:invalid});
},{native:process.argv.includes('--native')}).catch(e=>{console.error(e.stack);process.exitCode=1});
