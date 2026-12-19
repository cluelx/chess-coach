/* Shared analysis board: immutable source tree + separate user/engine branches. */
(function () {
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const label = (tag, cls, text) => el(tag, cls, text);
  async function request(path, options) {
    const response = await fetch(path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = data.detail;
      throw Error(typeof detail === "string" ? detail : JSON.stringify(detail || data || "请求失败"));
    }
    return data;
  }
  const post = (path, body) => request(path, {
    method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify(body),
  });

  function readPreset() {
    try {
      const raw = sessionStorage.getItem("cc-analysis-source");
      if (!raw) return null;
      sessionStorage.removeItem("cc-analysis-source");
      return JSON.parse(raw);
    } catch { return null; }
  }

  function captureReturn() {
    const fields=[...document.querySelectorAll('#app input:not([type=password]):not([type=file]),#app textarea,#app select')].map((n,index)=>({index,value:n.value,checked:n.checked}));
    sessionStorage.setItem('cc-analysis-return-ui',JSON.stringify({route:location.hash,scroll:scrollY,fields}));
  }
  function restoreReturn() {
    let state;try{state=JSON.parse(sessionStorage.getItem('cc-analysis-return-ui'));}catch{return;}
    if(!state||!location.hash.startsWith(state.route.split('?')[0]))return;
    let attempts=0;
    const timer=setInterval(()=>{if(++attempts>30){clearInterval(timer);return;}const fields=document.querySelectorAll('#app input:not([type=password]):not([type=file]),#app textarea,#app select');
      if(fields.length<state.fields.length||attempts<3)return;
      for(const saved of state.fields){const n=fields[saved.index];if(n){n.value=saved.value;if(n.type==='checkbox')n.checked=saved.checked;}}
      scrollTo(0,state.scroll);clearInterval(timer);
    },100);
  }
  function open(source, orientation, returnContext) {
    captureReturn();
    sessionStorage.setItem("cc-analysis-source", JSON.stringify({
      source, orientation: orientation || "white", return_context: returnContext || {},
    }));
    const already = location.hash === "#/analysis";
    location.hash = "#/analysis";
    if (already && window.AnalysisBoard) window.AnalysisBoard.render(document.querySelector("#app"));
  }

  function render(app) {
    window.__analysisDispose?.();
    app.replaceChildren();
    const page = el("section", "analysis-board-page");
    const head = el("header","analysis-heading");
    head.append(label("h1", "", "共享分析棋盘"),
      label("p", "lead", "导入一段棋谱，或从初始局面开始。试走与引擎变化不会覆盖原谱。"));
    app.append(page);
    page.append(head);

    const start = el("div", "analysis-entry");
    const preview = el("div","analysis-sample");
    const form = el("div", "analysis-form");
    const type = el("select", "btn sm");
    type.add(new Option("FEN 局面", "fen"));
    type.add(new Option("PGN 棋谱", "pgn"));
    type.add(new Option("题目 ID（隐藏解答）", "puzzle"));
    type.add(new Option("棋谱树 JSON", "tree"));
    const orientation = el("select", "btn sm");
    orientation.add(new Option("白方在下", "white"));
    orientation.add(new Option("黑方在下", "black"));
    const fen = el("input");
    fen.placeholder = "完整 FEN";
    const pgn = el("textarea", "pgn");
    pgn.placeholder = "粘贴 PGN（可含注释、NAG 和变化）";
    pgn.style.minHeight = "110px";
    const puzzle = el("input");
    puzzle.placeholder = "本地题目 ID";
    const openButton = label("button", "btn primary", "打开");
    openButton.type = "button";
    const formStatus = label("p", "muted", "");
    formStatus.setAttribute("role", "status");
    const formRow = el("div", "board-tools");
    formRow.append(type, orientation, openButton);
    const inputs = el("div");
    inputs.append(fen, pgn, puzzle);
    const launch=label("button","btn primary","从初始局面开始");
    launch.type="button";launch.append(Academy.icon("arrow"));
    launch.onclick=()=>{type.value="fen";fen.value=new Chess().fen();syncInputs();openButton.click()};
    form.append(label("h2","","打开局面"),formRow, inputs, formStatus,launch);
    for(const [field,name] of [[type,"来源类型"],[orientation,"棋盘朝向"],[fen,"FEN 局面"],[pgn,"PGN 棋谱或棋谱树"],[puzzle,"本地题目 ID"]])field.setAttribute("aria-label",name);
    start.append(preview,form);page.append(start);

    function syncInputs() {
      fen.hidden = type.value !== "fen";
      pgn.hidden = !["pgn","tree"].includes(type.value);
      puzzle.hidden = type.value !== "puzzle";
    }
    type.onchange = syncInputs;
    syncInputs();

    let preset = readPreset();
    if (preset?.source) {
      type.value = preset.source.type || "fen";
      orientation.value = preset.orientation || "white";
      fen.value = preset.source.fen || "";
      pgn.value = preset.source.pgn || (preset.source.tree?JSON.stringify(preset.source.tree):"");
      puzzle.value = preset.source.puzzle_id || "";
      syncInputs();
    }

    const workspace = el("div");
    page.append(workspace);

    openButton.onclick = async () => {
      openButton.disabled = launch.disabled = true;
      formStatus.textContent = "正在校验源棋谱…";
      try {
        const body = {type: type.value, orientation: orientation.value,
          return_context: preset?.return_context || {}};
        if (type.value === "fen") body.fen = fen.value.trim();
        if (type.value === "pgn") body.pgn = pgn.value;
        if (type.value === "tree") body.tree = JSON.parse(pgn.value);
        if (type.value === "puzzle") body.puzzle_id = puzzle.value.trim();
        if(preset?.source?.type==="tree"){body.type="tree";body.tree=preset.source.tree;}
        body.exploration_history = preset?.source?.exploration_history || [];
        body.selected_history = preset?.source?.selected_history || [];
        body.selected_ply = preset?.source?.selected_ply ?? preset?.return_context?.ply ?? 0;
        const session = preset?.session || await post("/api/analysis-board/session", body);
        if(preset?.orientation)session.orientation=preset.orientation;
        if(preset?.return_context)session.return_context=preset.return_context;
        formStatus.textContent = "源棋谱已加载，只读。";
        if(page.isConnected)renderSession(session);
      } catch (e) { formStatus.textContent = e.message; }
      finally { openButton.disabled = launch.disabled = false; preset=null; }
    };

    function renderSession(session) {
      if(!page.isConnected)return;
      page.classList.add("analysis-ready");preview.replaceChildren();preview.hidden=true;
      window.__analysisDispose?.();
      workspace.replaceChildren();
      const sourceBar = el("div", "analysis-source");
      const sourceText = label("p", "muted",
        `源：${session.source.type} · 哈希 ${session.source.hash.slice(0, 12)}… · 只读 · ${Object.keys(session.nodes).length} 个节点`);
      sourceBar.append(sourceText);
      const original=el('details'), originalSummary=label('summary','','完整来源棋谱');original.append(originalSummary,label('pre','',session.source.pgn || session.source.fen || nodesText(session)));sourceBar.append(original);
      function nodesText(s){return Object.values(s.nodes).filter(n=>n.san).map(n=>n.san).join(' ');}
      if(session.source.type==='puzzle'&&!session.solution){
        const reveal=label('button','btn sm','查看解法并分析');
        reveal.onclick=async()=>{
          if(reveal.disabled||!confirm('查看解法会结束独立练习状态，继续？'))return;
          reveal.disabled=true;
          try{
            const shown=await post('/api/analysis-board/reveal',{type:'puzzle',puzzle_id:session.source.puzzle_id,confirmed:true});
            if(sourceBar.isConnected)renderSession(shown);
          }catch(e){status.textContent='未能读取解法：'+e.message;reveal.disabled=false;}
        };
        sourceBar.append(reveal);
      }
      if (session.return_context?.route) {
        const back = label("button", "btn sm", session.return_context.label?.trim() || "返回打开位置");
        back.onclick = () => {
          const context = session.return_context;
          sessionStorage.setItem("cc-review-context",JSON.stringify(context));
          setTimeout(restoreReturn,150);
          if (context.route === "#/review" && context.review_id) {
            const params = new URLSearchParams();
            params.set("review_id", context.review_id);
            if (context.ply != null) params.set("ply", context.ply);
            location.hash = "#/review?" + params.toString();
          } else {
            if(context.route.startsWith("#/"))location.hash=context.route;
            else {const url=new URL(context.route,location.origin);if(url.origin===location.origin)location.href=url.href;}
          }
        };
        sourceBar.append(back);
      }
      workspace.append(sourceBar);

      form.hidden=true;head.querySelector(".lead").hidden=true;
      const loadAnother=label("button","btn sm","加载其他棋谱");loadAnother.onclick=()=>{form.hidden=!form.hidden;};sourceBar.append(loadAnother);
      const layout = el("div", "analysis-board-layout");

      const left = el("div","analysis-left");
      const right = el("div","analysis-right");
      layout.append(left, right);
      workspace.append(layout);

      const boardHost = el("div");
      const evalBar = el("div", "analysis-eval-bar");
      const evalText = label("span", "analysis-eval-text", "待分析");

      const controls = el("div", "board-tools");
      const flip = label("button", "btn sm", "翻转棋盘");
      const reset = label("button", "btn sm", "回到源局面");
      const clear = label("button", "btn sm", "清空自建分支");
      flip.prepend(Academy.icon("flip"));clear.classList.add("danger");
      const status = label("p", "muted", "");
      status.setAttribute("role", "status");
      const pvBox = el("div", "analysis-pv");
      left.append(boardHost, controls, status);
      const engine=el("section","analysis-engine");
      const engineHead=el("div","analysis-engine-head");
      engineHead.append(label("h2","","引擎评估"),evalText);
      const track=el("div","analysis-track");track.append(label("span","","白方"),evalBar,label("span","","黑方"));
      engine.append(engineHead,track);right.append(engine);
      evalBar.setAttribute("role","img");evalBar.setAttribute("aria-label","等待引擎分析");

      const treeBox = el("div");
      const moveBox = el("div", "analysis-move-list");
      const detailBox = el("div");
      right.append(label("h2", "", "变化树"), treeBox, label("h3", "", "当前线路"), moveBox, detailBox);
      if (session.solution_message) right.append(label("p", "muted", session.solution_message));
      if (session.solution?.length) {
        const revealBox = el("p", "", "已揭示解答：" + session.solution.join(" "));
        right.append(revealBox);
      }

      const immutableSource = JSON.parse(JSON.stringify(session));
      const nodes = structuredClone(session.nodes);
      const rootId = session.root_id;
      let selectedId = session.selected_id || rootId;
      let revision = 0;
      let requestSeq = 0;
      let realtimeId = null;
      let pollTimer = null;
      const cache = new Map();

      const board = new Board(boardHost, {
        fen: nodes[rootId].fen, orientation: session.orientation, interactive: true,
        onMove(move) { addUserMove(move); },
      });

      const liveHost = el("div","analysis-live");engine.append(liveHost,pvBox);
      const live = LiveAnalysis({host:liveHost, position:()=>({initial:nodes[rootId].fen,history:historyOf(selectedId)}),
        onResult:result=>applyAnalysis(result,selectedId)});
      window.__analysisDispose=()=>live.destroy();
      const previous=label('button','btn sm','后退'), next=label('button','btn sm','前进');
      previous.prepend(Academy.icon('prev'));next.append(Academy.icon('next'));
      previous.onclick=()=>{if(nodes[selectedId].parent_id)selectNode(nodes[selectedId].parent_id);};
      next.onclick=()=>{if(childrenOf(selectedId)[0])selectNode(childrenOf(selectedId)[0]);};
      const decode=label('button','btn sm','Decode 当前变化');controls.append(previous,next,flip,reset,clear,decode);
      decode.onclick=async()=>{
        decode.disabled=true;status.textContent='计算已有变化的概念…';
        try {
          const sourceId=selectedId,path=pathOf(selectedId);
          const result=await post('/api/analysis-board/decode',{initial:nodes[rootId].fen,history:historyOf(selectedId),node_ids:[rootId,...path.map(n=>n.id)]});
          for(const node of result.lines[0].positions)if(nodes[node.source_node_id])nodes[node.source_node_id].decode=node;
          if(selectedId!==sourceId){status.textContent="上条变化已解析；当前局面已改变。";return;}
          detailBox.replaceChildren(label('p','',`已保存 ${result.lines[0].positions.length} 个局面的完整概念数据 · 搜索 0 次`));
          const details=el('details'), summary=label('summary','','概念及变化');details.append(summary);
          const pre=label('pre','',JSON.stringify(result.lines[0].positions.map(n=>({ply:n.ply,concepts:n.concept_observations,deltas:n.concept_deltas})),null,2));details.append(pre);detailBox.append(details);
          status.textContent='Decode 完成';
        }catch(e){status.textContent=e.message;}finally{decode.disabled=false;}
      };
      const keyboard=e=>{if(!page.isConnected||e.defaultPrevented||e.isComposing||e.target.closest?.(".coach-sidebar")||document.querySelector("dialog[open]"))return; if(/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return;if(e.key==='ArrowLeft'){e.preventDefault();previous.click();}if(e.key==='ArrowRight'){e.preventDefault();next.click();}};
      document.addEventListener('keydown',keyboard);
      window.__analysisDispose=()=>{live.destroy();document.removeEventListener('keydown',keyboard);};

      function pathOf(id) {
        const path = [];
        let node = nodes[id];
        while (node && node.parent_id) {
          path.unshift({ uci: node.uci, id: node.id, san: node.san });
          node = nodes[node.parent_id];
        }
        return path;
      }
      function historyOf(id) { return pathOf(id).map(item => item.uci); }
      function childrenOf(id) { return (nodes[id]?.children || []).filter(child => nodes[child]); }

      function selectNode(id, { analyse = true } = {}) {
        if (!nodes[id]) return;

        selectedId = id;
        revision++;
        const node = nodes[id];
        previous.disabled=!node.parent_id;
        next.disabled=!childrenOf(id).length;
        evalBar.removeAttribute("title");evalBar.setAttribute("aria-label","等待引擎分析");
        board.setFen(node.fen);
        if (node.uci) board.setLastMove(node.uci.slice(0, 2), node.uci.slice(2, 4));
        board.setArrows([]);
        renderTree();
        renderMoves();
        const cursor=treeBox.querySelector(".variation-tree .current,.variation-tree [aria-current]");
        if(cursor){
          const box=cursor.closest(".variation-tree");
          if(box)box.scrollLeft=cursor.offsetLeft-box.clientWidth/2+cursor.offsetWidth/2;
        }
        detailBox.replaceChildren();
        if (node.origin !== "source") detailBox.append(label("p", "muted", `当前节点：${node.origin === "engine" ? "引擎假设" : "用户试走"} ${node.san}`));
        evalText.textContent='待分析';delete evalText.dataset.fen;evalBar.style.setProperty('--white-share','50%');pvBox.replaceChildren();
        if(cache.has(id))applyAnalysis(cache.get(id),id);
        live.changed();
        sessionStorage.setItem('cc-analysis-active', JSON.stringify({...session,nodes,selected_id:id,orientation:board.orientation}));
      }

      function renderTree() {
        treeBox.replaceChildren();
        const view = {};
        for (const [id, node] of Object.entries(nodes)) {
          view[id] = {
            san: (node.san || "起点") + (node.origin === "user" ? " · 试走" : node.origin === "engine" ? " · 引擎" : ""), ply: node.ply, parentId: node.parent_id,
            children: (node.children || []).filter(child => nodes[child]), isMainline: node.mainline,
            conceptMarks: [], label: node.origin,
          };
        }
        treeBox.append(VariationTree({
          nodes: view, currentNodeId: selectedId,
          onSelect(id) { selectNode(id); },
        }));
      }

      function renderMoves() {
        moveBox.replaceChildren();
        const path = pathOf(selectedId);
        for (const item of path) {
          const b = label("button", "btn sm", item.san);
          b.type = "button";
          b.onclick = () => selectNode(item.id);
          if(item.id===selectedId)b.setAttribute("aria-current","step");
          moveBox.append(b);
        }
        const children = childrenOf(selectedId);
        if (children.length) moveBox.append(label("span", "muted", "后续："));
        for (const childId of children) {
          const node = nodes[childId];
          const b = label("button", "btn sm", `${node.san}${node.origin === "engine" ? "（引擎）" : ""}`);
          b.type = "button";
          b.onclick = () => selectNode(childId);
          moveBox.append(b);
        }
      }

      function applyAnalysis(result, nodeId) {
        if (nodeId !== selectedId) return;
        cache.set(nodeId,result);evalText.dataset.fen=result.fen;
        if (result.status !== "ok") {
          evalText.textContent = result.status === "unavailable" ? "引擎不可用" : result.status;
          return;
        }
        evalText.textContent = `${result.eval} · d${result.depth}${result.cache?.hit ? " · 缓存" : ""}`;
        const pct = Math.max(2, Math.min(98, result.scores?.win_chance_white ?? 50));
        evalBar.style.setProperty("--white-share", pct + "%");
        evalBar.title = `白方胜率 ${result.scores?.win_chance_white ?? "?"}%`;
        evalBar.setAttribute("aria-label",evalBar.title);
        pvBox.replaceChildren();
        if (result.best_uci) {
          board.setArrows([{ from: result.best_uci.slice(0, 2), to: result.best_uci.slice(2, 4), color: "green" }]);
        }
        const title = label("p", "", `推荐：${result.best_san || "—"} · 深度 ${result.depth} · MultiPV ${result.multipv}`);
        pvBox.append(title);
        if (result.pv_san?.length) {
          const row = el("div", "board-tools");
          result.pv_san.forEach((san, index) => {
            const b = label("button", "btn sm", san);
            b.type = "button";
            b.onclick = () => playPv(result.pv_san.slice(0, index + 1));
            row.append(b);
          });
          pvBox.append(row);
        }
        if (result.pv_san?.length) {
          const play = label("button", "btn sm primary", "在树上预览引擎假设线");
          play.onclick = () => playPv(result.pv_san);
          pvBox.append(play);
        }
      }

      async function addUserMove(move) {
        const parentId = selectedId;
        const expectedRevision=revision;board.interactive=false;
        const uci = move.from + move.to + (move.promotion || "");
        status.textContent = "正在校验并保存试走…";
        try {
          const result = await post("/api/analysis-board/move", {
            fen: nodes[parentId].fen, initial: nodes[rootId].fen,
            history: historyOf(parentId), uci, parent_id: parentId, origin: "user",
          });
          if(!page.isConnected||revision!==expectedRevision)return;
          const node = { ...result.node, origin: "user", parent_id: parentId, children: [] };
          nodes[node.id] = node;
          if(!nodes[parentId].children.includes(node.id))nodes[parentId].children.push(node.id);
          selectNode(node.id, { analyse: false });

          status.textContent = "";
        } catch (e) {
          status.textContent = e.message;
          selectNode(parentId, { analyse: false });
        }finally{board.setInteractive(true);}
      }

      async function playPv(sans) {
        let parentId = selectedId;
        status.textContent = "正在逐手验证引擎假设线…";
        try {
          for (const san of sans) {
            const result = await post("/api/analysis-board/move", {
              fen: nodes[parentId].fen, initial: nodes[rootId].fen,
              history: historyOf(parentId), san, parent_id: parentId, origin: "engine",
            });
            const node = { ...result.node, origin: "engine", parent_id: parentId, children: [] };
            nodes[node.id] = node;
            if(!nodes[parentId].children.includes(node.id))nodes[parentId].children.push(node.id);
            parentId = node.id;
          }
          selectNode(parentId, { analyse: false });
          status.textContent = "引擎假设线已作为独立分支预览；源棋谱未改变。";
        } catch (e) { status.textContent = e.message; }
      }

      flip.onclick = () => { board.setOrientation(board.orientation === "white" ? "black" : "white"); session.orientation=board.orientation; };
      reset.onclick = () => {selectNode(immutableSource.selected_id || rootId);};
      clear.onclick = () => {
        for (const [id, node] of Object.entries(nodes)) {
          if (id !== rootId && node.origin !== "source") {
            delete nodes[id];
            cache.delete(id);
          }
        }
        for (const node of Object.values(nodes)) {
          node.children = (node.children || []).filter(child => nodes[child]);
        }
        selectNode(rootId);
      };

      renderTree();
      renderMoves();
      selectNode(selectedId);
      window.CoachBridge?.attach({
        context: () => ({ route: location.hash, revision: String(revision), initial: nodes[rootId].fen,
          history: historyOf(selectedId), fen: nodes[selectedId].fen, node_id: selectedId,
          source_hash: session.source.hash, source_pgn:session.source.pgn, source_session:{...immutableSource,nodes:structuredClone(nodes)}, orientation:board.orientation }),
        apply(command) {
          if(command.action === "locate_analysis_node") {const path=command.history || [];let id=rootId;for(const uci of path){const child=childrenOf(id).find(c=>nodes[c].uci===uci);if(!child)throw Error("节点不在当前树中");id=child;}selectNode(id);}
          else if (command.action === "jump_ply" && Number.isInteger(command.ply)) {
            if (command.ply <= 0) { selectNode(rootId); return; }
            const path = pathOf(selectedId);
            const target = path[Math.min(path.length, command.ply) - 1];
            if (target) selectNode(target.id);
          } else if (command.action === "select_pv" && command.line?.san) {
            playPv(command.line.san.slice(0, command.ply ?? command.line.san.length));
          }
        },
      });
    }

    if (preset?.source || preset?.session) openButton.onclick();
    else {
      try {const saved=JSON.parse(sessionStorage.getItem('cc-analysis-active'));if(saved)renderSession(saved);}catch{}
      if(!page.classList.contains("analysis-ready")){
        const sample=new Board(preview,{interactive:false});
        orientation.onchange=()=>{if(!preview.hidden)sample.setOrientation(orientation.value)};
      }
    }
  }

  function openLines(fen, lines, selectedIndex=0, ply=0, orientation='white') {
    const nodes={root:{id:'root',fen,parent_id:null,children:[],ply:0}}, selected=[];
    for(let index=0;index<lines.length;index++){
      const probe=new Chess(fen);let parent='root';
      for(const san of lines[index].san||[]){const mv=probe.move(san);if(!mv)throw Error('教学变化含非法棋步');const uci=mv.from+mv.to+(mv.promotion||'');let id=nodes[parent].children.find(c=>nodes[c].uci===uci);
        if(!id){id=parent+'-'+uci;nodes[id]={id,fen:probe.fen(),uci,san:mv.san,parent_id:parent,ply:nodes[parent].ply+1,children:[],comments:[lines[index].label||'']};nodes[parent].children.push(id);}parent=id;
        if(index===selectedIndex&&selected.length<ply)selected.push(uci);
      }
    }
    open({type:'tree',tree:{root_id:'root',nodes},selected_history:selected},orientation,{route:location.hash,label:'返回教学案例'});
  }
  async function openReference(kind,id,ply=0,context={route:location.hash}) {
    captureReturn();
    const session=await request('/api/analysis-board/source/'+kind+'/'+encodeURIComponent(id)+'?ply='+ply);
    session.return_context=context;
    sessionStorage.setItem('cc-analysis-source',JSON.stringify({session}));
    location.hash='#/analysis';
  }
  window.AnalysisBoard = { render, open, openLines, openReference, captureReturn };
})();
