(() => {
  'use strict';
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
  const names={queued:'等待执行',running:'正在处理',completed:'已完成',failed:'失败',
    interrupted:'已中断',cancelled:'已取消',cancel_requested:'正在取消',paused:'已暂停',pause_requested:'本阶段结束后暂停'};
  const stages={capture:'识别棋盘',recognition:'识别棋子',cursor:'游标标记',fragments:'重建片段',gaps:'校验缺口',forest:'重建棋谱树',export:'导出棋谱'};
  async function request(url, options={}) {
    const response=await fetch(url,{cache:'no-store',...options});
    const data=await response.json();
    if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'视频工作台请求未完成。');
    return data;
  }
  const post=(url,body)=>request(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
  const isBusy=job=>['queued','running','paused','pause_requested','cancel_requested'].includes(job.status);
  // Decoder messages may include a whole local path or a signed CDN URL.
  // Keep details useful while displaying a brief actionable headline in both shells.
  function readable(value){
    return String(value||'')
      .replace(/https?:\/\/[^\s]+/gi,'[媒体地址]')
      .replace(/\b(?:Cookie|Authorization|Bearer|access_token|token|signature|api[_-]?key)\b\s*[:=\s][^\r\n]*/gi,'[已隐藏凭据]')
      .replace(/\b[a-z]:(?:[\\/]|users|windows|programfiles)[^\r\n]*/gi,'[本地文件]')
      .replace(/(?:\/(?:Users|home|tmp|var)\/)[^\r\n]*/g,'[本地文件]')
      .trim().slice(0,600);
  }
  function taskMessage(job){
    const message=readable(job.message);
    if(job.status!=='failed')return message;
    if(/Invalid data found|moov atom|invalid input/i.test(message))
      return '视频无法解码。请确认文件完整且能正常播放，再选择文件重试。';
    if(/timeout|timed out/i.test(message))return '视频处理超时。请确认来源可用，稍后重试。';
    if(!message||!/[\u4e00-\u9fa5]/.test(message.replace(/\[.*?\]/g,'')))
      return '未能处理这段视频。请检查文件格式或视频来源，并查看下方任务详情。';
    return message.length>135?message.slice(0,135)+'…':message;
  }
  function render(host) {
    const desktop=window.chessDesktop?.isDesktop?window.chessDesktop:null;
    const base=desktop?'/api/desktop/media':'/api/video-workbench';
    const main=el('section',null,'desktop-media');
    host.append(main);main.append(el('h1','视频工作台'));
    const status=el('p','正在读取本机能力…','muted');status.setAttribute('role','status');main.append(status);
    const banner=el('div',null,'card media-progress');banner.setAttribute('aria-live','polite');banner.hidden=true;main.append(banner);
    const list=el('section',null,'media-history'),recent=el('div');
    list.append(el('h2','任务历史与进度'),recent);
    let updatePending=false,mountedTimer,busy=false,tracked=new URLSearchParams(location.hash.split('?')[1]).get('job'),serial='',states={};
    const buttons=new Set();
    function btn(text,fn,submit=false) {
      const n=el('button',text,'btn');n.type='button';n.onclick=fn;
      if(submit){buttons.add(n);n.disabled=busy;}
      return n;
    }
    function link(target,label,url) {
      if(!/^\/tutorial\/[0-9a-f]{24}$/.test(url||''))return;
      const a=el('a',label,'btn sm');a.href=url;target.append(a);
    }
    function picker(title,fields) {
      return new Promise(resolve=>{
        const d=el('dialog',null,'coach-plan study-dialog'),form=el('form');form.method='dialog';d.setAttribute('aria-label',title);form.append(el('h2',title));
        const chosen=fields.map(([label,accept,directory])=>{
          const l=el('label',label),i=el('input');i.type='file';i.setAttribute('aria-label',label);
          if(directory)i.setAttribute('webkitdirectory','');else i.accept=accept;
          i.required=true;l.append(i);form.append(l);return {i,directory};
        });
        const ok=el('button','开始','btn primary');ok.type='submit';ok.value='save';
        form.append(btn('取消',()=>d.close('cancel')),ok);
        d.append(form);document.body.append(d);
        d.addEventListener('close',()=>{
          const data=d.returnValue==='save'?chosen.map(x=>x.directory?Array.from(x.i.files):x.i.files[0]):null;
          d.remove();resolve(data);
        },{once:true});d.showModal();
      });
    }
    async function upload(file,kind) {
      if(!file)throw Error('没有选择需要的文件。');
      status.textContent='正在把 '+file.name+' 送到本机工作台…';
      const p=new URLSearchParams({kind,name:file.name});
      return (await request(base+'/uploads?'+p.toString(),{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file})).id;
    }
    async function choose(mode) {
      if(desktop)return desktop.chooseMedia(mode);
      const fields=[['本地视频','video/*,.mkv,.flv']];
      if(mode==='tutorial-subtitle')fields.push(['现有字幕','.srt,.vtt']);
      const picked=await picker('选择本地视频',fields);
      if(!picked)return {cancelled:true};
      const video=await upload(picked[0],'video');
      const subtitle=picked[1]?await upload(picked[1],'subtitle'):null;
      return post(base+'/jobs',{video,subtitle,tutorial:mode!=='pgn'});
    }
    async function importData(mode) {
      if(desktop)return desktop.importMediaData(mode);
      if(mode==='knowledge') {
        const data=await picker('导入已授权的知识资料',[['知识库 JSONL','.jsonl']]);
        return data?post(base+'/knowledge',{id:await upload(data[0],'knowledge')}):{cancelled:true};
      }
      const data=await picker('选取已生成的教程目录',[['已有教程文件夹','',true]]);
      if(!data)return {cancelled:true};
      const files=data[0];
      const find=name=>files.find(f=>f.name===name&&f.webkitRelativePath.split('/').length===2);
      const m=find('meta.json'),l=find('tutorial-data.json'),v=find('video.mp4')||find('video.webm');
      if(!m||!l)throw Error('教程目录必须含 meta.json 和 tutorial-data.json。');
      const meta=await upload(m,'meta'),lesson=await upload(l,'lesson'),video=v?await upload(v,'video'):null;
      return post(base+'/tutorial',{meta,lesson,video});
    }
    async function run(op,done) {
      if(busy)return;
      busy=true;for(const b of buttons)b.disabled=true;
      status.textContent='正在提交，请稍候…';
      try {
        const value=await op();
        if(value?.cancelled){status.textContent='已取消，未更改原文件。';return;}
        if(done)await done(value);
      } catch(e){status.textContent='未能完成：'+readable(e.message||e);}
      finally{busy=false;for(const b of buttons)b.disabled=false;}
    }
    function queued(job){
      tracked=job.id;
      status.textContent=job.reused?'已找到同一个任务或已保存的结果。':'任务已提交，进度和结果会保留在工作台。';
      window.dispatchEvent(new Event('learning-jobs-changed'));refreshJobs();
    }
    function startOnline(url,mode,review=false) {
      return desktop?desktop.startMediaOnline(url,mode,review):post(base+'/online',{url,mode,review_subtitles:review,confirmed:true});
    }
    async function retry(job){
      if(!await window.CoachLibrary.confirm('重试视频任务？','重新检查并处理同一个公开 B 站分集。','重试'))return;
      if(job.unified){
        tracked=job.id;
        return run(()=>post('/api/coach/episodes/'+job.id+'/retry'),refreshJobs);
      }
      await run(()=>startOnline(job.source_url,job.online_tutorial?'tutorial':job.mode,false),queued);
    }
    async function cancel(job) {
      const value=job.unified?await post('/api/coach/episodes/'+job.id+'/cancel'):job.online_tutorial?await post('/api/coach-v1/jobs/'+job.id+'/cancel'):
        desktop?await desktop.cancelMediaJob(job.id):await post(base+'/jobs/'+job.id+'/cancel');
      return value;
    }
    function saveResult(job,subtitle) {
      if(desktop)return desktop.saveMediaResult(job.id,subtitle);
      const a=el('a');a.href=base+'/jobs/'+job.id+(subtitle?'/subtitles':'/pgn');
      a.download=subtitle?'transcript.json':'all.pgn';document.body.append(a);a.click();a.remove();
      return {};
    }
    function favorite(job,target) {
      const id=job.resource_id;
      if(!id)return;
      const saved=!!states[id]?.favorite;
      const control=btn(saved?'取消收藏教程':'收藏教程',async()=>{
        control.disabled=true;
        try{
          await window.CoachLibrary.mark(id,saved?'unfavorite':'favorite');
          status.replaceChildren(document.createTextNode(saved?'已取消收藏。':'教程已收藏。 '));
          if(!saved){const a=el('a','查看收藏与课程','btn sm');a.href=window.CoachLibrary.url(id);status.append(a);}
        }catch(e){status.textContent='收藏未更新：'+e.message;control.disabled=false;}
      });
      target.append(control);
      if(saved){const a=el('a','在收藏中查看','btn sm');a.href=window.CoachLibrary.url(id);target.append(a);}
    }
    function draw(jobs) {
      const key=JSON.stringify([jobs,states,tracked]);
      if(key===serial)return;serial=key;
      const top=tracked?jobs.find(j=>j.id===tracked):jobs.find(isBusy)||jobs[0];
      if(top&&tracked)jobs=[top,...jobs.filter(j=>j!==top)];
      banner.replaceChildren();banner.hidden=!top;
      if(top){
        banner.dataset.state=top.status;
        banner.append(el('strong',(names[top.status]||top.status)+' · '+(readable(top.name)||'视频任务')),
                      el('p',taskMessage(top)||'正在等待进度。','muted'));
        if(isBusy(top)){
          const bar=el('progress');bar.setAttribute('aria-label','当前视频处理进度');
          banner.append(bar);
        }
        if(top.batch?.total>1){
          const count=el('progress');count.max=top.batch.total;count.value=top.batch.done;
          count.setAttribute('aria-label','分集完成进度');
          banner.append(el('span','本批已完成 '+top.batch.done+' / '+top.batch.total+' 集'),count);
        }
        if(top.unified && ['failed','cancelled','interrupted'].includes(top.status))
          banner.append(btn('重试该集',()=>retry(top)));
        if(top.status==='completed')link(banner,'打开刚保存的教程',top.tutorial_url);
      }
      recent.replaceChildren();
      if(!jobs.length)recent.append(el('p','还没有视频任务。导入本地视频或填写链接后，处理进度会显示在这里。','muted'));
      for(const j of jobs) {
        const row=el('article',null,'learning-job');row.dataset.jobId=j.id;row.dataset.state=j.status;
        recent.append(row);
        const reason=taskMessage(j),detail=readable(j.message);
        row.append(el('h3',readable(j.name)||'视频教程'),el('p',names[j.status]||j.status,'media-state'),el('p',reason,'muted'));
        if(j.status==='failed'&&reason!==detail&&detail){
          const note=el('details');note.append(el('summary','查看详细原因'),el('p',detail,'muted'));row.append(note);
        }
        for(const [k,value] of Object.entries(j.branches||{}))row.append(el('small',k+'：'+readable(value),'muted'));
        const real=Object.entries(j.stages||{}).filter(([k,v])=>stages[k]&&['running','complete','failed'].includes(v));
        if(real.length){
          const stageList=el('ol',null,'media-stages');
          for(const [k,v] of real){
            const item=el('li',stages[k]+' · '+({running:'进行中',complete:'已完成',failed:'失败'}[v]));
            item.dataset.state=v;stageList.append(item);
          }
          row.append(stageList);
        }
        const actions=el('div',null,'learning-actions');row.append(actions);
        if(j.status==='completed') {
          if(j.summary)row.append(el('p','棋谱树 '+j.summary.trees+' 棵，节点 '+j.summary.nodes+' 个；待复核 '+(j.pending??0)+' 项。','muted'));
          if(!j.online_tutorial&&!j.mode)actions.append(btn('保存 PGN',()=>run(()=>saveResult(j,false),()=>{status.textContent=desktop?'PGN 已保存。':'已请求下载 PGN。';})));
          if(j.mode==='subtitles')actions.append(btn('保存字幕 JSON',()=>run(()=>saveResult(j,true),()=>{status.textContent=desktop?'字幕已保存。':'已请求下载字幕。';})));
          link(actions,'打开交互教程',j.tutorial_url);favorite(j,actions);
        }
        if(!j.unified&&isBusy(j)&&j.status!=='cancel_requested'&&(j.online_tutorial||!j.source_url)){
          const hold=['pause_requested','paused'].includes(j.status);actions.append(btn(hold?'继续处理':'阶段结束后暂停',()=>run(()=>desktop?desktop.pauseMediaJob(j.id,hold):post(base+'/jobs/'+j.id+'/'+(hold?'resume':'pause')),refreshJobs)));
        }
        if(isBusy(j)&&j.status!=='cancel_requested')actions.append(btn('取消任务',()=>run(()=>cancel(j),refreshJobs)));
        if(['failed','cancelled','interrupted'].includes(j.status)&&j.source_url)actions.append(btn('重试',()=>retry(j)));
      }
    }
    function libraryChanged(event) {
      const {id,event:kind}=event.detail;
      if(['unfavorite','favorite','deleted'].includes(kind)){
        states[id]={...states[id],favorite:kind==='favorite'};refreshJobs();
      }
    }
    async function refreshJobs() {
      clearTimeout(mountedTimer);
      if(!main.isConnected){window.removeEventListener('coach-library-changed',libraryChanged);return;}
      if(updatePending)return;
      updatePending=true;
      try{const data=await request(base+'/jobs');const jobs=data.items||[];
        if(/^[a-f0-9]{32}$/.test(tracked)&&!jobs.some(j=>j.id===tracked))
          jobs.unshift(await request('/api/coach/episodes/'+tracked));
        draw(jobs);}
      catch(e){
        banner.hidden=false;banner.replaceChildren(el('p','任务历史暂不可用：'+e.message),btn('重新读取',refreshJobs));
      } finally {
        updatePending=false;
        // Completion/history stays durable while away from this page. Poll
        // only while the workbench is actually in the document.
        if(main.isConnected)mountedTimer=setTimeout(refreshJobs,1400);else window.removeEventListener('coach-library-changed',libraryChanged);
      }
    }
    const resources=el('section',null,'card');
    resources.append(el('h2','已有资料'),el('p','导入有权限使用的教程目录（meta.json、tutorial-data.json 和可选 MP4/WebM），或带来源和许可的 JSONL 知识记录。','muted'),
      btn('导入已有交互教程',()=>run(()=>importData('tutorial'),d=>{status.textContent='教程已导入。 ';link(status,'打开教程',d.tutorial_url);}),true),
      btn('导入知识库 JSONL',()=>run(()=>importData('knowledge'),d=>{status.textContent='知识导入完成：'+JSON.stringify(d.counts||d);}),true));
    const local=el('section',null,'card');
    local.append(el('h2','本地视频'),
      el('p',desktop?'原视频不会被覆盖或删除。可配合原字幕生成教程，也可自动转写。':'文件只复制到本机工作台，不会传给网站或模型。原视频不修改。','muted'),
      btn('选择视频并转成 PGN',()=>run(()=>choose('pgn'),queued),true),
      btn('视频与现有字幕 → 教程',()=>run(()=>choose('tutorial-subtitle'),queued),true),
      btn('视频自动转写 → 教程',()=>run(()=>choose('tutorial'),queued),true));
    const online=el('section',null,'card');
    const ff=el('p','正在检查 FFmpeg…','muted'),input=el('input');
    input.placeholder='https://www.bilibili.com/video/BV...';input.type='url';input.setAttribute('aria-label','B 站分集链接');
    const controls=el('div',null,'learning-actions'),llm=el('input');llm.type='checkbox';
    const label=el('label');label.append(llm,document.createTextNode(' 使用已配置的模型复核字幕（可选，可能计费）'));
    for(const [mode,title] of [['probe','检测可转化性'],['subtitles','仅获取字幕'],['tutorial','生成交互教程']]) {
      controls.append(btn(title,async()=>{
        const selected=input.value.trim();
        if(!selected){status.textContent='请填写公开 B 站 BV 分集链接。';return;}
        if(!await window.CoachLibrary.confirm('确认处理公开视频','请确认有权处理此分集；若没有原字幕，程序会下载可公开访问的原音轨用于转写。','开始处理'))return;
        await run(()=>startOnline(selected,mode,mode==='tutorial'&&llm.checked),queued);
      },true));
    }
    const refs=el('details'),keyword=el('input'),matches=el('div');
    keyword.setAttribute('aria-label','本地视频候选关键词');keyword.placeholder='例如：意大利、伦敦、战术';
    async function search() {
      matches.textContent='正在读取候选索引…';
      try {
        const data=await window.LearningSystem.api('/api/learning-v5/video-candidates?query='+encodeURIComponent(keyword.value));
        matches.replaceChildren(el('p',data.basis,'muted'));
        if(!data.items.length)matches.append(el('p','已登记的候选里没有相关条目。','muted'));
        for(const r of data.items){
          const row=el('p',r.title+' ');
          row.append(btn('使用此链接',()=>{input.value=r.url;input.focus();}));
          matches.append(row);
        }
      } catch(e){matches.textContent=e.message;}
    }
    const searchButton=btn('搜索已登记候选',search);
    refs.append(el('summary','找公开视频候选'),keyword,searchButton,matches);
    online.append(el('h2','公开 B 站视频'),ff,el('p','只处理有权处理的公开内容。受限视频会说明原因，不下载。','muted'),refs,input,label,controls);controls.hidden=true;
    local.hidden=true;online.hidden=true;
    local.className='media-source local-source';
    online.className='media-source online-source';
    resources.className='media-import';
    local.querySelector('h2').prepend(Academy.icon('folder'));
    online.querySelector('h2').prepend(Academy.icon('video'));
    local.querySelector('button').classList.add('primary');
    const sources=el('div',null,'media-sources');sources.append(local,online);
    main.append(sources,list,resources);
    request(base+'/status').then(spec=>{
      local.hidden=!spec.local_video;online.hidden=!spec.local_video;
      controls.hidden=!spec.online_video;
      ff.textContent=spec.ffmpeg_ready?'已就绪，可处理公开视频。':spec.ffmpeg_error||'当前环境未准备在线视频组件。';
      ff.hidden=spec.ffmpeg_ready;
      status.textContent=spec.local_video?'可以开始处理视频；任务会保留在下方历史记录。':'当前环境不具备视频识谱依赖，可导入和阅读已有资料。';
    }).catch(e=>status.textContent=e.message);
    window.addEventListener('coach-library-changed',libraryChanged);
    // Sync bookmarks once before polling; page exit detaches immediately.
    main.dispose=()=>{clearTimeout(mountedTimer);window.removeEventListener('coach-library-changed',libraryChanged)};
    window.LearningSystem.api('/api/learning-v5/library?limit=1').then(data=>{states=data.states}).catch(()=>{}).finally(refreshJobs);
  }
  window.DesktopMedia={render};
})();
