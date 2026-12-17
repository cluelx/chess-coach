/* Appearance and keyboard help are purely client side. Keep the existing forms and callbacks in app.js. */
(() => {
  const {node:n,icon,prefs,set}=Academy;
  function appearance(){
    const panel=n('section','display-preferences');
    panel.append(n('h2','','外观与棋盘'));
    const examples=n('div','display-example');
    const choices=n('div','display-options');
    const grid=n('div','display-grid');
    grid.append(choices,examples);panel.append(grid);
    for(const [key,name,values] of [
      ['theme','界面', {light:'浅色',dark:'深色'}],
      ['palette','棋盘',{academy:'棋院绿',classic:'经典',walnut:'胡桃木'}],
      ['pieces','棋子',{atelier:'棋院',classic:'经典'}],
      ['coords','坐标',{show:'显示',hide:'隐藏'}],
      ['nav','导航栏',{wide:'展开',narrow:'收起'}]
    ]){
      const line=n('div','display-row'),buttons=n('div','choice-row');
      buttons.setAttribute('role','group');buttons.setAttribute('aria-label',name);
      for(const [value,title] of Object.entries(values)){
        const b=n('button','',title);
        b.type='button';b.dataset.display=key;b.value=value;
        b.setAttribute('aria-pressed',String(prefs[key]===value));
        b.onclick=()=>set(key,value);
        buttons.append(b);
      }
      line.append(n('span','',name),buttons);choices.append(line);
    }
    const board=new Board(examples,{interactive:false});
    board.chess.move('e4');board.setLastMove('e2','e4');
    panel.refreshBoard=()=>board.render();
    const portable=!!window.chessDesktop?.isDesktop;
    const persistence=n('p','muted',portable?
      (window.chessDesktop?.saveAppearance?'外观保存在当前桌面档案，重启后会恢复。':'当前桌面运行时不支持自动保存，可用方案码恢复。'):
      '外观保存在当前浏览器和站点。更换端口或设备时，可用方案码恢复。');
    choices.append(persistence);
    panel.updatePersistence=ok=>{
      persistence.textContent=ok?'外观保存在当前桌面档案，重启后会恢复。':
        '这次未能写入桌面外观。可复制方案码备用。';
    };
    const transfer=n('details','display-transfer'),summary=n('summary','','外观方案码');
    const current=n('input');current.readOnly=true;current.setAttribute('aria-label','当前外观方案码');
    current.value=Academy.exportAppearance();current.onfocus=()=>current.select();
    const form=n('form'),input=n('input'),apply=n('button','btn sm','应用方案');
    input.autocomplete='off';input.spellcheck=false;input.placeholder='输入方案码';input.maxLength=18;
    input.setAttribute('aria-label','要恢复的外观方案码');apply.type='submit';
    const note=n('p','muted');note.setAttribute('role','status');
    form.onsubmit=e=>{
      e.preventDefault();
      if(!Academy.importAppearance(input.value)){note.textContent='方案码不正确，请核对完整的 CC2 方案码。';input.select();return}
      note.textContent='已应用。方案只包含外观设置，不涉及学习记录。';input.value='';
    };
    const row=n('label','','当前方案');row.append(current);
    form.append(input,apply);transfer.append(summary,row,form,note);transfer.open=portable;
    choices.append(transfer);panel.refreshPreset=()=>{current.value=Academy.exportAppearance()};
    return panel;
  }
  document.addEventListener('academy:display',event=>{
    const key=event.detail;
    for(const el of document.querySelectorAll('[data-display]'))if(el.dataset.display===key)
      el.setAttribute('aria-pressed',String(prefs[key]===el.value));
    document.querySelector('.display-preferences')?.refreshPreset?.();
    if(key==='pieces')document.querySelector('.display-preferences')?.refreshBoard?.();
  });
  document.addEventListener('academy:appearance-stored',event=>{
    document.querySelector('.display-preferences')?.updatePersistence?.(event.detail);
  });
  function mount(page,api,desktop){
    page.classList.add('preferences');
    const nav=n('nav','settings-jump');
    nav.setAttribute('aria-label','设置分组');
    const look=appearance(),about=n('section','academy-help');
    const info=n('p','muted','私人棋院 · 前端 V2.0 / '+(desktop?'Windows 桌面版':'浏览器版'));
    about.append(n('h2','','帮助与关于'),info);
    const help=n('dl','help-list');
    for(const [title,value] of [
      ['走棋','单击起点、终点，或拖动棋子。也可以用方向键定位，回车选择或落子，Esc 取消。'],
      ['复盘','左右方向键按步回放，导入 PGN 后可以查看评估曲线、失误证据和关联练习。'],
      ['AI 教练','拖动棋盘与对话之间的分隔线调整空间。双击分隔线恢复默认比例。'],
      ['本地数据','训练记录、对局和教练记忆在当前档案中管理；取消收藏不会删除识谱结果。']
    ])help.append(n('dt','',title),n('dd','',value));
    const actions=n('div','learning-actions');
    for(const [label,route] of [['查看记忆与棋局','profile'],['收藏与课程','favorites'],['视频工作台','video']]){
      const link=n('a','btn sm',label);link.href='#/'+route;actions.append(link);
    }
    about.append(help,actions);
    page.append(nav,look,about);
    const register=(panel,name,glyph)=>{
      panel.classList.add('settings-section');
      panel.tabIndex=-1;
      const jump=n('button');jump.type='button';jump.append(icon(glyph),name);
      jump.onclick=()=>{panel.focus({preventScroll:true});panel.scrollIntoView({block:'start'})};
      nav.append(jump);
    };
    register(look,'外观','sun');
    if(desktop)api('/api/desktop/info').then(d=>{if(d.version)info.append(' · 桌面运行时 '+d.version)}).catch(()=>{});
    return {add(panel,name,glyph){
      about.before(panel);register(panel,name,glyph);
    },ready(){register(about,'帮助与数据','help')}};
  }
  window.AcademySettings={mount};
})();
