/* Shared first-screen actions and stable, version-specific reading progress. */
(() => {
  const n=(tag,text,cls)=>{const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cls)x.className=cls;return x;};
  const api=(route,body,method)=>window.LearningSystem.api('/api/academy'+route,body,method);
  const link=(text,href)=>{const a=n('a',text,'btn sm');a.href=href;return a;};
  const button=(text,fn,cls='btn sm')=>{const b=n('button',text,cls);b.type='button';b.onclick=()=>fn(b);return b;};
  function status(){
    const x=n('p',null,'muted');x.setAttribute('role','status');return x;
  }
  function action(host,descriptor,{name,sections=[]}={}){
    const nav=n('div',null,'learning-actions academy-assignment');
    const msg=status(), add=button(name||'加入学习计划',()=>apply(descriptor), 'btn primary');
    nav.append(add,msg);host.append(nav);
    if(sections.length){
      const extra=n('details'),body=n('div');
      extra.append(n('summary','修改安排（可选）'),body);
      const fields=sections.map(s=>{
        const l=n('label',s.title),c=n('input');c.type='checkbox';c.value=s.key;c.checked=true;l.prepend(c);body.append(l);return c;
      });
      const whole=n('select');whole.setAttribute('aria-label','课程任务编排');whole.add(new Option('按日程自动安排','default'));
      whole.add(new Option('合成一项整课任务','whole'));whole.add(new Option('拆成章节任务','chapters'));body.append(whole);
      body.append(button('按新选定章节加入',()=>{
        const chapters=fields.filter(x=>x.checked).map(x=>x.value);
        if(!chapters.length){msg.textContent='请至少选择一章。';return}
        return apply({...descriptor,chapters,arrangement:whole.value});
      }));
      nav.append(extra);
    }
    if(!name){
      add.disabled=true;
      api('/assignment-state').then(s=>{add.textContent=s.active?'加入学习计划':'创建学习安排并加入';}).catch(()=>{}).finally(()=>{add.disabled=false;});
    }
    async function apply(details){
      add.disabled=true;msg.textContent='正在安排…';
      try {
        const response=await api('/assign',details);
        const dates=[...new Set(response.tasks.map(t=>t.date))];
        msg.replaceChildren(document.createTextNode((response.receipt?'已加入学习计划。':'已在学习计划。')+
          ' '+response.plan_title+' · '+dates.join('、')+' · '+response.tasks.length+' 项 '),
          link('查看计划位置',response.route));
        if(response.receipt)msg.append(button('撤销这次加入',async b=>{
          b.disabled=true;
          try{const z=await api('/assign/'+response.receipt+'/undo',{});msg.replaceChildren(document.createTextNode('已撤销这次加入。 '),link('打开学习计划',z.route));}
          catch(err){msg.textContent=err.message;}
          finally{b.disabled=false;}
        }));
      }catch(err){msg.textContent=err.message;}
      finally{add.disabled=false;}
    }
    return nav;
  }
  async function read(key){return api('/section-progress?key='+encodeURIComponent(key));}
  async function position(key,step){return api('/section-progress',{key,step,complete:false},'PUT');}
  function progress(host,key,{getStep=()=>0,restore}={}){
    const nav=n('nav',null,'learning-actions academy-shared-progress'),info=status();
    let state=null;
    const done=button('标记本节学完',async b=>{
      b.disabled=true;
      try {
        const r=await api('/section-progress',{key,step:getStep(),complete:true},'PUT');
        state=await read(key);draw();
        info.append(document.createTextNode(r.updated_plan_tasks?' 已同步到 '+r.updated_plan_tasks+' 个计划任务。':' 进度已保存。'));
      }catch(err){info.textContent=err.message;}
      finally{b.disabled=!!state?.progress?.completed_at;}
    });
    function draw(){
      const at=state?.progress?.completed_at,plan=state?.plan;
      done.disabled=!!at;done.textContent=at?'本节已学完':'标记本节学完';
      info.replaceChildren(document.createTextNode(at?'已学完 · '+new Date(at*1000).toLocaleString('zh-CN')+'。 ': '本节尚未标记学完。 '));
      if(plan)info.append(document.createTextNode('已入计划 · '+[...new Set(plan.tasks.map(t=>t.date))].join('、')+' '),link('返回对应学习计划',plan.route));
    }
    nav.append(done,info);host.append(nav);
    read(key).then(s=>{
      if(!nav.isConnected)return;
      state=s;draw();if(s.progress?.last_opened&&restore)restore(s.progress.step);
    }).catch(e=>{if(nav.isConnected)info.textContent=e.message;});
    return nav;
  }
  window.AcademyAssignments={action,progress,read,position,link,button};
})();
