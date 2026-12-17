(function () {
  const $ = id => document.getElementById(id);
  const status = $("coach-status");
  for (let depth = 10; depth <= 19; depth++) { const option = document.createElement("option");
    option.value = depth; option.textContent = depth; option.selected = depth === 12; $("depth").append(option); }
  const board = new Board($("coach-board"), {fen: $("fen").value});
  let path = null, currentPly = 0, busy = false;
  function showEvidence(evidence, ply) {
    path = evidence; currentPly = Math.min(Math.max(0, ply), path.fens.length - 1);
    board.setFen(path.fens[currentPly]);
    $("evidence-caption").textContent = currentPly ? `证据第 ${currentPly} 半步 · ${path.san[currentPly - 1]}` : "行棋前局面";
    $("evidence-prev").disabled = currentPly <= 0; $("evidence-next").disabled = currentPly >= path.san.length;
  }
  $("evidence-prev").onclick = () => path && showEvidence(path, currentPly - 1);
  $("evidence-next").onclick = () => path && showEvidence(path, currentPly + 1);
  $("evidence-root").onclick = () => { if (path) showEvidence(path, 0); else { try { board.setFen($("fen").value.trim()); } catch { status.textContent = "FEN 无效。"; } } };
  function payload() {
    const fen = $("fen").value.trim();
    const normalize = id => {
      const chess = new Chess(fen), raw = $(id).value.trim();
      const match = raw.match(/^([a-h][1-8])([a-h][1-8])([qrbn])?$/);
      const move = chess.move(match ? {from: match[1], to: match[2], promotion: match[3] || "q"} : raw, {sloppy: true});
      if (!move) throw new Error("走法非法：" + raw);
      return move.from + move.to + (move.promotion || "");
    };
    return {fen, recommended: normalize("recommended"), played: normalize("played"), depth: Number($("depth").value),
      reply_counts: $("replies").value.split(",").map(Number)};
  }
  async function post(url, data) {
    const response = await fetch(url, {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify(data)});
    const result = await response.json().catch(()=>null);
    if(!response.ok||!result){
      if(typeof result?.detail==="string")throw Error(result.detail);
      if(url.endsWith("/concept-stability")&&response.status>=500)
        throw Error("当前服务无法运行参数对照（HTTP "+response.status+"）。请检查引擎后重试；已生成的棋局证据仍可回放。");
      throw Error("请求未完成（HTTP "+response.status+"），请检查输入或稍后重试。");
    }
    return result;
  }
  async function run(action) {
    if (busy) return; busy = true;
    const controls = [...document.querySelectorAll("#coach-form input, #coach-form select, #coach-form textarea, #coach-form button, #stability")];
    controls.forEach(c => c.disabled = true);
    try { await action(); } catch (error) { status.textContent = error.message || "分析失败，请重试。"; }
    finally { busy = false; controls.forEach(c => c.disabled = false); }
  }
  // Newer servers return the standard decision and two PVs, not the original
  // five-part narrative. Display only returned evidence, without reconstructing it.
  function renderStandard(host, standard) {
    const node=(tag,value)=>{const el=document.createElement(tag);if(value!=null)el.textContent=value;return el};
    const routes=node("div"),title=node("h2","逐步比较"),features=node("details");
    host.replaceChildren(title,routes);
    CoachPV.render(routes,standard,null,(line,ply)=>{
      const fens=line.positions.map(n=>n.fen);
      if(!fens[ply]){status.textContent="此步缺少局面证据。";return;}
      showEvidence({san:line.san,fens},ply);
    });
    if(!standard.features?.length)return;
    features.append(node("summary","行棋前 · 双方特征"));
    const table=node("table"),head=table.createTHead().insertRow(),body=table.createTBody();
    for(const col of ["特征","白方","黑方"])head.append(node("th",col));
    for(const f of standard.features){
      const row=body.insertRow();row.append(node("th",f.label));
      for(const side of ["white","black"]){
        const item=f.sides?.[side];
        row.insertCell().textContent=[item?.label,item?.reason].filter(Boolean).join(" · ")||"未提供";
      }
    }
    features.append(table);host.append(features);
  }
    $("coach-form").onsubmit = event => {
    event.preventDefault(); run(async () => {
      const data = payload(); status.textContent = "正在运行引擎与30条概念规则…";
      $("stability-result").replaceChildren();
      const result = await post("/api/analysis/explain-move", data);
      if (result.coach) CoachAnalysis.render($("coach-result"),result.coach,{onEvidence:showEvidence});
      else if(result.standard?.lines?.length===2)renderStandard($("coach-result"),result.standard);
      else throw new Error("未获得可回放的分析，请检查两步棋或引擎状态。");
      const quality=result.quality||result.standard?.concept_quality;
      $("coach-editor").open = false;
      showEvidence({san: [], fens: [data.fen]}, 0);
      status.textContent = `已完成 · 规则 ${quality?.evaluated ?? "—"}/${quality?.expected ?? 30}；跨参数稳定性尚未验证。`;
    });
  };
  $("engine-best").onclick = () => run(async () => {
    status.textContent = "正在查找引擎推荐着…";
    const result = await post("/api/analysis/position", {initial: $("fen").value.trim(), history: [], depth: Number($("depth").value)});
    if (!result.uci) throw new Error("未获得推荐着：局面已结束或引擎不可用。");
    $("recommended").value = result.uci; status.textContent = "引擎推荐：" + result.san;
  });
  $("stability").onclick = () => run(async () => {
    const data = payload(); status.textContent = "正在对照四组参数。深度较高或候选分支较多时可能用时数分钟；完成后可下载实验记录。";
    const report = await post("/api/analysis/concept-stability", {...data,
      depths: [...new Set([data.depth, Math.min(19, data.depth + 2)])], reply_profiles: [[1, 1], [3, 2]]});
    CoachAnalysis.renderStability($("stability-result"), report);
    const counts = report.comparison.counts;
    if(report.runs.every(r=>r.quality?.evaluated==null)){
      status.textContent="实验完成 · 服务未返回各组规则统计，"+counts.incomplete+" 项证据不全，不能判断稳定性。";
      return;
    }
    status.textContent = `实验完成 · 稳定 ${counts.stable}，敏感 ${counts.sensitive}，证据不全 ${counts.incomplete}，一致未命中 ${counts.no_signal}。`;
  });
})();
