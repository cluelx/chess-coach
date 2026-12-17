/* Shared, evidence-bound coach view for Decode and the standalone workspace. */
(function () {
  const node = (tag, text, cls) => {
    const result = document.createElement(tag);
    if (text != null) result.textContent = text;
    if (cls) result.className = cls;
    return result;
  };
  const badge = (text, status) => node("span", text, "coach-badge coach-" + status);
  function table(headers, rows) {
    const wrap = node("div", null, "coach-table-scroll");
    const table = node("table", null, "coach-table");
    const head = node("thead"), tr = node("tr");
    for (const text of headers) { const th = node("th", text); th.scope = "col"; tr.append(th); }
    head.append(tr); table.append(head);
    const body = node("tbody");
    for (const cells of rows) {
      const row = node("tr");
      cells.forEach((content, i) => { const cell = node(i ? "td" : "th"); if (!i) cell.scope = "row";
        cell.append(typeof content === "string" ? document.createTextNode(content) : content); row.append(cell); });
      body.append(row);
    }
    table.append(body); wrap.append(table); return wrap;
  }
  function section(number, title, hint) {
    const root = node("section", null, "coach-stage");
    root.append(node("h3", number + ". " + title));
    if (hint) root.append(node("p", hint, "muted"));
    return root;
  }
  function render(host, coach, {onEvidence} = {}) {
    host.replaceChildren(); host.classList.add("coach-analysis");
    host.append(node("p", "按教练的思路读懂这一步", "eyebrow"));
    const overview = section(1, "局面概览", "行棋前的当前状态 · 启发式指标；展开数值可核对依据。");
    overview.append(table(["局面特征", "白方", "黑方"], coach.overview.map(row => [row.label, ...["white", "black"].map(side => {
      const cell = node("div"); const value = row.sides[side]; cell.append(badge(value.label, value.state));
      const details = node("details", null, "coach-reason"); details.append(node("summary", "数值与依据"), node("p", value.reason));
      cell.append(details); return cell;
    })])));
    host.append(overview);
    const plans = section(2, "双方计划", "根据当前特征提出候选计划；是否可行还需检查具体应对。");
    for (const plan of coach.plans) {
      const block = node("div", null, "coach-plan"); block.append(node("strong", plan.side === "white" ? "白方" : "黑方"));
      const list = node("ul");
      for (const item of plan.items) { const li = node("li", item.suggestion); li.append(node("small", "依据：" + item.basis)); list.append(li); }
      block.append(list); plans.append(block);
    }
    host.append(plans);
    const impact = section(3, "走法影响", "只比较落子后的直接变化；维持描述变化趋势，好 / 中性 / 差描述状态。");
    const effect = item => {
      const cell = node("div"); cell.append(badge(item.trend_label, item.trend), node("small", "走后状态：" + item.state_label));
      cell.title = item.reason; return cell;
    };
    impact.append(table(["特征", "推荐 " + coach.immediate.positive.san, "实战 / 候选 " + coach.immediate.negative.san],
      coach.impacts.map(row => [row.label, effect(row.positive), effect(row.negative)])));
    const concepts = node("details", null, "coach-concepts");
    concepts.append(node("summary", "BinProp 概念：当前状态、直接趋势与后续机会（" + coach.concepts.filter(c => c.displayable).length + " 项）"));
    concepts.append(node("p", "相对概念的中性表示双方均未触发规则。己方阵营压力是绝对状态，双方可同时良好；未知表示失败、不适用、缺证据或相对规则冲突。", "muted"));
    for (const concept of coach.concepts.filter(c => c.displayable)) {
      const block = node("details", null, "coach-concept");
      block.append(node("summary", concept.text + " · " + (ConceptTimeline.nature[concept.nature] || "混合")));
      block.append(node("p", "行棋前状态：" + concept.current_label));
      for (const side of ["positive", "negative"]) {
        const value = concept.moves[side], future = value.future;
        const line = node("div", null, "coach-opportunity");
        line.append(node("strong", side === "positive" ? "推荐着 " : "实战 / 候选着 "),
          badge(value.trend_label, value.trend), node("span", " 走后状态：" + value.state_label));
        line.append(node("p", !concept.available ? "后续机会：未知（规则未成功评估）。" :
          `后续采样：${future.hits}/${future.total} 组去重证据中出现${future.pending ? `；${future.pending} 组待确认` : ""}。这是采样频次，不是概率。`));
        for (const ref of future.evidence.slice(0, 2)) {
          const evidence = coach.evidence.find(e => e.id === ref.line_id);
          if (!evidence || !onEvidence) continue;
          const button = node("button", "核对第 " + ref.ply + " 半步证据", "btn sm"); button.type = "button";
          button.onclick = () => onEvidence(evidence, ref.ply); line.append(button);
        }
        block.append(line);
      }
      concepts.append(block);
    }
    impact.append(concepts); host.append(impact);
    const evidence = section(4, "变化证据", "点棋步查看对应局面。蓝色为出现，绿色为持续，灰色为消失，黄色为未验证；所有支持仅限所示变化。");
    const paths = coach.evidence.filter(e => e.group === "main");
    for (const path of (paths.length ? paths : coach.evidence.slice(0, 2))) {
      const line = node("div", null, "coach-evidence-line");
      line.append(node("strong", path.index === 1 ? "实战 / 候选着主变化 " : "推荐着主变化 "));
      const marks = ConceptTimeline.marks(path.concepts);
      const root = node("button", "原局面", "btn sm"); root.type = "button"; root.disabled = !onEvidence; root.onclick = () => onEvidence(path, 0); ConceptTimeline.decorate(root, marks[0]); line.append(root);
      path.san.forEach((san, i) => {
        const button = node("button", `${i + 1}. ${san}`, "btn sm"); button.type = "button";
        ConceptTimeline.decorate(button, marks[i + 1]);
        button.disabled = !onEvidence; button.onclick = () => onEvidence(path, i + 1); line.append(button);
      }); evidence.append(line);
    }
    if (!coach.evidence.length) evidence.append(node("p", "没有可回放的变化证据。", "muted"));
    host.append(evidence);
    const summary = section(5, "教练总结"); summary.append(node("p", coach.summary.text));
    const list = node("ul"); for (const lesson of coach.summary.lessons) list.append(node("li", lesson)); summary.append(list);
    const limits = node("details", null, "coach-reason"); limits.append(node("summary", "判断范围与限制"));
    for (const text of coach.limitations) limits.append(node("p", text)); summary.append(limits); host.append(summary);
  }
  function renderStability(host, report) {
    host.replaceChildren(); host.append(node("h3", "跨参数稳定性"));
    host.append(node("p", report.limitations, "muted"));
    const labels = {stable: "本次网格稳定", sensitive: "参数敏感", incomplete: "证据不全", no_signal: "一致未命中"};
    host.append(table(["参数", "规则完成", "用时"], report.runs.map(r => [
      `深度 ${r.depth} · ${r.reply_counts.join("×")}`, r.quality?.evaluated==null?"未返回":`${r.quality.evaluated}/${r.quality.expected??30}`, r.seconds + "s"])));
    host.append(table(["概念", "当前状态", "直接趋势", "后续采样", "综合"], report.comparison.concepts.map(c =>
      [c.text, ...["current", "trend", "opportunity"].map(d => labels[c.dimensions?.[d]] || "未分项"), labels[c.status]])));
    const download = node("button", "下载完整实验 JSON", "btn sm"); download.type = "button";
    download.onclick = () => { const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: "application/json"}));
      const link = node("a"); link.href = url; link.download = "concept-stability.json"; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); };
    host.append(download);
  }
  function renderCompact(host, coach, {onEvidence, onConcept} = {}) {
    host.replaceChildren();
    host.classList.add("coach-analysis", "coach-compact");
    host.append(node("p", "即时状态与后续采样分别呈现；命中组数不是概率。", "muted"));
    const cell = (value, stateKey = "label") => {
      const root = node("div");
      if (!value) { root.textContent = "未知 / 未提供"; return root; }
      root.append(badge(value[stateKey] || "未知", value.state || "unknown"));
      if (value.reason) { const details = node("details"); details.append(node("summary", "数值与依据"), node("p", value.reason)); root.append(details); }
      return root;
    };
    const rows = coach.overview.map(row => {
      const before = node("div");
      for (const side of ["white", "black"]) { before.append(node("small", side === "white" ? "白方" : "黑方"), cell(row.sides[side])); }
      const impact = coach.impacts.find(item => item.label === row.label);
      const afterCell = group => {
        const root = node("div");
        const after = coach.immediate[group].overview?.find(item => item.id === row.id || item.label === row.label);
        for (const side of ["white", "black"]) root.append(node("small", side === "white" ? "白方" : "黑方"), cell(after?.sides?.[side]));
        return root;
      };
      return [row.label, before, afterCell("negative"), afterCell("positive"), "即时指标"];
    });
    const trees = node("div");
    for (const concept of coach.concepts.filter(c => c.displayable)) {
      const moveCell = side => {
        const value = concept.moves[side], root = node("div");
        root.append(badge(value.state_label, value.trend), node("small", value.trend_label));
        const future = value.future;
        root.append(node("p", concept.available ? `${side === "positive" ? "推荐着" : "实战着"} ${future.hits}/${future.total} 组${future.pending ? `；${future.pending} 组待确认` : ""}` : "后续证据未知"));
        return root;
      };
      const button = node("button", "分支树", "btn sm");
      const detail = node("details", null, "coach-concept-tree");
      detail.hidden = true;
      detail.append(node("summary", concept.text + " · 概念分支"));
      const target = node("div"); detail.append(target); trees.append(detail);
      button.onclick = () => {
        const open = detail.hidden || !detail.open;
        for (const other of trees.children) { other.hidden = true; other.open = false; }
        detail.hidden = !open; detail.open = open;
        if (open && onConcept) onConcept(concept, target);
        if (open) detail.scrollIntoView({block:"nearest"});
      };
      detail.addEventListener("toggle", () => { if (detail.open && !target.childNodes.length && onConcept) onConcept(concept, target); });
      rows.push([concept.text, concept.current_label || "未知", moveCell("negative"), moveCell("positive"), button]);
    }
    host.append(table(["局面特征", "行棋前", "实战 " + coach.immediate.negative.san, "推荐 " + coach.immediate.positive.san, "证据"], rows), trees);
    const advanced = node("details"); advanced.append(node("summary", "完整分析与原始证据"));
    const original = node("div"); advanced.append(original); advanced.addEventListener("toggle", () => { if (advanced.open && !original.childNodes.length) render(original, coach, {onEvidence}); });
    host.append(advanced);
  }
  window.CoachAnalysis = {render, renderCompact, renderStability};
})();
