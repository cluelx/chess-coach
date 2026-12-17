/* Private Academy: UI preferences only. Runs synchronously before the first stylesheet. */
(() => {
  'use strict';
  const html = document.documentElement;
  const defaults = {theme:'light', nav:'wide', split:48, focus:'both', palette:'academy', pieces:'atelier', coords:'show'};
  const options = {theme:['light','dark'], nav:['wide','narrow'], focus:['both','board','chat'],
    palette:['academy','classic','walnut'], pieces:['atelier','classic'], coords:['show','hide']};
  const valid = (key,value) => key==='split' ? Number.isFinite(value)&&value>=30&&value<=70 : options[key]?.includes(value);
  const preference = 'chess_coach_display_v2';
  const prefs={...defaults};
  // The desktop host retains an ephemeral partition. It persists only the
  // validated appearance code, separate from learning data and credentials.
  const presetKeys=Object.keys(options);
  const exportAppearance=()=> 'CC2-'+presetKeys.map(k=>options[k].indexOf(prefs[k])).join('')+'-'+prefs.split;
  function decodeAppearance(input) {
    const data=/^CC2-(\d{6})-(\d{2})$/.exec(input.trim().toUpperCase());
    if(!data)return null;
    const next=Object.fromEntries(presetKeys.map((k,i)=>[k,options[k][Number(data[1][i])]]));
    next.split=Number(data[2]);
    return Object.entries(next).every(([key,value])=>valid(key,value)) ? next : null;
  }
  function importAppearance(input) {
    const next=decodeAppearance(input);
    if(!next)return false;
    Object.assign(prefs,next);
    changed(Object.keys(next));
    return true;
  }
  const native=window.chessDesktop;
  const restored=decodeAppearance(native?.appearance||'');
  if(restored)Object.assign(prefs,restored);
  // Current-origin values are newer after a same-process navigation.
  try {
    const saved = JSON.parse(localStorage.getItem(preference)||'{}');
    for(const k of Object.keys(defaults)) if(valid(k,saved[k])) prefs[k]=saved[k];
  } catch {}
  function paint() {
    for (const k of ['theme','nav','palette','pieces','coords']) html.dataset[k]=prefs[k];
    html.style.colorScheme=prefs.theme;
  }
  function changed(keys) {
    paint();
    try{localStorage.setItem(preference,JSON.stringify(prefs))}catch{}
    native?.saveAppearance?.(exportAppearance())
      .then(result=>{
        document.dispatchEvent(new CustomEvent('academy:appearance-stored',{detail:result?.ok===true}));
      }).catch(()=>{
        document.dispatchEvent(new CustomEvent('academy:appearance-stored',{detail:false}));
      });
    for(const key of keys)document.dispatchEvent(new CustomEvent('academy:display',{detail:key}));
  }
  function set(key,value) {
    if(!valid(key,value))return;
    prefs[key]=value;
    changed([key]);
  }
  paint();
  const icons = {
  "home": "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z",
  "ask": "M3 4h18v14H3zM14 4v14M6 9h5M6 12h3M17.5 8v6",
  "agent": "M3 4h18v12H9l-5 4v-4H3ZM8 10h.1M12 10h.1M16 10h.1",
  "training": "M5 5h14v16H5zM9 3h6v4H9zM8 13l2.7 2.7L16 10",
  "library": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 17.5h7M17.5 14v7",
  "favorites": "M5 3h14v18l-7-5-7 5zM9 7h6",
  "courses": "M12 6q-4-3-10-1v14q5-2 10 1 5-3 10-1V5q-6-2-10 1v14",
  "openings": "M5 3a2 2 0 1 0 .1 0M19 3a2 2 0 1 0 .1 0M12 17a2 2 0 1 0 .1 0M5 7v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7M12 12v5",
  "analysis": "M3 3h18v18H3zM3 9h18M3 15h18M9 3v18M15 3v18M11 11h2v2h-2z",
  "review": "M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v5l4 2",
  "video": "M3 5h18v14H3ZM10 9l5 3-5 3ZM6 2h12",
  "profile": "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
  "settings": "M4 6h5m4 0h7M4 12h9m4 0h3M4 18h2m4 0h10M13 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM17 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM10 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z",
  "moon": "M20.5 14.5A9 9 0 0 1 9.5 3.4a9 9 0 1 0 11 11.1Z",
  "sun": "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5",
  "collapse": "M3 4h18v16H3ZM9 4v16M16 9l-3 3 3 3",
  "expand": "M3 4h18v16H3ZM9 4v16M13 9l3 3-3 3",
  "arrow": "M4 12h16m-6-6 6 6-6 6",
  "next": "m9 5 7 7-7 7",
  "prev": "m15 5-7 7 7 7",
  "first": "M5 5v14m13-14-8 7 8 7",
  "last": "M19 5v14M6 5l8 7-8 7",
  "check": "m4 12 5 5 11-11",
  "plus": "M12 4v16M4 12h16",
  "close": "m5 5 14 14M19 5 5 19",
  "flip": "M4 10a8 8 0 0 1 14-4l2 3m0-5v5h-5M20 14a8 8 0 0 1-14 4l-2-3m0 5v-5h5",
  "reset": "M3 4v6h6M3 10a9 9 0 1 1 2 8",
  "split": "M3 4h18v16H3Zm9 0v16",
  "maximize": "M3 10V4h6M15 4h6v6M21 14v6h-6M9 20H3v-6",
  "shrink": "M9 4v6H3m12-6v6h6m0 4h-6v6m-6 0v-6H3",
  "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 6v6l4 2",
  "chart": "M4 4v16h16M7 15l4-5 4 2 5-7",
  "folder": "M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v10H3ZM3 10h18",
  "photo": "M3 4h18v16H3ZM3 16l5-5 6 6 3-3 4 4M17 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0Z",
  "send": "M12 20V4m-7 7 7-7 7 7",
  "pin": "M9 4h6l1 5 3 3v2H5v-2l3-3ZM12 14v7",
  "note": "M5 3h14v13l-5 5H5zM14 21v-5h5M9 8h6M9 12h3",
  "copy": "M9 9h12v12H9zM15 5V3H3v12h2",
  "help": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM9 9a3 3 0 1 1 4 2.8q-1 .4-1 2M12 17h.01",
  "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
  "attention": "M12 3 2 21h20ZM12 10v4m0 3h.01",
  "grip": "M10 5v14m4-14v14",
  "redo": "M20 5v6h-6m6 0a9 9 0 0 0-17 4",
  "undo": "M4 5v6h6M4 11a9 9 0 0 1 17 4"
};
  function icon(name) {
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    for(const [k,v] of Object.entries({'class':'glyph','viewBox':'0 0 24 24',width:20,height:20,fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',focusable:'false'}))svg.setAttribute(k,v);
    const line=document.createElementNS(svg.namespaceURI,'path');
    line.setAttribute('d',icons[name]||icons.help);svg.append(line);return svg;
  }
  function node(tag,cls,text){
    const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;
  }
  function button(name,text,action,iconOnly=false){
    const b=node('button',iconOnly?'btn icon-only':'btn');b.type='button';b.setAttribute('aria-label',text);
    b.append(icon(name));if(iconOnly)b.title=text;else b.append(node('span','',text));
    b.onclick=action;return b;
  }
  function init(){
    document.querySelectorAll('[data-icon]').forEach(n=>n.prepend(icon(n.dataset.icon)));
    const theme=document.getElementById('theme-toggle'),collapse=document.getElementById('nav-toggle');
    function label(b,i,text){
      if(!b)return;
      b.replaceChildren(icon(i),node('span','rail-label',text));
      b.setAttribute('aria-label',text);b.title=text;b.dataset.tip=text;
    }
    function sync(){
      const dark=prefs.theme==='dark',narrow=prefs.nav==='narrow';
      label(theme,dark?'sun':'moon',dark?'切换浅色':'切换深色');
      label(collapse,narrow?'expand':'collapse',narrow?'展开导航':'收起导航');
      collapse?.setAttribute('aria-expanded',String(!narrow));
    }
    sync();
    document.addEventListener('academy:display',sync);
    if(theme)theme.onclick=()=>set('theme',prefs.theme==='light'?'dark':'light');
    if(collapse)collapse.onclick=()=>set('nav',prefs.nav==='wide'?'narrow':'wide');
    const rail=document.querySelector('.academy-rail');
    if(rail){
      const tip=node('span','rail-tooltip');tip.hidden=true;tip.setAttribute('aria-hidden','true');document.body.append(tip);
      const hide=()=>{tip.hidden=true};
      function show(e){
        const b=e.target.closest('[data-tip]');if(!b||!b.querySelector('.rail-label')||b.querySelector('.rail-label').getClientRects().length)return hide();
        const r=b.getBoundingClientRect();tip.style.top=Math.min(innerHeight-22,Math.max(22,r.top+r.height/2))+'px';tip.style.left=(r.right+14)+'px';
        tip.textContent=b.dataset.tip;tip.hidden=false;
      }
      rail.addEventListener('pointerover',show);rail.addEventListener('focusin',show);
      for(const t of ['pointerleave','focusout','click','scroll'])rail.addEventListener(t,hide,true);
      document.addEventListener('keydown',e=>{if(e.key==='Escape')hide()});
      const jump=document.getElementById('skip-navigation');
      if(jump)jump.onclick=()=>document.getElementById('app')?.focus();
    }
    requestAnimationFrame(()=>requestAnimationFrame(()=>html.classList.add('ui-ready')));
  }
  document.addEventListener('DOMContentLoaded',init,{once:true});
  // Electron does not implement prompt(). Keep the original browser dialog contract.
  function ask(title,initial=''){
    if(!window.chessDesktop?.isDesktop)return Promise.resolve(window.prompt(title,initial));
    return new Promise(resolve=>{
      const d=node('dialog','academy-ask'),form=node('form'),heading=node('h2','',title);
      d.setAttribute('aria-label',title);form.method='dialog';
      const input=node(/记忆/.test(title)?'textarea':'input');input.autofocus=true;input.required=true;
      input.value=initial;input.setAttribute('aria-label',title);
      const controls=node('div','learning-actions');
      const cancel=node('button','btn','取消'),ok=node('button','btn primary','确认');
      cancel.type='button';cancel.onclick=()=>d.close('cancel');
      ok.value='confirm';ok.type='submit';
      controls.append(cancel,ok);form.append(heading,input,controls);d.append(form);document.body.append(d);
      d.onclose=()=>{const result=d.returnValue==='confirm'?input.value:null;d.remove();resolve(result)};
      d.showModal();input.select();
    });
  }
  window.Academy={prefs,set,icon,node,button,ask,exportAppearance,importAppearance};
})();
