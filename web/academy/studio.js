/* Only board display and local trial lines. Existing Chess and CoachBridge own legality and model actions. */
(() => {
 const {node:n,icon,button,prefs,set}=Academy;
 function create(chat,changed) {
   const table=n('section','studio'),head=n('div','studio-head'),title=n('h1','','AI 教练');
   const views=n('div','studio-views');
   views.setAttribute('role','group');views.setAttribute('aria-label','教练布局');
   const focusBoard=button('analysis','放大棋盘',()=>focus('board'));
   const focusChat=button('agent','放大对话',()=>focus('chat'));
   const reset=button('split','恢复布局',()=>{set('split',48);set('focus','both');layout()});
   reset.title='恢复默认双栏（48 : 52）';
   const focus=value=>{set('focus',prefs.focus===value?'both':value);layout()};
   views.append(focusBoard,focusChat,reset);head.append(title,views);
   const body=n('div','studio-body'),desk=n('section','studio-left'),grip=n('div','studio-grip');
   const frame=n('div','studio-position'),info=n('div','studio-info'),who=n('strong'),source=n('span');
   desk.setAttribute('aria-label','对话棋盘');desk.id='studio-chess';chat.id='studio-chat';
   const transport=n('div','studio-tools'),moves=n('div','studio-notation'),note=n('p','studio-note');
   note.setAttribute('role','status');
   const board=new Board(frame,{interactive:true});
   let original=null,history=[],index=0,serial=0,initial=board.fen,snapshot=null,side='white',isTrial=false;
   const first=button('first','回到起点',()=>seek(0),true),back=button('prev','上一步',()=>seek(index-1),true);
   const next=button('next','下一步',()=>seek(index+1),true),last=button('last','最后一步',()=>seek(history.length),true);
   const flip=button('flip','翻转棋盘',()=>{side=side==='white'?'black':'white';board.setOrientation(side);send()},true);
   const restore=button('reset','恢复原局面',()=>load(original,true),true);
   const analyse=button('analysis','在分析棋盘打开',()=>{
     const game=replay(index);
     const data=index?{type:'pgn',pgn:game.pgn(),selected_ply:index}:{type:'fen',fen:board.fen};
     window.AnalysisBoard.open(data,side,{route:'#/agent',label:'返回教练'});
   },true);
   const step=n('span','studio-index');
   transport.append(first,back,step,next,last,flip,restore,analyse);
   info.append(who,source);desk.append(info,frame,transport,moves,note);
   grip.tabIndex=0;
   for(const [key,value] of Object.entries({role:'separator','aria-label':'调整棋盘与教练对话宽度','aria-orientation':'vertical','aria-controls':'studio-chess studio-chat','aria-valuemin':30,'aria-valuemax':70}))grip.setAttribute(key,String(value));
   grip.title='拖动调整，双击复位；也可使用左右方向键';
   grip.append(icon('grip'));
   body.append(desk,grip);table.append(head,body);
   function layout() {
     table.dataset.focus=prefs.focus;
     focusBoard.setAttribute('aria-pressed',String(prefs.focus==='board'));
     focusChat.setAttribute('aria-pressed',String(prefs.focus==='chat'));
     ratio(prefs.split);
   }
   function ratio(value){
     table.style.setProperty('--left-share',value+'%');
     grip.setAttribute('aria-valuenow',String(value));
     grip.setAttribute('aria-valuetext','棋盘占 '+value+'%');
   }
   let drag=null;
   const clamp=x=>Math.max(30,Math.min(70,Math.round(x)));
   grip.onpointerdown=e=>{
     if(e.button!==0||!e.isPrimary)return;
     drag={id:e.pointerId,area:body.getBoundingClientRect(),value:prefs.split};
     grip.setPointerCapture(e.pointerId);table.classList.add('resizing');e.preventDefault();
   };
   grip.onpointermove=e=>{
     if(!drag||drag.id!==e.pointerId)return;
     drag.value=clamp((e.clientX-drag.area.left)*100/drag.area.width);
     ratio(drag.value);
   };
   grip.onlostpointercapture=grip.onpointerup=grip.onpointercancel=e=>{
     if(!drag||drag.id!==e.pointerId)return;
     table.classList.remove('resizing');set('split',drag.value);drag=null;
   };
   grip.ondblclick=()=>{set('split',48);layout()};
   grip.onkeydown=e=>{
     const target={ArrowLeft:prefs.split-2,ArrowRight:prefs.split+2,Home:30,End:70,Enter:48}[e.key];
     if(target===undefined)return;
     e.preventDefault();set('split',clamp(target));layout();
   };
   function replay(end){
     const game=new Chess(initial);
     for (const h of history.slice(0,end))game.move({from:h.from,to:h.to,promotion:h.promotion});
     return game;
   }
   function send(){
     if(original && !isTrial && index===0) snapshot={...original,orientation:side};
     else snapshot={route:'#/agent',revision:'studio:'+ ++serial+':'+Date.now(),initial,fen:board.fen,orientation:side,
       history:history.slice(0,index).map(m=>m.from+m.to+(m.promotion||'')),ply:index};
     changed(snapshot);
   }
   function update(tell=true){
     who.textContent=(board.turn==='w'?'白方':'黑方')+(board.chess.in_checkmate()?'被将死':board.chess.in_draw()?' · 和棋':board.chess.in_check()?'应将':'走棋');
     source.textContent=isTrial||index>0?'本地试走':(original?.fen?'来自上一局面':'初始局面');
     step.textContent=index+' / '+history.length;
     first.disabled=back.disabled=index===0;
     next.disabled=last.disabled=index>=history.length;
     moves.replaceChildren();
     if(!history.length)moves.append(n('span','muted','可直接走棋。提问时会附上当前局面。'));
     const startTurn=initial.split(' ')[1],startNo=Number(initial.split(' ')[5])||1;
     history.forEach((m,i)=>{
       const turn=startTurn==='b'?i+1:i;
       const b=n('button','studio-move',(turn%2===0?(startNo+turn/2)+'. ':i===0?startNo+'… ':'')+m.san);
       b.type='button';b.onclick=()=>seek(i+1);
       if(index===i+1)b.setAttribute('aria-current','step');moves.append(b);
     });
     const current=moves.querySelector('[aria-current]');
     if(current)moves.scrollTop=current.offsetTop-moves.clientHeight/2+current.offsetHeight/2;
     if(tell)send();
   }
   function seek(num) {
     index=Math.max(0,Math.min(history.length,num));
     board.setFen(replay(index).fen());
     const m=history[index-1];if(m)board.setLastMove(m.from,m.to);
     note.textContent='';update();
   }
   function load(context,force=false) {
     if(!force&&snapshot&&context&&snapshot.revision===context.revision&&snapshot.fen===context.fen){update(false);return}
     original=context?.fen?context:null;
     initial=original?.fen||new Chess().fen();
     if(!new Chess().validate_fen(initial).valid){original=null;initial=new Chess().fen()}
     history=[];index=0;isTrial=false;side=original?.orientation==='black'?'black':'white';
     board.setOrientation(side);board.setFen(initial);
     const final=original?.history?.at(-1);if(/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(final||''))board.setLastMove(final.slice(0,2),final.slice(2,4));
     note.textContent='';update();
   }
   board.onMove=move=>{
     history.splice(index);history.push(move);index++;
     isTrial=true;note.textContent='';update();
   };
   function preview(san){
     const plain=san.replace(/\d+\.(?:\.\.)?/g,' ').trim().split(/\s+/);
     if(!plain.length||plain.length>300)throw Error('这段棋谱过长，请在分析棋盘中打开。');
     let parsed=null;
     for(const fen of [...new Set([board.fen,initial,new Chess().fen()])]){
       const game=new Chess(fen),line=[];
       try{for(const token of plain){
         const m=game.move(token);if(!m)break;line.push(m);
       }}catch{}
       if(line.length===plain.length){parsed={fen,line};break}
     }
     if(!parsed)throw Error('棋谱与当前局面不匹配，已保留原棋盘。');
     if(history.length&&!confirm('在棋盘预览这段棋谱？当前试走将被替换，原始棋局不变。'))return;
     initial=parsed.fen;history=parsed.line;isTrial=true;
     set('focus','both');layout();seek(1);note.textContent='已校验 '+history.length+' 个半回合。可逐步回放或恢复原局面。';
   }
   return {mount(host,context){body.append(chat);host.append(table);layout();load(context);board.render()},preview};
 }
 window.AcademyStudio={create};
})();
