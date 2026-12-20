/* Shared import panel for review and learner history. */
(function () {
  const make = (tag, text, cls) => { const node = document.createElement(tag); if (text) node.textContent = text; if (cls) node.className = cls; return node; };
  async function post(path, body) {
    const r = await fetch('/api/game-import/' + path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await r.json();
    if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
    return data;
  }
  window.GameImport = {mount(host, onSelect, onSaved) {
    const panel = make('section', null, 'card game-import');
    panel.append(make('h2', '棋谱导入与同步'), make('p', '下载公开对局，重复导入自动去重。导入后可选一盘复盘，或前往棋谱库与记忆批量分析。', 'muted'));
    const source = make('select', null, 'btn'), username = make('input'), count = make('select', null, 'btn'), file = make('input'), side = make('select', null, 'btn');
    source.setAttribute('aria-label', '棋谱来源'); username.setAttribute('aria-label', '平台用户名'); count.setAttribute('aria-label', '导入范围'); side.setAttribute('aria-label', '本地棋谱执子颜色');
    source.add(new Option('Lichess', 'lichess')); source.add(new Option('Chess.com', 'chesscom')); source.add(new Option('本地 PGN 文件', 'local'));
    username.placeholder = '输入 Lichess 用户名'; username.maxLength = 50;
    for (const n of [10, 25, 50, 100]) count.add(new Option('最近 ' + n + ' 局', n)); count.value = '100';
    file.type = 'file'; file.accept = '.pgn,.txt'; file.setAttribute('aria-label', '上传单局或多局 PGN');
    side.add(new Option('按已保存用户名识别，未匹配逐盘选择', 'auto'));
    side.add(new Option('本文件均为我执白', 'white')); side.add(new Option('本文件均为我执黑', 'black'));
    const button = make('button', '一键导入', 'btn primary'), status = make('p'), results = make('div'); status.setAttribute('role','status');
    const controls = make('div', null, 'board-tools'); controls.append(source, username, count, file, side, button); panel.append(controls, status, results); host.append(panel);
    source.onchange = () => { const local = source.value === 'local'; file.hidden = side.hidden = !local; username.hidden = count.hidden = local; username.placeholder = '输入 ' + (source.value === 'lichess' ? 'Lichess' : 'Chess.com') + ' 用户名'; }; source.onchange();

    function resolveGames(items, platform) {
      return new Promise((resolve, reject) => {
        const card = make('section', null, 'card');
        card.append(make('h3', '需要逐盘确认执子颜色'), make('p', '用户名无法唯一确定你执哪一方；系统不会用 Elo 猜测。请为每盘选择，或留空跳过。', 'muted'));
        const rows = [];
        for (const game of items) {
          const row = make('div', null, 'board-tools');
          const text = make('span', `${game.headers.White || '白方'} vs ${game.headers.Black || '黑方'} · ${game.headers.Date || ''}`);
          const select = make('select', null, 'btn');
          select.setAttribute('aria-label',`逐盘执子：${game.headers.White} vs ${game.headers.Black}`);
          select.add(new Option('跳过这盘', ''));
          select.add(new Option('我执白', 'white'));
          select.add(new Option('我执黑', 'black'));
          row.append(text, select); card.append(row); rows.push([game, select]);
        }
        const confirm = make('button', '按选择导入', 'btn primary'), cancel = make('button', '取消', 'btn sm');
        const actions = make('div', null, 'board-tools'); actions.append(confirm, cancel); card.append(actions);
        confirm.onclick = () => {
          const resolutions = {};
          for (const [game, select] of rows) if (select.value) resolutions[game.fingerprint] = select.value;
          card.remove(); resolve({resolutions, platform});
        };
        cancel.onclick = () => { card.remove(); reject(Error('已取消导入')); };
        results.append(card);
      });
    }

    button.onclick = async () => {
      button.disabled = true; for (const c of [source, username, count, file, side]) c.disabled = true;
      results.replaceChildren(); status.textContent = '正在读取棋谱，请稍候…';
      try {
        let pgn, name = '', downloadErrors = [], resolutions = {}, platform = source.value;
        if (source.value === 'local') {
          const selected = file.files[0]; if (!selected) throw Error('请选择 PGN 文件');
          if (selected.size > 2_000_000) throw Error('文件最大 2 MB，每批最多 100 局'); pgn = await selected.text();
          const preview=await post('preview',{pgn,player:side.value,platform});
          if(preview.needs_resolution?.length)resolutions=(await resolveGames(preview.needs_resolution,platform)).resolutions;
        } else {
          name = username.value.trim(); if (!name) throw Error('请填写平台用户名');
          const downloaded = await post('download', {platform:source.value, username:name, count:Number(count.value)});
          pgn = downloaded.pgn;
          downloadErrors = downloaded.errors;
          if (!pgn) throw Error(downloaded.errors.length ? downloaded.errors.map(e=>e.error).join('；') : '该用户暂无可导入的公开标准国际象棋对局');
          if (downloaded.needs_resolution?.length) {
            const answer = await resolveGames(downloaded.needs_resolution, source.value);
            resolutions = answer.resolutions;
          }
        }
        const saved = await post('save', {pgn, username:name, player:side.value, platform, resolutions});
        saved.errors.unshift(...downloadErrors);
        status.textContent = `新增 ${saved.imported} 局，重复 ${saved.duplicates} 局，跳过 ${saved.errors.length} 局。`;
        if (saved.unresolved?.length) status.textContent += ` 仍有 ${saved.unresolved.length} 局未确认执子颜色，已跳过。`;
        if (saved.errors.length) results.append(make('p', saved.errors.map(e=>e.error).join('；')));
        if (saved.games.length && onSelect) {
          const select = make('select', null, 'btn'); select.setAttribute('aria-label','选择已导入棋局');
          saved.games.forEach((g,i)=>select.add(new Option(`${g.headers.Date || ''} · ${g.headers.White || '白方'} vs ${g.headers.Black || '黑方'} · ${g.headers.Result || '*'}`,i)));
          const open = make('button', '载入复盘', 'btn'); open.onclick = () => onSelect(saved.games[Number(select.value)]); results.append(select, open);
        }
        const link = make('a','前往棋谱库与记忆分析棋局','btn'); link.href = '#/profile'; results.append(link);
        if (onSaved) await onSaved();
      } catch (e) { status.textContent = e.message; }
      finally { button.disabled = false; for (const c of [source, username, count, file, side]) c.disabled = false; }
    };
  }};
})();
