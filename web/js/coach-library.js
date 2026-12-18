(() => {
  'use strict';
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
  const api=(...args)=>window.LearningSystem.api(...args);
  const kinds={collection:'资料集合',research:'收藏回答',course:'课程',tutorial:'交互教程',video:'在线视频',article:'知识资料',opening:'开局参考',game:'棋局',puzzle:'习题',engine:'引擎推演'};
  const url=id=>'#/favorites/'+encodeURIComponent(id);
  function a(text,href) {const n=el('a',text,'btn sm');n.href=href;return n;}
  function button(text,fn,cls='btn sm') {
    const n=el('button',text,cls);n.type='button';n.onclick=fn;return n;
  }
  function dialog(title,body,confirmTitle,read) {
    const d=el('dialog',null,'coach-plan study-dialog'),form=el('form');
    form.method='dialog';d.setAttribute('aria-label',title);
    const controls=el('div',null,'learning-actions');
    const ok=el('button',confirmTitle,'btn primary');ok.type='submit';ok.value='save';
    const cancel=button('取消',()=>d.close('cancel'),'btn');
    controls.append(cancel,ok);
    const warning=el('p',null,'muted');warning.setAttribute('role','alert');
    form.append(el('h2',title),body,warning,controls);d.append(form);document.body.append(d);
    return new Promise(resolve=>{
      let data=null;
      form.addEventListener('submit',event=>{
        try{data=read?read():true;}catch(e){event.preventDefault();warning.textContent=e.message;}
      });
      d.addEventListener('close',()=>{
        const result=d.returnValue==='save'?data:null;
        d.remove();resolve(result);
      },{once:true});
      d.showModal();
    });
  }
  function confirm(title,text,ok='确认') {
    return dialog(title,el('p',text),ok);
  }
  function confirmConversion(description){
    const panel=el('div'),label=el('label'),choice=el('input');
    choice.type='checkbox';choice.checked=true;
    label.append(choice,document.createTextNode(' 保留本地视频，可在教程中离线联动播放'));
    panel.append(el('p',description),label,el('p','取消勾选可节省空间，只保留棋谱、字幕和原视频链接。复用已有教程时不会自动重新下载。','muted'));
    return dialog('确认转换为本地棋谱',panel,'开始转换',()=>({keepVideo:choice.checked}));
  }
  function notifyChange(id,event) {
    window.dispatchEvent(new CustomEvent('coach-library-changed',{detail:{id,event}}));
  }
  async function mark(id,event) {
    const data=await api('/api/learning-v5/resources/'+encodeURIComponent(id)+'/state',{event});
    notifyChange(id,event);return data;
  }
  async function saveAnswer(message,items,course,{edit=false}={}) {
    if(!edit){
      const found=await api('/api/learning-v5/library',{message_id:message.id,course,confirmed:true,
         ordered_ids:course?items.map(r=>r.id):[]});
      if(!found.id)throw Error('未保存，请重试。');
      notifyChange(found.id,course?'course':'research');return found;
    }
    const body=el('div');
    const input=el('input');
    input.required=true;input.maxLength=200;input.autofocus=true;input.setAttribute('aria-label',course?'资料集合名称':'收藏标题');
    input.value=String(message.content||'').trim().split('\n')[0].replace(/^#+\s*/,'').slice(0,80)||'国际象棋学习';
    const row=el('label',course?'资料集合名称':'收藏标题');row.append(input);body.append(row);
    const choices=[];
    if(course) {
      body.append(el('p','为资料指定阅读顺序；相同数字归为一组，留空表示跳过。这不会生成教学章节。保存现有回答和真实资源，不另行请求模型。'));
      for(const [i,item] of items.entries()){
        if(!item.id)continue;
        const label=el('label',(kinds[item.kind]||'资料')+' · '+(item.line_name||item.title));
        const n=el('input');n.type='number';n.min=1;n.max=10000;n.step=1;
        n.setAttribute('aria-label','资料组 '+item.title);
        n.value=i+1;label.append(n);body.append(label);choices.push({n,id:item.id});
      }
    }
    const saved=await dialog(course?'整理为资料集合':'收藏这份回答',body,course?'保存资料集合':'确认收藏',()=>{
      const title=input.value.trim();if(!title)throw Error('请输入标题。');
      const order=choices.filter(x=>x.n.value.trim()).map(x=>({id:x.id,lesson:Number(x.n.value)}));
      if(course&&!order.length)throw Error('至少选择一项资料。');
      return {title,message_id:message.id,course,confirmed:true,ordered_ids:order.map(x=>x.id),lesson_numbers:order.map(x=>x.lesson)};
    });
    if(!saved)return null;
    const result=await api('/api/learning-v5/library',saved);
    if(!result.id)throw Error('服务没有确认已保存。');
    notifyChange(result.id,course?'course':'research');
    return result;
  }
  function statusNode() {
    const n=el('p',null,'muted');n.setAttribute('role','status');return n;
  }
  const materialUrl=({local_url:href}={})=>/^\/tutorial\/[a-f0-9]{24}(?:[?#].*)?$/.test(href||'')?href:null;
  async function detailsFor(container,entry,states,onChange) {
    if(container.dataset.loaded==='yes')return;
    container.dataset.loaded='yes';
    const status=statusNode();status.textContent='正在读取…';container.append(status);
    try {
      const item=await api('/api/learning-v5/resources/'+encodeURIComponent(entry.id));
      status.remove();
      if(item.content){
        const body=el('div',null,'saved-answer');
        if(window.CoachChat?.renderMarkdown)window.CoachChat.renderMarkdown(body,item.content);
        else body.textContent=item.content;
        container.append(body);
      }
      if(item.kind==='course'){
        const materials=Array.isArray(item.materials)?item.materials:[];
        const byLesson=new Map();
        for(const [i,r] of materials.entries()){
          const lesson=r.lesson||i+1;
          if(!byLesson.has(lesson))byLesson.set(lesson,[]);
          byLesson.get(lesson).push(r);
        }
        const done=[...byLesson.values()].filter(rows=>rows.every(r=>['learned','understood'].includes(states[r.id]?.state))).length;
        if(!item.work_route)container.append(el('p','资料集合 · '+byLesson.size+' 组 · '+materials.length+' 项。分组是学习顺序，不代表完整教学章节。','muted'));
        if(item.work_route)container.append(a('打开固定版本的课程',item.work_route));
        if(byLesson.size){
          const chapters=[...byLesson.keys()].map(i=>({key:'saved-course:'+item.id+':'+i,title:'第 '+i+' 课'}));
          AcademyAssignments.action(container,{kind:'resource',ref:item.id},{sections:chapters});
        }
        const linked=new URLSearchParams(location.hash.split('?')[1]||'').get('chapter');
        for(const [lesson,rows] of byLesson){
          const section=el('section');section.id='saved-chapter-'+lesson;
          section.append(el('h3','资料组 '+lesson));
          for(const r of rows)section.append(window.LearningSystem.resourceCard(r));
          AcademyAssignments.progress(section,'saved-course:'+item.id+':'+lesson);
          container.append(section);if(String(lesson)===linked)section.scrollIntoView({block:'start'});
        }
      } else if(item.kind==='research') {
        const materials=Array.isArray(item.materials)?item.materials:[];
        if(materials.length) {
          const list=el('details');list.append(el('summary','关联资料（'+materials.length+'）'));
          for(const r of materials)list.append(window.LearningSystem.resourceCard(r));
          container.append(list);
        }
      } else if(item.kind==='tutorial') {
        const href=materialUrl(item);
        if(href)container.append(a('打开交互教程',href));
        else container.append(el('p','教程没有可打开的本地地址。','muted'));
      } else container.append(window.LearningSystem.resourceCard(item));
      const actions=el('div',null,'learning-actions'),feedback=statusNode();
      const isSnapshot=['research','course'].includes(item.kind);
      const favorite=!!states[item.id]?.favorite;
      const label=item.kind==='course'&&!item.work_route?'删除资料集合':item.kind==='course'?'删除课程':'取消收藏';
      const remove=button(label,async()=>{
        if(!await confirm(label,item.kind==='course'?'只删除这份已保存的编排，不会删除原回答或学习资料。':
          '只取消这份收藏，不会删除原回答、视频或解析产物。',label))return;
        remove.disabled=true;feedback.textContent='正在更新…';
        try{
          if(isSnapshot) {
            await api('/api/learning-v5/resources/'+encodeURIComponent(item.id)+'?confirmed=true',{},'DELETE');
            notifyChange(item.id,'unfavorite');
          } else await mark(item.id,'unfavorite');
          onChange(item.id);
        }catch(e){feedback.textContent=e.message;remove.disabled=false;}
      });
      remove.classList.add('danger');
      if(isSnapshot)actions.append(button('修改标题',async()=>{
        const field=el('input');field.value=item.title;field.maxLength=160;field.required=true;field.setAttribute('aria-label','新标题');
        const title=await dialog('修改标题',field,'保存标题',()=>{if(!field.value.trim())throw Error('请输入标题。');return field.value.trim();});
        if(title){await api('/api/learning-v5/library/'+item.id,{title},'PATCH');onChange(item.id,'renamed');}
      }));
      if(item.kind!=='tutorial'||favorite)actions.append(remove);
      else actions.append(button('收藏教程',async()=>{
        try{await mark(item.id,'favorite');onChange(item.id);}
        catch(e){feedback.textContent=e.message;}
      }));
      if(item.kind==='tutorial') {
        const del=button('删除本地教程',async()=>{
          if(!await confirm('删除本地教程？','该教程将移入备份，识谱产物保留。','删除教程'))return;
          del.disabled=true;
          try{await api('/api/learning-v5/resources/'+encodeURIComponent(item.id)+'?confirmed=true',{},'DELETE');notifyChange(item.id,'deleted');onChange(item.id);}
          catch(e){feedback.textContent=e.message;del.disabled=false;}
        });
        del.classList.add('danger');actions.append(del);
      }
      container.append(actions,feedback);
    }catch(e){
      status.textContent='资料加载失败：'+e.message;container.dataset.loaded='no';
      container.replaceChildren(status,button('重新读取',()=>{container.replaceChildren();detailsFor(container,entry,states,onChange)}));
    }
  }
  async function render(host,focusId) {
    const main=el('section',null,'coach-library');host.append(main);
    main.append(el('h1','收藏与课程'),el('p','保存的回答、课程和收藏的交互教程都在这里。','muted'));
    const nav=el('div',null,'learning-actions'),list=el('div'),status=statusNode();
    const destinations=el('div',null,'reading-links');
    destinations.append(a('教程目录','#/courses'),a('我的学习计划','#/study-plan'));
    main.querySelector('h1').after(destinations);
    nav.classList.add('reading-tabs');nav.setAttribute('aria-label','资料分类');nav.setAttribute('role','group');
    list.className='reading-shelf';
    main.append(nav,status,list);
    let filter='all',all=[],states={},offset=0,more=true,loading=false;
    const tabs={all:'全部',favorites:'仅收藏',research:'回答',course:'课程',collection:'资料集合',tutorial:'交互教程',other:'其他资料'};
    function show(){
      if(!main.isConnected)return;
      nav.replaceChildren();list.replaceChildren();
      for(const [key,label] of Object.entries(tabs)){
        const n=button(label,()=>{
          filter=key;show();nav.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
        });
        n.setAttribute('aria-pressed',String(key===filter));nav.append(n);
      }
      const items=all.filter(r=>filter==='all'||(r.display_kind||r.kind)===filter||(filter==='favorites'&&(r.kind==='research'||states[r.id]?.favorite))||(filter==='other'&&!['research','course','tutorial'].includes(r.kind)));
      if(!items.length){
        const box=el('section',null,'reading-empty');
        box.append(Academy.icon('favorites'),el('h2',all.length?'这个分类暂无内容。':'还没有收藏。'),
          el('p','可以从教练回答下保存，或收藏已生成的交互教程。','muted'));
        const actions=el('div',null,'learning-actions');
        actions.append(a('向教练提问','#/agent'),a('打开视频工作台','#/video'));
        box.append(actions);list.append(box);
      }
      for(const item of items){
        const box=el('details',null,'card saved-resource');box.dataset.resourceId=item.id;
        const summary=el('summary');
        summary.append(el('span',(states[item.id]?.favorite?'已收藏 · ':'')+(kinds[item.display_kind||item.kind]||'资料'),'reading-type'),el('strong',item.title),Academy.icon('next'));
        box.append(summary);
        const content=el('div');
        const open=()=>detailsFor(content,item,states,async (id,change='removed')=>{
          if(change==='removed'&&location.hash===url(id))history.replaceState(null,'','#/favorites');
          try{await load(true);status.textContent='已更新收藏与课程。';}catch(e){status.textContent=e.message;}
        });
        box.append(content);list.append(box);
        box.addEventListener('toggle',()=>{if(box.open)open();});
        if(item.id===focusId){box.open=true;open();}
      }
      if(more)list.append(button('加载更多',()=>load(false).catch(e=>status.textContent=e.message)));
    }
    async function load(reset) {
      if(loading)return;
      loading=true;
      status.textContent='正在读取收藏与课程…';
      if(reset){offset=0;all=[];}
      let data;
      try {data=await api('/api/learning-v5/library?limit=50&offset='+offset)}
      finally { loading=false }
      states=data.states;all.push(...data.items.filter(x=>!all.some(y=>y.id===x.id)));
      offset+=data.returned;more=data.has_more;status.textContent='';show();
    }
    try{
      await load(true);
      if(focusId&&!all.some(r=>r.id===focusId)){
        const one=await api('/api/learning-v5/resources/'+encodeURIComponent(focusId));
        if(!['research','course','tutorial'].includes(one.kind)&&!states[one.id]?.favorite)
          status.textContent='该资料尚未收藏，或收藏已经移除。';
        else {all.unshift(one);show();}
      }
    }catch(e){status.textContent='无法读取收藏与课程：'+e.message;list.append(button('重新读取',()=>load(true).catch(err=>status.textContent=err.message)));}
  }
  window.CoachLibrary={render,saveAnswer,confirm,confirmConversion,mark,notifyChange,url};
})();
