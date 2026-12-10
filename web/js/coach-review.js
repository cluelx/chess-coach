/* Shared, bounded bridge between the review controller and the coach sidebar. */
(function () {
  let adapter = null, generation = 0;
  const bridge = {
    attach(value) { adapter = value; generation++; },
    detach() { adapter = null; generation++; },
    changed() { generation++; },
    snapshot() { return {route: location.hash, revision: String(generation), ...(adapter?.context() || {})}; },
    apply(command, expectedRevision) {
      const snapshot = bridge.snapshot();
      if (!adapter || expectedRevision !== snapshot.revision) throw Error("页面或局面已变化，已拒绝旧操作；请重新提问。");
      if (snapshot.route.startsWith("#/analysis")) {
        if (!["jump_ply", "select_pv", "locate_analysis_node"].includes(command.action)) throw Error("不允许的分析棋盘操作");
        adapter.apply(command); generation++;
        return bridge.snapshot().revision;
      }
      if (command.review_id !== snapshot.review_id || !snapshot.route.startsWith("#/review"))
        throw Error("页面或局面已变化，已拒绝旧操作；请重新提问。");
      if (!["jump_ply", "select_pv", "highlight_concept"].includes(command.action)) throw Error("不允许的棋盘操作");
      adapter.apply(command); generation++;
      return bridge.snapshot().revision;
    }
  };
  window.CoachBridge = bridge;
  const element = (tag, text, cls) => { const n=document.createElement(tag); if(text!=null)n.textContent=text; if(cls)n.className=cls; return n; };
  window.CoachPV = {
    render(host, standard, raw, onSelect) {
      host.replaceChildren(); host.classList.add("coach-pv");
      host.append(element("p", "两条路线的首手分别为实战着与推荐着，之后均为引擎最佳应对，属于假设变化。", "muted"));
      const grid=element("div",null,"coach-pv-grid"); host.append(grid);
      for (const line of standard.lines) {
        const card=element("section",null,"coach-pv-line"); grid.append(card);
        card.append(element("h4", line.role === "played_best_response" ? "实战着 → 最佳应对" : "推荐着 → 最佳应对"));
        let ply=0;
        const caption=element("p","起始局面","muted"), moves=element("div",null,"coach-pv-moves"), controls=element("div",null,"board-tools");
        const jump=(value,node=null)=>{ply=Math.max(0,Math.min(line.san.length,value));caption.textContent=ply?`第 ${ply} 半步 · ${line.san[ply-1]}`:"起始局面";onSelect(line,ply,node);for(const b of moves.children)b.classList.toggle("on",Number(b.dataset.ply)===ply);};
        for (const [title,step] of [["起点",()=>0],["上一步",()=>ply-1],["下一步",()=>ply+1]]) {
          const b=element("button",title,"btn sm");b.type="button";b.onclick=()=>jump(step());controls.append(b);
        }
        const keys=new Map(line.key_nodes.map(n=>[n.ply,n]));
        line.san.forEach((san,i)=>{const b=element("button",san+(keys.has(i+1)?" ◆":""),"btn sm");b.type="button";b.dataset.ply=i+1;b.onclick=()=>jump(i+1,keys.get(i+1));moves.append(b);});
        card.append(controls,caption,moves);
        const nodes=element("div",null,"coach-pv-key-nodes");
        if(!line.key_nodes.length)nodes.append(element("p","本条变化暂无通过验证的关键概念，保留棋步证据。","muted"));
        const appendNode=(host,node)=>{const b=element("button",`${node.ply===0?"起点":"第 "+node.ply+" 半步"} · ${node.text}`,"btn sm coach-key-node");b.type="button";b.title=JSON.stringify(node.score_components);b.onclick=()=>jump(node.ply,node);host.append(b);};
        line.key_nodes.forEach(n=>appendNode(nodes,n));card.append(nodes);
        const more=element("details");more.append(element("summary",`其余概念与排序依据（${line.all_nodes.length}）`));
        line.all_nodes.forEach(n=>appendNode(more,n));card.append(more);
      }
      const dev=element("details",null,"coach-developer");dev.append(element("summary","开发者模式：完整候选、PV、概念与搜索数据"));
      dev.addEventListener("toggle",()=>{if(dev.open&&dev.children.length===1){const pre=element("pre",JSON.stringify({standard,raw},null,2));dev.append(pre);}});host.append(dev);
    }
  };
})();
