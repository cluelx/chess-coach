const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../.tmp/test-deps/playwright/driver/package');
(async()=>{
  const folder=process.argv[2];
  const payload=fs.readFileSync(path.join(folder,'tutorial-data.json'),'utf8');
  const html=fs.readFileSync('web/tutorial/index.html','utf8')
    .replace('__TUTORIAL_DATA__',()=>payload.replaceAll('</','<\\/'))
    .replace('__TUTORIAL_META__',()=>JSON.stringify({intake_id:path.basename(folder),local_media:false}));
  const browser=await chromium.launch({headless:true,executablePath:process.env.COACH_BROWSER||'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'});
  try {
    const page=await browser.newPage({viewport:{width:390,height:844}}),errors=[];
    page.on('pageerror',e=>{errors.push(e.message);console.log(e.message);});
    page.setDefaultTimeout(8000);
    await page.route('**/*',async route=>{
      const u=new URL(route.request().url());
      if(u.origin!=='http://localhost')return route.abort();
      if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
      const file=path.resolve('web',u.pathname.replace(/^\/static\//,''));
      if(file.startsWith(path.resolve('web')+path.sep)&&fs.existsSync(file)&&fs.statSync(file).isFile())return route.fulfill({path:file});
      return route.abort();
    });
    const positions=JSON.parse(payload).segments.flatMap(x=>x.positions||[]).filter(x=>x.selected);
    const jump=positions.find((p,i)=>i&&p.node_id!==positions[0].node_id);
    assert.ok(jump);
    const link='http://localhost/?'+new URLSearchParams({tree:jump.tree,node:jump.node_id,t:jump.time_s});
    await page.goto(link);
    assert.ok((await page.locator('#position-info').textContent()).includes('节点 '+jump.node_id+' '));
    assert.ok(await page.locator('#narration .active').count()>0);
    await page.locator('#edit-toggle').click();
    await page.getByText('上下翻转盘面',{exact:true}).click();
    await page.getByText('保存为本节点的人工修正',{exact:true}).click();
    await page.locator('.corr-list li').first().waitFor({state:'attached'});
    assert.equal(await page.locator('video').count(),0);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
    await page.reload();await page.locator('.corr-list li').first().waitFor({state:'attached'});
    await page.setViewportSize({width:1440,height:900});
    await page.locator('#edit-toggle').click();
    await page.getByText('删除本节点已有修正',{exact:true}).click();
    await page.reload();assert.equal(await page.locator('.corr-list li').count(),0);
    assert.deepEqual(errors,[]);console.log('OK: generated tutorial, flip, save, restore, remove');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});

