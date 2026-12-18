/* Shared resource rendering and user-confirmed learning actions. No model HTML. */
(function(){
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  async function api(url,body,method){const r=await fetch(url,body===undefined?{}:{method:method||'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});let d;try{d=await r.json();}catch{throw Error('本地服务未确认操作完成，请稍后再试（HTTP '+r.status+'）。');}if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:JSON.stringify(d.detail||d));return d;}
  const note=(host,e)=>host.textContent=e.message||String(e);
  function safeLink(value){try{const u=new URL(value,location.origin);if(['http:','https:'].includes(u.protocol)&&!u.username&&!u.password)return u.href;}catch{}return null;}
  function resourceCard(r,{conversationId,proposal}={}){
    const card=el('section',null,'card learning-resource');card.dataset.resourceId=r.id;
    const kindLabel={engine:'Stockfish 推演',article:'本地知识',web:'在线网页',video:'在线视频',tutorial:'交互教程',puzzle:'战术练习',game:'历史棋局',opening:'开局参考线路'};
    card.append(el('small',r.content_type==='praxis'?'Praxis 引擎证据':kindLabel[r.kind]||'学习资源','muted'),el('h4',r.title||'资源'),el('p',r.excerpt||r.summary||''));
    if(r.match_scores){
      const m=r.match_scores;
      card.append(el('p',m.exact===10?'完全相同的局面':'相似局面 · 兵形重合 '+Math.round(m.pawn_structure*50)+'% · 布局重合 '+Math.round(m.layout*100)+'% · 子力重合 '+Math.round(m.material*100)+'%','muted'));
    }
    if(r.source?.startsWith('catalog_')||r.source==='previous_search')card.append(el('p',(r.source==='previous_search'?'历史检索':'视频目录 · '+r.source.slice(8))+' · 仅按标题初筛，未验证当前可用性','muted'));
    if(r.reason)card.append(el('p','推荐理由 · '+r.reason));
    if(r.merged)card.append(el('p','打开棋盘后，从起点选择各条变化。相同前缀已合并，分支末端有开局名称。'));
    else if(r.pgn)card.append(el('p',r.pgn));
    const metadata=[r.platform,r.author,r.duration&&('时长 '+r.duration),r.level,r.view_count&&('播放 '+r.view_count)].filter(Boolean);
    if(metadata.length)card.append(el('small',metadata.join(' · '),'muted'));
    if(r.thumbnail&&safeLink(r.thumbnail)?.startsWith('https://')){
      const cover=el('button','加载封面','btn sm');
      cover.onclick=()=>{const img=el('img');img.referrerPolicy='no-referrer';img.alt=r.title;img.style.maxWidth='100%';img.src=safeLink(r.thumbnail);cover.replaceWith(img);};
      card.append(cover);
    }
    if(r.response_chars)card.append(el('small','网页工具返回约 '+r.response_chars+' 字符，含元数据，不能确认全文覆盖。','muted'));
    if(r.fetch_status)card.append(el('p',r.fetch_status==='returned'?'已取回内容，引用以实际片段为准':'已取得详情索引，正文较长未直接返回','muted'));
    else if(r.source==='WebSearch')card.append(el('p','依据搜索结果的标题和摘要，未核验完整内容。','muted'));
    const status=el('p','','muted'),actions=el('div',null,'learning-actions');status.setAttribute('role','status');
    const bundledReading=r.kind==='tutorial'&&/^first-game:\d+$/.test(r.source_id||'')&&/^\/#\/first-game\?section=\d+$/.test(r.local_url||'');
    let url=r.local_url||r.url;
    if(r.kind==='tutorial'&&r.local_url&&r.start_s==null&&r.positions?.[0]?.node_id){const u=new URL(r.local_url,location.origin);u.searchParams.set('tree',r.positions[0].tree_id);u.searchParams.set('node',r.positions[0].node_id);url=u.href;}
    if(r.kind==='tutorial'&&r.local_url&&r.start_s!=null){const u=new URL(r.local_url,location.origin);u.searchParams.set('t',String(r.start_s));const position=r.positions?.[0];if(position){u.searchParams.set('tree',position.tree_id);u.searchParams.set('node',position.node_id);}url=u.href;card.append(el('p',`片段 ${Math.floor(r.start_s/60)}:${String(Math.floor(r.start_s%60)).padStart(2,'0')} 起`,'muted'));}
    const href=safeLink(url||'');
    if(url&&href){const open=el('a',r.kind==='tutorial'?'打开交互教程':r.kind==='video'?'观看原视频':'打开资源','btn sm');open.href=href;
      if(new URL(href).origin!==location.origin){open.target='_blank';open.rel='noopener noreferrer';}open.onclick=()=>api('/api/learning-v5/resources/'+r.id+'/opened',{}).catch(()=>{});actions.append(open);}
    if(r.source_url&&safeLink(r.source_url)){const source=el('a','原始来源','btn sm');source.href=safeLink(r.source_url);source.target='_blank';source.rel='noopener noreferrer';actions.append(source);}
    if(r.quality)card.append(el('p',({project_authored:'项目原创讲解',machine_generated_evidence_not_human_annotation:'机器生成的引擎证据，未经人工教学审校',needs_source_review:'来源与使用条件待审查',needs_review:'教程棋谱待复核',community_opinion_not_verified:'社区问答观点，需结合棋规和引擎证据判断',opening_reference_line_not_complete_theory:'开局库中的参考线路，并非完整理论讲解'})[r.quality]||'质量标记：'+r.quality,'muted'));
    if(r.kind==='game'||r.kind==='puzzle'||(r.kind==='tutorial'&&!bundledReading)||r.has_board){
      const board=el('button','进入分析棋盘','btn sm');board.onclick=async()=>{try{
        const data=await api('/api/learning-v5/resources/'+r.id+'/board',{});
        window.AnalysisBoard?.captureReturn?.();
        sessionStorage.setItem('cc-analysis-source',JSON.stringify({session:data,source:data.source}));
        if(location.hash==='#/analysis')window.AnalysisBoard.render(document.querySelector('#app'));else location.hash='#/analysis';
      }catch(e){note(status,e);}};actions.append(board);
    }
    if(r.kind==='puzzle'){const practice=el('a','开始练习','btn sm');practice.href='#/training?resource_id='+encodeURIComponent(r.id);actions.append(practice);}
    if(window.AcademyAssignments&&r.id){const holder=el('div');actions.append(holder);
      AcademyAssignments.action(holder,{kind:'resource',ref:r.id});
    }
    if(r.kind==='video'&&!conversationId){
      const star=el('button','收藏','btn sm');
      star.onclick=async()=>{star.disabled=true;try{await CoachLibrary.mark(r.id,'favorite');status.textContent='已收藏，可在收藏与课程里查看。';}
        catch(e){note(status,e)}finally{star.disabled=false}};
      actions.append(star);
    }
    const originalVideo=r.kind==='video'?r.url:r.kind==='tutorial'?r.source_url:null;
    if(originalVideo&&safeLink(originalVideo)){
      const convert=el('button','转换为本地棋谱','btn sm');
      convert.type='button';
      convert.onclick=async()=>{
        convert.disabled=true;status.textContent='正在核对原站分集、模型与识谱组件，不会下载…';
        try{
          const pre=await api('/api/learning-v5/resources/'+r.id+'/conversion-preflight',{});
          if(!pre.can_start){status.textContent=pre.reason;return;}
          status.textContent=pre.reason;
          const description=pre.pipeline+'。第 '+pre.part+' 集，原站标注 '+pre.duration_s+' 秒。'+
             ' 请确认你有权处理该内容；任务可取消。';
          const settings=await window.CoachLibrary.confirmConversion(description);
          if(!settings)return;
          const cid=(typeof conversationId==='function'?conversationId():conversationId)||'';
          const j=await api('/api/learning-v5/video-jobs',{resource_id:r.id,conversation_id:cid,confirmed:true,
            keep_video:settings.keepVideo});
          status.replaceChildren(document.createTextNode(j.reused?(j.local_playback===false?'已复用旧教程。本地视频未保留，可回放棋谱、阅读字幕或打开原视频；没有重新下载。':'已复用已有任务或结果。'):'已在后台开始转换。'));
          const link=el('a','打开视频工作台','btn sm');link.href='#/video';status.append(link);
          window.dispatchEvent(new Event('learning-jobs-changed'));
        }catch(e){note(status,e);}
        finally{convert.disabled=false;}
      };
      actions.append(convert);
    }
    if(r.compatibility==='unknown')card.append(el('p','识谱兼容性未知；链接可访问性尚未核验。','muted'));
    for(const w of r.warnings||[])card.append(el('p',typeof w==='string'?w:JSON.stringify(w),'muted'));
    if(r.kind==='tutorial'&&!bundledReading){const remove=el('button','删除本地教程','btn sm');remove.onclick=async()=>{if(!confirm('删除此教程？相关任务会归档，生成页面移入备份目录，保留已有识谱产物。'))return;try{await api('/api/learning-v5/resources/'+r.id+'?confirmed=true',{},'DELETE');card.replaceChildren(el('p','教程已删除，关联学习记录保留。'));}catch(e){note(status,e);}};actions.append(remove);}
    card.append(actions,status);return card;
  }
  async function renderTasks(host){
    const standalone=host.id==='app';
    if(standalone)host.classList.add('study-resources');
    host.replaceChildren(el(standalone?'h1':'h2','我的学习资源'));
    try{const data=await api('/api/learning-v5/tasks');host.append(el('p',data.completion_policy,'muted'));
      if(!data.items.length){
        const box=el('div',null,'reading-empty');
        box.append(Academy.icon('courses'),el('h3','还没有待学资料'),el('p','在教练的文章、视频、教程或棋局卡片上，点击「加入学习计划」。'));
        const link=el('a','打开 AI 教练','btn sm');link.href='#/agent';
        box.append(link);host.append(box);
      }
      for(const t of data.items){const wrap=el('section',null,'card');wrap.append(el('h3',t.goal),el('p',t.reason),el('p',`预计 ${t.minutes} 分钟 · ${t.status}`));
        if(t.resource)wrap.append(resourceCard(t.resource));else wrap.append(el('p','来源已失效；历史学习记录保留。'));
        const feedback=el('textarea');feedback.setAttribute('aria-label','学习反馈');feedback.value=t.feedback;feedback.placeholder='学习反馈（可选）';feedback.maxLength=1000;
        const done=el('button',t.status==='completed'?'恢复待学习':'标记完成','btn sm');done.onclick=async()=>{if(!confirm('确认更新学习状态？打开链接本身不会记为完成。'))return;try{await api('/api/learning-v5/tasks/'+t.id,{status:t.status==='completed'?'pending':'completed',feedback:feedback.value,confirmed:true},'PUT');await renderTasks(host);}catch(e){alert(e.message);}};
        wrap.append(feedback,done);host.append(wrap);
      }
    }catch(e){host.append(el('p',e.message));}
  }
  async function questionnaire(host,current){
    const a={...current.answers},panel=el('section',null,'card learning-questionnaire');host.replaceChildren(panel);
    panel.append(el('h2','先认识你'),el('p','只需三项，也可跳过。保存不会生成或替换计划。'));
    const field=(parent,key,title,options=null)=>{const l=el('label',title),f=el(options?'select':'input');f.setAttribute('aria-label',title);if(options)for(const x of options)f.add(new Option(x,x));if(options&&a[key]&&!options.includes(a[key]))f.add(new Option(a[key],a[key]));f.value=a[key]??(options?'不知道':'');if(key==='minutes_per_day'){f.type='number';f.min=1;f.max=480;}f.oninput=()=>a[key]=key==='minutes_per_day'?(f.value?Number(f.value):null):f.value;l.append(f);parent.append(l);return f;};
    field(panel,'level','当前水平',['不知道','从零开始','会下棋，想少漏子','有棋谱，想系统复盘']);field(panel,'goal','学习目标');field(panel,'minutes_per_day','每天可投入分钟数');
    const more=el('details');more.append(el('summary','可选：开局和学习偏好'));for(const [k,t]of [['white_openings','常用执白开局'],['black_openings','执黑应对'],['weaknesses','薄弱环节'],['time_control','常用时限'],['notes','其他偏好']])field(more,k,t);panel.append(more);
    const go=el('button','保存学习档案','btn primary'),skip=el('button','暂时跳过','btn');panel.append(go,skip);
    async function write(skipped){go.disabled=skip.disabled=true;try{const d=await api('/api/learning-v5/preferences',{...(skipped?current.answers:a),revision:current.revision,skipped},'PUT');panel.replaceChildren(el('h2',skipped?'已跳过，可以自由学习':'学习档案已保存'),el('p',[d.answers.level,d.answers.goal,d.answers.minutes_per_day?d.answers.minutes_per_day+' 分钟/天':''].filter(Boolean).join(' · ')||'可随时补填'));const c=el('button','请教练为我制定计划','btn primary');c.onclick=()=>AcademyExperience.ask('请根据我的学习档案制定一份可执行的混合学习计划。我的目标：'+(d.answers.goal||'从基础开始')+'；每天 '+(d.answers.minutes_per_day||'未指定')+' 分钟。');const l=el('a','先自由探索','btn');l.href='#/first-game';panel.append(el('p','当前计划不变。要调整时可再请教练。'),c,l);}catch(e){go.disabled=skip.disabled=false;panel.append(el('p',e.message));}}
    skip.onclick=()=>write(true);go.onclick=()=>{if(!panel.querySelector('input[type=number]').reportValidity())return;write(false)};
  }
  async function home(host,onSummary){
    // 新用户问卷在推荐练习下方展开，可跳过或收起。
    const slot=host.querySelector('[data-home-direction]');
    const panel=el('section',null,'home-direction');
    if(slot)slot.replaceWith(panel);else host.prepend(panel);
    const box=el('details',null,'home-direction-box'),summary=el('summary'),body=el('div',null,'hd-body');
    const title=el('span','我的学习方向','hd-title'),hint=el('span','','hd-hint'),caret=el('span','›','hd-caret');
    caret.setAttribute('aria-hidden','true');
    summary.append(title,hint,caret);box.append(summary,body);panel.append(box);
    const phase={opening:'开局',middlegame:'中局',endgame:'残局'};
    try{
      const data=await api('/api/learning-v5/summary');if(!panel.isConnected)return;
      onSummary?.(data);
      const goal=data.preferences.answers.goal,cats=data.categories.items;
      hint.textContent=goal||cats.map(m=>`${phase[m.phase]||m.phase} ${Math.round(m.mean_loss_cp)}`).join(' · ')||'还没设学习目标，展开填写';
      if(goal)body.append(el('p',goal));
      const actions=el('div',null,'learning-actions');
      const edit=el('button','设置学习需求','btn sm');edit.onclick=()=>questionnaire(body,data.preferences);actions.append(edit);
      for(const [text,href] of [['继续训练','#/training'],['学习资源','#/learning-plan'],['与教练讨论','#/agent']]){const a=el('a',text,'btn sm');a.href=href;actions.append(a);}
      body.append(actions);
      for(const m of cats)body.append(el('p',`${phase[m.phase]||m.phase}：${m.games} 盘、${m.samples} 个用户着样本；平均损失 ${Math.round(m.mean_loss_cp)} cp（描述性统计）`,'muted'));
      if(data.preferences.status==='new'){
        box.open=true;await questionnaire(body,data.preferences);
      }
    }catch(e){hint.textContent='学习摘要暂不可用';body.append(el('p',e.message,'muted'));}
  }
  window.LearningSystem={api,resourceCard,renderTasks,home};
})();
