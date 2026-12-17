/* Prototype board editor + correction store.
 *
 * Deliberately independent of chess.js legality: the whole point is fixing broken parser
 * output, so an illegal position must still be editable. chess.js is used only to produce
 * advisory warnings, never to block an edit.
 *
 * Corrections are non-destructive: graph.json is never touched, every edit is stored as an
 * overlay bound to media sha256 + graph revision, and exported as a downloadable JSON file.
 */
(function () {
  const FILES = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'];
  const PALETTE = [
    { code: 'K', label: '白王' }, { code: 'Q', label: '白后' }, { code: 'R', label: '白车' },
    { code: 'B', label: '白象' }, { code: 'N', label: '白马' }, { code: 'P', label: '白兵' },
    { code: 'k', label: '黑王' }, { code: 'q', label: '黑后' }, { code: 'r', label: '黑车' },
    { code: 'b', label: '黑象' }, { code: 'n', label: '黑马' }, { code: 'p', label: '黑兵' },
  ];

  /* ---------------- FEN helpers (own implementation, tolerates illegal positions) ------- */

  function parseFen(fen) {
    const parts = String(fen || '').trim().split(/\s+/);
    const rows = (parts[0] || '').split('/');
    const cells = new Array(64).fill(null);   // index 0 = a8 ... 63 = h1
    rows.forEach((row, r) => {
      if (r > 7) return;
      let c = 0;
      for (const ch of row) {
        if (ch >= '1' && ch <= '8') { c += Number(ch); continue; }
        if (c > 7) break;
        cells[r * 8 + c] = ch;
        c += 1;
      }
    });
    return {
      cells,
      turn: parts[1] === 'b' ? 'b' : 'w',
      castling: parts[2] || '-',
      ep: parts[3] || '-',
      halfmove: Number.isFinite(Number(parts[4])) ? Number(parts[4]) : 0,
      fullmove: Number.isFinite(Number(parts[5])) && Number(parts[5]) > 0 ? Number(parts[5]) : 1,
      rankCount: rows.length,
    };
  }

  function serializeFen(st) {
    const rows = [];
    for (let r = 0; r < 8; r++) {
      let row = '';
      let empty = 0;
      for (let c = 0; c < 8; c++) {
        const p = st.cells[r * 8 + c];
        if (!p) { empty += 1; continue; }
        if (empty) { row += empty; empty = 0; }
        row += p;
      }
      if (empty) row += empty;
      rows.push(row);
    }
    return [rows.join('/'), st.turn, st.castling || '-', st.ep || '-', st.halfmove, st.fullmove].join(' ');
  }

  /** Vertical mirror of the board part: the suspected parser defect in sample B. */
  function flipVertical(st) {
    const cells = new Array(64).fill(null);
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) cells[r * 8 + c] = st.cells[(7 - r) * 8 + c];
    }
    return { ...st, cells };
  }

  /** Advisory only. Errors are rule violations a human almost certainly wants to know about. */
  function validate(st) {
    const notes = [];
    const cells = st.cells;
    if (st.rankCount !== 8) notes.push({ level: 'error', text: `FEN 只有 ${st.rankCount} 条横线（应为 8）` });
    const wk = cells.filter((p) => p === 'K').length;
    const bk = cells.filter((p) => p === 'k').length;
    if (wk !== 1) notes.push({ level: 'error', text: `白王数量 ${wk}（应为 1）` });
    if (bk !== 1) notes.push({ level: 'error', text: `黑王数量 ${bk}（应为 1）` });
    const badPawns = [];
    for (let c = 0; c < 8; c++) {
      if (/[Pp]/.test(cells[c] || '')) badPawns.push(FILES[c] + '8');
      if (/[Pp]/.test(cells[56 + c] || '')) badPawns.push(FILES[c] + '1');
    }
    if (badPawns.length) notes.push({ level: 'error', text: `兵出现在第 1/8 横线：${badPawns.join(' ')}` });
    const total = cells.filter(Boolean).length;
    if (total > 32) notes.push({ level: 'warn', text: `棋子总数 ${total}，超过 32` });
    const rights = st.castling && st.castling !== '-' ? st.castling : '';
    if (rights.includes('K') && cells[63] !== 'R') notes.push({ level: 'warn', text: '保留白方短易位权，但 h1 不是白车' });
    if (rights.includes('Q') && cells[56] !== 'R') notes.push({ level: 'warn', text: '保留白方长易位权，但 a1 不是白车' });
    if (rights.includes('k') && cells[7] !== 'r') notes.push({ level: 'warn', text: '保留黑方短易位权，但 h8 不是黑车' });
    if (rights.includes('q') && cells[0] !== 'r') notes.push({ level: 'warn', text: '保留黑方长易位权，但 a8 不是黑车' });
    if ((rights.includes('K') || rights.includes('Q')) && cells[60] !== 'K') notes.push({ level: 'warn', text: '保留白方易位权，但 e1 不是白王' });
    if ((rights.includes('k') || rights.includes('q')) && cells[4] !== 'k') notes.push({ level: 'warn', text: '保留黑方易位权，但 e8 不是黑王' });
    if (st.ep !== '-' && !/^[a-h][36]$/.test(st.ep)) notes.push({ level: 'warn', text: `吃过路兵格 ${st.ep} 不在第 3/6 横线` });
    if (typeof Chess === 'function') {
      const fen = serializeFen(st);
      try {
        const game = new Chess(fen);
        const back = typeof game.fen === 'function' ? game.fen() : '';
        if (back.split(' ')[0] !== fen.split(' ')[0]) {
          notes.push({ level: 'warn', text: 'chess.js 不接受该局面（已按初始局面回退），保存后仍会记录你的盘面' });
        } else if (typeof game.in_check === 'function' && game.in_check()) {
          const other = st.turn === 'w' ? '黑' : '白';
          notes.push({ level: 'warn', text: `${other}方处于被将军状态却轮到对方走子，通常不合法` });
        }
      } catch (error) {
        notes.push({ level: 'warn', text: 'chess.js 校验失败：' + String(error.message || error).slice(0, 80) });
      }
    }
    return notes;
  }

  /* --------------------------- correction store ---------------------------------------- */

  function CorrectionStore(meta) {
    const map = new Map();
    const store = {
      get size() { return map.size; },
      get(id) { return map.get(String(id)); },
      ids() { return [...map.keys()]; },
      all() { return [...map.values()]; },
      has(id) { return map.has(String(id)); },
      set(id, record) {
        const rec = { ...record, node_id: String(id) };
        map.set(String(id), rec);
        return rec;
      },
      remove(id) { return map.delete(String(id)); },
      clear() { map.clear(); },
      /** Accepts a parsed corrections file; rejects foreign samples instead of mixing them. */
      load(json) {
        if (!json || json.schema !== 'tutorial-corrections-v1' || !Array.isArray(json.corrections)) {
          return { ok: false, error: '不是 tutorial-corrections-v1 格式' };
        }
        if (meta.media_sha256 && json.media_sha256 && json.media_sha256 !== meta.media_sha256) {
          return { ok: false, error: `媒体指纹不符：文件属于 ${(json.media_sha256 || '').slice(0, 12)}，当前是 ${(meta.media_sha256 || '').slice(0, 12)}` };
        }
        map.clear();
        json.corrections.forEach((c) => { if (c && c.node_id != null) map.set(String(c.node_id), c); });
        return { ok: true, count: map.size, stale: Boolean(meta.graph_revision && json.graph_revision && json.graph_revision !== meta.graph_revision) };
      },
      toJSON() {
        return {
          schema: 'tutorial-corrections-v1',
          kind: 'human_overlay',
          note: '人工修正覆盖层，不修改 parser 产物；下游必须与 parser_raw 区分对待',
          media_sha256: meta.media_sha256 || null,
          graph_revision: meta.graph_revision || null,
          video_id: meta.video_id || null,
          generated_at: new Date().toISOString(),
          source: 'human',
          count: map.size,
          corrections: store.all(),
        };
      },
      download(filename) {
        const blob = new Blob([JSON.stringify(store.toJSON(), null, 1)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename || 'corrections.json';
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
        return a.download;
      },
    };
    return store;
  }

  /* ------------------------------- board editor ---------------------------------------- */

  /**
   * opts: { host, pieceBase, orientation(), effectiveFen(nodeId), subtree(nodeId),
   *         store, onSaved(record), onCancelled(), onChanged() }
   */
  function BoardEditor(opts) {
    const host = opts.host;
    let node = null;
    let st = null;
    let dirty = false;
    let brush = 'K';       // currently selected palette piece, '' = eraser

    const el = (tag, cls, text) => {
      const n = document.createElement(tag);
      if (cls) n.className = cls;
      if (text != null) n.textContent = text;
      return n;
    };

    const root = el('div', 'editor');
    const boardWrap = el('div', 'editor-main');
    const grid = el('div', 'board editor-board');
    boardWrap.append(grid);
    const side = el('div', 'editor-side');
    const palette = el('div', 'palette');
    const fields = el('div', 'fen-fields');
    const fenLine = el('div', 'fen-line');
    const advice = el('div', 'advice');
    const downstream = el('div', 'downstream');
    const noteField = el('textarea', 'note-field');
    noteField.placeholder = '修正依据（可选）：例如“视频 3:12 画面里白车在 a8，识别成了 a1”';
    const actions = el('div', 'editor-actions');
    side.append(palette, fields, fenLine, advice, downstream, noteField, actions);
    root.append(boardWrap, side);
    host.replaceChildren(root);
    root.hidden = true;

    const squares = [];
    for (let i = 0; i < 64; i++) {
      const sq = el('div', 'sq');
      sq.dataset.index = String(i);
      sq.addEventListener('click', (event) => onSquare(i, event.shiftKey));
      sq.addEventListener('contextmenu', (event) => { event.preventDefault(); onSquare(i, true); });
      grid.append(sq);
      squares.push(sq);
    }

    function renderPalette() {
      palette.replaceChildren();
      const items = [{ code: '', label: '橡皮擦' }].concat(PALETTE);
      items.forEach((item) => {
        const b = el('button', 'palette-btn' + (brush === item.code ? ' active' : ''));
        b.type = 'button';
        b.title = item.label;
        if (item.code) {
          const img = document.createElement('img');
          const color = item.code === item.code.toUpperCase() ? 'w' : 'b';
          img.src = opts.pieceBase + color + item.code.toUpperCase() + '.svg';
          img.alt = item.label;
          b.append(img);
        } else {
          b.textContent = '⌫';
        }
        b.onclick = () => { brush = item.code; renderPalette(); };
        palette.append(b);
      });
    }

    function renderGrid() {
      const flipped = opts.orientation() === 'black';
      for (let i = 0; i < 64; i++) {
        // Display position -> board index (a8 = 0). Flipped view mirrors both axes.
        const src = flipped ? 63 - i : i;
        const row = Math.floor(i / 8);
        const col = i % 8;
        const sq = squares[i];
        const isLight = (row + col) % 2 === 0;
        sq.className = 'sq ' + (isLight ? 'light' : 'dark');
        sq.innerHTML = '';
        const piece = st.cells[src];
        sq.dataset.sq = FILES[flipped ? 7 - col : col] + (flipped ? row + 1 : 8 - row);
        if (piece) {
          const img = document.createElement('img');
          img.src = opts.pieceBase + (piece === piece.toUpperCase() ? 'w' : 'b') + piece.toUpperCase() + '.svg';
          img.alt = piece;
          sq.append(img);
        }
        const showFile = row === 7;
        const showRank = col === 0;
        if (showFile) sq.append(el('span', 'coord f', sq.dataset.sq[0]));
        if (showRank) sq.append(el('span', 'coord r', sq.dataset.sq[1]));
      }
    }

    function renderFields() {
      fields.replaceChildren();
      const turnRow = el('div', 'field-row');
      turnRow.append(el('label', null, '行棋方'));
      ['w', 'b'].forEach((t) => {
        const b = el('button', 'mini' + (st.turn === t ? ' active' : ''), t === 'w' ? '白' : '黑');
        b.type = 'button';
        b.onclick = () => { st.turn = t; touch(); };
        turnRow.append(b);
      });
      const flipBtn = el('button', 'mini', '上下翻转盘面');
      flipBtn.type = 'button';
      flipBtn.title = '把 8 条横线整体镜像；用于修正疑似方向读反的局面';
      flipBtn.onclick = () => { st = flipVertical(st); touch(); };
      turnRow.append(flipBtn);
      fields.append(turnRow);

      const textFields = [
        ['castling', '易位权', st.castling, '如 KQkq 或 -'],
        ['ep', '吃过路兵', st.ep, '如 e3 或 -'],
        ['halfmove', '半回合数', String(st.halfmove), '数字'],
        ['fullmove', '回合数', String(st.fullmove), '数字'],
      ];
      const row = el('div', 'field-row wrap');
      textFields.forEach(([key, label, value, placeholder]) => {
        const wrap = el('label', 'field');
        wrap.append(el('span', null, label));
        const input = document.createElement('input');
        input.value = value;
        input.placeholder = placeholder;
        input.addEventListener('change', () => {
          if (key === 'halfmove' || key === 'fullmove') st[key] = Number(input.value) || 0;
          else st[key] = input.value.trim() || '-';
          touch();
        });
        wrap.append(input);
        row.append(wrap);
      });
      fields.append(row);

      fenLine.replaceChildren();
      const fenInput = document.createElement('input');
      fenInput.className = 'fen-text';
      fenInput.setAttribute('aria-label','手动修正 FEN');
      fenInput.value = serializeFen(st);
      const apply = el('button', 'mini', '应用整串 FEN');
      apply.type = 'button';
      apply.onclick = () => { st = parseFen(fenInput.value); touch(); };
      fenLine.append(fenInput, apply);
    }

    function renderAdvice() {
      const notes = validate(st);
      advice.replaceChildren();
      advice.append(el('div', 'advice-title', notes.length ? '校验提示（不阻止保存）' : '校验通过：未发现规则冲突'));
      notes.forEach((n) => advice.append(el('div', 'advice-item ' + n.level, n.text)));
      const errors = notes.filter((n) => n.level === 'error').length;
      return { notes, errors, warnings: notes.length - errors };
    }

    /** Editing a parent invalidates the parser's moves below it; report, never rewrite. */
    function renderDownstream() {
      downstream.replaceChildren();
      if (!node) return;
      const kids = opts.subtree(node.id) || [];
      if (!kids.length) return;
      const fen = serializeFen(st);
      const problems = [];
      kids.forEach((child) => {
        const parentFen = String(child.parent_id) === String(node.id) ? fen : opts.effectiveFen(child.parent_id);
        if (!child.move_uci || !parentFen) return;
        if (typeof Chess !== 'function') return;
        try {
          const game = new Chess(parentFen);
          const from = child.move_uci.slice(0, 2);
          const to = child.move_uci.slice(2, 4);
          const promo = child.move_uci.length > 4 ? child.move_uci[4] : undefined;
          const moved = game.move({ from, to, promotion: promo });
          if (!moved) { problems.push(`节点 ${child.id}（${child.san}）：着法 ${child.move_uci} 在新父局面下不合法`); return; }
          if (game.fen().split(' ')[0] !== String(child.fen).split(' ')[0]) {
            problems.push(`节点 ${child.id}（${child.san}）：走完 ${child.move_uci} 后与其记录局面不一致`);
          }
        } catch (error) {
          problems.push(`节点 ${child.id}：无法校验（${String(error.message || error).slice(0, 40)}）`);
        }
      });
      downstream.append(el('div', 'advice-title', problems.length
        ? `下游 ${problems.length} 个节点需复核（本工具不会自动改写它们）`
        : `下游 ${kids.length} 个节点与新盘面一致`));
      problems.slice(0, 8).forEach((p) => downstream.append(el('div', 'advice-item warn', p)));
      if (problems.length > 8) downstream.append(el('div', 'advice-item warn', `…另有 ${problems.length - 8} 条`));
    }

    function touch() {
      dirty = true;
      renderGrid();
      renderFields();
      renderAdvice();
      renderDownstream();
      if (opts.onChanged) opts.onChanged(true);
    }

    function onSquare(displayIndex, erase) {
      const flipped = opts.orientation() === 'black';
      const src = flipped ? 63 - displayIndex : displayIndex;
      st.cells[src] = erase ? null : (brush || null);
      touch();
    }

    function renderActions() {
      actions.replaceChildren();
      const save = el('button', 'btn primary', '保存为本节点的人工修正');
      save.type = 'button';
      save.onclick = () => {
        const check = renderAdvice();
        const before = node ? node.fen : null;
        const after = serializeFen(st);
        const record = opts.store.set(node.id, {
          tree: node.tree,
          kind: 'fen_override',
          before,
          after,
          issues_at_edit: node.issues || [],
          validation: { errors: check.errors, warnings: check.warnings,
                        messages: check.notes.map((n) => n.level + ': ' + n.text) },
          note: noteField.value.trim() || null,
          edited_at: new Date().toISOString(),
          source: 'human',
          graph_revision: opts.graphRevision || null,
          media_sha256: opts.mediaSha256 || null,
        });
        dirty = false;
        if (opts.onSaved) opts.onSaved(record);
      };
      const revert = el('button', 'btn secondary', '丢弃本次改动');
      revert.type = 'button';
      revert.onclick = () => { if (node) load(node); };
      const clear = el('button', 'btn secondary', '删除本节点已有修正');
      clear.type = 'button';
      clear.disabled = !opts.store.has(node ? node.id : '');
      clear.onclick = () => {
        opts.store.remove(node.id);
        if (opts.onSaved) opts.onSaved(null);
      };
      const close = el('button', 'btn secondary', '退出编辑');
      close.type = 'button';
      close.onclick = () => { if (opts.onCancelled) opts.onCancelled(); };
      actions.append(save, revert, clear, close);
    }

    function load(target) {
      node = target;
      st = parseFen(opts.store.get(target.id) ? opts.store.get(target.id).after : target.fen);
      dirty = false;
      noteField.value = (opts.store.get(target.id) || {}).note || '';
      brush = 'K';
      renderPalette();
      renderGrid();
      renderFields();
      renderAdvice();
      renderDownstream();
      renderActions();
      if (opts.onChanged) opts.onChanged(false);
    }

    return {
      open(target) { root.hidden = false; load(target); },
      close() { root.hidden = true; node = null; },
      refresh() { if (node && !dirty) load(node); else if (node) { renderGrid(); renderActions(); } },
      get isOpen() { return !root.hidden; },
      get isDirty() { return dirty; },
      get currentNodeId() { return node ? node.id : null; },
      serialize: serializeFen,
      parse: parseFen,
      validateFen(fen) { return validate(parseFen(fen)); },
    };
  }

  window.TutorialEditor = { parseFen, serializeFen, flipVertical, validate, CorrectionStore, BoardEditor };
})();
