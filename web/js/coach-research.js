/* Pure intent preview, shared by the sidebar and the full page. No network before confirmation. */
(function(global){
  function preview(question,scope='mixed'){
    const local=/仅(?:查|搜索|用)?本地|只(?:查|用|搜|搜索|看)?本地|不(?:要|用)?联网|不用网络|别联网|不要上网|local[- ]only|offline/i.test(question);
    if(local)scope='local';
    if(/^关于《.*请根据可读取的原文解释/.test(question))return null;
    const games=/败局|输掉|输棋|总是输|最近.*(?:棋局|失误|表现|开局|对局|错误)|历史.*(?:分析|判断|对局|棋局)|共同问题/.test(question);
    const study=/推荐.*开局|比较.*开局|学习.*西西里|系统(?:性)?学|深入研究|全面|专题|想学|打算学|准备学|研究一下|学习.*(?:体系|防御|开局)|哪个开局|比较.*适合|适合.*开局/.test(question);
    const sources=/相似局面|类似局面|相同局面|搜寻|[找搜查].*(?:资源|教程|资料|文章|视频|教材|课程|网站|书籍|讲解)|(?:搜索|搜集|检索|上网|联网查|查找|帮我找|推荐.*(?:视频|文章|书|资料|课程|教程)|继续.*研究|找一些|找几个|找点|[Bb]站.*视频|[整制]理.*资料)|\b(?:research|search|find videos)\b/i.test(question);
    const course=/(?:制定|生成|安排|设计|规划).*(?:课程|学习计划|学习路线)/.test(question);
    if(!games&&!study&&!sources&&!course)return null;
    const fields=[];
    if(games&&!/(?:\d+|[一二三四五六七八九十]+)\s*(?:盘|场|局|天|周|月)|全部|所有|本周|上周|本月|上月|今天|昨天|\d{4}[-./年]/.test(question)){
      fields.push(['分析范围',['最近 10 盘','最近 30 盘','最近一周','最近一个月','全部历史']]);
    }
    if(study&&/西西里|防御|防卫/.test(question)&&!/执白|执黑|白方|黑方|对抗|双方|应对/.test(question)){
      fields.push(['学习视角',['执黑使用','执白应对','双方都学']]);
    }
    const steps=[];
    const similar=/相似|类似|同一局面|相同局面|同样局面/.test(question);
    if(similar)steps.push('按当前局面检索个人对局和本地教程，分别列出完全相同及仅兵形、子力相似的例子');
    if(games)steps.push('按指定范围检查个人对局，说明分析覆盖、统计分母和典型局面，仅使用已保存分析');
    if(study)steps.push('参考棋力与开局经验，按知识点整理学习顺序');
    if(study&&/开局|体系|防御|变例|西西里/.test(question)&&scope!=='online'&&!/只.*(?:视频|网站)/.test(question))
      steps.push('查询标准开局库，列出主要变例与可点击棋谱');
    const bili=/B *站|哔哩哔哩|bilibili/i.test(question);
    if(similar&&!/联网|上网|推荐|网上/.test(question))scope='local';
    if(!/不用.*资料|不需要.*资料|不要.*推荐|只分析|仅分析/.test(question)){
      if(scope!=='online')steps.push(bili?'查找已有 B 站教程':'检索本地教程与知识库，阅读相关正文');
      if(scope!=='local')steps.push(bili?'搜索 B 站视频，按标题、简介和章节筛选':'联网搜索相关视频和网页，优先 B 站，阅读可访问正文');
      steps.push('去重并按知识点排序，说明推荐理由、来源和缺口');
    }else scope='local';
    if(course)steps.push('提出课程草案，等待确认，不写入正式课程');
    return {fields,steps,scope};
  }

  async function confirmPlan(question,scope){
    // A concrete plan/tutorial can be drafted from the learner's local catalogue.
    // Do not open a general research wizard or silently expand the requested scope.
    const direct=/制定.{0,12}计划|制订.{0,12}计划|调整计划|计划.{0,8}为什么|创建分章节|创建.{0,8}教程|只改写成果|我想学伦敦体系/.test(question);
    const localVideos=scope==='local'&&/找.{0,12}视频/.test(question)&&!/(上网|联网查|深入研究|系统性)/.test(question);
    if((direct||localVideos)&&!/(深入研究|系统学习|联网搜|搜集资料)/.test(question))return {scope:'local',plan:''};
    const plan=preview(question,scope);
    if(!plan)return {scope,plan:''};
    const dialog=document.createElement('dialog');
    dialog.className='coach-plan';dialog.setAttribute('aria-label','确认研究计划');
    const form=document.createElement('form');
    form.method='dialog';
    const add=(tag,text,parent=form)=>{
      const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
    };
    add('h3',plan.fields.length?'确认研究范围与计划':'确认研究计划');
    add('p',question.slice(0,240));
    const fields=plan.fields.map(([title,choices])=>{
      const label=add('label',title);
      const select=add('select','',label);select.required=true;
      select.add(new Option('请选择',''));
      for(const choice of choices)select.add(new Option(choice,choice));
      return [title,select];
    });
    const editor=add('textarea',plan.steps.join('\n'));
    editor.setAttribute('aria-label','修改执行步骤');editor.maxLength=1600;editor.required=true;
    editor.rows=Math.max(4,plan.steps.length+2);
    let web;
    if(plan.scope==='mixed'){
      const label=add('label','允许联网搜索和阅读网页');
      web=add('input','',label);web.type='checkbox';web.checked=true;
      const webStep=plan.steps.find(x=>x.startsWith('联网')||x.startsWith('搜索 B 站'));
      web.onchange=()=>{
        if(web.checked&&webStep&&!editor.value.includes(webStep))editor.value+='\n'+webStep;
        if(!web.checked)editor.value=editor.value.split('\n').filter(x=>!x.startsWith('联网')&&!x.startsWith('搜索 B 站')).join('\n');
      };
    }else add('p',plan.scope==='local'?'仅本地，不联网':'仅在线资料');
    add('p','可直接修改步骤。下载、转化和正式课程需另外确认。');
    const actions=add('div','');actions.className='learning-actions';
    const cancel=add('button','取消',actions);cancel.type='button';cancel.className='btn';cancel.onclick=()=>dialog.close();
    const start=add('button','确认并开始',actions);start.value='start';start.className='btn primary';
    form.onsubmit=e=>{if(!editor.value.trim())e.preventDefault();};
    dialog.append(form);document.body.append(dialog);
    await new Promise(resolve=>{dialog.onclose=resolve;dialog.showModal();});
    const accepted=dialog.returnValue==='start';
    dialog.remove();
    if(!accepted)return null;
    return {scope:web&&(!web.checked||!/(?:联网|互联网|网站|网页|B 站|B站|YouTube|上网)/i.test(editor.value))?'local':plan.scope,
      plan:[...fields.map(([title,select])=>title+'：'+select.value),editor.value.trim()].join('\n')};
  }
  global.CoachResearch={preview,confirmPlan};
})(globalThis);
