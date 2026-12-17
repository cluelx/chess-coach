/* Prototype page logic: board + variation tree + narration stream + human correction overlay.
   Every aligned position belongs to exactly one subtitle segment ("one position, one passage").
   Isolated trees are aligned too, but flagged as likely-to-need-fixing and hidden by default. */
(function () {
  const $ = (id) => document.getElementById(id);
  const DATA = JSON.parse($('window.TUTORIAL_DATA').textContent);
  const META = JSON.parse($('window.TUTORIAL_META').textContent);
  const favorite=$('tutorial-favorite'),library=$('tutorial-library'),libraryStatus=$('tutorial-library-status');
  if(favorite&&META?.intake_id&&/^[a-f0-9]{24}$/.test(META.intake_id)){
    const endpoint='/api/learning-v5/tutorials/'+META.intake_id+'/favorite';
    let marked=false;
    function set(data){marked=!!data.favorite;favorite.textContent=marked?'取消收藏教程':'收藏教程';
      library.href=marked?'/#/favorites/'+data.id:'/#/favorites';}
    async function change(event) {
      const result=await fetch(endpoint,event?{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({event})}:{cache:'no-store'});
      const data=await result.json();if(!result.ok)throw Error(typeof data.detail==='string'?data.detail:'收藏状态不可用');
      set(data);
    }
    change().then(()=>{
      favorite.disabled=false;
      favorite.onclick=async()=>{
        favorite.disabled=true;
        try{await change(marked?'unfavorite':'favorite');libraryStatus.textContent=marked?'教程已收藏。':'已取消收藏。';}
        catch(e){libraryStatus.textContent='收藏未更新：'+e.message;}
        finally{favorite.disabled=false;}
      };
    }).catch(e=>libraryStatus.textContent=e.message);
  }
  if (!DATA) { $('title').textContent = '缺少 tutorial-data.js，请先运行 align.py 与 build.py'; return; }
  const TE = window.TutorialEditor;

  const RELATION_ZH = {
    initial: '该树首次出现', forward: '沿棋谱前进', backtrack: '回退到此前局面',
    variation: '切换到同父变例', branch_switch: '跳到相近分支', distant_jump: '远距离跳变（存疑）',
  };
  const EVIDENCE_ZH = { san: '记号', piece_square: '棋子+格', castle: '易位', square: '格名' };
  // Labels for the issue tags computed in align.py; every tag is verifiable from parser output.
  const ISSUE_ZH = {
    isolated_tree: '孤立子树（节点数未达阈值）',
    single_node_tree: '单节点树',
    suspected_flip: '疑似方向翻转',
    inferred_move: 'parser 推断着法',
    root_not_at_start: '树根非初始局面',
    invalid_fen: 'FEN 未通过合法性校验',
  };
  const ISSUE_BADGE = { suspected_flip: 'flagged', invalid_fen: 'flagged' };

  const fmt = (s) => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
  const videoUrl = (t) => {
    const base = DATA.video.source_url;
    return base ? base + (base.includes('?') ? '&' : '?') + 't=' + Math.floor(t) : null;
  };
  const moveLabel = (ply) => (ply ? Math.ceil(ply / 2) + (ply % 2 ? '.' : '...') : '');

  // Chronological index of every aligned position, including the excluded (isolated) trees.
  const allPositions = [];
  const positionIndex = new Map();
  DATA.segments.forEach((seg, si) => seg.positions.forEach((p, pi) => {
    positionIndex.set(si + ':' + pi, allPositions.length);
    allPositions.push({ ...p, segIndex: si, posIndex: pi, gIndex: allPositions.length });
  }));

  // Node ids are unique across trees in the parser graph, so one index is enough.
  const nodeById = new Map();
  Object.entries(DATA.trees).forEach(([tree, t]) => Object.entries(t.nodes).forEach(([id, n]) => {
    nodeById.set(String(id), { tree, node: n });
  }));
  const nodeOf = (tree, id) => DATA.trees[tree].nodes[id];
  const rawFen = (id) => (nodeById.get(String(id)) || { node: {} }).node.fen || '';

  const issueTypes = Object.keys(DATA.stats.issue_counts || {});
  const filter = { scope: 'selected', issues: new Set(issueTypes) };

  let board = null;
  let editor = null;
  let store = null;
  let activeTree = DATA.tree_order[0];
  let activeNode = null;
  let activePos = null;
  let cursor = -1;                 // index into allPositions
  const segRows = [];
  const chipEls = new Map();

  /* ------------------------- human correction overlay --------------------------------- */

  const effectiveFen = (id) => (store.get(id) || {}).after || rawFen(id);

  /** Every descendant of a node: editing a parent puts all of them under suspicion. */
  function subtreeOf(id) {
    const entry = nodeById.get(String(id));
    if (!entry) return [];
    const nodes = DATA.trees[entry.tree].nodes;
    const out = [];
    const seen = new Set([String(id)]);
    const queue = (nodes[String(id)].children || []).map(String);
    while (queue.length) {
      const cid = queue.shift();
      if (seen.has(cid) || !nodes[cid]) continue;
      seen.add(cid);
      const n = nodes[cid];
      out.push({ id: cid, parent_id: n.parentId, move_uci: n.move_uci, san: n.san, fen: n.fen });
      (n.children || []).forEach((c) => queue.push(String(c)));
    }
    return out;
  }

  function editorTarget() {
    const node = nodeOf(activeTree, activeNode);
    // The editor always starts from the parser FEN so `before` stays the machine value.
    return { id: String(activeNode), tree: activeTree, fen: node.fen, issues: node.issues || [] };
  }

  function canLeaveNode(targetId) {
    if (!editor || !editor.isOpen) return true;
    if (String(editor.currentNodeId) === String(targetId) || !editor.isDirty) return true;
    return window.confirm('当前修正尚未保存，切换局面会丢弃未保存的改动。继续？');
  }

  function openEditor() {
    if (activeNode === null) return;
    editor.open(editorTarget());
    document.body.classList.add('editing');
    $('edit-toggle').textContent = '退出修正模式';
    $('edit-toggle').classList.add('primary-on');
  }

  function closeEditor() {
    if (editor.isDirty && !window.confirm('当前修正尚未保存，确定退出修正模式？')) return;
    editor.close();
    document.body.classList.remove('editing');
    $('edit-toggle').textContent = '修正此局面';
    $('edit-toggle').classList.remove('primary-on');
    $('edit-toggle').classList.remove('dirty');
  }

  function toggleEditor() {
    if (editor.isOpen) closeEditor(); else openEditor();
  }

  const overlayKey='chess-coach-corrections:'+DATA.video.sha256+':'+DATA.graph_revision;
  function persistCorrections(){
    if(!DATA.video.sha256||!DATA.graph_revision)return;
    try{
      if(store.size)localStorage.setItem(overlayKey,JSON.stringify(store.toJSON()));
      else localStorage.removeItem(overlayKey);
    }catch{setCorrNote('浏览器无法保存，请下载修正 JSON。');}
  }
  const safeText=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
  function renderCorrections() {
    const host = $('corrections');
    const list = store.all();
    host.replaceChildren();
    const head = document.createElement('div');
    head.className = 'corr-head';
    head.innerHTML = `<strong>人工修正覆盖层</strong><span class="muted">${list.length} 条 · 不修改 parser 产物，在当前浏览器保留，可导出 JSON</span>`;
    const btns = document.createElement('div');
    btns.className = 'corr-actions';
    const download = document.createElement('button');
    download.type = 'button';
    download.className = 'btn secondary';
    download.textContent = '下载修正 JSON';
    download.disabled = !list.length;
    download.onclick = () => {
      const name = store.download(`corrections-${DATA.video.video_id}.json`);
      setCorrNote(`已下载 ${name}（schema tutorial-corrections-v1，绑定媒体指纹 ${String(DATA.video.sha256 || '').slice(0, 12)}）`);
    };
    const load = document.createElement('button');
    load.type = 'button';
    load.className = 'btn secondary';
    load.textContent = '载入修正 JSON';
    load.onclick = () => $('corrections-file').click();
    btns.append(download, load);
    head.append(btns);
    host.append(head);

    if (!list.length) {
      host.append(el('p', 'muted corr-empty', '暂无修正。点击右上「修正此局面」可自由摆放棋子、改行棋方/易位权，或整盘上下翻转。'));
      return;
    }
    const ul = document.createElement('ul');
    ul.className = 'corr-list';
    list.forEach((rec) => {
      const li = document.createElement('li');
      const v = rec.validation || {};
      const title = document.createElement('div');
      title.className = 'corr-title';
      title.innerHTML = `<span>节点 ${safeText(rec.node_id)} · 树 ${safeText(rec.tree)}</span>`
        + `<span class="badge ${v.errors ? 'flagged' : 'text'}">保存时校验 ${safeText(v.errors || 0)} 错 / ${safeText(v.warnings || 0)} 警</span>`;
      const goto = document.createElement('button');
      goto.type = 'button';
      goto.textContent = '定位';
      goto.onclick = () => {
        const i = allPositions.findIndex((p) => String(p.node_id) === String(rec.node_id));
        if (i >= 0) selectPosition(i); else { activeTree = String(rec.tree); onTreeNode(String(rec.node_id)); }
      };
      const del = document.createElement('button');
      del.type = 'button';
      del.textContent = '删除';
      del.onclick = () => { store.remove(rec.node_id); refreshAll();persistCorrections(); reloadEditor(); };
      title.append(goto, del);
      li.append(title);
      li.append(el('div', 'corr-fen', `parser 原值：${rec.before || '?'}`));
      li.append(el('div', 'corr-fen after', `人工修正：${rec.after || '?'}`));
      if (rec.note) li.append(el('div', 'corr-note', '依据：' + rec.note));
      const meta = [`保存于 ${new Date(rec.edited_at).toLocaleString()}`, `source=${rec.source}`];
      if ((rec.issues_at_edit || []).length) meta.push('编辑时标签：' + rec.issues_at_edit.map((i) => ISSUE_ZH[i] || i).join('、'));
      li.append(el('div', 'muted corr-meta', meta.join(' · ')));
      ul.append(li);
    });
    host.append(ul);
    const clear = document.createElement('button');
    clear.type = 'button';
    clear.className = 'btn secondary';
    clear.textContent = `清空全部 ${list.length} 条`;
    clear.onclick = () => {
      if (!window.confirm('清空本页所有人工修正？（已下载的 JSON 不受影响）')) return;
      store.clear();persistCorrections();
      refreshAll();
      reloadEditor();
    };
    host.append(clear);
  }

  function setCorrNote(text) {
    const note = el('p', 'muted corr-note-line', text);
    $('corrections').append(note);
  }

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function onLoadCorrectionsFile(event) {
    const file = event.target.files && event.target.files[0];
    event.target.value = '';
    if (!file) return;
    file.text().then((text) => {
      let json = null;
      try { json = JSON.parse(text); } catch (error) { window.alert('文件不是合法 JSON：' + error.message); return; }
      const res = store.load(json);
      if (!res.ok) { window.alert('载入失败：' + res.error); return; }
      refreshAll();
      reloadEditor();
      if(!res.stale)persistCorrections();
      setCorrNote(`已载入 ${res.count} 条修正${res.stale ? '（注意：graph_revision 与当前数据不同，节点可能已变化）' : ''}`);
    }).catch((error) => window.alert('读取文件失败：' + error.message));
  }

  /* --------------------------------- filtering ---------------------------------------- */

  function positionVisible(p) {
    if (filter.scope === 'selected' && !p.selected) return false;
    if (filter.scope === 'suspect' && !(p.issues || []).length) return false;
    return (p.issues || []).every((i) => filter.issues.has(i));
  }

  function treeVisible(tree) {
    const t = DATA.trees[tree];
    if (filter.scope === 'selected') return t.selected;
    if (filter.scope === 'suspect') return !t.selected || t.suspected_flip;
    return true;
  }

  function visiblePositions() {
    return allPositions.filter(positionVisible).map((p) => p.gIndex);
  }

  function renderFilters() {
    const scopeHost = $('filter-scope');
    scopeHost.replaceChildren(el('span', 'filter-label', '范围'));
    const scopes = [
      ['selected', `仅入选树（${DATA.selected_trees.length}）`],
      ['all', `全部树（${DATA.tree_order.length}，含孤立子树）`],
      ['suspect', '只看有问题的'],
    ];
    scopes.forEach(([key, label]) => {
      const b = el('button', 'pill' + (filter.scope === key ? ' active' : ''), label);
      b.type = 'button';
      b.onclick = () => { filter.scope = key; refreshAll(); };
      scopeHost.append(b);
    });

    const issueHost = $('filter-issues');
    issueHost.replaceChildren(el('span', 'filter-label', '问题类型'));
    if (!issueTypes.length) issueHost.append(el('span', 'muted', '本样本没有任何问题标签'));
    issueTypes.forEach((key) => {
      const count = DATA.stats.issue_counts[key];
      const label = el('label', 'chk issue' + (filter.issues.has(key) ? ' on' : ''));
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = filter.issues.has(key);
      box.onchange = () => {
        if (box.checked) filter.issues.add(key); else filter.issues.delete(key);
        syncMasterToggle();
        refreshAll();
      };
      label.append(box, document.createTextNode(`${ISSUE_ZH[key] || key}（${count} 节点）`));
      issueHost.append(label);
    });
    syncMasterToggle();

    const vis = visiblePositions().length;
    const hidden = allPositions.length - vis;
    $('filter-note').textContent = `当前显示 ${vis} / ${allPositions.length} 个对齐局面`
      + (hidden ? `，隐藏 ${hidden} 个。` : '。')
      + '未入选的孤立子树同样按画面时间戳对齐到字幕段，但一律标注“很可能需要修正”；勾掉问题类型即可把它们从字幕流与棋谱树里隐藏。';
  }

  function syncMasterToggle() {
    const master = $('show-issues');
    master.disabled = issueTypes.length === 0;
    master.checked = issueTypes.length > 0 && filter.issues.size === issueTypes.length;
    master.indeterminate = filter.issues.size > 0 && filter.issues.size < issueTypes.length;
  }

  function onMasterToggle(event) {
    filter.issues = event.target.checked ? new Set(issueTypes) : new Set();
    refreshAll();
  }

  /* ---------------------------------- rendering --------------------------------------- */

  function renderHeader() {
    $('title').textContent = DATA.video.title || '教程页';
    const t = DATA.video.transcript || {};
    const scope = DATA.stats.scope || {};
    const sourceLabel = DATA.video.platform === 'local' ? '本地视频' : (DATA.video.platform || '视频');
    $('lecture-meta').textContent = [
      sourceLabel, fmt(DATA.video.duration_s), DATA.video.transcript_segments + ' 段字幕',
      (scope.trees_total || DATA.tree_order.length) + ' 棵棋谱树',
    ].join('  ·  ');
    $('subtitle').textContent = `${DATA.video.platform} · ${DATA.video.video_id} · `
      + `原片 ${fmt(DATA.video.duration_s)} · 字幕 ${DATA.video.transcript_segments} 段（${t.source || '?'} ${t.model || '?'}） · `
      + `棋谱树 ${scope.trees_total || DATA.tree_order.length} 棵（入选 ${scope.trees_selected || DATA.selected_trees.length} · `
      + `孤立 ${scope.trees_excluded || DATA.excluded_trees.length} 棵也已对齐并标注待复核）`;
    const link = $('video-link');
    if (DATA.video.source_url) link.href = DATA.video.source_url; else link.remove();
    $('narration-note').textContent = `字幕为 ${t.source || 'ASR'} ${t.model || ''} 识别原文（language=${t.language || '?'}），未做简繁转换与纠错。`
      + '带棋步按钮的段落已对齐到局面；琥珀色「待修正」按钮来自未入选的孤立子树，对齐结果很可能不可靠；灰色段落为纯讲解，无画面变化。';
  }

  function renderStats() {
    const s = DATA.stats;
    const rs = s.root_sanity || {};
    const fs = s.flip_sanity || {};
    const scope = s.scope || {};
    $('quality-summary').textContent = [
      '显示 ' + visiblePositions().length + ' 个局面',
      '问题节点 ' + (s.nodes_with_issues || 0),
      '孤立子树局面 ' + (scope.occurrences_excluded || 0),
      '人工修正 ' + store.size,
    ].join('  ·  ');
    const items = [
      ['对齐局面', `${visiblePositions().length} 显示 / ${s.accepted} 接受`],
      ['孤立子树局面', `${scope.occurrences_excluded || 0}（待修正）`],
      ['覆盖字幕段', s.segments_narrating_a_position + ' / ' + s.segments_total],
      ['纯讲解段', s.segments_narration_only],
      ['带文本证据', (s.confidence_counts['text+time'] || 0)],
      ['仅时间锚定', (s.confidence_counts['time'] || 0)],
      ['存疑跳变', s.flagged_distant_jump],
      ['带问题节点', `${s.nodes_with_issues || 0} / ${scope.nodes_total || 0}`],
      ['疑似翻转节点', `${fs.suspected_flipped_nodes || 0} / ${fs.checked_nodes || 0}`],
      ['非起始树根', `${rs.roots_not_at_start || 0} / ${rs.roots || 0}`],
      ['人工修正', store.size],
    ];
    $('stats').innerHTML = '<dl>' + items.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('') + '</dl>'
      + `<p class="muted note">方法：${safeText(DATA.method)}。所有局面均来自解析产物的画面时间戳，页面不新增任何棋步；人工修正只写入覆盖层，不改写解析产物。</p>`;
  }

  function renderNotes() {
    const s = DATA.stats;
    const t = DATA.video.transcript || {};
    const scope = s.scope || {};
    const hits = s.text_evidence_examples || [];
    const evidenceText = hits.length
      ? hits.slice(0, 4).map((h) => `t=${h.time_s}s ${h.san}「${h.hits.map((x) => x.fragment).join('、')}」`).join('；')
      : '本样本没有任何字幕文本命中，全部局面只靠画面时间锚定。';
    const consistency = s.flagged_distant_jump === 0
      ? `路径一致性检查（同树内前进/回退/变例/分支跳变）在本视频上<strong>没有拒绝任何局面</strong>（存疑 0 个），说明接受结果实际由时间锚定决定，一致性检查此处只是安全网。`
      : `路径一致性检查标记了 <strong>${s.flagged_distant_jump}</strong> 个同树远距离跳变为存疑（页面以“存疑”标记显示），需人工复核。`;
    const rs = s.root_sanity || {};
    const rootNote = rs.roots_not_at_start
      ? `${rs.roots} 个树根里有 <strong>${rs.roots_not_at_start}</strong> 个不是初始局面（parser 未记录进入树根的着法），页面标为“树根·无着法”，不能当成开局第一步。`
      : `${rs.roots || 0} 个树根均为初始局面。`;
    const invalidNote = (rs.invalid_root_fens || []).length
      ? ` 其中 ${rs.invalid_root_fens.length} 个树根 FEN 未通过 python-chess 合法性校验（节点 ${rs.invalid_root_fens.join('、')}）：识谱产物本身可疑，页面照原样显示，不做修正。`
      : '';
    const fs = s.flip_sanity || {};
    const flipped = fs.suspected_flipped_trees || [];
    const flipNote = flipped.length
      ? `<strong>${flipped.length}/${scope.trees_total || DATA.tree_order.length}</strong> 棵树疑似画面方向被读反（如树 ${flipped.slice(0, 12).join('、')}${flipped.length > 12 ? '…' : ''}）：启发式规则为“${fs.rule}”，共命中 ${fs.suspected_flipped_nodes}/${fs.checked_nodes} 个节点。这是<strong>识谱（parser）阶段的问题</strong>，与字幕对齐无关；页面只标记，编辑器里可整盘上下翻转后保存为人工修正。`
      : `翻转启发式（${fs.rule}）在 ${fs.checked_nodes || 0} 个节点上<strong>未命中</strong>，本样本没看到方向读反的迹象。`;
    const issues = Object.entries(s.issue_counts || {}).map(([k, v]) => `${ISSUE_ZH[k] || k} ${v}`).join('、') || '无';
    $('notes').innerHTML = `<ul>
      <li>数据源：<code>${DATA.video.video_id}</code>（intake <code>${(DATA.video.source_url || '').slice(0, 60)}</code>），字幕 <code>${t.source || '?'} ${t.model || '?'}</code>，language=<code>${t.language || '?'}</code>，未纠错；棋谱来自 parser 产物 <code>graph.json</code>（revision <code>${DATA.graph_revision.slice(0, 12)}</code>，媒体指纹 <code>${String(DATA.video.sha256 || '').slice(0, 12)}</code>）。</li>
      <li>对齐方式：每个画面出现时刻归属到覆盖它的字幕段（空隙容差 ${DATA.params.gap_tolerance_s}s），未使用 LLM。</li>
      <li>${consistency}</li>
      <li>文本证据仅 ${s.confidence_counts['text+time'] || 0}/${s.accepted} 条：ASR 常把着法读成谐音，因此文本匹配只能佐证，不能作为准确率证明。实际命中：${evidenceText}</li>
      <li>范围：全部 ${scope.trees_total || 0} 棵树都参与对齐（入选 ${scope.trees_selected || 0} 棵 / ${scope.occurrences_selected || 0} 个局面，孤立 ${scope.trees_excluded || 0} 棵 / ${scope.occurrences_excluded || 0} 个局面）。节点数 &lt; ${DATA.params.min_tree_nodes} 的孤立子树<strong>不再被丢弃</strong>，而是照样按时间戳挂到字幕段上，并统一标注“很可能需要修正”，默认与问题局面一起在过滤条里可开可关。</li>
      <li>问题标签全部由 parser 产物算出（不猜测）：${issues}。</li>
      <li>${rootNote}${invalidNote}</li>
      <li>${flipNote}</li>
      <li>人工修正：编辑器自研 FEN 解析，<strong>不依赖 chess.js 合法性</strong>（破损局面也能改），chess.js 只产生建议性提示，不阻止保存。修正存为 <code>tutorial-corrections-v1</code> 覆盖层，绑定媒体指纹与 graph revision，在当前浏览器保留，也可下载/载入 JSON，<strong>不会写回 parser 产物</strong>。</li>
      <li>下游影响：改动一个父局面后，编辑器会用 chess.js 逐个检查其子孙节点的 <code>move_uci</code> 是否仍合法、走完后是否仍等于记录局面，<strong>只报告不改写</strong>。因此方向翻转这类整树问题应优先回识谱阶段处理，逐点手工修正只适合个别节点。</li>
      <li>三态区分：<code>parser_raw</code>（机器原值）／<code>heuristic_suspect</code>（启发式怀疑，如疑似翻转）／<code>human_verified</code>（本页保存的人工修正）。任何下游消费都必须带上这个状态，不能把人工值当成 parser 输出。</li>
      <li>回合号取自 FEN 的 fullmove / 行棋方字段（parser 识别结果），而非树内相对序号：树根不是初始局面时，相对序号会从 1 重新数起，导致编号错位。若 FEN 计数本身不可信（如方向读反的树），回合号也会跟着错。</li>
      <li><code>board_verified=${String(DATA.video.board_verified)}</code>：二维棋盘属性未经严格核验。</li>
    </ul>`;
  }

  function renderTreeTabs() {
    const host = $('tree-tabs');
    host.replaceChildren();
    DATA.tree_order.forEach((tree) => {
      if (!treeVisible(tree)) return;
      const t = DATA.trees[tree];
      const b = document.createElement('button');
      b.type = 'button';
      b.className = (t.selected ? '' : 'unselected ') + (t.suspected_flip ? 'flip' : '');
      b.textContent = `树 ${tree} · ${t.node_count} 节点`
        + (t.selected ? '' : ' · 未入选')
        + (t.suspected_flip ? ' ⚠疑似翻转' : '');
      b.dataset.tree = tree;
      b.onclick = () => selectTree(tree);
      host.append(b);
    });
    if (!host.children.length) host.append(el('span', 'muted', '当前过滤条件下没有可显示的树'));
  }

  function renderTree() {
    const tree = DATA.trees[activeTree];
    for (const [id, node] of Object.entries(tree.nodes)) {
      const marks = [];
      const states = new Map();
      if (node.occurrence_times.length > 1) {
        const mark = `视频中出现 ${node.occurrence_times.length} 次`;
        marks.push(mark);
        states.set(mark, 'appeared');
      }
      if (store.has(id)) {
        marks.push('已人工修正（覆盖层）');
        states.set('已人工修正（覆盖层）', 'corrected');
      }
      (node.issues || []).forEach((issue) => {
        const mark = '待复核：' + (ISSUE_ZH[issue] || issue);
        marks.push(mark);
        states.set(mark, 'suspect');
      });
      node.conceptMarks = marks;
      node.markStates = states;
    }
    $('tree-meta').textContent = `树 ${activeTree} · ${tree.node_count} 节点 · ${tree.selected ? '入选' : '未入选（孤立子树，待复核）'}`
      + ` · 当前 ${activeNode === null ? '未选中' : '节点 ' + activeNode}`;
    $('tree-host').replaceChildren(VariationTree({
      nodes: tree.nodes,
      currentNodeId: activeNode,
      onSelect: onTreeNode,
    }));
    scrollTreeToCurrent();
    [...$('tree-tabs').children].forEach((b) => b.classList.toggle('active', b.dataset.tree === activeTree));
  }

  function scrollTreeToCurrent() {
    const host = $('tree-scroll');
    const current = host.querySelector('.variation-tree-node.current');
    if (!current) return;
    const rect = current.getBoundingClientRect();
    const box = host.getBoundingClientRect();
    host.scrollLeft += rect.left - box.left - box.width / 2 + rect.width / 2;
    host.scrollTop += rect.top - box.top - box.height / 2 + rect.height / 2;
  }

  function renderNarration() {
    const host = $('narration');
    host.replaceChildren();
    chipEls.clear();
    DATA.segments.forEach((seg, si) => {
      const row = document.createElement('div');
      row.className = 'seg' + (seg.positions.length ? '' : ' plain');
      const head = document.createElement('div');
      head.className = 'seg-head';
      const url = videoUrl(seg.start_s);
      head.innerHTML = `<span class="t">${fmt(seg.start_s)}–${fmt(seg.end_s)}</span>`
        + (url ? `<a href="${url}" target="_blank" rel="noopener">原视频</a>` : '')
        + `<span>${seg.id}</span>`;
      const text = document.createElement('p');
      text.className = 'seg-text';
      text.textContent = seg.text || '（无文本）';
      row.append(head, text);
      if (seg.positions.length) {
        const chips = document.createElement('div');
        chips.className = 'chips';
        seg.positions.forEach((p, pi) => {
          const chip = document.createElement('button');
          chip.type = 'button';
          const node = nodeOf(p.tree, p.node_id);
          const suspect = (p.issues || []).includes('suspected_flip');
          chip.className = 'chip'
            + (p.status === 'flagged' ? ' flagged' : (p.confidence === 'text+time' ? ' text-hit' : ''))
            + (p.selected ? '' : ' unverified');
          chip.innerHTML = `<span>${moveLabel(node.abs_ply ?? node.ply)}${p.san}</span><span class="meta">t=${p.time_s}s</span>`
            + (p.selected ? '' : '<span class="tag warn">待修正</span>')
            + (suspect ? '<span class="tag warn">疑翻转</span>' : '')
            + (p.inferred ? '<span class="tag">推断</span>' : '')
            + (p.confidence === 'text+time' ? '<span class="tag">文本</span>' : '')
            + (p.tree_switch ? '<span class="tag">换树</span>' : '')
            + (p.status === 'flagged' ? '<span class="tag">存疑</span>' : '')
            + (store.has(p.node_id) ? '<span class="tag ok">已修正</span>' : '');
          const issueText = (p.issues || []).map((i) => ISSUE_ZH[i] || i).join('、');
          chip.title = `${RELATION_ZH[p.relationship] || p.relationship} · 树${p.tree} 节点${p.node_id} 第${p.occurrence_id + 1}次出现`
            + (issueText ? ` · 待复核：${issueText}` : '')
            + (p.selected ? '' : ' · 来自未入选的孤立子树，对齐结果很可能需要修正');
          chip.onclick = () => selectPosition(positionIndex.get(si + ':' + pi));
          chips.append(chip);
          chipEls.set(si + ':' + pi, chip);
        });
        row.append(chips);
      }
      host.append(row);
      segRows[si] = row;
    });
    applyVisibilityToDom();
  }

  /** Filtering hides DOM instead of rebuilding it, so scroll position and chips stay stable. */
  function applyVisibilityToDom() {
    allPositions.forEach((p) => {
      const chip = chipEls.get(p.segIndex + ':' + p.posIndex);
      if (chip) chip.classList.toggle('filtered-out', !positionVisible(p));
    });
    DATA.segments.forEach((seg, si) => {
      const row = segRows[si];
      if (!row) return;
      const anyVisible = seg.positions.some((p, pi) => positionVisible(allPositions[positionIndex.get(si + ':' + pi)]));
      row.classList.toggle('no-visible', seg.positions.length > 0 && !anyVisible);
    });
  }

  function showNode(nodeId, pos) {
    const node = nodeOf(activeTree, nodeId);
    const correction = store.get(nodeId);
    const fen = correction ? correction.after : node.fen;
    try {
      board.setFen(fen);
    } catch (error) {
      // The parser keeps uncertain positions and so does the editor; a broken FEN must not blank the page.
      $('position-badge').innerHTML = '<span class="badge flagged">FEN 无法渲染</span>';
      $('position-info').innerHTML = `<div class="row muted"><code>${fen}</code></div><div class="row muted">${error}</div>`
        + '<div class="row"><button class="btn secondary" id="fix-now">进入修正模式手工修复</button></div>';
      const fix = $('fix-now');
      if (fix) fix.onclick = openEditor;
      return;
    }
    if (node.move_uci && !correction) board.setLastMove(node.move_uci.slice(0, 2), node.move_uci.slice(2, 4));
    else board.setLastMove(null, null);

    const badges = [];
    if (correction) badges.push('<span class="badge corrected">已人工修正（覆盖层）</span>');
    if (pos) {
      badges.push(`<span class="badge ${pos.confidence === 'text+time' ? 'text' : 'time-only'}">${pos.confidence === 'text+time' ? '时间＋文本证据' : '仅时间锚定'}</span>`);
      badges.push(`<span class="badge">${RELATION_ZH[pos.relationship] || pos.relationship}</span>`);
      if (!pos.selected) badges.push('<span class="badge flagged">未入选孤立子树 · 很可能需要修正</span>');
      if (pos.status === 'flagged') badges.push('<span class="badge flagged">存疑：同树远距离跳变</span>');
      if (pos.tree_switch) badges.push('<span class="badge">切换到另一棵树</span>');
    } else if (!node.selected) {
      badges.push('<span class="badge flagged">未入选孤立子树 · 很可能需要修正</span>');
    }
    (node.issues || []).forEach((issue) => {
      badges.push(`<span class="badge ${ISSUE_BADGE[issue] || 'inferred'}">${ISSUE_ZH[issue] || issue}</span>`);
    });
    if (DATA.trees[activeTree].suspected_flip && !(node.issues || []).includes('suspected_flip')) {
      badges.push('<span class="badge flagged">所属树疑似方向翻转（启发式）</span>');
    }
    $('position-badge').innerHTML = badges.join('');

    const rows = [];
    rows.push(`<div class="san-line">${moveLabel(node.abs_ply ?? node.ply)}${node.san}</div>`);
    if (node.san_path.length) rows.push(`<div class="path">路径：${node.san_path.join(' ')}</div>`);
    if (pos) {
      const url = videoUrl(pos.time_s);
      rows.push(`<div class="row">画面时间 <strong>${pos.time_s}s</strong>（第 ${pos.occurrence_id + 1} 次出现）`
        + (url ? ` · <a href="${url}" target="_blank" rel="noopener">在原视频定位</a>` : '') + '</div>');
      if (pos.evidence.length) {
        rows.push('<div class="row">字幕证据：' + pos.evidence
          .map((h) => `<span class="badge text">${EVIDENCE_ZH[h.kind] || h.kind}「${h.fragment}」${h.source === 'lead_in' ? '（前一句）' : ''}</span>`).join('') + '</div>');
      }
      rows.push(`<div class="row">字幕原文：${pos.lead_in_text ? `<span class="muted">${pos.lead_in_text}</span> → ` : ''}${DATA.segments[pos.segIndex].text}</div>`);
    } else {
      rows.push('<div class="row muted">该节点没有对齐到任何字幕段（仅浏览棋谱树）。</div>');
    }
    if (node.occurrence_times.length > 1) {
      const buttons = node.occurrence_times.map((t) => {
        const target = allPositions.find((p) => p.tree === activeTree && p.node_id === nodeId && p.time_s === t);
        const active = pos && target && target.time_s === pos.time_s && target.occurrence_id === pos.occurrence_id;
        return target
          ? `<button class="occurrence-btn${active ? ' active' : ''}" data-jump="${target.gIndex}">t=${t}s</button>`
          : `<span class="occurrence-btn" title="该次出现未被接受">t=${t}s</span>`;
      }).join('');
      rows.push(`<div class="row">同一局面的全部出现时刻：${buttons}</div>`);
    }
    if (correction) {
      const v = correction.validation || {};
      rows.push(`<div class="row corrected-box"><strong>人工修正</strong>（${new Date(correction.edited_at).toLocaleString()}）`
        + ` · 保存时校验 ${safeText(v.errors || 0)} 错 / ${safeText(v.warnings || 0)} 警`
        + (correction.note ? ` · 依据：${safeText(correction.note)}` : '')
        + `<div class="muted">parser 原值 <code>${safeText(correction.before || node.fen)}</code></div></div>`);
    }
    rows.push(`<div class="row muted">节点 ${nodeId} · 树 ${activeTree} · 第 ${node.abs_ply ?? '?'} 半回合（取自 FEN 计数）· 树内第 ${node.ply} 步 · ${node.state_status || ''}</div>`);
    rows.push(`<div class="row muted"><code>${safeText(correction ? correction.after : node.fen)}</code></div>`);
    $('position-info').innerHTML = rows.join('');
    $('position-info').querySelectorAll('[data-jump]').forEach((b) => {
      b.onclick = () => selectPosition(Number(b.dataset.jump));
    });
  }

  function highlight(i) {
    segRows.forEach((row) => row && row.classList.remove('active'));
    chipEls.forEach((chip) => chip.classList.remove('active'));
    if (i < 0) return;
    const p = allPositions[i];
    const row = segRows[p.segIndex];
    const chip = chipEls.get(p.segIndex + ':' + p.posIndex);
    if (row) row.classList.add('active');
    if (chip) chip.classList.add('active');
    const host = $('narration');
    if (row) {
      // offsetTop is relative to the offset parent, not the scroll box; measure against the container.
      const top = row.getBoundingClientRect().top - host.getBoundingClientRect().top + host.scrollTop;
      host.scrollTop = top - host.clientHeight / 2 + row.clientHeight / 2;
    }
  }

  let recordStudyPlace=()=>{};
  function selectPosition(i) {
    if (i < 0 || i >= allPositions.length) return;
    const p = allPositions[i];
    if (!canLeaveNode(p.node_id)) return;
    cursor = i;
    activeTree = p.tree;
    activeNode = p.node_id;
    activePos = p;
    recordStudyPlace();
    showNode(p.node_id, p);
    renderTree();
    highlight(i);
    syncEditorNode();
    updateNav();
  }

  function selectTree(tree) {
    if (!treeVisible(tree)) return;
    const i = allPositions.findIndex((p) => p.tree === tree && positionVisible(p));
    if (i >= 0) { selectPosition(i); return; }
    if (!canLeaveNode(DATA.trees[tree].root)) return;
    activeTree = tree;
    activeNode = DATA.trees[tree].root;
    activePos = null;
    cursor = -1;
    showNode(activeNode, null);
    renderTree();
    highlight(-1);
    syncEditorNode();
    updateNav();
  }

  function onTreeNode(nodeId) {
    const i = allPositions.findIndex((p) => p.tree === activeTree && p.node_id === nodeId && positionVisible(p));
    if (i >= 0) { selectPosition(i); return; }
    if (!canLeaveNode(nodeId)) { renderTree(); return; }
    activeNode = nodeId;
    activePos = null;
    cursor = -1;
    showNode(nodeId, null);
    renderTree();
    highlight(-1);
    syncEditorNode();
    updateNav();
  }

  /** Follow the browsing cursor while editing, but never throw away unsaved work silently. */
  function syncEditorNode() {
    if (!editor.isOpen || String(editor.currentNodeId) === String(activeNode)) return;
    editor.open(editorTarget());
  }

  /** The store changed underneath an open editor (delete / clear / load): re-read the same node. */
  function reloadEditor() {
    if (!editor.isOpen) return;
    if (editor.isDirty) return;               // unsaved edits win; the user can discard them explicitly
    editor.open(editorTarget());
  }

  function updateNav() {
    const vis = visiblePositions();
    const at = vis.indexOf(cursor);
    $('prev').disabled = !vis.length || at === 0;
    $('next').disabled = !vis.length || at === vis.length - 1;
  }

  function step(dir) {
    const vis = visiblePositions();
    if (!vis.length) return;
    const at = vis.indexOf(cursor);
    const target = at < 0
      ? (dir > 0 ? vis[0] : vis[vis.length - 1])
      : vis[Math.min(vis.length - 1, Math.max(0, at + dir))];
    selectPosition(target);
  }

  function onKey(event) {
    if (event.target.matches('input, textarea')) return;
    if (event.key === 'ArrowRight') { step(1); event.preventDefault(); }
    if (event.key === 'ArrowLeft') { step(-1); event.preventDefault(); }
    if (event.key === 'f') {
      board.setOrientation(board.orientation === 'white' ? 'black' : 'white');
      if (editor.isOpen) editor.refresh();
    }
    if (event.key === 'e') { toggleEditor(); event.preventDefault(); }
  }

  function refreshAll() {
    renderFilters();
    renderStats();
    renderTreeTabs();
    renderNarration();
    renderCorrections();
    if (!treeVisible(activeTree)) {
      const first = DATA.tree_order.find(treeVisible);
      if (first) { activeTree = first; activeNode = DATA.trees[first].root; cursor = -1; activePos = null; }
    }
    showNode(activeNode, activePos);
    renderTree();
    if (editor.isOpen) syncEditorNode();
    updateNav();
  }

  /* ----------------------------------- bootstrap -------------------------------------- */

  board = new Board($('board'), { pieceBase: Board.pieceBase(), interactive: false });
  store = TE.CorrectionStore({
    media_sha256: DATA.video.sha256 || null,
    graph_revision: DATA.graph_revision || null,
    video_id: DATA.video.video_id || null,
  });
  try{
    const data=JSON.parse(localStorage.getItem(overlayKey)||'null');
    if(data&&data.media_sha256===DATA.video.sha256&&data.graph_revision===DATA.graph_revision)store.load(data);
  }catch{/* Export is still available without local storage. */}
  editor = TE.BoardEditor({
    host: $('editor-host'),
    pieceBase: Board.pieceBase(),
    orientation: () => board.orientation,
    effectiveFen,
    subtree: subtreeOf,
    store,
    graphRevision: DATA.graph_revision,
    mediaSha256: DATA.video.sha256,
    onSaved: () => { refreshAll();persistCorrections(); if (editor.isOpen) editor.refresh(); },
    onCancelled: () => closeEditor(),
    onChanged: (dirty) => $('edit-toggle').classList.toggle('dirty', dirty),
  });

  renderHeader();
  renderNotes();
  $('prev').onclick = () => step(-1);
  $('next').onclick = () => step(1);
  $('flip').onclick = () => {
    board.setOrientation(board.orientation === 'white' ? 'black' : 'white');
    if (editor.isOpen) editor.refresh();
  };
  const analyse=document.createElement('button');analyse.className='btn secondary';analyse.textContent='在公共分析棋盘探索';
  $('flip').parentElement.append(analyse);
  analyse.onclick=()=>{
    const original=DATA.trees[activeTree],nodes={};
    for(const [id,n] of Object.entries(original.nodes))nodes[id]={...n,uci:n.move_uci,parent_id:n.parentId,fen:effectiveFen(id)};
    const history=[];for(let id=String(activeNode);nodes[id]?.parent_id;id=nodes[id].parent_id)history.unshift(nodes[id].uci);
    sessionStorage.setItem('cc-analysis-source',JSON.stringify({source:{type:'tree',tree:{root_id:original.root,nodes},selected_history:history},orientation:board.orientation,
      return_context:{route:location.href,label:'返回视频棋谱',source_id:String(activeNode)}}));
    sessionStorage.setItem('cc-tutorial-return',JSON.stringify({page:location.pathname,tree:activeTree,node:activeNode,orientation:board.orientation}));
    location.href='/#/analysis';
  };
  $('edit-toggle').onclick = toggleEditor;
  $('only-positions').onchange = (e) => document.body.classList.toggle('only-positions', e.target.checked);
  $('show-issues').onchange = onMasterToggle;
  $('corrections-file').onchange = onLoadCorrectionsFile;
  document.addEventListener('keydown', onKey);

  const first = allPositions.findIndex(positionVisible);
  if (first >= 0) selectPosition(first);
  else {
    const tree = DATA.tree_order.find(treeVisible) || activeTree;
    activeTree = tree;
    activeNode = DATA.trees[tree].root;
    showNode(activeNode, null);
    updateNav();
  }
  try{const restore=JSON.parse(sessionStorage.getItem('cc-tutorial-return')||'null');if(restore?.page===location.pathname&&DATA.trees[restore.tree]?.nodes[restore.node]){activeTree=restore.tree;activeNode=restore.node;showNode(activeNode,null);board.setOrientation(restore.orientation);}}catch{}
  refreshAll();
  const deepLink=new URLSearchParams(location.search),requestedTime=Number(deepLink.get('t'));
  const requestedTree=deepLink.get('tree'),requestedNode=deepLink.get('node');
  if(requestedTree&&requestedNode&&DATA.trees[requestedTree]?.nodes[requestedNode]){
    const index=allPositions.findIndex(p=>String(p.tree_id??p.tree)===requestedTree&&String(p.node_id)===requestedNode&&Math.abs(p.time_s-requestedTime)<0.01);
    if(index>=0)selectPosition(index);
    else{activeTree=requestedTree;activeNode=requestedNode;showNode(activeNode,null);renderTree();updateNav();}
  }else if(deepLink.has('t')&&Number.isFinite(requestedTime)&&requestedTime>=0){
    let target=-1,distance=Infinity;
    allPositions.forEach((p,i)=>{const d=Math.abs(p.time_s-requestedTime);if(positionVisible(p)&&d<distance){target=i;distance=d;}});
    if(target>=0)selectPosition(target);
  }
  const intakeId=META?.intake_id;
  if(META?.local_media !== false && /^[a-f0-9]{24}$/.test(intakeId||'')){
    const media=document.createElement('video');media.controls=true;media.preload='metadata';media.setAttribute('aria-label','本地视频');
    media.src='/tutorial/'+intakeId+'/media';
    const hint=document.createElement('p');hint.className='muted';hint.textContent='按时间联动棋盘与字幕，待复核标记保留。';
    let mediaFailed=false;media.onerror=()=>{mediaFailed=true;hint.textContent=DATA.video.source_url?'浏览器无法播放此媒体格式，请使用上方原视频链接。':'浏览器无法播放此格式。可在原播放器查看视频，或继续阅读棋谱与字幕。';};
    $('player').append(media,hint);
    const noteUrl='/api/academy/notes/position/video:'+intakeId;let ready=false,timer=0,last='',lastTime=0;
    const saveHere=(keepalive=false)=>{if(!ready||mediaFailed)return;const value={seconds:Math.round(media.currentTime*10)/10,node:String(activeNode??''),tree:String(activeTree??''),title:String(DATA.video?.title||'视频棋谱').slice(0,120)},key=JSON.stringify(value);
      if(key===last)return;last=key;lastTime=performance.now();fetch(noteUrl,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({value}),keepalive}).then(r=>{if(!r.ok)throw Error()}).catch(()=>{if(last===key)last='';hint.textContent='当前进度未保存，可继续播放或暂停后重试。'})};
    recordStudyPlace=()=>{if(!ready)return;clearTimeout(timer);timer=setTimeout(saveHere,450)};
    const restore=async()=>{try{if(!deepLink.has('t')&&!deepLink.has('node')&&!deepLink.has('tree')){const r=await fetch(noteUrl,{cache:'no-store'});if(r.ok){const value=(await r.json()).value;if(value&&Number.isFinite(value.seconds)&&value.seconds>=0&&media.paused&&media.currentTime<.1){const i=allPositions.findIndex(x=>String(x.node_id)===value.node&&String(x.tree)===value.tree&&positionVisible(x));if(i>=0)selectPosition(i);media.currentTime=Math.min(value.seconds,media.duration||value.seconds);hint.textContent='已恢复上次视频时间与可用分支；可从这里继续。';}}}}finally{ready=true}};
    media.addEventListener('loadedmetadata',()=>restore().catch(()=>{ready=true}),{once:true});media.addEventListener('pause',()=>saveHere());media.addEventListener('seeked',recordStudyPlace);media.addEventListener('timeupdate',()=>{if(!media.paused&&performance.now()-lastTime>5000)saveHere()});window.addEventListener('pagehide',()=>{clearTimeout(timer);saveHere(true)});
    const askHere=document.createElement('button');askHere.type='button';askHere.className='btn secondary';askHere.textContent='询问这一段';askHere.onclick=()=>{const n=DATA.trees?.[activeTree]?.nodes?.[activeNode];const fen=String(n?.fen||'');saveHere(true);const question='请解释这段视频约 '+Math.round(media.currentTime)+' 秒的局面'+(fen?'，FEN：'+fen:'')+'。';try{sessionStorage.setItem('academy-media-question',JSON.stringify({question,route:'/tutorial/'+intakeId}))}catch{}location.assign('/#/agent')};$('player').append(askHere);
    if(deepLink.has('t')&&Number.isFinite(requestedTime)&&requestedTime>=0)media.addEventListener('loadedmetadata',()=>{media.currentTime=Math.min(requestedTime,Number.isFinite(media.duration)?media.duration:requestedTime);},{once:true});
    let previous=-1;
    media.addEventListener('timeupdate',()=>{
      const i=allPositions.findIndex(p=>p.time_s>=media.currentTime-1&&p.time_s<=media.currentTime+1&&positionVisible(p));
      if(i>=0&&i!==previous&&!editor.isOpen){previous=i;selectPosition(i);}
    });
    document.addEventListener('click',event=>{const link=event.target.closest('a');if(mediaFailed||!link?.href||!DATA.video.source_url||!link.href.startsWith(DATA.video.source_url))return;const params=new URL(link.href).searchParams;if(!params.has('t'))return;const t=Number(params.get('t'));if(Number.isFinite(t)&&t>=0){event.preventDefault();if(media.readyState)media.currentTime=t;else{media.addEventListener('loadedmetadata',()=>{media.currentTime=t;},{once:true});media.load();}media.scrollIntoView({block:'nearest'});}});
  }
})();
