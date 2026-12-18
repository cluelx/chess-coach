/* One lesson, two shells: the app supplies an endpoint; the offline build supplies the exact same JSON. */
(function (global) {
  "use strict";
  const rootPath = "/static/first-game/";
  const names = {p:"兵", n:"马", b:"象", r:"车", q:"后", k:"王"};
  const glyphs = {
    left: "M15 6l-6 6 6 6", right: "M9 6l6 6-6 6",
    start: "M4 4v6h6 M4.4 9C5.6 4.9 11 2.7 15.6 5s6 8.2 2.9 12.1S9 21.5 5.8 17.2",
    down: "M6 9l6 6 6-6", book: "M3 5q4-2 9 1 5-3 9-1v14q-4-2-9 1-5-3-9-1z M12 6v14"
  };
  function icon(key) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    const path = document.createElementNS(svg.namespaceURI,"path");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    path.setAttribute("d",glyphs[key]);svg.append(path);svg.classList.add("fg-icon");
    return svg;
  }
  function node(tag,cls,text) {
    const n=document.createElement(tag);
    if (cls) n.className=cls;
    if (text!=null) n.textContent=text;
    return n;
  }
  function action(cls,label,key,fn,hide=false) {
    const b=node("button","fg-action "+cls);
    b.type="button";b.title=label;b.setAttribute("aria-label",label);
    if(key) b.append(icon(key));
    if(!hide) b.append(node("span","",label));
    b.addEventListener("click",fn);
    return b;
  }
  function pad(n){return String(n).padStart(2,"0");}
  function clock(s){return pad(Math.floor(s/60))+":"+pad(Math.floor(s%60));}
  function moveName(m) {
    return (m.side==="white"?"白":"黑")+names[m.piece.toLowerCase()]+
      " "+m.uci.slice(0,2)+(m.capture?" × ":" → ")+m.uci.slice(2,4)+
      (m.uci.length>4?" ＝ "+names[m.uci[4]]:"");
  }
  function build(target,data,pieces,resume=null) {
    let pendingSave=Promise.resolve();
    const chapters=data.chapters;
    if(data.schema!==1 || !chapters?.length)throw Error("这份课程数据不完整。");
    let section=0,step=0;
    const bar=node("header","fg-header");
    const id=node("div","fg-identity");
    const mark=node("span","fg-emblem");mark.setAttribute("aria-hidden","true");
    id.append(mark,node("span","",data.title.split("：")[0]),node("small","","CHESS COACH"));
    const selector=node("nav","fg-nav");
    selector.setAttribute("aria-label","知识点");
    const picker=node("label","fg-picker");
    const menu=node("select","fg-chapters");
    menu.setAttribute("aria-label","跳到知识点");
    chapters.forEach((ch,i)=>{
      const option=node("option","",pad(i+1)+"　"+ch.title);
      option.value=String(i);menu.append(option);
    });
    picker.append(icon("book"),menu,icon("down"));
    const prior=action("fg-prior","上一个知识点","left",()=>go(section-1,0),true);
    const following=action("fg-following","下一个知识点","right",()=>go(section+1,0),true);
    menu.onchange=()=>go(Number(menu.value),0);
    selector.append(prior,picker,following);bar.append(id,selector);
    const layout=node("div","fg-layout");
    const boardWrap=node("div","fg-stage");
    const surface=node("div","fg-board");
    surface.setAttribute("role","img");
    surface.setAttribute("tabindex","0");
    const message=node("div","fg-message");
    const turn=node("span","fg-turn");
    const progress=node("span","fg-progress");
    message.append(turn,progress);
    boardWrap.append(surface,message);
    const detail=node("section","fg-detail");
    const eyebrow=node("div","fg-eyebrow");
    const tag=node("span","fg-tag"),time=node("span","fg-time");
    time.title="在配套视频中的位置，无需下载视频";
    eyebrow.append(tag,time);
    const heading=node("h1","fg-heading");
    const copy=node("div","fg-copy");copy.setAttribute("aria-live","polite");
    const sub=node("strong","fg-move-title");
    const body=node("p","fg-body");
    copy.append(sub,body);
    const moves=node("section","fg-score");
    moves.setAttribute("aria-label","棋谱");
    const jump=node("button","fg-first","起始局面");
    jump.type="button";jump.onclick=()=>go(section,0);
    const caption=node("div","fg-caption");
    caption.append(node("strong","","棋谱"),jump);
    const list=node("div","fg-list");
    moves.append(caption,list);
    const controls=node("div","fg-controls");
    const reset=action("fg-reset","重新开始","start",()=>go(section,0));
    reset.title="回到本节起始局面";
    const prev=action("fg-prev","上一着","left",()=>back());
    const next=action("fg-next","下一着","right",()=>forward());
    controls.append(reset,prev,next);
    detail.append(eyebrow,heading,copy,moves,controls);
    layout.append(boardWrap,detail);
    target.replaceChildren(bar,layout);
    const board=new Board(surface,{fen:chapters[0].fen, pieceBase:pieces || rootPath+"pieces/"});
    function back(){
      if(step) go(section,step-1);
      else if(section)go(section-1,chapters[section-1].moves.length);
    }
    function forward(){
      if(step<chapters[section].moves.length)go(section,step+1);
      else if(section<chapters.length-1)go(section+1,0);
    }
    function prepare(ch) {
      heading.textContent=ch.title;tag.textContent="第 "+pad(section+1)+" / "+pad(chapters.length)+" 节　·　"+ch.tag;
      menu.value=String(section);
      prior.disabled=section===0;following.disabled=section===chapters.length-1;
      list.replaceChildren();
      ch.moves.forEach((m,i)=>{
        const button=node("button","fg-move");
        button.type="button";button.dataset.step=i+1;
        const label=(m.side==="white"?"白":"黑");
        button.append(node("small","",m.moveNumber+(m.side==="white"?".":"…")),
                      node("span","fg-side "+m.side,label),node("b","",m.san));
        button.title=moveName(m);
        button.setAttribute("aria-label","第"+m.moveNumber+"回合，"+moveName(m)+"，"+m.san);
        button.onclick=()=>go(section,i+1);list.append(button);
      });
    }
    function go(s,p) {
      if(!Number.isInteger(s)||!chapters[s]||!Number.isInteger(p)||p<0||p>chapters[s].moves.length)return;
      const redraw=section!==s||!list.children.length;
      const ch=chapters[s],m=ch.moves[p-1],state=m||ch;
      section=s;step=p;
      if(global.AcademyExperience){pendingSave=pendingSave.catch(()=>{}).then(()=>global.AcademyExperience.save('position','first-game',{section:s,step:p})).catch(e=>{if(target.isConnected)global.AcademyExperience.err(target,e)});}
      if(redraw)prepare(ch);
      if(global.AcademyAssignments){
        if(!target.querySelector('.academy-shared-progress')||redraw){
          target.querySelector('.academy-shared-progress')?.remove();target.querySelector('.academy-assignment')?.remove();
          global.AcademyAssignments.action(target,{kind:'first-game',ref:'intro',chapters:['first-game:'+s]},{name:'将本节加入学习计划'});
          global.AcademyAssignments.progress(target,'first-game:'+s,{getStep:()=>step});
        }
        if(p>0)global.AcademyAssignments.position('first-game:'+s,p).catch(()=>{});
      }
      target.dataset.section=String(s);target.dataset.ply=String(p);
      target.dataset.fen=state.fen;
      // All replay operations use the project's original Board. No remote service or video is needed.
      board.setFen(state.fen);
      if(m)board.setLastMove(m.uci.slice(0,2),m.uci.slice(2,4));
      board.setMarks(state.marks||[]);
      board.setArrows(state.arrows||[]);
      const end=m?.mate?"将死，白方胜":m?.stalemate?"逼和，双方和棋":"";
      const side=state.fen.split(" ")[1]==="w"?"白":"黑";
      const title=m?moveName(m):ch.label;
      const desc=m?m.comment:ch.note;
      turn.textContent=end||("轮到"+side+"方"+(m?.check?" · 将军":""));
      turn.dataset.color=end?"end":side;
      surface.setAttribute("aria-label",ch.title+"，"+title+"。"+turn.textContent);
      progress.textContent=(p?"第 "+p+" / ":"共 ")+ch.moves.length+" 步";
      sub.textContent=title;body.textContent=desc;
      time.textContent="视频 "+clock(state.start);
      jump.setAttribute("aria-pressed",String(p===0));
      Array.from(list.children).forEach((b,i)=>b.setAttribute("aria-pressed",String(i===p-1)));
      const first=p===0,last=p===ch.moves.length;
      reset.disabled=first;
      prev.disabled=first&&!section;next.disabled=last&&section===chapters.length-1;
      [[prev,first&&section?"上一节":"上一着"],[next,last?(next.disabled?"已读完":"下一节"):"下一着"]].forEach(([b,txt])=>{
        b.querySelector("span").textContent=txt;b.setAttribute("aria-label",txt);b.title=txt;
      });
    }
    // Only this lesson handles keys; leaving the hash route removes all handlers.
    target.addEventListener("keydown",e=>{
      if(e.target===menu||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey)return;
      if(e.key==="ArrowRight"||e.key==="ArrowLeft"){
        e.preventDefault();e.key==="ArrowRight"?forward():back();
      } else if(e.key==="Home"){e.preventDefault();go(section,0);}
    });
    const sr=Number.isInteger(resume?.section)&&resume.section>=0&&resume.section<chapters.length?resume.section:0;
    go(sr,Number.isInteger(resume?.step)&&resume.step>=0&&resume.step<=chapters[sr].moves.length?resume.step:0);
  }
  async function mount(host,options={}) {
    const slot=node("article","fg-lesson");slot.setAttribute("aria-label","国际象棋入门");
    slot.append(node("p","fg-body","正在准备棋盘…"));host.replaceChildren(slot);
    try {
      let data=options.data;
      if(!data) {
        const r=await fetch(rootPath+"course.zh-CN.json",{credentials:"same-origin"});
        if(!r.ok)throw Error("课程读取失败（"+r.status+"）。");
        data=await r.json();
      }
      if(slot.parentNode!==host)return;
      const resume=global.AcademyExperience?await global.AcademyExperience.read('position','first-game').catch(()=>null):null;
      const raw=new URLSearchParams(location.hash.split('?')[1]||'').get('section');const saved=raw!==null&&/^[0-9]{1,2}$/.test(raw)?await global.AcademyAssignments?.read('first-game:'+Number(raw)).catch(()=>null):null;
      const initial=raw!==null&&/^[0-9]{1,2}$/.test(raw)?{section:Number(raw),step:saved?.progress?.step||0}:resume;
      if(slot.isConnected){build(slot,data,options.pieces,initial);global.AcademyStudyBoard?.tools(slot,()=>slot.dataset.fen,()=>slot.querySelector('h1')?.textContent||'入门课');if(global.AcademyPlans?.taskContext())slot.append(global.AcademyPlans.back());}
    } catch (err) {
      if(slot.parentNode!==host)return;
      slot.replaceChildren(node("p","fg-body","无法打开这节课。"+err.message));
      throw err;
    }
  }
  global.FirstGame=Object.freeze({mount});
})(window);

