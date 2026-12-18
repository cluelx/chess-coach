/* 应用主逻辑：选档、课程、题库、复盘播放器。 */
(function () {
  const $ = (sel, root = document) => root.querySelector(sel);
  let app = $("#app");
  const toastEl = $("#toast");

  const state = { boot: null };

  function toast(msg, ms = 2400) {
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => toastEl.classList.remove("show"), ms);
  }

  function requestError(message, payload, status) {
    const error = new Error(message || payload?.message || "请求失败");
    if (payload) error.payload = payload;
    if (status) error.status = status;
    return error;
  }

  async function responseError(res) {
    let payload = null;
    let message = res.statusText;
    try {
      const body = await res.json();
      if (body.detail && typeof body.detail === "object") {
        payload = body.detail;
        message = payload.message || message;
      } else if (body.detail) {
        message = body.detail;
        payload = { message };
      }
    } catch (e) {}
    return requestError(message, payload, res.status);
  }

  async function api(path, opts) {
    // A missing local service must not leave a blank screen. Long analyses and mutations have their own lifecycle.
    const simpleRead=(!opts||!opts.method)&&['/api/bootstrap','/api/openings'].includes(path);
    let res;
    try {
      res=await fetch(path, simpleRead && !opts?.signal && typeof AbortSignal.timeout==='function'
        ? {...opts,signal:AbortSignal.timeout(15000)} : opts);
    } catch(e) {
      if(e.name==='TimeoutError')throw requestError('本地服务响应超时，请稍后再试。');
      throw e;
    }
    if (!res.ok) throw await responseError(res);
    return res.json();
  }

  const apiPost = (path, body) =>
    api(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

  // 流式接口：进度用 stage 事件，结果在 done 事件里。
  async function apiStream(path, body, { signal, onEvent } = {}) {
    const res = await fetch(path, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify(body), signal });
    if (!res.ok) throw await responseError(res);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let result = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const chunk = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        const line = chunk.split("\n").find(part => part.startsWith("data: "));
        if (!line) continue;
        let event;
        try { event = JSON.parse(line.slice(6)); } catch { continue; }
        if (event.type === "stage") onEvent?.(event.text);
        else if (event.type === "done") result = event.data;
        else if (event.type === "error") throw requestError(event.message, event.error);
      }
    }
    if (!result) throw requestError("没有收到可用的回复，请重试",
      {message: "没有收到可用的回复，请重试", code: "empty_stream", stage: "stream", retryable: true});
    return result;
  }

  function el(tag, cls, html) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html != null) n.innerHTML = html;
    return n;
  }

  const LEVEL_NAMES = { 1: "入门", 2: "进阶", 3: "高级" };
  const SEV_CLASS = (s) => (s >= 90 ? "s90" : s >= 60 ? "s60" : s >= 40 ? "s40" : "s0");
  const PIECE_CN = { p: "兵", n: "马", b: "象", r: "车", q: "后", k: "王" };

  // 静态特征可视化只在复盘证据面板里用到，首次打开时再加载，首屏不必等这 14KB。
  let featureBundle = null;
  function ensureFeatureBundle() {
    if (window.createReviewEvidence) return Promise.resolve();
    if (!featureBundle) {
      featureBundle = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "/static/review-lab/features.js?v=2";
        script.onload = () => resolve();
        script.onerror = () => {
          featureBundle = null;
          reject(requestError("可视化模块加载失败，请检查网络后重试", { retryable: true }));
        };
        document.head.append(script);
      });
    }
    return featureBundle;
  }

  // ------------------------------------------------------------------
  // 启动
  // ------------------------------------------------------------------
  async function boot() {
    state.boot = await api("/api/bootstrap");
    renderWho();
    $("#dbinfo").textContent = `题库 ${state.boot.puzzle_total.toLocaleString()} 题`;
  }

  function renderWho() {
    if (!state.boot) return;
    $("#who").innerHTML =
      `<span class="pill green">${LEVEL_NAMES[state.boot.learner.level]}档</span>` +
      `<span>今日 <b>${state.boot.stats.today_attempts}</b> 题</span>`;
  }

  document.getElementById('desktop-video-nav').hidden = false;
  const routes = [
    [/^#\/video$/, () => window.DesktopMedia.render(app)],
    [/^#\/home$/, viewHome],
    [/^#\/first-game(?:\?.*)?$/, () => window.FirstGame.mount(app)],
    [/^#\/task-puzzle\?.+$/,()=>AcademyPlans.puzzle(app,openPuzzleModal)],
    [/^#\/study-material\?.+$/,()=>AcademyPlans.material(app)],
    [/^#\/academy-courses(?:\/([a-z0-9-]+))?$/, id => window.FieldGuide.mount(app,id)],
    [/^#\/learning$/, () => {location.hash='#/agent';}],
    [/^#\/agent$/, () => window.CoachChat.mount(app)],
    [/^#\/learning-plan$/, () => window.LearningSystem.renderTasks(app)],
    [/^#\/settings$/, viewLearningSettings],
    [/^#\/favorites(?:\/([a-f0-9]{32}))?(?:\?.*)?$/, viewFavorites],
    [/^#\/material\/([\w-]+)$/, viewMaterial],
    [/^#\/coach(?:\?.*)?$/, () => { sessionStorage.setItem("coach-merged-notice", "1"); location.hash = "#/agent"; }],
    [/^#\/library(?:\?.*)?$/, viewLibrary],
    [/^#\/openings(?:\/([a-z]+))?$/, viewOpenings],
    [/^#\/courses(?:\/(\d))?$/, viewCourses],
    [/^#\/lesson\/([\w-]+)$/, viewLesson],
    [/^#\/practice(?:\?.*)?$/, viewPractice],
    [/^#\/analysis$/, () => window.AnalysisBoard.render(app)],
    [/^#\/review(?:\?.*)?$/, viewReview],
    [/^#\/diagnostics$/,()=>AcademyExperience.diagnostics(app)],
    [/^#\/study-plan(?:\?.*)?$/,()=>AcademyPlans.render(app)],
    [/^#\/growth$/,()=>AcademyPlans.growth(app)],
    [/^#\/background-tasks$/,()=>AcademyExperience.jobs(app)],
    [/^#\/study-works(?:\?.*)?$/,()=>AcademyWorks.render(app)],
    [/^#\/play(?:\?.*)?$/,()=>AcademyPlay.render(app)],
    [/^#\/repertoire(?:\?.*)?$/,()=>AcademyPlay.library(app)],
    [/^#\/profile$/, () => window.CoachProfile.render(app)],
    [/^#\/training(?:\?.*)?$/, async () => {
      // Keep the public training deep link and its original exercise controls. The
      // learner first sees the same current curriculum as on the home desk.
      const hub=document.createElement('div'),exercises=document.createElement('div');
      app.replaceChildren(hub,exercises);
      if(!new URLSearchParams(location.hash.split('?')[1]||'').has('legacy'))await AcademyPlans.render(hub);
      await window.TrainingPage.render(exercises,openPuzzleModal);
    }],
  ];

  function presentFailure(host, error, retry, title="页面暂时无法加载") {
    const box = el("section", "failure");
    box.setAttribute("role", "alert");
    box.append(label("h2", "", title), label("p", "", /超时/.test(error?.message||"") ? error.message : navigator.onLine
      ? "请检查本地 Chess Coach 服务是否就绪。重试不会重置学习数据。" : "当前网络已断开。恢复连接后请重试。"));
    const info = el("details");
    info.append(label("summary", "", "查看详细原因"), label("p", "", String(error?.message || "未返回详细原因")));
    const again = label("button", "btn", "重新加载");
    again.onclick = () => { again.disabled = true; retry(); };
    box.append(info, again);
    host.replaceChildren(box);
  }

  const parentNav = {"first-game":"favorites","academy-courses":"favorites",lesson:"favorites", material:"favorites", courses:"favorites",
    openings:"library", practice:"library", "learning-plan":"training","study-plan":"training", coach:"agent", learning:"agent"};
  function showNavigation(key) {
    const target = parentNav[key] || key;
    document.querySelectorAll(".nav a").forEach(a => {
      const current = a.dataset.nav === target;
      a.classList.toggle("active", current);
      if (current) {
        a.setAttribute("aria-current", "page");
        document.title = "Chess Coach · " + a.dataset.tip;
      } else a.removeAttribute("aria-current");
    });
  }

  let previousRoute='#/home';
  async function route() {
    // A quick link/hash change can arrive while /api/bootstrap is pending.
    // Startup replays the current hash once the actual bootstrap data is ready.
    if (!state.boot) return;
    if(location.hash==='#/agent'||location.hash==='#/learning')window.CoachChat?.captureContext(previousRoute);
    previousRoute=location.hash||'#/home';
    app.querySelector('.desktop-media')?.dispose?.();
    window.CoachChat?.mount(null);
    document.querySelector('.training-puzzle-overlay')?.dismiss?.();
    window.__analysisDispose?.();
    window.__analysisDispose=null;
    window.__reviewKeys?.(); window.__reviewKeys=null;
    // Pending responses can only populate the detached container of their own route.
    const old = app;
    app = document.createElement("main");
    app.id = "app"; app.className = "app"; app.tabIndex = -1;
    old.replaceWith(app);
    const current = app;
    window.CoachBridge?.detach();
    const hash = location.hash || "#/home";
    document.body.dataset.route = (hash.split("/")[1] || "home").split("?")[0];
    document.body.classList.remove("learning-mode");
    if (rvCloser) { rvCloser(); rvCloser = null; }
    showNavigation(document.body.dataset.route);
    window.scrollTo(0,0);
    if (!state.boot.tutorials_published && /^#\/lesson(?:[/?]|$)/.test(hash)) {
      app.replaceChildren(label("p", "empty", "教程正在校对，暂时下架。"), link("去题库", "#/library"));
      return;
    }
    for (const [re, fn] of routes) {
      const m = hash.match(re);
      if (m) {
        current.setAttribute("aria-busy", "true");
        try {
          await fn(...m.slice(1));if(current.isConnected)AcademyExperience.after(current,document.body.dataset.route).catch(e=>console.warn("学习引导暂不可用"));
        } catch (e) {
          if (current === app) {
            document.body.classList.remove("learning-mode");
            presentFailure(current, e, route);
          }
        } finally {
          current.removeAttribute("aria-busy");
        }
        return;
      }
    }
    location.hash = "#/home";
  }

  // ------------------------------------------------------------------
  // 界面组件
  // ------------------------------------------------------------------
  function label(tag, cls, value) {
    const n = el(tag, cls);
    n.textContent = value;
    return n;
  }

  function link(value, href) {
    const n = label("a", "btn sm", value);
    n.href = href;
    return n;
  }

  function player(examples) {
    const wrap = el("div", "card learning-player");
    const chooser = el("select");
    chooser.setAttribute("aria-label", "选择变化");
    examples.forEach((ex, i) => chooser.add(new Option(ex.title, i)));
    const boardHost = el("div");
    const note = label("p", "muted", "");
    const controls = el("div", "board-tools");
    const prev = label("button", "btn sm", "上一步");
    const next = label("button", "btn sm primary", "下一步");
    const reset = label("button", "btn sm", "重头看");
    const count = label("span", "muted", "");
    const sequence = el("div", "board-tools");
    const source = el("p", "muted");
    let i = 0;
    let ex = examples[0];
    const board = new Board(boardHost, {fen: ex.fen});
    function render(step) {
      i = step;
      board.setFen(ex.fen);
      board.setMarks(ex.marks || []);
      let last = null;
      for (const m of ex.moves.slice(0, i)) {
        last = m.uci ? board.chess.move({from:m.uci.slice(0,2),to:m.uci.slice(2,4),promotion:m.uci[4]}) : board.chess.move(m.san);
      }
      if (last) board.setLastMove(last.from,last.to);
      count.textContent = i + " / " + ex.moves.length;
      note.textContent = (ex.moves[i-1] && ex.moves[i-1].comment) || ex.note;
      prev.disabled = i === 0;
      next.disabled = i >= ex.moves.length;
      Array.from(sequence.children).forEach((b,k) => {
        b.classList.toggle("primary",k+1===i);
        b.setAttribute("aria-pressed",String(k+1===i));
      });
    }
    function change() {
      ex = examples[Number(chooser.value)];
      sequence.replaceChildren();
      ex.moves.forEach((m,k) => {
        const b = label("button","btn sm",m.san);
        b.onclick = () => render(k+1);
        sequence.append(b);
      });
      source.replaceChildren();
      if (ex.source && ex.source.url) {
        const a = link(ex.source.label || "查看来源", ex.source.url);
        a.target = "_blank"; a.rel = "noopener";
        source.append(a);
      } else source.textContent = "教学构造局面";
      render(0);
    }
    chooser.onchange = change;
    controls.append(prev,next,reset,count);
    sequence.classList.add('variation-notes');note.setAttribute('role','status');
    const panel=el("section","player-notes");
    panel.append(chooser,controls,note,sequence,source);
    wrap.append(boardHost,panel);
    prev.onclick=()=>render(i-1); next.onclick=()=>render(i+1); reset.onclick=()=>render(0);
    change();
    return wrap;
  }

  function positionExamples(items) {
    return (items || []).filter(item => item && (item.fen || item.placement)).map((item, index) => ({
      title: item.title || "图示 " + (index + 1),
      fen: item.fen || item.placement + " w - - 0 1",
      moves: Array.isArray(item.moves) ? item.moves : [],
      note: item.note || (!item.fen && item.placement ? "仅棋子摆放，行棋方与历史未确认。" : ""),
      source: item.source,
    }));
  }

  function learningBoardGallery(examples) {
    const wrap = el("div", "learning-board-browser");
    if (!examples.length) return wrap;
    const head = el("div", "learning-board-head");
    const title = label("h3", "learning-board-title", "");
    const pager = el("div", "learning-board-pager");
    const prevDiagram = label("button", "btn sm", "上一图");
    const nextDiagram = label("button", "btn sm", "下一图");
    const diagramCount = label("span", "learning-page-count", "");
    prevDiagram.type = nextDiagram.type = "button";
    pager.append(prevDiagram, diagramCount, nextDiagram);
    head.append(title, pager);

    const boardHost = el("div", "learning-board-host");
    const controls = el("div", "board-tools learning-move-controls");
    const prev = label("button", "btn sm", "上一步");
    const next = label("button", "btn sm primary", "下一步");
    const reset = label("button", "btn sm", "重头看");
    const count = label("span", "learning-step-count", "");
    const sequence = el("div", "learning-san-list");
    const note = label("p", "learning-board-note", "");
    const source = el("p", "muted");
    controls.append(prev, reset, next, count);
    wrap.append(head, boardHost, controls, sequence, note, source);

    let current = 0;
    const steps = examples.map(() => 0);
    const board = new Board(boardHost, {fen: examples[0].fen});

    function currentExample() {
      return examples[current];
    }

    function render() {
      const ex = currentExample();
      const step = steps[current];
      board.setFen(ex.fen);
      board.setMarks(ex.marks || []);
      let last = null;
      for (const move of ex.moves.slice(0, step)) {
        try {
          last = move.uci
            ? board.chess.move({from: move.uci.slice(0, 2), to: move.uci.slice(2, 4), promotion: move.uci[4]})
            : board.chess.move(typeof move === "string" ? move : move.san);
        } catch (error) {
          break;
        }
      }
      if (last) board.setLastMove(last.from, last.to);
      count.textContent = step + " / " + ex.moves.length + " 步";
      const move = ex.moves[step - 1];
      note.textContent = (move && move.comment) || ex.note || ex.title;
      prev.disabled = step === 0;
      next.disabled = step >= ex.moves.length;
      Array.from(sequence.children).forEach((button, index) =>
        button.classList.toggle("primary", index + 1 === step));
    }

    function buildSequence() {
      const ex = currentExample();
      sequence.replaceChildren();
      ex.moves.forEach((move, index) => {
        const button = label("button", "san-chip", typeof move === "string" ? move : move.san);
        button.type = "button";
        button.onclick = () => {
          steps[current] = index + 1;
          render();
        };
        sequence.append(button);
      });
      sequence.hidden = ex.moves.length === 0;
    }

    function show(index) {
      current = Math.max(0, Math.min(examples.length - 1, index));
      const ex = currentExample();
      title.textContent = ex.title;
      diagramCount.textContent = "图示 " + (current + 1) + " / " + examples.length;
      prevDiagram.disabled = current === 0;
      nextDiagram.disabled = current === examples.length - 1;
      source.replaceChildren();
      if (ex.source && ex.source.url) {
        const anchor = link(ex.source.label || "查看来源", ex.source.url);
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        source.append(anchor);
      } else {
        source.textContent = ex.moves.length ? "来源局面，可逐步回放" : "来源局面";
      }
      buildSequence();
      render();
    }

    prevDiagram.onclick = () => show(current - 1);
    nextDiagram.onclick = () => show(current + 1);
    prev.onclick = () => {
      steps[current] = Math.max(0, steps[current] - 1);
      render();
    };
    next.onclick = () => {
      steps[current] = Math.min(examples[current].moves.length, steps[current] + 1);
      render();
    };
    reset.onclick = () => {
      steps[current] = 0;
      render();
    };
    pager.hidden = examples.length < 2;
    wrap.goTo = show;
    show(0);
    return wrap;
  }

  function sourceCacheBadge(cache, onRefresh) {
    if (!cache) return null;
    const row = el("div", "learning-cache");
    const fetched = new Date(cache.fetched_at || "");
    const when = Number.isNaN(fetched.getTime()) ? "" :
      fetched.toLocaleString("zh-CN", {month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit"});
    const text = label("span", "", (cache.hit ? "已使用缓存" : "已解析并缓存") + (when ? " · " + when : ""));
    row.append(text);
    if (onRefresh) {
      const refresh = label("button", "btn sm ghost", "重新解析");
      refresh.type = "button";
      refresh.onclick = async () => {
        refresh.disabled = true;
        refresh.textContent = "解析中…";
        try {
          await onRefresh();
        } finally {
          refresh.disabled = false;
          refresh.textContent = "重新解析";
        }
      };
      row.append(refresh);
    }
    return row;
  }

  function errorInfo(error) {
    const payload = error?.payload || {};
    return {
      message: error?.message || payload.message || "执行失败",
      code: payload.code || "request_error",
      stage: payload.stage || "request",
      operation: payload.operation || "",
      retryable: payload.retryable !== false,
      request_id: payload.request_id || "",
      elapsed_ms: payload.elapsed_ms,
      details: payload.details || "",
      status: error?.status || "",
    };
  }

  function learningErrorPanel(info, onRetry) {
    const wrap = el("div", "learning-error");
    const heading = el("div", "learning-error-head");
    heading.append(label("span", "learning-error-mark", "!"),
                   label("h3", "", "执行失败"));
    wrap.append(heading, label("p", "learning-error-message", info.message));
    const actions = el("div", "learning-error-actions");
    if (onRetry && info.retryable) {
      const retry = label("button", "btn sm primary", "重试");
      retry.type = "button";
      retry.onclick = onRetry;
      actions.append(retry);
    }
    if (info.request_id) {
      const copy = label("button", "btn sm ghost", "复制请求 ID");
      copy.type = "button";
      copy.onclick = async () => {
        try { await navigator.clipboard.writeText(info.request_id); copy.textContent = "已复制"; }
        catch { copy.textContent = info.request_id; }
      };
      actions.append(copy);
    }
    const details = el("details", "learning-error-details");
    details.append(label("summary", "", "查看技术详情"));
    const facts = el("dl", "learning-error-facts");
    for (const [name, value] of [
      ["错误码", info.code],
      ["失败阶段", info.stage],
      ["操作", info.operation || "—"],
      ["请求 ID", info.request_id || "—"],
      ["耗时", info.elapsed_ms != null ? info.elapsed_ms + " ms" : "—"],
      ["HTTP 状态", info.status || "—"],
      ["可重试", info.retryable ? "是" : "否"],
    ]) {
      facts.append(label("dt", "", name), label("dd", "", String(value)));
    }
    details.append(facts);
    if (info.details) {
      const raw = el("pre", "learning-error-log");
      raw.textContent = info.details;
      details.append(label("p", "learning-error-log-label", "模型 / CLI 原始诊断"), raw);
    }
    wrap.append(actions, details);
    return wrap;
  }

  async function viewOpenings(id) {
    const app = $("#app");
    const page = el("section","opening-book");
    app.append(page);
    const pending=label("p","room-status","正在读取开局与变化…");
    pending.setAttribute("role","status");page.append(pending);
    const data=await api("/api/openings");
    if(!page.isConnected)return;
    pending.remove();
    const o = data.find(x=>x.id===id);
    page.append(label("h1","",o ? o.name : "经典开局与变化"));
    if (!o) {
      const list = el("div","opening-shelf");
      for (const item of data) {
        const card = el("article","card learning-card");
        const preview=el("div","opening-preview"),chapter=item.branches[0];
        if(chapter){
          const pos=new Chess(chapter.fen);
          let move;
          for(const m of chapter.moves.slice(0,6)){
            move=m.uci?pos.move({from:m.uci.slice(0,2),to:m.uci.slice(2,4),promotion:m.uci[4]}):pos.move(m.san);
            if(!move)break;
          }
          const board=new Board(preview,{fen:pos.fen()});if(move)board.setLastMove(move.from,move.to);
        }
        const text=el("section"),enter=link(item.branches.length+" 条变化","#/openings/"+item.id);
        enter.append(Academy.icon('next'));
        text.append(label("h2","",item.name),label("p","muted",item.summary),enter);
        card.append(preview,text);
        list.append(card);
      }
      page.append(list);
      return;
    }
    const viewer=player(o.branches),guide=viewer.querySelector('.player-notes');
    page.classList.add('opening-detail');
    page.append(link("全部开局","#/openings"),viewer);
    guide.prepend(label("p","lead",o.summary));
    guide.append(label("p","muted","逐手回放时，试着指出双方控制了哪些中心格、哪些棋子已经出动。"),
                 link("这个开局的实战战术题", "#/library?opening=" + encodeURIComponent(o.practice_tag)));
  }

  async function viewLibrary() {
    const app = $("#app");
    const params = new URLSearchParams(location.hash.split("?")[1] || "");
    const page = el("section","library-page"),bar=el("header","library-heading");
    const primary=link("按档练习","#/practice");
    primary.classList.add("primary");
    bar.append(label("h1", "", state.boot.tutorials_published ? "知识点与题库" : "练习题库"),
      link("经典开局与变化", "#/openings"),link("训练计划","#/training"),primary);
    page.append(bar);
    app.append(page);
    const requestedKp = params.get("kp");
    const kp = state.boot.kps.some(k => k.id === requestedKp) ? requestedKp : "";
    if (kp) {
      const r = await api("/api/knowledge/"+encodeURIComponent(kp));
      const detail = el("div","card learning-card");
      detail.append(label("h2","",r.kp.name), label("p","lead",r.kp.summary));
      for (const p of r.kp.explain || []) detail.append(label("p","",p));
      if (r.kp.mistake) detail.append(label("p","muted",r.kp.mistake));
      r.lessons.forEach(l=>detail.append(link(l.title,l.href)));
      page.append(detail,link("全部知识点","#/library"));
    } else if (state.boot.tutorials_published) {
      const grid=el("div","learning-grid");
      state.boot.kps.forEach(k=>{
        const card=el("div","card learning-card");
        card.append(link(k.name,"#/library?kp="+encodeURIComponent(k.id)),label("p","muted",k.summary));
        grid.append(card);
      });
      page.append(grid);
    }
    const filters=el("form","library-filters");
    const theme=el("select"); theme.setAttribute("aria-label","战术主题");
    theme.add(new Option("全部主题",""));
    const themeNames=new Set(state.boot.practice_themes);
    for(const t of [...themeNames].sort()) theme.add(new Option(themeCN(t),t));
    const requestedTheme = params.get("theme");
    if (themeNames.has(requestedTheme)) theme.value = requestedTheme;
    const studied=el("select"); studied.setAttribute("aria-label","做题状态");
    [["全部进度",""],["未做","new"],["做过","seen"]].forEach(([n,v])=>studied.add(new Option(n,v)));
    const opening=el("input"); opening.placeholder="开局标签，如 French";
    opening.value = params.get("opening") || "";
    const low=el("input"), high=el("input");
    low.type=high.type="number"; low.placeholder="最低难度"; high.placeholder="最高难度";
    const submit=label("button","btn sm primary","筛选"); submit.type="submit";
    for(const [field,title] of [[theme,"战术主题"],[studied,"做题状态"],[opening,"开局标签"],[low,"最低难度"],[high,"最高难度"]]){
      const name=label("label","",title);
      field.setAttribute("aria-label",title);
      name.append(field);filters.append(name);
    }
    const reset=label("button","btn sm ghost","清空");
    reset.type="button";
    reset.onclick=()=>{for(const c of [theme,studied,opening,low,high])c.value="";fetchPage(true)};
    filters.append(submit,reset);
    const status=label("p","room-status","正在读取题库…");
    status.setAttribute("role","status");
    const result=el("div","library-index");
    const more=label("button","btn sm","下一批");
    if(state.boot.tutorials_published)page.append(label("h2","","题库"));
    page.append(filters,status,result,more);
    let cursor="", token=0;
    async function fetchPage(reset) {
      const request=++token;
      if(reset){cursor="";result.replaceChildren();}
      more.disabled=submit.disabled=true;
      status.textContent="正在筛选题目…";
      const q=new URLSearchParams({kp,theme:theme.value,studied:studied.value,
        opening:opening.value,lo:low.value||"0",hi:high.value||"4000",after:cursor});
      try {
        const data=await api("/api/library?"+q);
        if(request!==token)return;
        const count=result.children.length+data.items.length;
        status.textContent=data.total?"共 "+data.total.toLocaleString("zh-CN")+" 道题 · 已显示 "+count+" 道":"没有符合当前筛选的题目。请更换主题或清空筛选。";
        for(const item of data.items){
          const b=el("button","puzzle-row"),info=el("span");
          info.append(label("strong","","难度 "+item.rating),item.themes.split(" ").map(themeCN).join(" · "));
          b.append(label("small","","#"+item.id),info,Academy.icon('next'));
          b.onclick=async()=>{
            if(b.disabled||page.dataset.busy)return;
            page.dataset.busy='true';
            b.disabled=true;b.setAttribute("aria-busy","true");
            try{
              const p=await api("/api/puzzles/"+encodeURIComponent(item.id));
              if(!b.isConnected)return;
              b.disabled=false;b.focus({preventScroll:true});
              openPuzzleModal(p,{kpIds:kp?[kp]:[],onDone:ok=>{if(ok)b.classList.add("done")},
                next:b.nextElementSibling?()=>b.nextElementSibling?.click():null});
            }catch(e){toast(e.message)}
            finally{delete page.dataset.busy;b.disabled=false;b.removeAttribute("aria-busy")}
          };
          result.append(b);
        }
        cursor=data.next||""; more.hidden=!cursor;
      } catch(e){if(request===token) status.textContent=e.message;}
      finally {if(request===token)more.disabled=submit.disabled=false;}
    }
    filters.onsubmit=e=>{e.preventDefault();fetchPage(true);};
    more.onclick=()=>fetchPage(false);
    await fetchPage(true);
  }

  async function learningItems() {
    if (window.chessDesktop?.isDesktop) return api("/api/learning/favorites");
    try {
      return JSON.parse(localStorage.getItem("chess-coach-learning-v1") || "{}");
    } catch {
      return {};
    }
  }

  async function saveLearningItem(item) {
    if (window.chessDesktop?.isDesktop) return apiPost("/api/learning/favorites", item);
    const items = await learningItems();
    items[item.id] = item;
    localStorage.setItem("chess-coach-learning-v1", JSON.stringify(items));
  }

  function learningCards(host, items) {
    for (const item of items) {
      const card = el("article", "card learning-card");
      card.append(label("h3", "", item.title));
      if (item.summary) card.append(label("p", "muted", item.summary));
      const open = label("button", "btn sm primary", "打开学习");
      open.onclick = () => {
        state.material = item;
        location.hash = "#/material/" + item.id;
      };
      card.append(open);
      if (item.practice) card.append(link("本站练习", item.practice));
      host.append(card);
    }
  }

  async function viewLearning() {
    location.hash = "#/agent"; return;

    const page = el("section");
    const review = state.learningReview;
    state.learningReview = null;
    const form = el("form", "learning-composer");
    const input = el("textarea");
    input.placeholder = "例如：我想学怎么识别牵制";
    input.setAttribute("aria-label", "学习需求");
    input.maxLength = 500;
    const submit = label("button", "btn primary", "找学习资料");
    const results = el("div", "learning-grid");
    const status = label("p", "learning-composer-status", "");
    status.setAttribute("role", "status");
    const photo = el("input");
    photo.type = "file";
    photo.accept = "image/png,image/jpeg,image/webp,.pgn,.fen";
    photo.setAttribute("aria-label", "添加学习附件");
    const attachmentName = label("span", "", "添加附件");
    const attachment = el("label", "learning-attachment");
    attachment.append(attachmentName, photo);
    page.append(label("h1", "", "学习助手"),
                label("p", "lead", "输入想学的知识点，先找本站资料，再补充网络来源。"));
    app.append(page);
    if (review) {
      const item = {id: crypto.randomUUID(), title: "复盘 · 第 " + review.move_no + " 回合",
                    fen: review.fen, moves: [], review: {played: review.uci, recommended: review.best?.uci}};
      learningCards(results, [item]);
      status.textContent = "已带入这步复盘。";
      page.append(status, results);
      page.append(link("返回复盘", "#/review"));
      if (item.review.recommended && item.review.recommended !== item.review.played) {
        status.textContent = "正在核对本地历史复盘…";
        try {
          const matches = await apiPost("/api/learning/review-matches",
            {fen: item.fen, ...item.review, review_id: review.reviewId});
          status.textContent = matches.length ? "找到局面和错误走法均一致的历史复盘。" :
            "本地历史复盘里未找到局面和错误走法均一致的案例。";
          learningCards(results, matches.map(match => ({...match, id: crypto.randomUUID()})));
        } catch (error) {
          status.textContent = error.message;
        }
      }
      return;
    }

    document.body.classList.add("learning-mode");
    page.classList.add("learning-workspace");
    const head = el("header", "learning-head");
    const heading = el("div");
    heading.append(label("h1", "", "学习助手"),
                   label("p", "learning-head-sub", "先查本站资料，再按需读取网页。棋盘与解释会并排显示。"));
    head.append(heading, link("模型与搜索设置", "#/settings"));
    const conversation = el("div", "learning-conversation");
    conversation.setAttribute("role", "log");
    conversation.setAttribute("aria-live", "polite");
    if (!state.learningTurns) {
      try { state.learningTurns = JSON.parse(sessionStorage.getItem("chess-learning-turns") || "[]"); }
      catch { state.learningTurns = []; }
    }
    const turns = state.learningTurns;
    const stop = label("button", "btn", "停止");
    stop.type = "button";
    stop.hidden = true;
    let activeRequest;
    stop.onclick = () => activeRequest?.abort();
    const composerFoot = el("div", "learning-composer-foot");
    input.placeholder = "说说你想学什么，也可以粘贴网页链接、PGN 或 FEN";
    input.maxLength = 100000;
    submit.textContent = "发送 ↑";
    photo.addEventListener("change", () => {
      attachmentName.textContent = photo.files[0]?.name || "添加附件";
    });
    input.addEventListener("input", () => {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 150) + "px";
    });
    composerFoot.append(attachment, status, stop, submit);
    form.append(input, composerFoot);
    page.replaceChildren(head, conversation, form);
    if (!turns.length) {
      const empty = el("div", "learning-empty");
      empty.append(label("p", "learning-empty-title", "从一个问题开始"),
                   label("p", "", "例如：解释牵制怎么识别，或粘贴一个开局课程网页。"));
      conversation.append(empty);
    }

    function persistTurns() {
      try {
        sessionStorage.setItem("chess-learning-turns", JSON.stringify(turns.slice(-8).map(entry => ({
          ...entry, items: (entry.items || []).map(({original, ...item}) => item)
        }))));
      } catch { /* The conversation remains available in memory. */ }
    }

    function scrollToLatest() {
      requestAnimationFrame(() => {
        conversation.scrollTop = conversation.scrollHeight;
      });
    }

    function retryQuestion(question) {
      input.value = question;
      input.focus();
      form.requestSubmit();
    }

    function showTurn(turn, options = {}) {
      conversation.querySelector(".learning-empty")?.remove();
      const block = el("section", "learning-turn");
      const question = el("div", "learning-question");
      question.append(label("span", "learning-question-mark", "你"),
                      label("p", "", turn.question));
      block.append(question);

      if (turn.error) {
        block.append(learningErrorPanel(turn.error,
          options.onRetry || (() => retryQuestion(turn.question))));
        conversation.append(block);
        scrollToLatest();
        return block;
      }

      const items = turn.items || [];
      const positionItems = items.filter(item => item?.kind === "position" ||
        /^棋盘\s*\d/.test(item?.title || ""));
      const resources = items.filter(item => !positionItems.includes(item));
      const answer = el("div", "learning-answer");
      const copy = el("div", "learning-result-copy");
      const split = el("div", positionItems.length ? "learning-result-split" : "learning-result-single");

      if (positionItems.length) {
        const boardPane = el("div", "learning-board-pane");
        const gallery = learningBoardGallery(positionExamples(positionItems));
        boardPane.append(gallery);
        split.append(boardPane);
      }
      if (turn.cache) copy.append(sourceCacheBadge(turn.cache));
      if (turn.reply) copy.append(label("p", "learning-reply", turn.reply));
      if (turn.notice) copy.append(label("p", "learning-notice", turn.notice));
      if (positionItems.length > 1) {
        const index = el("div", "learning-board-index");
        index.append(label("p", "learning-block-title", "本页图示"));
        positionItems.forEach((item, i) => {
          const jump = label("button", "learning-board-jump",
            (i + 1) + " · " + (positionExamples([item])[0]?.title || "图示"));
          jump.type = "button";
          jump.onclick = () => {
            split.querySelector(".learning-board-browser")?.goTo?.(i);
          };
          index.append(jump);
        });
        copy.append(index);
      }
      if (resources.length) {
        const resourceList = el("div", "learning-resources");
        learningCards(resourceList, resources);
        copy.append(resourceList);
      }
      split.append(copy);
      answer.append(split);
      block.append(answer);
      conversation.append(block);
      scrollToLatest();
      return block;
    }

    turns.forEach(turn => showTurn(turn));
    scrollToLatest();
    input.addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        form.requestSubmit();
      }
    });
    form.onsubmit = async event => {
      event.preventDefault();
      const question = input.value.trim();
      const file = photo.files[0];
      if (!question && !file) return;
      if (file?.size > 5000000) {
        status.textContent = "请选择 5 MB 以下的附件。";
        return;
      }
      submit.disabled = true;
      stop.hidden = false;
      activeRequest = new AbortController();
      status.textContent = "正在理解需求…";
      try {
        const catalog = new Map(Object.values(await learningItems()).map(item => [item.id, item]));
        for (const [topic, topics] of SOURCE_TOPICS) {
          for (const [title, url, theme, source] of topics) {
            const id = "topic-" + encodeURIComponent(title).replaceAll("%", "");
            catalog.set(id, catalog.get(id) || {id, title, url, topic, summary: source,
              practice: state.boot.practice_themes.includes(theme) ? "#/library?theme=" + encodeURIComponent(theme) : null});
          }
        }
        if (!file && !/^https?:/.test(question)) {
          const openings = await api("/api/openings").catch(() => []);
          for (const opening of openings) {
            const id = "opening-" + opening.id;
            catalog.set(id, catalog.get(id) || {id, title: opening.name, topic: "开局",
              summary: opening.summary, fen: opening.branches[0]?.fen, moves: opening.branches[0]?.moves,
              practice: "#/openings/" + opening.id});
          }
        }
        let message = question;
        let original;
        if (file) {
          if (/\.(pgn|fen)$/i.test(file.name)) message = (await file.text()).trim();
          else original = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = reject;
            reader.readAsDataURL(file);
          });
        }
        const url = /^https?:\/\/\S+$/.test(message) ? message : undefined;
        const data = await apiStream("/api/learning/chat/stream", {
          message: message || file?.name, image: original?.split(",")[1],
          history: turns.filter(turn => !turn.error).slice(-8).map(turn => ({user: turn.question, assistant: turn.reply})),
          catalog: [...catalog.values()].slice(0, 120).map(({id,title,topic}) => ({id,title,topic}))
        }, {signal: activeRequest.signal, onEvent: text => { status.textContent = text; }});
        const items = (data.ids || []).map(id => catalog.get(id)).filter(Boolean);
        items.push(...(data.sources || []).map(item => ({...item, id: crypto.randomUUID(), remote: true})));
        if (url) {
          items.push({id: crypto.randomUUID(), title: "来源资料", url, summary: data.reply});
        }
        items.push(...(data.positions || []).map((item, index) => ({...item, kind: "position", original,
          id: crypto.randomUUID(), title: "棋盘 " + (index + 1), url})));
        const turn = {question: question || file.name, reply: data.reply, items,
          notice: data.notice, cache: data.cache, sourceUrl: url};
        turns.push(turn);
        persistTurns();
        showTurn(turn);
        input.value = "";
        photo.value = "";
        attachmentName.textContent = "添加附件";
        input.style.height = "";
        status.textContent = "";
      } catch (error) {
        if (error.name === "AbortError") {
          status.textContent = "已停止等待。";
        } else {
          const turn = {question: question || file?.name || "本次请求", reply: "", items: [],
                        error: errorInfo(error)};
          turns.push(turn);
          persistTurns();
          showTurn(turn, {onRetry: () => retryQuestion(turn.question)});
          status.textContent = "";
        }
      } finally {
        submit.disabled = false;
        stop.hidden = true;
      }
    };
  }

  async function viewLearningSettings() {
    const app = $("#app");
    const page = el("section");
    page.append(label("h1", "", "学习助手设置"));
    app.append(page);
    const config = await api("/api/learning/settings");
    const settingsView=AcademySettings.mount(page,api,config.desktop);
    const mdl=await api("/api/coach-v1/models");
    const models=el("form","card learning-settings");
    models.append(label("h2","","教练与辅助模型"),label("p","muted","两者共用已登录的 CodeBuddy。辅助模型只理解请求和生成标题，不联网搜索、不操作棋盘和资料。此设置不会安装未接入模型。"));
    const inputs={};
    for(const [name,title,options] of [
      ["coach_model","主教练模型 ID"],["coach_effort","主教练思考档位",["low","medium","high","xhigh"]],
      ["assistant_model","辅助模型 ID"],["assistant_effort","辅助模型思考档位",["low","medium","high","xhigh"]]
    ]){
      const wrapper=label("label","",title);const input=el(options?"select":"input");input.setAttribute("aria-label",title);
      if(options)options.forEach(v=>input.add(new Option(v==="low"?"low（最低）":v,v)));
      else {input.required=true;input.maxLength=80;input.pattern="[A-Za-z0-9_.-]{1,80}";input.spellcheck=false;}
      input.value=mdl[name];inputs[name]=input;wrapper.append(input);models.append(wrapper);
    }
    const option=label("label","","启用轻量意图识别和自动标题"), enabled=el("input");enabled.type="checkbox";enabled.checked=mdl.assistant_enabled;
    option.prepend(enabled);models.append(option);
    const modelStatus=label("p","muted","");modelStatus.setAttribute("role","status");
    const modelSave=label("button","btn primary","保存教练模型");
    models.append(modelSave,modelStatus);page.append(models);
    models.onsubmit=async event=>{
      event.preventDefault();modelSave.disabled=true;modelStatus.textContent="";
      try{
        const r=await fetch("/api/coach-v1/models",{method:"PUT",headers:{"content-type":"application/json"},
          body:JSON.stringify({...Object.fromEntries(Object.entries(inputs).map(([k,e])=>[k,e.value.trim()])),assistant_enabled:enabled.checked})});
        if(!r.ok)throw Error("未能保存，请检查模型 ID 或重试。");
        modelStatus.textContent="已保存。新请求使用所选设置，辅助调用失败时仍继续回答。";
      }catch(error){modelStatus.textContent=error.message;}
      finally{modelSave.disabled=false;}
    };
    const form = el("form", "card learning-settings");
    if (config.desktop) {
      // No API fields are constructed in a desktop webContents.
      const state = label("p", "", "正在检查本机组件…");
      state.setAttribute("role", "status");
      const pathRow = label("p", "muted", "");
      pathRow.style.overflowWrap = "anywhere";
      const downloads = label("p", "muted", "");
      downloads.style.overflowWrap = "anywhere";
      const alerts = el("ul", "muted");
      const download = label("button", "btn primary", "下载并安装 CodeBuddy");
      const choose = label("button", "btn", "选择已下载的 .whl 文件");
      const discover = label("button", "btn", "重新检测本机 SDK");
      const chooseDir = label("button", "btn", "选择已安装的 SDK 文件夹");
      const useAuto = label("button", "btn", "恢复自动选择");
      const openFolder = label("button", "btn", "打开 SDK 文件夹");
      const login = link("去 AI 教练登录", "#/agent");
      login.className = "btn primary";
      const area = label("label", "", "CodeBuddy 登录地区 ");
      const region = el("select");
      region.setAttribute("aria-label", "CodeBuddy 登录地区");
      region.add(new Option("国内版（默认）", "cn"));
      region.add(new Option("国际版", "intl"));
      area.append(region);
      const official = label("a", "", "官方下载");
      const terms = label("a", "", "腾讯服务协议");
      terms.href = "https://www.codebuddy.cn/agreement/";
      for (const a of [official, terms]) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
      const details = el("details");
      details.append(label("summary", "", "离线安装与校验信息"));
      const digest = label("p", "muted", "");
      digest.style.overflowWrap = "anywhere";
      details.append(official, digest, choose);
      form.append(label("h2", "", "CodeBuddy Agent SDK"),
        label("p", "muted", "检测并复用已校验的本机 SDK；若找不到，可选择现有 Python 环境或下载官方组件。教练只使用 CodeBuddy，不需要 API Key。"),
        label("p", "muted", "发送问题时，所需的对话、局面和工具结果会交给 CodeBuddy 处理，可能消耗账号额度。离线复盘与练习无需登录。"),
        terms, area, label("p", "muted", "国内版和国际版的登录分开保存。旧版默认升级到国内版，可能需要重新登录；切换到国际版不会删除原授权。"),
        state, pathRow, downloads, alerts, discover, chooseDir, useAuto, openFolder, download, login, details);
      settingsView.add(form,"AI 服务","agent");
      login.hidden = download.hidden = openFolder.hidden = useAuto.hidden = true;
      form.onsubmit = e => e.preventDefault();
      const buttons = [download, choose, discover, chooseDir, useAuto, openFolder];
      for (const button of buttons) button.type = "button";
      let busy = false, pollTimer = null, request = 0;
      let observed = [];
      function render(data) {
        region.value = data.region;
        official.href = data.url;
        digest.textContent = "SDK " + data.version + " · SHA256 " + data.sha256;
        login.hidden = !data.ready;
        download.hidden = data.ready;
        useAuto.hidden = data.selection === "auto";
        openFolder.hidden = !data.ready;
        for (const button of [...buttons, region]) button.disabled = !!(busy || data.installing);
        pathRow.textContent = data.ready
          ? (data.source === "local" ? "来源：本机 Python SDK　" : "来源：棋课安装的官方 SDK　")
            + "当前 SDK 文件夹：" + data.install_dir
          : "";
        pathRow.hidden = !data.ready;
        downloads.textContent = data.source === "managed" ? "" : "如果下载安装，将保存到：" + data.download_dir;
        downloads.hidden = !downloads.textContent;
        if (data.detected.length || !data.ready) observed = data.detected;
        alerts.replaceChildren(...observed.filter(item => item.path !== data.install_dir).map(item => label("li", "", item.message + " 路径：" + item.path)));
        state.textContent = data.installing && data.bytes
          ? "正在安装… " + Math.min(100, Math.floor(100 * data.received / data.bytes)) + "%"
          : "SDK " + data.version + " · " + data.message;
      }
      async function refresh(rescan = false) {
        clearTimeout(pollTimer);
        if (!page.isConnected) return;
        const sequence = ++request;
        const data = await api("/api/desktop/codebuddy/status" + (rescan ? "?refresh=true" : ""));
        if (!page.isConnected || sequence !== request) return;
        if (rescan) observed = data.detected;
        render(data);
        if (data.installing || busy) pollTimer = setTimeout(() => refresh().catch(() => {}), 1000);
        return data;
      }
      async function act(action, withProgress = false) {
        if (busy) return;
        busy = true;
        for (const button of [...buttons, region]) button.disabled = true;
        let failure = "";
        if (withProgress) {
          state.textContent = "请在弹窗中确认…";
          pollTimer = setTimeout(() => refresh().catch(() => {}), 1000);
        }
        try {
          const result = await action();
          if (result?.ready) window.dispatchEvent(new Event("coach-sdk-ready"));
        } catch (error) { failure = error.message; }
        finally {
          busy = false;
          await refresh().catch(() => { for (const button of [...buttons, region]) button.disabled = false; });
          if (failure) state.textContent = failure;
        }
      }
      download.onclick = () => act(() => window.chessDesktop.installCodeBuddy(false), true);
      choose.onclick = () => act(() => window.chessDesktop.installCodeBuddy(true), true);
      discover.onclick = () => act(() => refresh(true));
      chooseDir.onclick = () => act(() => window.chessDesktop.configureCodeBuddy("choose"));
      useAuto.onclick = () => act(() => window.chessDesktop.configureCodeBuddy("auto"));
      openFolder.onclick = () => act(() => window.chessDesktop.openCodeBuddyLocation());
      region.onchange = () => act(() => window.chessDesktop.configureCodeBuddy(region.value));
      await refresh();
    } else {
    const provider = el("select");
    provider.add(new Option("CodeBuddy CLI", "codebuddy"));
    provider.add(new Option("自定义 API", "api"));
    provider.value = config.provider;
    function field(parent, title, value = "", password = false, placeholder = "") {
      const wrapper = label("label", "", title);
      const input = el("input");
      input.value = value;
      input.type = password ? "password" : "text";
      input.placeholder = placeholder;
      if (password) input.autocomplete = "new-password";
      wrapper.append(input);
      parent.append(wrapper);
      return input;
    }
    const providerLabel = label("label", "", "接入方式");
    providerLabel.append(provider);
    const cli = el("fieldset");
    cli.append(label("legend", "", "CodeBuddy CLI"));
    const cliModel = field(cli, "模型", config.cli_model);
    const effortLabel = label("label", "", "推理档位");
    const cliEffort = el("select");
    for (const level of ["minimal", "low", "medium", "high", "xhigh", "max"]) cliEffort.add(new Option(level, level));
    cliEffort.value = config.cli_effort || "high";
    effortLabel.append(cliEffort);
    cli.append(effortLabel,
      label("p", "muted", config.cli_detected ? "已检测到本机 CLI。一次运行里可联网搜索、读取网页、查本地资料并核验棋谱。" : "未检测到 CodeBuddy CLI。"),
      label("p", "muted", "模型 ID 需与 CLI 支持列表一致，如 deepseek-v4.1-flash、deepseek-v4-pro。"));
    const custom = el("fieldset");
    custom.append(label("legend", "", "自定义 API"));
    const base = field(custom, "API Base URL", config.api_base);
    const model = field(custom, "模型", config.api_model);
    const apiKey = field(custom, "模型 API Key", "", true, config.has_api_key ? "已配置，留空保留" : "请输入密钥");
    const brave = field(custom, "Brave Search API Key", "", true, config.has_brave_key ? "已配置，留空保留" : "需要联网时填写");
    const status = label("p", "muted", "");
    status.setAttribute("role", "status");
    function update() {
      cli.hidden = provider.value !== "codebuddy";
      custom.hidden = provider.value !== "api";
    }
    provider.onchange = update;
    update();
    async function save() {
      const typedApiKey = apiKey.value || null;
      const typedBrave = brave.value || null;
      const settings = { provider: provider.value, cli_model: cliModel.value.trim(),
        cli_effort: cliEffort.value, api_base: base.value.trim(), api_model: model.value.trim() };
      const saved = await apiPost("/api/learning/settings", {...settings, api_key: typedApiKey, brave_key: typedBrave});
      apiKey.placeholder = saved.has_api_key ? "已配置，留空保留" : "请输入密钥";
      brave.placeholder = saved.has_brave_key ? "已配置，留空保留" : "需要联网时填写";
      apiKey.value = brave.value = "";
    }
    const saveButton = label("button", "btn primary", "保存设置");
    form.onsubmit = async event => {
      event.preventDefault();
      if(saveButton.disabled)return;
      saveButton.disabled=true;
      try { await save(); status.textContent = "已保存，新请求立即生效。"; }
      catch (error) { status.textContent = error.message; }
      finally { saveButton.disabled=false; }
    };
    form.append(label("h2","","AI 服务"),providerLabel, cli, custom, saveButton);
    for (const [name, title] of [["model", "保存并测试模型"], ["search", "保存并测试搜索"]]) {
      const button = label("button", "btn", title);
      button.type = "button";
      button.onclick = async () => {
        button.disabled = true;
        status.textContent = "正在测试…";
        try { await save(); status.textContent = (await apiPost("/api/learning/test/" + name, {})).message; }
        catch (error) { status.textContent = error.message; }
        finally { button.disabled = false; }
      };
      form.append(button);
    }
    form.append(status);
    settingsView.add(form,"AI 服务","agent");
    }

    const identityCard = el("section", "card");
    identityCard.append(label("h2", "", "棋谱平台用户名"),
      label("p", "muted", "同一平台可以保存多个用户名或别名。导入与复盘只用大小写不敏感的用户名匹配执子颜色，绝不用 Elo 猜测。双方都匹配或都不匹配时，按盘让用户手动确认。"));
    const platform = el("select");
    platform.add(new Option("Lichess", "lichess"));
    platform.add(new Option("Chess.com", "chesscom"));
    platform.add(new Option("本地/其他", "other"));
    const username = el("input");
    username.placeholder = "平台用户名（不是主页链接）";
    username.maxLength = 50;
    const addIdentity = label("button", "btn sm primary", "添加用户名");
    const identityList = el("div", "board-tools");
    const identityStatus = label("p", "muted", "");
    identityStatus.setAttribute("role", "status");
    const identityRows = el("div");
    async function loadIdentities() {
      try {
        const data = await api("/api/settings/identities");
        identityRows.replaceChildren();
        if (!data.items.length) identityRows.append(label("p", "muted", "还没有保存用户名；auto 模式会显示为未匹配，不会自动写入画像。"));
        for (const item of data.items) {
          const row = el("div", "board-tools");
          row.append(label("span", "pill", item.platform), label("span", "", item.username));
          const remove = label("button", "btn sm ghost", "删除");
          remove.onclick = async () => {
            remove.disabled = true;
            try { await api("/api/settings/identities/" + item.id, {method: "DELETE"}); await loadIdentities(); }
            catch (e) { identityStatus.textContent = e.message; remove.disabled = false; }
          };
          row.append(remove);
          identityRows.append(row);
        }
      } catch (e) { identityStatus.textContent = e.message; }
    }
    addIdentity.onclick = async () => {
      addIdentity.disabled = true;
      try {
        await apiPost("/api/settings/identities", {platform: platform.value, username: username.value.trim()});
        username.value = "";
        identityStatus.textContent = "已保存。下一盘 auto 复盘会重新匹配。";
        await loadIdentities();
      } catch (e) { identityStatus.textContent = e.message; }
      finally { addIdentity.disabled = false; }
    };
    platform.setAttribute('aria-label','棋谱平台');
    username.setAttribute('aria-label','平台用户名');
    const identityOptions=el('div','identity-options');
    identityOptions.append(platform,username,addIdentity);
    identityCard.append(identityOptions,identityStatus,identityList,identityRows);
    settingsView.add(identityCard,"棋谱身份","profile");
    const engineCard=el('section','card');engineCard.append(label('h2','','引擎设置'));
    settingsView.add(engineCard,"引擎","analysis");settingsView.ready();
    api('/api/analysis-board/settings').then(config=>{
      const fields={},grid=el('div','engine-options');engineCard.append(grid);
      for(const [key,title,min,max] of [['review_depth','初始复盘深度',1,40],['realtime_depth','实时目标深度',1,40],['threads','每个引擎线程数',1,32],['hash_mb','每个引擎 Hash（MB）',16,4096],['concurrency','引擎并发数量',1,8]]){
        const row=label('label','',title),input=el('input');input.type='number';input.min=min;input.max=max;input.value=config[key];input.setAttribute('aria-label',title);fields[key]=input;row.append(input);grid.append(row);
      }
      const save=label('button','btn primary','保存引擎设置'),status=label('p','muted','实时分析始终只显示第一选择；新搜索采用新配置。');status.setAttribute('role','status');engineCard.append(save,status);
      save.onclick=async()=>{save.disabled=true;try{await apiPost('/api/analysis-board/settings',Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,Number(v.value)])));status.textContent='已保存';}catch(e){status.textContent=e.message;}finally{save.disabled=false}};
    }).catch(e=>engineCard.append(label('p','',e.message)));

    loadIdentities();
  }

  async function viewFavorites(focusId) {
    const app = $("#app");
    await window.CoachLibrary.render(app,focusId);
    if(!focusId&&location.hash==="#/favorites") {
      const academyEntry=link("私人棋院 · 本地课程中心","#/academy-courses");
      const entry=link("入门棋谱课：只吃一个兵，怎么就赢了？","#/first-game");
      academyEntry.className="reading-link";
      entry.className="reading-link";
      entry.prepend(Academy.icon('note'));entry.append(Academy.icon('next'));
      app.querySelector(".coach-library .reading-links")?.after(entry,academyEntry);
    }
    // Retain previous web and desktop bookmarks without conflating those
    // independent stores with the Agent's transactional collection.
    if(focusId)return;
    try{
      const items=Object.values(await learningItems());
      if(!items.length||location.hash!=='#/favorites')return;
      const old=el("details","card"),grid=el("div","learning-grid");
      old.append(label("summary","","旧版资料收藏"),grid);
      learningCards(grid,items);app.append(old);
    }catch(e){toast('旧版资料收藏暂不可读：'+e.message);}
  }

  async function viewMaterial(id) {
    const app = $("#app");
    const saved = (await learningItems())[id];
    if(!app.isConnected)return;
    const item=state.material?.id===id?{...saved,...state.material}:saved;
    if (!item) {
      app.append(label("p", "empty", "这份资料目前无法打开。"), link("返回学习助手", "#/learning"));
      return;
    }
    // Reuse the edited copy on an analysis round trip. The opening card can
    // still hold the pre-edit value; never spread it over a newly saved draft.
    state.material=item;
    const page=el("section","archive-reading");
    const header=el("div","board-tools");
    const bookmark=label("button","btn sm",saved?"已收藏":"收藏资料");
    bookmark.onclick=async()=>{
      if(bookmark.disabled)return;
      bookmark.disabled=true;
      try{await saveLearningItem({...item,original:undefined});bookmark.textContent="已收藏";toast("资料已保存到收藏与课程的旧版资料收藏");}
      catch(error){toast(error.message);}
      finally{bookmark.disabled=false;}
    };
    header.append(link("学习助手", "#/learning"), link("我的收藏", "#/favorites"), bookmark);
    if (item.fen || item.pgn || item.tree) {
      const analysis = label("button", "btn sm", "在分析棋盘打开");
      analysis.onclick = () => window.AnalysisBoard.open(
        item.tree?{type:"tree",tree:item.tree}:item.pgn?{type:"pgn",pgn:item.pgn}:{type: "fen", fen: item.fen}, "white", {route: "#/material/" + id, label: "返回资料"});
      header.append(analysis);
    }
    page.append(header, label("h1", "", item.title));
    const grid = el("div", "learning-material");
    const boardPanel = el("div");
    const sourceBoards = el("div", "learning-source-boards");
    const reading = el("div", "card");
    page.append(grid);
    grid.append(boardPanel, reading);
    boardPanel.append(sourceBoards);
    if (item.fen || item.placement) {
      boardPanel.append(player([{title: "来源局面", fen: item.fen || item.placement + " w - - 0 1",
                                moves: item.moves || [], note: item.fen ? "" : "仅棋子摆放，行棋方与历史未确认。"}]));
    }
    if (item.original) {
      const preview = el("img", "learning-original");
      preview.src = item.original;
      preview.alt = "识别前的原图";
      boardPanel.append(preview);
    }
    if (item.placement) {
      const placement = el("input");
      placement.value = item.placement;
      placement.setAttribute("aria-label", "棋子摆放字段");
      const flip = label("button", "btn sm", "校正方向");
      flip.onclick = () => {
        placement.value = placement.value.split("/").reverse().map(row => [...row].reverse().join("")).join("/");
      };
      const apply = label("button", "btn sm", "更新摆放");
      apply.onclick = () => {
        const rows = placement.value.trim().split("/");
        if (rows.length !== 8 || rows.some(row => !/^[prnbqkPRNBQK1-8]+$/.test(row) ||
            [...row].reduce((sum, char) => sum + (Number(char) || 1), 0) !== 8)) {
          toast("请输入有效的 8 行棋子摆放字段");
          return;
        }
        item.placement = rows.join("/");
        viewMaterialRefresh();
      };
      async function viewMaterialRefresh(){
        if(apply.disabled)return;
        apply.disabled=true;
        try{
          if(saved)await saveLearningItem({...item,original:undefined});
          if(!page.isConnected)return;
          await viewMaterial(id);
          if(page.isConnected)page.remove();
        }catch(error){toast(error.message);}
        finally{apply.disabled=false;}
      }
      reading.append(label("h2", "", "核对识图结果"), placement, flip, apply);
    }
    if (item.summary) reading.append(label("p", "lead", item.summary));
    if (item.remote && item.url) {
      const progress = label("p", "muted", "正在读取来源…");
      const cacheHost = el("div");
      const errorHost = el("div");
      reading.append(progress, cacheHost, errorHost);
      const loadSource = async (refresh = false) => {
        progress.hidden = false;
        progress.textContent = refresh ? "正在重新解析来源…" : "正在读取来源…";
        errorHost.replaceChildren();
        try {
          const data = await apiPost("/api/learning/source", {query: item.url, refresh});
          if (!page.isConnected) return;
          item.agentSummary = data.reply;
          item.positions = data.positions || [];
          item.remote = false;
          item.cache = data.cache;
          progress.textContent = item.agentSummary;
          cacheHost.replaceChildren();
          const badge = sourceCacheBadge(data.cache, () => loadSource(true));
          if (badge) cacheHost.append(badge);
          showSourcePositions();
        } catch (error) {
          progress.hidden = true;
          cacheHost.replaceChildren();
          errorHost.append(learningErrorPanel(errorInfo(error), () => loadSource(refresh)));
        }
      };
      loadSource(false);
    } else {
      if (item.agentSummary) reading.append(label("p", "lead", item.agentSummary));
      if (item.cache) {
        const badge = sourceCacheBadge(item.cache);
        if (badge) reading.append(badge);
      }
      showSourcePositions();
    }
    function showSourcePositions() {
      const positions = positionExamples((item.positions || []).map((position, index) => ({
        title: "来源棋盘 " + (index + 1),
        fen: position.fen,
        placement: position.placement,
        moves: position.moves || [],
        note: position.placement ? "仅棋子摆放，方向和行棋方待核对。" : ""
      })));
      sourceBoards.replaceChildren();
      if (positions.length) sourceBoards.append(learningBoardGallery(positions));
    }
    if (item.url) {
      const source = link("打开原始来源 ↗", item.url);
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      reading.append(source);
      const translation = label("p", "lead", item.translation || "");
      translation.style.whiteSpace = "pre-wrap";
      const excerpt = el("textarea");
      excerpt.placeholder = "粘贴你想读的英文段落";
      excerpt.setAttribute("aria-label", excerpt.placeholder);
      excerpt.maxLength = 6000;
      const translate = label("button", "btn sm", "翻译成中文");
      const status = label("p", "muted", "");
      translate.onclick = async () => {
        if (!excerpt.value.trim()) return;
        translate.disabled = true;
        status.textContent = "正在翻译…";
        try {
          const data = await apiPost("/api/learning/translate", {content: excerpt.value.trim()});
          item.translation = data.translation;
          translation.textContent = data.translation;
          status.textContent = "中文译文";
          bookmark.textContent = "保存到收藏";
        } catch (error) {
          status.textContent = error.message;
        } finally {
          translate.disabled = false;
        }
      };
      reading.append(excerpt, translate, status, translation);
    }
    if (item.practice) reading.append(link("打开本站练习或课程", item.practice));
    if (item.review?.played && item.review.recommended && item.review.played !== item.review.recommended) {
      const generate = label("button", "btn sm primary", "生成讲解 · Beta");
      const draft = el("textarea");
      draft.setAttribute("aria-label", "可编辑讲解草稿");
      draft.value = item.draft || "";
      draft.hidden = !item.draft;
      const evidence = label("p", "muted", item.evidence || "");
      const saveDraft = label("button", "btn sm", "保存文案");
      saveDraft.hidden = !item.draft;
      generate.onclick = async () => {
        generate.disabled = true;
        evidence.textContent = "正在对照引擎变化…";
        try {
          const data = await apiPost("/api/learning/explain", {fen: item.fen, ...item.review});
          draft.value = data.draft;
          draft.hidden = saveDraft.hidden = false;
          evidence.textContent = "推荐变化：" + data.evidence.positive_example + "｜实战变化：" + data.evidence.negative_example;
        } catch (error) {
          evidence.textContent = error.message;
        } finally {
          generate.disabled = false;
        }
      };
      saveDraft.onclick = async () => {
        if (!draft.value.trim()) return;
        item.draft = draft.value.trim();
        item.evidence = evidence.textContent;
        if(saveDraft.disabled)return;
        saveDraft.disabled=true;
        try{await saveLearningItem(item);}catch(error){toast(error.message);return;}finally{saveDraft.disabled=false;}
        if(!page.isConnected)return;
        bookmark.textContent = "已收藏";
        toast("文案已保存到收藏");
      };
      reading.append(generate, evidence, draft, saveDraft);
    }
    app.append(page);
  }

  // 已废弃：导航不再暴露，路由 #/coach 现重定向到 #/agent。保留实现待第四批清理。
  async function viewCoach() {
    const page=el("section");
    page.append(label("h1","","我的学习教练"));
    const form=el("form","card learning-card");
    const input=el("textarea");
    const request=new URLSearchParams(location.hash.split("?")[1]||"").get("ask");
    if(request) input.value=request.slice(0,1500);
    input.rows=3; input.maxLength=1500; input.required=true;
    input.placeholder="例如：我在 Lichess 快棋约 1400 分，想用四周学开局和残局，每天 20 分钟";
    const send=label("button","btn primary","发送给教练");
    const mode=label("p","muted","");
    const result=el("div","learning-coach");
    form.append(input,send,mode); page.append(form,result); app.append(page);
    const data=await api("/api/coach");
    mode.textContent=data.ai_available?(data.ai_provider==="codebuddy"?(window.chessDesktop?.isDesktop ? "CodeBuddy SDK · DeepSeek" : "WorkBuddy / CodeBuddy · DeepSeek"):"已配置 AI 教练"):(window.chessDesktop?.isDesktop ? "本地规划模式 · 可在设置中获取 CodeBuddy" : "本地规划模式 · 可在服务端配置 AI 教练");
    function render(data) {
      result.replaceChildren();
      const memory=el("details","card learning-card");
      memory.append(label("summary","","教练记忆与对话"));
      const goal=data.goals||{};
      if(goal.request) memory.append(label("p","","学习要求："+goal.request));
      if(goal.rating_note) memory.append(label("p","","水平说明："+goal.rating_note));
      const reads=(data.read_lessons||[]).map(id=>state.boot.levels.flatMap(l=>l.lessons).find(l=>l.id===id)?.title||id);
      memory.append(label("p","muted","已读课程："+(reads.join("、")||"暂无")));
      for(const r of data.review_observations||[]) memory.append(label("p","muted",r.topic+"：最近 "+r.sample+" 局中有 "+r.games+" 局出现已验证的关联事件"));
      for(const r of data.opening_observations||[]) memory.append(label("p","muted","执"+(r.side==="white"?"白":"黑")+"时，近期导入棋局有 "+r.games+" 局匹配 "+r.opening));
      for(const row of data.conversation||[]) memory.append(label("p","","你："+row.request),label("p","muted","教练："+row.reply));
      const clear=label("button","btn sm","清除教练对话、目标与计划");
      clear.onclick=async()=>{try{await api("/api/coach/memory",{method:"DELETE"});render(await api("/api/coach"));}catch(e){toast(e.message);}};
      memory.append(clear); result.append(memory);
      if(!data.plan)return;
      function showPlan(plan, editable, title) {
        const list=el("div","learning-coach");
        list.append(label("h2","",title),label("p","muted",plan.reply));
        if(plan.source==="fallback") list.append(label("p","muted",plan.provider_status==="login_required"?"CodeBuddy CLI 尚未登录，本次使用本地规划。":"AI 暂不可用，本次使用本地规划。"));
        for(const t of plan.tasks){
          const row=el("div","card learning-card");
          row.append(label("strong","",(plan.mode==="plan"?"第 "+t.day+" 天 · ":"")+t.minutes+" 分钟 · "+(t.done?"已完成":"待学习")),
            label("p","muted",t.activity),link(t.title,t.href), ...t.kps.slice(0,1).map(k=>link("相关题目","#/library?kp="+k)));
          if(editable){
            const done=label("button","btn sm",t.done?"撤销完成":"标记完成");
            done.onclick=async()=>{done.disabled=true;try{render(await apiPost("/api/coach/task",{task_id:t.task_id,done:!t.done}));}
              catch(e){toast(e.message);done.disabled=false;}};
            row.append(done);
          }
          list.append(row);
        }
        return list;
      }
      result.append(showPlan(data.plan,true,data.plan.mode==="plan"?"我的长期计划":"本次学习"));
      if(data.plan.mode==="single"&&data.long_plan){
        const prior=el("details","card learning-card");
        const resume=label("button","btn sm primary","继续长期计划");
        resume.onclick=async()=>{try{render(await apiPost("/api/coach/resume",{level:state.boot.learner.level}));}catch(e){toast(e.message);}};
        prior.append(label("summary","","保留的长期计划"),resume,showPlan(data.long_plan,false,"长期计划"));result.append(prior);
      }
      if(data.versions?.length){
        const history=el("details","card learning-card");
        history.append(label("summary","","历史计划"));
        data.versions.slice().reverse().forEach((p,i)=>history.append(showPlan(p,false,"历史版本 "+(i+1))));
        result.append(history);
      }
    }
    render(data);
    form.onsubmit=async e=>{
      e.preventDefault();
      if(!input.value.trim())return;
      send.disabled=true;send.textContent="正在规划…";
      try{render(await apiPost("/api/coach",{message:input.value}));input.value="";}
      catch(e){toast(e.message);}
      finally{send.disabled=false;send.textContent="发送给教练";}
    };
  }

  function viewHome() {
    const target=app;
    StudyDesk.render(target,{boot:state.boot,api,openPuzzle:openPuzzleModal,
      async onLevel(level) {
        try {
          await apiPost("/api/level", { level:level.id });
          await boot();
          if (target===app) await route();
          toast("已切换到「"+level.name+"」档，题目难度同步调整");
        } catch(e) { toast("未能切换练习档位："+e.message); }
      }
    });
  }

  // ------------------------------------------------------------------
  // 课程列表
  // ------------------------------------------------------------------
  const PRACTICE = "https://lichess.org/practice/";
  const TRAINING = "https://lichess.org/training/";
  const CHECKMATES = PRACTICE + "checkmates/piece-checkmates-i/BJy6fEDf/";
  const ROOK_ENDGAMES = PRACTICE + "rook-endgames/practicestnambasicrookendgames/pqUSUw8Y";
  const BASIC_RULES = "https://lichess.org/study/HhrD9dbE";
  const FIDE_RULES = "https://handbook.fide.com/chapter/E012023";

  const SOURCE_TOPICS = [
    ["基本规则", [
      ["应将", BASIC_RULES, null, "应将例局 · 第 1–6 章", "§3.9"],
      ["逼和", BASIC_RULES, null, "逼和例局 · 第 14–18 章", "§5.2.1"],
      ["兵的升变", TRAINING + "promotion", "promotion", "Lichess 升变题库", "§3.7.3.3–3.7.3.5"],
    ]],
    ["杀王", [
      ["单后杀王", CHECKMATES + "U3r4wkFn", null, "Lichess 单后杀王"],
      ["单车杀王", CHECKMATES + "VeKiltmx", null, "Lichess 单车杀王"],
      ["双车阶梯杀王", CHECKMATES + "8K8FdT6P", null, "Lichess 双车杀王"],
      ["一步杀", TRAINING + "mateIn1", "mateIn1", "Lichess 一步杀专题"],
      ["底线杀", TRAINING + "backRankMate", "backRankMate", "Lichess 底线杀专题"],
      ["阿拉伯杀", TRAINING + "arabianMate", "arabianMate", "Lichess 阿拉伯杀专题"],
      ["闷杀", TRAINING + "smotheredMate", "smotheredMate", "Lichess 闷杀专题"],
    ]],
    ["基础战术", [
      ["白吃子", TRAINING + "hangingPiece", "hangingPiece", "Lichess 白吃子专题"],
      ["牵制", PRACTICE + "fundamental-tactics/practicestnamthepin/9ogFv8Ac", "pin"],
      ["串击", PRACTICE + "fundamental-tactics/practicestnamtheskewer/tuoBxVE5", "skewer"],
      ["叉子", PRACTICE + "fundamental-tactics/practicestnamthefork/Qj281y1p", "fork"],
      ["闪击", PRACTICE + "fundamental-tactics/practicestnamdiscoveredattacks/MnsJEWnI", "discoveredAttack"],
      ["双将", PRACTICE + "fundamental-tactics/practicestnamdoublecheck/RUQASaZm", "doubleCheck"],
      ["过载", PRACTICE + "fundamental-tactics/practicestnamoverloadedpieces/o734CNqp", "overloading"],
      ["过渡着", PRACTICE + "fundamental-tactics/practicestnamzwischenzug/ITWY4GN2", "intermezzo"],
    ]],
    ["进阶战术", [
      ["消除保护", PRACTICE + "advanced-tactics/practicestnamundermining/udx042D6", "capturingDefender"],
      ["引离", PRACTICE + "advanced-tactics/practicestnamdeflection/kdKpaYLW", "deflection"],
      ["引入", PRACTICE + "advanced-tactics/practicestnamattraction/jOZejFWk", "attraction"],
      ["低升变", PRACTICE + "advanced-tactics/practicestnamunderpromotion/49fDW0wP", "underPromotion"],
    ]],
    ["基础残局", [
      ["关键格", PRACTICE + "pawn-endgames/practicestnamkeysquares/xebrDvFe"],
      ["对王", PRACTICE + "pawn-endgames/practicestnamopposition/A4ujYOer"],
      ["后对七横线边兵", PRACTICE + "pawn-endgames/practicestnam7thrankrookpawn/pt20yRkT"],
      ["卢塞纳局面", ROOK_ENDGAMES],
      ["菲利多尔防守", ROOK_ENDGAMES + "/CvqYotss"],
    ]],
  ];

  async function viewCourses(levelArg) {
    const app = $("#app");
    const topics = el("section");
    topics.className="course-index";
    topics.append(label("h1", "", "国际象棋教程"),link("国际象棋入门","#/first-game"));
    const availableThemes = new Set(state.boot.practice_themes);
    function sourceLink(title, url) {
      const source = link(title, url);
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      return source;
    }
    const shelf=el("div","archive-shelf");
    const intro=topics.querySelector('a');intro.className='reading-link';intro.prepend(Academy.icon('courses'));
    intro.append(label("small","muted","15 节 · 随步解说"),Academy.icon("next"));
    function archiveLink(title,path){
      if(window.chessDesktop?.isDesktop)return label("span","archive-note",title+" · 此包未附资料");
      return link(title,path);
    }
    const videoCourse = el("article", "card learning-card");
    videoCourse.append(
      label("h2", "", "大师入门课 · 24 集"),
      label("p", "muted", "Jeremy Silman · 分集图文、原片时间戳和部分可回放棋谱"),
      archiveLink("打开分集目录", "/static/tutorials/silman/index.html")
    );
    shelf.append(videoCourse);
    const bookCourse = el("article", "card learning-card");
    bookCourse.append(
      label("h2", "", "卡帕布兰卡《国际象棋基础》"),
      label("p", "muted", "中文译本 · 棋图"),
      archiveLink("阅读中文译本", "/static/tutorials/fundamentals/translation.html"),
      archiveLink("中文导读与回放", "/static/tutorials/fundamentals/index.html")
    );
    shelf.append(bookCourse);topics.append(shelf);
    for (const [sectionTitle, items] of SOURCE_TOPICS) {
      const section = el("section");
      section.append(label("h2", "", sectionTitle));
      const grid = el("div", "learning-grid");
      for (const [name, url, theme, sourceTitle = "Lichess 原课", rule] of items) {
        const card = el("article", "card learning-card");
        card.append(label("h3", "", name), sourceLink(sourceTitle, url));
        if (rule) card.append(sourceLink("FIDE 棋规 " + rule, FIDE_RULES));
        if (availableThemes.has(theme)) {
          card.append(link("本站练习", "#/library?theme=" + encodeURIComponent(theme)));
        }
        grid.append(card);
      }
      section.append(grid);
      topics.append(section);
    }
    app.append(topics);
    const openingSection = el("section");
    openingSection.append(label("h2", "", "开局"));
    topics.append(openingSection);
    try {
      const openings = await api("/api/openings");
      const grid = el("div", "learning-grid");
      for (const item of openings) {
        const card = el("article", "card learning-card");
        card.append(label("h3", "", item.name), label("p", "muted", item.summary),
                    link("本站开局课", "#/openings/" + item.id));
        grid.append(card);
      }
      openingSection.append(grid);
    } catch (e) {
      openingSection.append(label("p", "muted", e.message));
    }
    if (!state.boot.tutorials_published || !topics.isConnected) return;
    const bd = state.boot;
    const lv = levelArg ? parseInt(levelArg, 10) : bd.learner.level;
    const level = bd.levels.find((l) => l.id===lv)||bd.levels.find(l=>l.id===bd.learner.level);
    const wrap = el("div");
    wrap.innerHTML = `<div class="eyebrow">第 ${level.id} 档 · ${level.sub}</div>
      <h1>${level.name}课程</h1><p class="lead">${level.desc}</p>
      <p class="muted" style="margin-top:8px">每课的验收题是固定的同一批，方便你隔几天回来重做对照。</p>`;
    const levels = el("div","board-tools");
    bd.levels.forEach(l=>{
      const a=link(l.name,"#/courses/"+l.id);
      if(l.id===lv)a.classList.add("primary");
      levels.append(a);
    });
    wrap.append(levels);
    const list = el("div");
    list.style.marginTop = "26px";
    level.lessons.forEach((l) => {
      const row = el("a", "course-row");
      row.innerHTML = `
        <div class="no">${String(l.order).padStart(2, "0")}</div>
        <div class="body">
          <div class="t">${l.title} ${l.done ? '<span class="pill green" style="margin-left:6px">已读</span>' : ""}</div>
          <div class="d">${l.intro}</div>
        </div>
        <div class="go">→</div>`;
      row.href = "#/lesson/" + l.id;
      list.appendChild(row);
    });
    wrap.appendChild(list);
    app.appendChild(wrap);
  }

  // ------------------------------------------------------------------
  // 单课
  // ------------------------------------------------------------------
  async function viewLesson(lessonId) {
    const app = $("#app");
    const data = await api(`/api/lessons/${lessonId}`);
    const lesson = data.lesson;

    const wrap = el("div");
    const head = el("div", "lesson-head");
    head.innerHTML = `
      <div class="eyebrow">第 ${lesson.level} 档 · 第 ${lesson.order} 课</div>
      <h1>${lesson.title}</h1>
      <p class="lead">${lesson.intro}</p>
      <div style="margin-top:12px;display:flex;gap:6px;flex-wrap:wrap">
        ${data.kps.map((k) => `<span class="pill">${k.name}</span>`).join("")}
      </div>`;

    const example = lesson.example;
    const ex = example?.source?.kind === "puzzle" ? example : null;
    const grid = el("div", "lesson-grid");
    const left = el("div", "lesson-body");
    lesson.sections.forEach((s) => {
      left.appendChild(el("h3", null, s.h));
      left.appendChild(el("p", null, s.p));
    });

    const kp = data.kps[0];
    if (kp && kp.mistake) {
      const box = el("div", "card");
      box.style.cssText = "margin:22px 0;background:var(--amber-soft);border-color:var(--line)";
      box.innerHTML = `<div class="eyebrow" style="color:var(--amber)">常见误区</div>
        <p style="margin:0;color:var(--amber)">${kp.mistake}</p>`;
      left.appendChild(box);
    }

    if (data.quiz.length) {
      left.appendChild(el("h3", null, "验收题"));
      left.appendChild(el("p", "muted", `这 ${data.quiz.length} 道题固定用于本课，难度匹配你当前档位。练习记录保存在本机。`));
      const qlist = el("div", "quiz-list");
      data.quiz.forEach((p, i) => {
        const item = el("div", "quiz-item");
        item.innerHTML = `
          <div class="idx">${i + 1}</div>
          <div class="meta"><b>难度 ${p.rating}</b>${p.themes.slice(0, 3).map((t) => themeCN(t)).join(" · ")}</div>
          <button class="btn sm">开始</button>`;
        item.querySelector("button").onclick = () => {
          openPuzzleModal(p, { onDone: (ok) => item.classList.toggle("done", ok) });
        };
        qlist.appendChild(item);
      });
      left.appendChild(qlist);
    }

    const right = el("div");
    if (ex && (ex.branches || (ex.source && ex.source.label))) {
      right.append(player(ex.branches || [ex]));
    } else if (ex) {
      right.appendChild(el("div", "eyebrow", "局面演示"));
      const boardCard = el("div", "card");
      boardCard.style.padding = "16px";
      const boardHost = el("div");
      const caption = el("div", "board-caption", "");
      const tools = el("div", "board-tools");
      const btnNext = el("button", "btn sm primary", "下一步");
      const btnReset = el("button", "btn sm", "重置");
      tools.append(btnNext, btnReset);
      boardCard.append(boardHost, tools, caption);
      right.appendChild(boardCard);

      const moves = ex.moves || [];
      let idx = 0;
      const board = new Board(boardHost, {
        fen: ex.fen,
        orientation: ex.orientation || "white",
        interactive: false,
      });
      if (ex.marks && ex.marks.length) board.setMarks(ex.marks);

      const startText = ex.note || "";
      const say = (txt) => (caption.textContent = txt || startText);
      say(startText);

      const applyMove = (m) => {
        let mv = null;
        let from = null, to = null;
        try {
          if (m.uci) {
            from = m.uci.slice(0, 2);
            to = m.uci.slice(2, 4);
            mv = board.chess.move({ from, to, promotion: m.uci[4] || "q" });
          }
        } catch (e) {
          mv = null;
        }
        if (!mv && m.san) {
          // 手写的教学局面只给了 SAN，没有 UCI
          try {
            mv = board.chess.move(m.san);
          } catch (e) {
            try { mv = board.chess.move((m.san || "").replace(/[+#]$/, "")); } catch (e2) { mv = null; }
          }
        }
        if (!mv) return null;
        from = mv.from;
        to = mv.to;
        board.lastMove = { from, to };
        board.render();
        return mv;
      };

      btnNext.onclick = () => {
        if (idx >= moves.length) { toast("演示已经走完了"); return; }
        const m = moves[idx++];
        if (!applyMove(m)) { toast("这一步无法在当前局面上执行：" + (m.san || m.uci)); return; }
        say(m.comment || m.san);
        if (idx >= moves.length) btnNext.disabled = true;
      };
      btnReset.onclick = () => {
        idx = 0;
        board.setFen(ex.fen);
        board.setMarks(ex.marks || []);
        btnNext.disabled = moves.length === 0;
        say(startText);
      };
      if (!moves.length) btnNext.disabled = true;

      // 来源说明：真实题目给原题链接，教学构造局面明说不是题库题
      const src = el("div", "card");
      src.style.cssText = "margin-top:12px;padding:16px;font-size:13px";
      if (ex.source && ex.source.kind === "puzzle") {
        src.innerHTML = `<div class="eyebrow">演示来源</div>
          <div>题库原题 <b>#${ex.source.puzzle_id}</b> · 难度 ${ex.source.rating}</div>
          <div class="muted" style="margin-top:4px">主题：${ex.source.themes_cn.join("、")}</div>
          <a class="btn sm ghost" style="margin-top:10px" target="_blank" rel="noopener"
             href="${ex.source.url}">在 Lichess 上核对这道题 →</a>`;
      } else {
        const hasMoves = (ex.moves || []).length > 0;
        src.innerHTML = `<div class="eyebrow">演示来源</div>
          <div>教学构造局面（不是题库题）。${
            hasMoves
              ? "演示走法是这类技术的标准次序，不是唯一解；重点是看形状和次序，不是背招。"
              : "这类内容没有唯一答案，所以只标出关键格和判断要点，不假装有“正确走法”。"
          }</div>`;
      }
      right.appendChild(src);
    }

    const nav = el("div");
    nav.style.cssText = "margin-top:28px;display:flex;gap:10px";
    const coursesBtn = el("a", "btn ghost", "← 返回课程列表");
    coursesBtn.href = "#/courses";
    const nextBtn = el("a", "btn primary", "去题库练这一课");
    nextBtn.href = "#/practice?kp=" + lesson.kps.join(",");
    const read = label("button", "btn sm", state.boot.levels.flatMap(l=>l.lessons).find(l=>l.id===lessonId)?.done ? "已标记读完" : "标记已读");
    read.onclick = async () => {
      try {
        await apiPost("/api/lessons/"+lessonId+"/read",{level:lesson.level});
        read.textContent="已标记读完"; read.disabled=true;
        const meta=state.boot.levels.flatMap(l=>l.lessons).find(l=>l.id===lessonId);
        if(meta)meta.done=true;
      } catch(e){toast(e.message);}
    };
    nav.append(coursesBtn, read, nextBtn);

    wrap.append(head, grid, nav);
    grid.append(left);
    if (ex) grid.append(right);
    app.appendChild(wrap);
  }

  // ------------------------------------------------------------------
  // 题目弹层
  // ------------------------------------------------------------------
  function openPuzzleModal(puzzle, opts = {}) {
    let tracker=null,trackedDone=false,disposed=false,trackedPending=Promise.resolve();
    if(document.querySelector('.training-puzzle-overlay'))return;
    const overlay=el("dialog","training-puzzle-overlay"),card=el("div","exercise-desk");
    overlay.setAttribute("aria-label","战术练习");
    overlay.append(card);
    document.body.append(overlay);
    const close=()=>{
      if(disposed)return;
      disposed=true;
      if(tracker&&!trackedDone)trackedPending.finally(()=>window.TrainingTracker.action(tracker.id,'abandon').catch(()=>{}));
      overlay.close();overlay.remove();
    };
    overlay.dismiss=close;
    overlay.oncancel=e=>{e.preventDefault();close()};
    overlay.onclick=e=>{if(e.target===overlay)close()};
    const guide=el("section","exercise-guide"),head=el("header","puzzle-head");
    const turn=el("h2"),meta=el("div","puzzle-meta");
    const difficulty=puzzle.rating===null?'个人复习题 · 难度未标定':'难度 '+puzzle.rating;
    meta.append(label("span","",'题号 '+puzzle.id),label("span","",difficulty));
    for(const t of puzzle.themes.slice(0,3))meta.append(label("span","",themeCN(t)));
    head.append(label("div","eyebrow","战术练习"),turn,meta);
    const boardHost = el("div","exercise-board");
    const fb = el("div", "feedback");
    const prompt=el('p','exercise-prompt');
    const answer=el("details","exercise-answer");
    answer.hidden=true;
    fb.setAttribute("role","status");
    const tools=el("div","board-tools");
    const btnNext=label("button","btn primary","下一题");
    btnNext.hidden=true;
    btnNext.onclick=()=>{close();opts.next?.()};
    function completed(){
      prompt.hidden=true;
      if(opts.next)btnNext.hidden=false;
      if(!puzzle.solution?.length)return;
      const line=new Chess(startFen),moves=[];
      for(const uci of puzzle.solution){
        const ply=line.move({from:uci.slice(0,2),to:uci.slice(2,4),promotion:uci[4]});
        if(!ply)return;
        moves.push(ply.san);
      }
      answer.replaceChildren(label('summary','','查看参考走法'),label('p','mono',moves.join('   ')));
      answer.hidden=false;
    }
    const btnHint = el("button", "btn sm", "提示");
    const restart=label('button','btn sm','从头重做'),reveal=label('button','btn sm','查看完整解答'),demo=label('button','btn sm','演示下一步');demo.hidden=true;let demoIdx=0;
    restart.onclick=async()=>{restart.disabled=true;await trackedPending;if(disposed)return;close();openPuzzleModal(puzzle,{...opts,taskId:trackedDone?null:opts.taskId});};
    demo.onclick=()=>{if(demoIdx>=puzzle.solution.length)demoIdx=0;if(demoIdx===0)board.setFen(startFen);const u=puzzle.solution[demoIdx++];board.chess.move({from:u.slice(0,2),to:u.slice(2,4),promotion:u[4]});board.render();board.setLastMove(u.slice(0,2),u.slice(2,4));fb.textContent='演示 '+demoIdx+' / '+puzzle.solution.length;};
    const btnClose = el("button", "btn sm ghost", "关闭");
    const btnAnalysis = el("button", "btn sm", "在分析棋盘打开");
    btnAnalysis.type = "button";
    btnAnalysis.onclick = () => {
      if(!confirm("进入分析棋盘会结束本次独立练习；启用引擎可看到推荐走法。继续？"))return;
      close();
      window.AnalysisBoard.open(
        {type: "puzzle", puzzle_id: puzzle.training_key?.startsWith("personal:")?puzzle.training_key:puzzle.id},
        board.orientation,
        {route: location.hash, label: "返回题目"},
      );
    };
    tools.append(btnNext, btnHint, restart, reveal, demo, btnAnalysis, btnClose);
    guide.append(head,prompt,fb,answer,tools);
    card.append(boardHost,guide);

    const board = new Board(boardHost, { fen: puzzle.fen, interactive: false });
    if (puzzle.pre) {
      const from = puzzle.pre.slice(0, 2), to = puzzle.pre.slice(2, 4);
      try {
        board.chess.move({ from, to, promotion: puzzle.pre[4] || "q" });
        board.render();
        board.setLastMove(from, to);
      } catch (e) {}
    }
    board.setOrientation(board.chess.turn() === "w" ? "white" : "black");
    const startFen = board.fen;
    const side=board.chess.turn()==="w"?"白方":"黑方";
    turn.textContent=side+"走";
    const instruction=()=>{
      fb.className="feedback";fb.textContent="";
      prompt.textContent="你执"+side+"。请找出最佳着法，点击或拖动棋子。";
    };
    overlay.showModal();
    let idx = 0;
    let solved = false;
    let errors = 0;
    const t0 = Date.now();

    const kpIds = [...(opts.kpIds || [])];
    for (const t of puzzle.themes) {
      (state.boot.kps || []).forEach((k) => {
        if ((k.themes || []).includes(t) && !kpIds.includes(k.id)) kpIds.push(k.id);
      });
    }

    function finish() {
      solved = true;
      fb.className = "feedback show ok";
      fb.textContent = "正确。这一步走对了。";
      board.setInteractive(false);
      const ms = Date.now() - t0;
      apiPost("/api/attempt", {

        puzzle_id: puzzle.id,
        correct: true,
        ms,
        kp_ids: kpIds,
      }).then((r) => {
        state.boot.stats = r.stats;
        state.boot.progress = r.progress;
        renderWho();
      }).catch(() => {});
      if (opts.onDone) opts.onDone(true);
      completed();
    }

    board.onMove = (mv) => {
      if (solved) return;
      const expect = puzzle.solution[idx];
      const uci = mv.from + mv.to + (mv.promotion || "");
      if (uci === expect) {
        idx++;
        errors = 0;
        fb.className = "feedback show ok";
        fb.textContent = "对。";
        if (idx >= puzzle.solution.length) { finish(); return; }
        board.setInteractive(false);
        setTimeout(() => {
          if(disposed)return;
          const reply = puzzle.solution[idx];
          const f = reply.slice(0, 2), t = reply.slice(2, 4);
          try {
            board.chess.move({ from: f, to: t, promotion: reply[4] || "q" });
            board.render();
            board.setLastMove(f, t);
          } catch (e) {}
          idx++;
          if (idx >= puzzle.solution.length) finish();else board.setInteractive(true);
        }, 380);
      } else {
        errors++;
        board.undo();
        board.render();
        fb.className = "feedback show bad";
        fb.textContent = errors >= 2 ? "还是不对。点「提示」看第一手。" : "不是这一步，再想想。";
        if (errors >= 3) {
          fb.className = "feedback show tip";
          fb.textContent = "答案是 " + uciToSan(startFen, puzzle.solution[0]) + "。这题算没做出来，已记入待复习。";
          const ms = Date.now() - t0;
          apiPost("/api/attempt", {

            puzzle_id: puzzle.id,
            correct: false,
            ms,
            kp_ids: kpIds,
          }).then((r) => { state.boot.stats = r.stats; renderWho(); }).catch(() => {});
          if (opts.onDone) opts.onDone(false);
          board.setInteractive(false);completed();
        }
      }
    };

    btnHint.onclick = () => {
      fb.className = "feedback show tip";
      fb.textContent = "第一手是 " + uciToSan(startFen, puzzle.solution[0]) + "（点一下棋盘再走）。";
    };
    btnClose.onclick = close;
    if(window.TrainingTracker && !opts.trainingDisabled) {
      const trainingControls=enabled=>{board.setInteractive(enabled);btnHint.disabled=!enabled;reveal.disabled=!enabled;};
      trainingControls(false);
      const retry=label('button','btn sm','重试保存本步');retry.hidden=true;tools.append(retry);
      const applyUci=uci=>{const move=board.chess.move({from:uci.slice(0,2),to:uci.slice(2,4),promotion:uci[4]});if(!move)throw Error('返回的练习走法无法回放');board.render();board.setLastMove(move.from,move.to);};
      const finished=result=>{
        trackedDone=true;solved=result.solved;demo.hidden=false;reveal.disabled=true;board.setInteractive(false);btnHint.disabled=true;
        fb.className='feedback show '+(result.correct?'ok':'tip');
        fb.textContent=result.correct?'独立完成，已记录耗时并更新复习与计划进度。':result.solved?'已完成；本次有错误或使用提示，将安排短间隔复习。':'本题未完成，错误和耗时已记录，可稍后复习。';
        if(result.stats){state.boot.stats=result.stats;state.boot.progress=result.progress;renderWho();}
        if(result.status==='viewed')fb.textContent='已查看完整解答，不计解题完成。可逐步演示或从头重做。';
        completed();answer.open=result.status==='viewed';opts.onDone?.(result.solved);opts.onResult?.({...result,session_id:tracker.id});
      };
      let busy=false;
      const action=async(kind,uci=null,requestId=window.TrainingTracker.requestId())=>{
        if(busy||trackedDone||disposed)return;busy=true;trainingControls(false);retry.hidden=true;
        try {
          const result=await window.TrainingTracker.action(tracker.id,kind,uci,requestId);
          if(disposed)return;
          if(kind==='move') {
            if(result.move_correct){applyUci(uci);if(result.opponent_uci)applyUci(result.opponent_uci);}
            idx=result.cursor;
          }
          if(result.status!=='active'){finished(result);return;}
          fb.className='feedback show '+(kind==='hint'?'tip':result.move_correct?'ok':'bad');
          fb.textContent=kind==='hint'?'提示：'+uciToSan(board.fen,result.hint_uci)+'（提示已记录，本次不计为独立完成）':result.move_correct?'对，继续。':'不是这一步，再想想（本次累计错误 '+result.errors+'）';
        }catch(e){
          fb.className='feedback show bad';fb.textContent='保存未确认：'+e.message+'。请重试本步，避免重复计数。';retry.hidden=false;
          retry.onclick=()=>sendAction(kind,uci,requestId);
        }finally{busy=false;if(!trackedDone&&!disposed&&retry.hidden)trainingControls(true);}
      };
      const sendAction=(...args)=>{trackedPending=action(...args);return trackedPending;};
      board.onMove=mv=>{if(busy||trackedDone)return;const uci=mv.from+mv.to+(mv.promotion||'');board.undo();board.render();sendAction('move',uci);};
      btnHint.onclick=()=>sendAction('hint');reveal.onclick=()=>{if(tracker&&!busy&&!trackedDone)sendAction('reveal');};
      const initialize=async()=>{
        try{tracker=await window.TrainingTracker.start(puzzle,opts.taskId);if(disposed){window.TrainingTracker.action(tracker.id,'abandon').catch(()=>{});return;}trainingControls(true);instruction();retry.hidden=true;
          if(document.activeElement===btnAnalysis||document.activeElement===overlay)boardHost.querySelector('[tabindex="0"]')?.focus({preventScroll:true});}
        catch(e){fb.className='feedback show bad';fb.textContent='练习初始化失败：'+e.message;retry.textContent='重试初始化';retry.hidden=false;retry.onclick=initialize;}
      };
      fb.className='feedback show tip';fb.textContent='正在创建可追溯的练习记录…';initialize();
    } else {
      board.setInteractive(true);instruction();reveal.disabled=!puzzle.solution?.length;
      reveal.onclick=()=>{if(reveal.disabled)return;reveal.disabled=true;btnHint.disabled=true;board.setInteractive(false);demo.hidden=false;completed();answer.open=true;fb.className='feedback show tip';fb.textContent='已查看完整解答，不计解题完成。可逐步演示或从头重做。';};
    }
    window.__cc = {
      id: puzzle.id,
      fen: () => board.fen,
      expect: () => puzzle.solution[idx],
      idx: () => idx,
      solved: () => solved,
    };
    if (puzzle.solution.length === 0) finish();
  }

  // ------------------------------------------------------------------
  // 变化演示弹层：转折点的更优走法、推荐着 / 实战着对比共用
  // ------------------------------------------------------------------
  let rvModalOpen = 0;
  let rvCloser = null;

  /** 把 SAN 数组展开成可逐手回放的步骤（每步都存 FEN，切步只换局面）。 */
  function openStaticVisualization(fen) {
    const dialog = el("dialog", "card");
    dialog.setAttribute("aria-label","棋局概念可视化");
    dialog.style.cssText = "width:min(1100px,95vw);height:90vh;padding:12px";
    const close = label("button", "btn sm", "关闭可视化");
    const frame = document.createElement("iframe");
    frame.title = "双方静态特征可视化";
    frame.src = "/static/review-lab/index.html?featureFen=" + encodeURIComponent(fen);
    frame.style.cssText = "width:100%;height:calc(100% - 45px);border:0";
    close.onclick = () => dialog.close();
    dialog.append(close, frame);document.body.append(dialog);
    dialog.addEventListener('close',()=>dialog.remove());dialog.showModal();
  }

  async function renderConceptVisualization(host, board, fen, concepts) {
    if (board._reviewEvidenceDispose) board._reviewEvidenceDispose();
    host.replaceChildren(label("p", "muted", "正在读取概念的完整可视化证据…"));
    if (!concepts.length) { host.replaceChildren(label("p", "muted", "当前变化没有最终展示的概念。")); return; }
    const requestToken = {};
    host._evidenceRequest = requestToken;
    try {
      await ensureFeatureBundle();
      const payload = await apiPost("/api/static-features", {fen});
      if (!host.isConnected || board.fen !== fen || host._evidenceRequest !== requestToken) return;
      host.innerHTML = "<div data-evidence=\"evidence-panel\"><div class=\"section-head\"><h2>静态特征可视化</h2><button data-evidence=\"feature-show\">显示</button></div>\n<p class=\"muted\">21项静态概念已接入；8、14、17、18、23、24、25、28、30尚未可视化。蓝圈表示白方项目，橙框表示黑方项目；项目所属视角不等于格上棋子的颜色。总判定未成立时仍可检查静态诊断。</p>\n<div class=\"evidence-controls\"><label>概念<select data-evidence=\"feature-rule\"></select></label><label>标记双方<select data-evidence=\"feature-side\"><option value=\"both\">双方</option><option value=\"white\">只看白方项目</option><option value=\"black\">只看黑方项目</option></select></label><label>标记类别<select data-evidence=\"feature-type\"><option value=\"all\">全部类别</option></select></label><label class=\"feature-checkbox\"><input type=\"checkbox\" data-evidence=\"feature-aux\">包含背景/正常项目</label></div>\n<p data-evidence=\"feature-status\" role=\"status\"></p><p data-evidence=\"feature-scores\"></p>\n<div class=\"evidence-tabs\"><button data-evidence=\"feature-show-all\" class=\"secondary\">标记全部目标</button><button data-evidence=\"feature-show-relations\" class=\"secondary\">同时显示攻防关系</button></div>\n<p class=\"muted\">实线为攻击/控制，虚线为同方保护。点击下方项目可单独显示坐标、关系和计分依据；点击棋盘格可检查该格关联项目。特征分采用各规则自己的单位。</p>\n<p data-evidence=\"feature-square-info\" aria-live=\"polite\"></p><div data-evidence=\"feature-items\"></div><div data-evidence=\"feature-detail\"></div>\n<details><summary>固定格式返回信息（测试打印）</summary><pre data-evidence=\"feature-text\"></pre></details>\n<details><summary>原始返回JSON（测试打印）</summary><label class=\"feature-checkbox\"><input type=\"checkbox\" data-evidence=\"feature-print-all\">打印全部返回概念数据</label><pre data-evidence=\"feature-raw\"></pre></details>\n<p data-evidence=\"feature-board-status\" aria-live=\"polite\"></p></div>";
      const names = concepts.map(c=>c.name);
      const labels = new Map(concepts.map(c=>[c.name,c.text]));
      const evidence = createReviewEvidence(host, {allowedNames:names, payload});
      evidence.init(board, payload.rules, name=>labels.get(name)||name, null);
      const dispose = () => { evidence.dispose(); if(board._reviewEvidenceDispose === dispose) board._reviewEvidenceDispose=null; };
      board._reviewEvidenceDispose = dispose;
      const clear = label("button", "btn sm", "退出可视化，恢复走棋");
      clear.onclick = () => { dispose(); host.replaceChildren(); };
      host.prepend(clear);
      await evidence.update(fen, board.orientation, "当前概念证据局面");
    } catch (e) { if(host.isConnected && host._evidenceRequest === requestToken) host.replaceChildren(label("p", "muted", e.message || "可视化读取失败，请重试。")); }
  }

  function lineSteps(fen, sans) {
    const steps = [{ fen, last: null, token: "" }];
    let chess;
    try { chess = new Chess(fen); } catch (e) { return steps; }
    const list = sans || [];
    for (let i = 0; i < list.length; i++) {
      const parts = chess.fen().split(" ");
      const no = parts[5] || "1";
      const black = parts[1] === "b";
      let mv = null;
      try { mv = chess.move(list[i], { sloppy: true }); } catch (e) { mv = null; }
      if (!mv) break;
      const prefix = black ? (i === 0 ? no + "…" : "") : no + ".";
      steps.push({
        fen: chess.fen(),
        last: { from: mv.from, to: mv.to },
        token: (prefix ? prefix + " " : "") + mv.san,
      });
    }
    return steps;
  }

  /** 优先回放本次解说使用的主变化，尚未请求解说时用整盘复盘的推荐线。 */
  function variationLines(t, result) {
    const pv = (t.best && t.best.pv) || [];
    const pos = (result && result.positive_example) || [];
    const neg = (result && result.negative_example) || [];
    const best = pos.length ? pos : pv.length ? pv : (t.best && t.best.san ? [t.best.san] : []);
    const lines = [];
    if (best.length) lines.push({ label: "推荐着变化", san: best });
    if (neg.length) lines.push({ label: "实战着变化", san: neg });
    return lines;
  }

  function openVariationPlayer(opts) {
    const { title, subtitle, fen, lines, orientation = "white", onBoard, startIndex = 1 } = opts;
    if (!fen || !lines || !lines.length) return;

    const overlay=el("dialog","var-overlay");
    overlay.setAttribute("aria-label",title||"引擎变化");
    const card=el("div","var-modal");
    overlay.appendChild(card);
    (opts.modalHost || document.body).appendChild(overlay);
    rvModalOpen++;

    const head = el("div", "var-head");
    const headText=el("div");
    headText.append(label("div","eyebrow","变化演示"),label("h3","",title||"引擎变化"));
    if (subtitle) headText.appendChild(label("div", "muted", subtitle));
    const btnClose = label("button", "btn sm ghost", "关闭");
    btnClose.style.flex = "0 0 auto";
    head.append(headText, btnClose);

    const tabs = el("div", "var-tabs");
    const boardHost = el("div", "var-board");

    const nav = el("div", "rv-steps var-nav");
    const bFirst=Academy.button("first","第一步",null,true);
    const bPrev=Academy.button("prev","上一步",null,true);
    const posText=el("span","pos","0 / 0");
    const bNext=Academy.button("next","下一步",null,true);
    const bLast=Academy.button("last","最后一步",null,true);
    const bPlay = label("button", "var-play", "自动");
    const sanRow = el("div", "var-san");
    const foot = el("div", "board-tools var-foot");
    nav.append(bFirst, bPrev, posText, bNext, bLast, bPlay);
    card.append(head, tabs, boardHost, nav, sanRow, foot);

    overlay.showModal();
    const board = new Board(boardHost, { fen, orientation, interactive: false });
    const cache = new Map();
    let lineIdx = 0;
    let idx = startIndex;
    const explore=label('button','btn sm','公共分析棋盘');explore.onclick=()=>{close();window.AnalysisBoard.openLines(fen,lines,lineIdx,idx,board.orientation);};foot.append(explore);

    function stepsFor(i) {
      if (!cache.has(i)) cache.set(i, lineSteps(fen, lines[i].san));
      return cache.get(i);
    }

    function renderTabs() {
      tabs.innerHTML = "";
      tabs.hidden = lines.length < 2;
      if (lines.length < 2) return;
      lines.forEach((ln, i) => {
        const b=label("button","var-tab"+(i===lineIdx?" on":""),ln.label);
        b.setAttribute("aria-pressed",String(i===lineIdx));
        b.onclick = () => {
          stopPlay();
          lineIdx = i;
          idx = Math.min(startIndex, stepsFor(i).length - 1);
          renderTabs();
          render();tabs.children[i]?.focus({preventScroll:true});
        };
        tabs.appendChild(b);
      });
    }

    function render() {
      const steps = stepsFor(lineIdx);
      idx = Math.max(0, Math.min(steps.length - 1, idx));
      const st = steps[idx];
      if (board._reviewEvidenceDispose) board._reviewEvidenceDispose();
      if (typeof visualization !== "undefined") visualization.replaceChildren();
      board.setMarks([]);
      board.setFen(st.fen);
      board.setLastMove(st.last ? st.last.from : null, st.last ? st.last.to : null);
      if (lines[lineIdx].showArrow && st.last) board.setArrow(st.last.from, st.last.to, "green");
      else board.clearArrow();
      posText.textContent = `${idx} / ${steps.length - 1}`;
      bFirst.disabled = bPrev.disabled = idx === 0;
      bNext.disabled = bLast.disabled = idx >= steps.length - 1;
      sanRow.innerHTML = "";
      steps.forEach((s, i) => {
        if (i === 0) return;
        const marks = lines[lineIdx].conceptMarks?.[i] || [];
        const tok = label("button", "san" + (i === idx ? " on" : ""), s.token + (marks.length ? " ◆" : ""));
        tok.type = "button";
        tok.setAttribute("aria-pressed",String(i===idx));
        if (marks.length) {
          // State colours come from ConceptTimeline; inline styles would override them.
          ConceptTimeline.decorate(tok, marks);
          if (i === idx) tok.style.outline = "2px solid var(--ink)";
        } else if (i === idx) {
          tok.style.cssText += "background:var(--ink);color:var(--paper)";
        } else {
          tok.style.cssText += "background:transparent;color:var(--ink-2)";
        }
        tok.onclick = () => { stopPlay(); idx=i; render();sanRow.children[i-1]?.focus({preventScroll:true}); };
        sanRow.appendChild(tok);
      });
      const on = sanRow.querySelector(".san.on");
      if (on) on.scrollIntoView({ block: "nearest", inline: "nearest" });
    }

    let timer = null;
    function stopPlay() {
      clearInterval(timer);
      timer = null;
      bPlay.textContent = "自动";
      bPlay.classList.remove("on");
    }
    bPlay.onclick = () => {
      if (timer) { stopPlay(); return; }
      const steps = stepsFor(lineIdx);
      if (idx >= steps.length - 1) { idx = 0; render(); }
      bPlay.textContent = "暂停";
      bPlay.classList.add("on");
      timer = setInterval(() => {
        if (idx >= stepsFor(lineIdx).length - 1) { stopPlay(); return; }
        idx++;
        render();
      }, 800);
    };

    bFirst.onclick = () => { stopPlay(); idx = 0; render(); };
    bPrev.onclick = () => { stopPlay(); idx--; render(); };
    bNext.onclick = () => { stopPlay(); idx++; render(); };
    bLast.onclick = () => { stopPlay(); idx = stepsFor(lineIdx).length - 1; render(); };

    if (onBoard) {
      const btn = label("button", "btn sm", "在大棋盘上试走这条线");
      btn.onclick = () => {
        const sans = lines[lineIdx].san || [];
        close();
        onBoard(sans, idx);
      };
      foot.appendChild(btn);
    }
    const visualization = el("div", "concept-visualization");
    card.append(visualization);
    const visualize = label("button", "btn sm", "可视化当前展示概念");
    visualize.onclick = () => renderConceptVisualization(visualization, board, stepsFor(lineIdx)[idx].fen, lines[lineIdx].concepts || []);
    foot.append(visualize);
    foot.appendChild(label("span", "muted", "◆ 标出概念证据（战略为连续验证起点，战术为出现半步） · 方向键翻步 · Esc 关闭"));

    function onKey(e) {
      if(!overlay.matches(":modal")||!overlay.contains(e.target)||/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return;
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (e.key === "ArrowLeft") { e.preventDefault(); stopPlay(); idx--; render(); }
      if (e.key === "ArrowRight") { e.preventDefault(); stopPlay(); idx++; render(); }
    }

    let closed = false;
    function close() {
      if (closed) return;
      closed = true;
      if (board._reviewEvidenceDispose) board._reviewEvidenceDispose();
      stopPlay();
      document.removeEventListener("keydown", onKey);
      overlay.close();overlay.remove();
      rvModalOpen = Math.max(0, rvModalOpen - 1);
      if (rvCloser === close) rvCloser = null;
    }

    rvCloser = close;
    document.addEventListener("keydown", onKey);
    overlay.addEventListener("cancel",e=>{e.preventDefault();close()});
    btnClose.onclick = close;
    overlay.onclick=e=>{
      if(e.target!==overlay)return;
      const box=overlay.getBoundingClientRect();
      if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)close();
    };

    renderTabs();
    render();
  }

  function uciToSan(fen, uci) {
    try {
      const c = new Chess(fen);
      const mv = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || "q" });
      return mv.san;
    } catch (e) { return uci; }
  }

  function themeCN(t) {
    const map = {
      mate: "将杀", fork: "叉子", pin: "牵制", skewer: "串击", mateIn1: "一步杀", mateIn2: "两步杀",
      mateIn3: "三步杀", backRankMate: "底线杀", hangingPiece: "白吃子", discoveredAttack: "闪击",
      discoveredCheck: "闪将", deflection: "引离", attraction: "引入", sacrifice: "弃子",
      endgame: "残局", middlegame: "中局", opening: "开局", promotion: "升变",
      advancedPawn: "通路兵", smotheredMate: "闷杀", rookEndgame: "车残局",
      pawnEndgame: "兵残局", queenEndgame: "后残局", bishopEndgame: "象残局",
      knightEndgame: "马残局", capturingDefender: "消除保护", interference: "拦截",
      intermezzo: "中间着", clearance: "腾挪", xRayAttack: "X 光", zugzwang: "楚茨旺格",
      perpetualCheck: "长将", doubleBishopMate: "双象杀", arabianMate: "阿拉伯杀",
      anastasiaMate: "阿纳斯塔西娅杀", bodenMate: "博登杀", dovetailMate: "燕尾杀",
      hookMate: "钩子杀", killBoxMate: "杀箱", supportMate: "支撑杀", oneMove: "一手题",
      collinearMove: "同线", castling: "易位", enPassant: "吃过路兵", equality: "均势",
      advantage: "优势", crushing: "碾压", master: "高手对局", masterVsMaster: "高手对局",
      superGM: "超级棋手", veryLong: "长计算", longCastling: "长易位", shortCastling: "短易位",
      queensideCastling: "后翼易位", kingsideAttack: "王翼进攻", attackingF2F7: "攻 f2/f7",
      exposedKing: "暴露的王", doubleCheck: "双将", underPromotion: "低升变",
      quietMove: "静着", defensiveMove: "防守着", trappedPiece: "困子", overloading: "过载",
    };
    return map[t] || t;
  }

  // ------------------------------------------------------------------
  // 题库练习
  // ------------------------------------------------------------------
  async function viewPractice() {
    const app = $("#app");
    const params = new URLSearchParams((location.hash.split("?")[1]) || "");
    const kpParam = params.get("kp") || "";
    const level = state.boot.learner.level;
    const data = await api(
      `/api/practice?level=${level}&kp=${encodeURIComponent(kpParam)}&count=10`
    );

    const wrap = el("section","practice-sheet");
    wrap.innerHTML = `<div class="eyebrow">第 ${level} 档 · ${LEVEL_NAMES[level]}</div>
      <h1>题库练习</h1>
      <p class="lead">按当前档位的难度区间抽题。做对的会延后复习，做错的会回到队列里。</p>`;

    const bar = el("div", "card");
    bar.className="practice-count";
    const completedPuzzles=new Set(),remaining=el("strong");
    const count=()=>remaining.textContent="本组完成 "+completedPuzzles.size+" / "+data.puzzles.length;
    count();
    const scope=kpParam?kpParam.split(",").map(k=>state.boot.kps.find(x=>x.id===k)?.name||k).join("、"):"全部";
    bar.append(remaining,label('span','muted','知识点：'+scope));
    const reload = el("button", "btn sm", "换一批");
    reload.onclick = () => {
      location.hash = "#/practice?kp=" + encodeURIComponent(kpParam) + "&t=" + Date.now();
    };
    bar.appendChild(reload);

    const list = el("div", "quiz-list");
    if (!data.puzzles.length) {
      list.appendChild(el("div", "empty", "这个知识点暂时没有匹配的题目。试试换一个知识点或提高档位。"));
    }
    function play(i) {
      const item=list.children[i],p=data.puzzles[i];
      if(!p||!app.isConnected)return;
      openPuzzleModal(p,{next:i+1<data.puzzles.length?()=>play(i+1):null,
        onDone:ok=>{
          if(ok)completedPuzzles.add(i);
          item.classList.toggle("done",completedPuzzles.has(i));
          item.querySelector(".idx").textContent=completedPuzzles.has(i)?"✓":i+1;
          item.querySelector("button").textContent=ok?"再练一次":"重试";
          count();
        }
      });
    }
    data.puzzles.forEach((p, i) => {
      const item = el("div", "quiz-item");
      item.innerHTML = `<div class="idx">${i + 1}</div>
        <div class="meta"><b>难度 ${p.rating}</b>${p.themes.slice(0, 3).map(themeCN).join(" · ")}</div>
        <button class="btn sm">开始</button>`;
      item.querySelector("button").onclick = () => play(i);
      list.appendChild(item);
    });

    wrap.append(bar, list);
    app.appendChild(wrap);
  }

  // ------------------------------------------------------------------
  // 复盘
  // ------------------------------------------------------------------
  const DEMO_PGN = `[Event "示例：贪吃一个兵"]
[Site "?"]
[White "学员"]
[Black "对手"]
[Result "0-1"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. Ng5 d5 5. exd5 Nxd5 6. Nxf7 Kxf7
7. Qf3+ Ke6 8. Nc3 Ncb4 9. a3 Nxc2+ 10. Kd1 Nxa1 0-1`;

  async function viewReview() {
    const app = $("#app");
    const wrap = el("div","review-page");
    wrap.innerHTML = `<h1>对局复盘</h1>
      <p class="lead">导入一盘棋，沿着评估曲线找出转折点。红色箭头是实战着，绿色箭头是引擎推荐。</p>`;

    const importDetails = el("details", "rv-import");
    const importSummary = label("summary", "", "导入棋谱 / 粘贴 PGN");
    const importBody = el("div", "rv-import-body");
    importDetails.append(importSummary, importBody);

    const box = el("div", "rv-paste");
    box.innerHTML = `<h3>粘贴棋谱</h3>`;
    const ta = el("textarea", "pgn");
    ta.setAttribute("aria-label","待复盘的 PGN 棋谱");
    ta.placeholder = `[Event "训练对局"]
[White "你"]
[Black "对手"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. Ng5 d5 ...`;
    const row = el("div", "board-tools");
    row.style.marginTop = "12px";
    const sel = el("select", "btn sm");
    sel.setAttribute("aria-label","复盘执子方");
    sel.innerHTML = `<option value="auto">执子：自动判断</option><option value="white">我执白</option><option value="black">我执黑</option>`;
    const depth = reviewSearchDepth(20);
    let edited=false;depth.addEventListener("change",()=>{edited=true});
    api("/api/analysis-board/settings").then(c=>{if(!edited)depth.value=c.review_depth;}).catch(()=>{});
    const btn = el("button", "btn primary", "开始复盘");
    const btnDemo = el("button", "btn sm ghost", "填入示例");
    row.append(sel, depth, btn, btnDemo);
    box.append(ta, row);
    window.GameImport.mount(importBody, game => { ta.value = game.pgn; sel.value = game.player; box.scrollIntoView({behavior: "smooth"}); });
    importBody.append(box);

    btnDemo.onclick = () => { ta.value = DEMO_PGN; };

    const out = el("div");
    out.style.marginTop = "20px";

    const history = el("div", "rv-toolbar");
    const gamesLabel = label("span", "rv-toolbar-label", "当前复盘");
    const games = el("select", "btn sm");
    games.setAttribute("aria-label", "已保存的复盘");
    const remove = label("button", "btn sm ghost", "删除所选复盘");
    const newGame = label("button", "btn sm", "导入新棋谱");
    const seePgn = label("button", "btn sm", "查看已保存棋谱");
    remove.classList.add("danger");newGame.prepend(Academy.icon("plus"));
    history.append(gamesLabel, games, seePgn, remove, newGame);
    let activeId = null;
    let selection = 0;

    function showGame(entry) {
      activeId = entry.res.id;
      games.value = String(activeId);
      remove.disabled = false;
      seePgn.disabled = !entry.pgn;
      seePgn.onclick = () => {
        ta.value = entry.pgn;
        sel.value = entry.color;
        depth.value = String(clampReviewDepth(entry.depth));
        box.hidden = false;
        importDetails.open = true;
        ta.focus();
      };
      box.hidden = true;
      importDetails.open = false;
      const player = el("div");
      out.replaceChildren(player);
      const trainingBox=el('section','rv-practice review-training-feedback');
      trainingBox.append(label('h3','','围绕本盘练习'),link('查看本盘练习与训练计划','#/training?review_id='+entry.res.id));
      // Keep the working board in a stable position while suggested exercises load.
      out.append(trainingBox);
      if (entry.pgn) {
        const analysisLink = label("button", "btn sm", "在分析棋盘打开整盘（源只读）");
        analysisLink.onclick = () => {const ctx=window.CoachBridge.snapshot();window.AnalysisBoard.open(
          {type:"pgn",pgn:entry.pgn,exploration_history:ctx.history||[],selected_ply:ctx.ply||0},
          ctx.orientation||entry.res.player,
          {route:"#/review",review_id:entry.res.id,ply:ctx.ply||0,label:"返回复盘",orientation:ctx.orientation},
        );};
        trainingBox.append(analysisLink);
      }
      api('/api/training/recommendations?review_id='+entry.res.id+'&limit=3').then(data=>{
        if(!trainingBox.isConnected)return;
        if(!data.profile_evidence.length&&!data.items.some(p=>p.origin.kind==='personal'))trainingBox.append(label('p','muted','本盘暂无已验证的战术主题证据，以下提供基础混合练习。'));
        if(!data.items.length)trainingBox.append(label('p','muted',data.empty_reason));
        for(const puzzle of data.items){const label_=puzzle.origin.kind==='personal'?'复习个人漏杀':('练习 '+puzzle.themes.slice(0,2).map(themeCN).join('、')+(puzzle.rating===null?'':' · '+puzzle.rating));const button=label('button','btn sm',label_);button.onclick=()=>openPuzzleModal(puzzle);trainingBox.append(button);}
      }).catch(e=>{if(trainingBox.isConnected)trainingBox.append(label('p','muted',e.message));});
      const requested = new URLSearchParams(location.hash.split("?")[1] || "");
      const startPly = Number(requested.get("review_id")) === entry.res.id && requested.has("ply") ? Number(requested.get("ply")) : entry.ply || 0;
      const option = games.selectedOptions[0];
      renderReviewResult(player, entry.res, {
        startPly, depth: entry.depth, pgn: entry.pgn,
        onPly(ply) {
          if (!option?.dataset.gameTitle || activeId !== entry.res.id) return;
          option.text = option.dataset.gameTitle + progressLabel(ply);
        },
      });
    }

    async function openGame(id) {
      const version = ++selection;
      const entry = await api("/api/review/saved/" + id);
      if (version === selection && wrap.isConnected) showGame(entry);
    }

    function progressLabel(ply) {
      return ply > 0 ? " · 第 " + ply + " 半步" : " · 起始局面";
    }

    async function refreshGames() {
      const { items } = await api("/api/review/saved");
      games.replaceChildren(new Option("选择一盘", ""));
      for (const item of items) {
        const h = item.headers;
        const when = new Date(item.created_at * 1000);
        const pad = (n) => String(n).padStart(2, "0");
        const date = `${when.getMonth() + 1} 月 ${when.getDate()} 日 ${pad(when.getHours())}:${pad(when.getMinutes())}`;
        const title = `${h.White || "白方"} vs ${h.Black || "黑方"} · ${date}`;
        const option = new Option(title + progressLabel(item.ply), String(item.id));
        option.dataset.gameTitle = title;
        games.add(option);
      }
      history.hidden = !items.length;
      return items;
    }

    games.onchange = async () => {
      if (!games.value) { games.value = activeId || ""; return; }
      try { await openGame(games.value); }
      catch (e) { games.value = activeId || ""; toast(e.message); }
    };

    newGame.onclick = () => {
      ++selection;
      ta.value = "";
      box.hidden = false;
      importDetails.open = true;
      ta.focus();
    };

    remove.onclick = async () => {
      if (!activeId || !window.confirm("删除这盘棋的复盘记录？")) return;
      ++selection;
      remove.disabled = true;
      try {
        await api("/api/review/saved/" + activeId, { method: "DELETE" });
        activeId = null;
        seePgn.disabled = true;
        out.replaceChildren();
        box.hidden = false;
        await refreshGames();
      } catch (e) {
        remove.disabled = !activeId;
        toast(e.message);
      }
    };
    remove.disabled = true;
    seePgn.disabled = true;
    history.hidden = true;

    try {
      const legacy = JSON.parse(localStorage.getItem("cc_review_last") || "null");
      if (legacy?.pgn && typeof legacy.pgn === "string") {
        const importOld = label("button", "btn sm", "载入旧版缓存棋谱");
        importOld.onclick = () => {
          ta.value = legacy.pgn;
          if (["auto", "white", "black"].includes(legacy.color)) sel.value = legacy.color;
          if (legacy.depth != null) depth.value = String(clampReviewDepth(legacy.depth));
          ta.focus();
        };
        row.append(importOld);
      }
    } catch {
      // A malformed legacy cache does not affect SQLite history.
    }

    btn.onclick = async () => {
      if (!ta.value.trim()) { toast("先粘贴一段 PGN"); return; }
      const version = ++selection;
      const pgn = ta.value;
      const color = sel.value;
      const engineDepth = parseInt(depth.value, 10);
      btn.disabled = true;
      btn.innerHTML = '<span class="spin"></span> 引擎分析中';
      out.innerHTML = "";
      try {
        const res = await apiPost("/api/review", {

          pgn,
          color,
          depth: engineDepth,
        });
        if (!wrap.isConnected) return;
        await refreshGames();
        if (version === selection) showGame({ res, ply: 0, pgn, color, depth: engineDepth });
        else games.value = activeId || "";
      } catch (e) {
        out.replaceChildren(label("div", "empty", e.message));
      } finally {
        btn.disabled = false;
        btn.textContent = "开始复盘";
      }
    };

    const note = el("details", "rv-scope");
    note.innerHTML = `<summary>判定范围：引擎做什么、规则做什么</summary>
      <p style="font-size:13.5px;margin:12px 0 10px">复盘由两部分组成，各自负责能负责的事：</p>
      <ul style="font-size:13.5px;color:var(--ink-2);padding-left:18px;margin:0">
        <li><b>引擎</b>：每一步的评估、整盘走势、更优走法（本地 Stockfish）</li>
        <li><b>规则</b>：把失误对到知识点（送子、漏杀、叉子、牵制、底线）</li>
      </ul>
      <p class="muted" style="margin-top:12px">兵形好坏、空间、计划是否合理这类需要判断的东西，仍然不做自动关联。</p>`;

    wrap.append(history, importDetails, out, note);
    app.appendChild(wrap);
    try {
      const version = selection;
      const items = await refreshGames();
      importDetails.open = !items.length;
      const requested = Number(new URLSearchParams(location.hash.split("?")[1] || "").get("review_id"));
      if (items.length && selection === version && wrap.isConnected) await openGame(items.some(item => item.id === requested) ? requested : items[0].id);
    } catch (e) {
      toast(e.message);
    }
  }

  function fmtEval(cp, mate) {
    if (cp == null) return "—";
    if (mate === 0) return cp>0?"胜势（已将杀）":"败势（已被将杀）";
    if (mate != null) return (mate > 0 ? "+M" : "-M") + Math.abs(mate);
    if (Math.abs(cp) >= 9000) return cp > 0 ? "胜势" : "败势";
    return (cp > 0 ? "+" : "") + (cp / 100).toFixed(1);
  }

  function confirmedConceptStartMarks(rows, names) {
    // Ply -> deduped mark items ({text, state, label}); every replay surface shares these.
    const marks = {};
    for (const row of rows) {
      for (const [ply, items] of Object.entries(ConceptTimeline.marks(row.concepts, names))) {
        const merged = marks[ply] || (marks[ply] = []);
        for (const item of items) if (!merged.some(m => m.label === item.label)) merged.push(item);
      }
    }
    return marks;
  }

  function renderDecodeTree(turn, groups, openLines, selectedConcepts = new Set()) {
    const root = { children: new Map(), notes: new Map(), lines: new Set() };
    const inputs = [
      ["推荐着主变化", (groups.main || []).slice(0, 1)],
      ["实战着主变化", (groups.main || []).slice(1)],
      ["推荐着分支", groups.positive || []],
      ["实战着分支", groups.negative || []],
    ];
    for (const [title, rows] of inputs) {
      rows.forEach((row, index) => {
        const line = {
          label: rows.length === 1 ? title : `${title} ${index + 1}`,
          san: row.san, showArrow: true,
        };
        const path = [root];
        let node = root;
        for (const step of lineSteps(turn.fen, row.san).slice(1)) {
          if (!node.children.has(step.token)) {
            node.children.set(step.token, {
              token: step.token, children: new Map(), notes: new Map(), lines: new Set(),
              line, ply: path.length,
            });
          }
          node = node.children.get(step.token);
          node.lines.add(line);
          path.push(node);
        }
        function annotate(ply, text, state) {
          const target = path[ply];
          if (!target) return;
          if (!target.notes.has(text)) target.notes.set(text, []);
          if (state) (target.markStates ||= new Map()).set(text, state);
          target.notes.get(text).push({ line, ply });
        }
        for (const event of row.events || []) {
          const side = event.side === "white" ? "白方" : "黑方";
          const effect = {
            check: "将军", mate: "将死",
            capture_gain: `吃${event.target}，本条变化净收益 ${event.gain}（4 回合无吃子启发式）`,
          }[event.kind];
          if (effect) annotate(event.ply, side + effect);
        }
        for (const [ply, marks] of Object.entries(ConceptTimeline.marks(row.concepts))) {
          for (const mark of marks) annotate(Number(ply), mark.label, mark.state);
        }
      });
    }

    const trace = el("details", "explanation-concept decode-tree");
    trace.open = true;
    trace.append(label("summary", "", "逐回合事件与概念"));
    const start = el("div", "decode-tree-root");
    start.append(label("strong", "", `第 ${turn.move_no} 回合 · 行棋前局面`));
    const reset = label("button", "btn sm", "查看起始局面");
    reset.type = "button";
    reset.onclick = () => {
      const first = root.children.values().next().value;
      if (first) openLines([first.line], 0);
    };
    start.append(reset);
    trace.append(start);

    const nodes = {root:{san:"起点",ply:0,parentId:null,children:[],isMainline:true}};
    const sources = new Map();
    function collect(parent, parentId) {
      let index=0;
      for(const node of parent.children.values()) {
        const id = parentId + "/" + index;
        nodes[parentId].children.push(id);
        nodes[id]={san:node.token,ply:node.ply,parentId,children:[],isMainline:index===0,
          conceptMarks:[...node.notes.keys()].filter(text=>selectedConcepts.has(text.replace(/（.*$/, ""))),
          markStates:node.markStates};
        sources.set(id,node);
        collect(node,id);index++;
      }
    }
    collect(root,"root");
    trace.append(VariationTree({nodes,currentNodeId:"root",onSelect(id){
      const node=sources.get(id);
      if(node)openLines([node.line],node.ply);
      else {const first=root.children.values().next().value;if(first)openLines([first.line],0);}
    }}));
    return trace;
  }

  function clampReviewDepth(value) {
    const level = Number.parseInt(value, 10);
    return Number.isFinite(level) ? Math.max(1, Math.min(40, level)) : 20;
  }

  function reviewSearchDepth(value) {
    const select = el("select", "btn sm");
    select.setAttribute("aria-label", "Stockfish 搜索深度");
    for (let level = 1; level <= 40; level++) {
      select.add(new Option(`深度 ${level}`, String(level)));
    }
    select.value = String(clampReviewDepth(value));
    return select;
  }

  function renderReviewResult(host, res, opts = {}) {
    const moves = res.moves || [];
    let savedPly = opts.startPly || 0;
    if (!moves.length) {
      host.appendChild(el("div", "empty", "这盘棋没有可回放的着法。"));
      return;
    }
    const playerIsWhite = res.player === "white";
    let analysisIsWhite=playerIsWhite;
    const orientation = playerIsWhite ? "white" : "black";
    const curve = res.eval_curve || [];
    const tps = res.turning_points || [];
    const tpByPly = {};
    tps.forEach((t, i) => { tpByPly[t.ply] = i; });

    // ---------- 左侧：棋盘 + 步进 + 曲线 + 着法列表 ----------
    const leftCol = el("div","rv-left");

    const boardCard = el("div", "card rv-board-card");
    const scoreBanner = label("div", "rv-score-banner", "局面评估 · 待分析");
    boardCard.append(scoreBanner);
    const topLine = el("div", "rv-eval-top");
    const posLabel = el("div", "muted");
    const evalBadge = el("span", "badge", "0.0");
    const tagBadge = el("span", "");
    topLine.append(posLabel, evalBadge, tagBadge);

    const boardHost = el("div");
    const steps = el("div", "rv-steps");
    const bFirst = Academy.button("first","第一步",null,true);
    const bPrev = Academy.button("prev","上一步",null,true);
    const posText = el("span", "pos", "0 / 0");
    const bNext = Academy.button("next","下一步",null,true);
    const bLast = Academy.button("last","最后一步",null,true);
    steps.append(bFirst, bPrev, posText, bNext, bLast);

    const movelist = el("div", "rv-moves");
    boardCard.append(topLine, boardHost, steps, movelist);

    // 曲线
    const chartCard = el("section", "rv-chart-panel");
    chartCard.append(label("h3","","评估走势"));
    const chart = el("div", "rv-chart");
    chartCard.appendChild(chart);

    leftCol.append(boardCard);

    const branchBar=el("div","board-tools");
    const searchDepth = reviewSearchDepth(opts.depth);
    searchDepth.onchange = () => {
      revision++;
      reply.disabled = false;
    };
    const reply=label("button","btn sm primary","引擎应手");
    const undo=label("button","btn sm","撤回变化一步");
    const back=label("button","btn sm","返回主线");
    const choose=el("select"); choose.setAttribute("aria-label","选择试走变化");
    const branchInfo=label("div","muted","");
    const exportFen = label("button", "btn sm", "导出 FEN");
    exportFen.type = "button";
    exportFen.onclick = () => {
      // Snapshot the displayed board, including any user-created variation.
      const fen = board.fen;
      const dialog = el("dialog", "card");
      dialog.style.cssText = "width:min(620px,calc(100% - 32px));max-height:85vh;overflow:auto";
      dialog.setAttribute("aria-label", "导出当前棋盘 FEN");
      const title = label("h3", "", "导出当前棋盘 FEN");
      const field = el("textarea", "pgn");
      field.value = fen;
      field.readOnly = true;
      field.style.minHeight = "85px";
      field.setAttribute("aria-label", "当前局面完整 FEN");
      const status = label("p", "muted", "包含行棋方、易位权、吃过路兵及回合计数。此处为打开时的局面快照。");
      status.setAttribute("aria-live", "polite");
      const tools = el("div", "board-tools");
      const copy = label("button", "btn sm primary", "复制 FEN");
      copy.onclick = async () => {
        try {
          await navigator.clipboard.writeText(fen);
          status.textContent = "FEN 已复制。";
        } catch {
          field.focus(); field.select();
          status.textContent = "自动复制不可用，已选中 FEN，请按 Ctrl+C 复制。";
        }
      };
      const download = label("button", "btn sm", "下载 .fen");
      download.onclick = () => {
        const url = URL.createObjectURL(new Blob([fen + "\n"], {type:"text/plain;charset=utf-8"}));
        const link = document.createElement("a");
        link.href = url; link.download = "chess-position.fen";
        dialog.append(link); link.click(); link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      };
      const close = label("button", "btn sm", "关闭");
      close.onclick = () => dialog.close();
      tools.append(copy, download, close);
      dialog.append(title, field, status, tools);
      dialog.addEventListener("close", () => { rvModalOpen = Math.max(0, rvModalOpen - 1); dialog.remove(); }, {once:true});
      document.body.append(dialog);
      dialog.showModal();
      rvModalOpen++;
    };
    const flipReview=label("button","btn sm","翻转棋盘");flipReview.onclick=()=>board.setOrientation(board.orientation==="white"?"black":"white");
    flipReview.prepend(Academy.icon("flip"));
    branchBar.append(reply,undo,back,exportFen,choose,flipReview);
    boardCard.insertBefore(branchBar,movelist);
    boardCard.insertBefore(branchInfo,movelist);
    const visualButton = label("button", "btn sm", "可视化当前概念");
    visualButton.hidden = true;
    const visualOutput = el("div", "concept-visualization");
    boardCard.append(visualButton, visualOutput);
    const roots=new Map();
    let restoredBranches=null;
    try{
      const saved=JSON.parse(sessionStorage.getItem('cc-review-branches-'+res.id)||'null');
      if(saved){restoredBranches=saved;const inflate=(row,parent=null)=>{const n={...row,parent,children:[]};n.children=(row.children||[]).map(c=>inflate(c,n));return n;};for(const [ply,row] of saved.roots)roots.set(ply,inflate(row));}
    }catch{}

    let branch=null, revision=0, activeRole=null, activeDecisionPly=null;
    let reviewLive=null;
    const board = new Board(boardHost, {
      fen: moves[0].fen,
      orientation,
      interactive: true,
      onMove(mv) { addBranch(mv); },
    });

    const liveControls=el('div','board-tools'), livePv=el('div','analysis-pv'), liveEval=el('div','review-live-eval');
    boardCard.append(liveControls,liveEval,livePv);
    reviewLive=LiveAnalysis({host:liveControls,onPending:()=>{livePv.replaceChildren();liveEval.textContent="待分析";liveEval.style.background="";delete liveEval.dataset.fen;},position:()=>({initial:moves[0].fen,history:[...moves.slice(0,cur).map(m=>m.uci),...chain(branch).map(n=>n.uci)]}),onResult:r=>{
      liveEval.dataset.fen=r.fen;
      liveEval.textContent=`白方 ${r.eval} · 深度 ${r.depth}`;
      liveEval.style.setProperty("--white-share",r.scores.win_chance_white+"%");
      evalBadge.textContent=fmtEval(r.cp*(analysisIsWhite?1:-1),r.mate==null?null:r.mate*(analysisIsWhite?1:-1));livePv.replaceChildren();
      board.setArrows(r.best_uci?[{from:r.best_uci.slice(0,2),to:r.best_uci.slice(2,4),color:'green'}]:[]);
      const initialFen=board.fen;
      (r.pv_san||[]).forEach((san,i)=>{const b=label('button','btn sm',san);b.onclick=()=>{const probe=new Chess(initialFen);for(const token of r.pv_san.slice(0,i+1)){const mv=probe.move(token);board.setFen(probe.fen());addBranch(mv);}};livePv.append(b);});
    }});
    const explore=label('button','btn sm','在公共棋盘探索当前节点');
    explore.onclick=()=>{const ctx=window.CoachBridge.snapshot();window.AnalysisBoard.open({type:'pgn',pgn:opts.pgn||res.source_pgn,exploration_history:[...moves.slice(0,cur).map(m=>m.uci),...chain(branch).map(n=>n.uci)],selected_ply:cur},board.orientation,{route:'#/review',review_id:res.id,ply:cur,label:'返回复盘',orientation:board.orientation,analysis_perspective:perspectiveFilter.value});};
    branchBar.append(explore);
    const spar=label('button','btn sm','从此局面对弈');spar.onclick=()=>location.hash='#/play?fen='+encodeURIComponent(board.fen);branchBar.append(spar);

    function chain(node) {
      const path=[];
      for(let n=node;n&&n.parent;n=n.parent)path.unshift(n);
      return path;
    }
    function root() {
      if(!roots.has(cur)) roots.set(cur,{fen:fenAt(cur),parent:null,children:[]});
      return roots.get(cur);
    }
    function updateBranch() {
      revision++;
      reviewLive?.changed();
      window.CoachBridge?.changed();
      reply.disabled=false;
      undo.disabled=!branch;
      back.disabled=!branch;
      const current=branch||root();
      const all=[];
      function visit(n) { for(const child of n.children){all.push(child);visit(child);} }
      visit(root());
      choose.replaceChildren(new Option("查看已试走的变化",""));
      all.forEach((n,i)=>choose.add(new Option(chain(n).map(x=>x.san).join(" "),String(i))));
      choose.value=branch ? String(all.indexOf(branch)) : "";
      choose.hidden=false;
      choose.onchange=()=>{if(choose.value!=="") showBranch(all[Number(choose.value)]);else renderPly(cur);};
      branchInfo.textContent=branch ? "变化 · "+chain(branch).map(n=>n.san).join(" ") : "可直接在棋盘试走，主线保持不变。";
    }
    function showBranch(node) {
      if(!node.parent){renderPly(cur);return;}
      branch=node;
      if (board._reviewEvidenceDispose) board._reviewEvidenceDispose();
      board.setMarks([]);
      board.setFen(node.fen);
      board.setLastMove(node.uci.slice(0,2),node.uci.slice(2,4));
      board.setArrows([]);
      posLabel.textContent="变化 · 从主线第 "+cur+" 半回合分叉";
      evalBadge.textContent="变化盘面";
      scoreBanner.textContent="变化盘面 · 未单独评估";
      tagBadge.textContent="";
      updateBranch();
      renderTurn();
    }
    function addBranch(mv) {
      const parent=branch||root(), uci=mv.from+mv.to+(mv.promotion||"");
      let node=parent.children.find(x=>x.uci===uci);
      if(!node){node={parent,uci,san:mv.san,fen:board.fen,children:[]};parent.children.push(node);}
      showBranch(node);
    }
    undo.onclick=()=>{if(branch)showBranch(branch.parent);};
    back.onclick=()=>renderPly(cur);
    reply.onclick=async()=>{
      const version=++revision;
      reply.disabled=true;
      try {
        const result=await apiPost("/api/analysis/position", {
          initial:moves[0].fen, history:moves.slice(0,cur).map(m=>m.uci).concat(chain(branch).map(m=>m.uci)),
          depth: Number(searchDepth.value)
        });
        if(version!==revision||!boardHost.isConnected)return;
        if(result.status!=="ok"||!result.uci){toast(result.terminal?"这条变化已经结束":"引擎暂不可用");return;}
        const u=result.uci;
        const mv=board.chess.move({from:u.slice(0,2),to:u.slice(2,4),promotion:u[4]});
        if(mv){addBranch(mv);branchInfo.textContent+=" · 引擎："+result.san;}
      }catch(e){if(version===revision)toast(e.message);}
      finally{if(version===revision)reply.disabled=false;}
    };

    // 把一条 SAN 变化灌进大棋盘的变化树，接着就能用现有按钮继续试走
    function playLineOnBoard(startPly, sans, step) {
      if (!sans || !sans.length) return;
      renderPly(startPly, { keepTp: true, noArrows: true });
      let selected = root();
      for (const [i, san] of sans.entries()) {
        let mv = null;
        try { mv = board.chess.move(san, { sloppy: true }); } catch (e) { mv = null; }
        if (!mv) break;
        addBranch(mv);
        if (i < step) selected = branch;
      }
      showBranch(selected);
      boardCard.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }

    // 初始局面（第 0 个半回合之前）
    function fenAt(ply) {
      if (ply <= 0) return moves[0].fen;
      const m = moves[ply - 1];
      try {
        const c = new Chess(m.fen);
        const from = m.uci.slice(0, 2), to = m.uci.slice(2, 4);
        const mv = c.move({ from, to, promotion: m.uci[4] || "q" });
        if (!mv) return m.fen;
        return c.fen();
      } catch (e) {
        return m.fen;
      }
    }

    let cur = 0;

    function renderPly(ply, opts2 = {}) {
      activeRole=null; activeDecisionPly=null;
      cur = Math.max(0, Math.min(moves.length, ply));
      branch=null;
      visualButton.hidden=true; visualOutput.replaceChildren();
      updateBranch();
      if (board._reviewEvidenceDispose) board._reviewEvidenceDispose();
      board.setMarks([]);
      board.setFen(fenAt(cur));

      if (cur > 0) {
        const m = moves[cur - 1];
        board.setLastMove(m.from, m.to);
      }
      board.setArrows([]);

      // 位置与评估
      const node = curve[cur];
      const m = cur > 0 ? moves[cur - 1] : null;
      if (m) {
        posLabel.innerHTML = `第 ${m.move_no} 回合 · ${m.side === "white" ? "白" : "黑"} · <b>${m.san}</b>`;
      } else {
        posLabel.innerHTML = `开局 · ${playerIsWhite ? "你执白" : "你执黑"}`;
      }
      const cp = node?.cp == null ? null : node.cp * (analysisIsWhite ? 1 : -1);
      const mate = node && node.mate != null ? node.mate * (analysisIsWhite ? 1 : -1) : null;
      evalBadge.textContent = cp === null ? "待分析" : fmtEval(cp, mate);
      const selectedMove = cur > 0 ? moves[cur - 1] : null;
      const sign=analysisIsWhite?1:-1;
      const pair=selectedMove?.cp_before!=null?fmtEval(selectedMove.cp_before*sign,selectedMove.mate_before==null?null:selectedMove.mate_before*sign)+" → "+fmtEval(selectedMove.cp_after*sign,selectedMove.mate_after==null?null:selectedMove.mate_after*sign):evalBadge.textContent;
      scoreBanner.replaceChildren(label("span", "", "局面评估 · " + (analysisIsWhite ? "白方" : "黑方") + "视角"), label("strong", "", pair));
      evalBadge.className = "badge " + (cp >= 60 ? "good" : cp <= -60 ? "bad" : "");

      const tag = m ? m.tag : null;
      const tagText = { blunder: "重大失误", mistake: "明显失误", inaccuracy: "不够精确", great: "好棋", best:"一选",good:"好棋",normal:"普通着" }[tag] || "";
      tagBadge.className = "tag " + (tag || "");
      tagBadge.textContent = tagText;

      // 如果是转折点，画两条箭头
      if (m && tpByPly[cur] != null && !opts2.noArrows) {
        const t = tps[tpByPly[cur]];
        const list = [{ from: t.from, to: t.to, color: "red" }];
        if (t.best && t.best.uci && !t.best_is_played) {
          list.push({ from: t.best.uci.slice(0, 2), to: t.best.uci.slice(2, 4), color: "green" });
        }
        board.setArrows(list);
      }

      posText.textContent = `${cur} / ${moves.length}`;
      opts.onPly?.(cur);
      bFirst.disabled = bPrev.disabled = cur === 0;
      bNext.disabled = bLast.disabled = cur === moves.length;

      // 着法列表高亮
      movelist.querySelectorAll(".mv").forEach((n) => {
        const selected=Number(n.dataset.ply)===cur;
        n.classList.toggle("on",selected);
        if(selected){
          n.setAttribute("aria-current","step");
          const y=n.offsetTop-movelist.scrollTop;
          if(y<0||y+n.offsetHeight>movelist.clientHeight)movelist.scrollTop=n.offsetTop-movelist.clientHeight/2;
        }else n.removeAttribute("aria-current");
      });

      // 更新右侧选中态
      if(cur>0&&tpByPly[cur]!=null&&visibleIndices().includes(tpByPly[cur]))selectTp(tpByPly[cur],false);
      else if (!opts2.keepTp) {
        document.querySelectorAll(".tp").forEach((n) => n.classList.remove("on"));
      }
      renderTurn();
      moveCursor();
      if (res.id && cur !== savedPly) {
        savedPly = cur;
        api("/api/review/saved/" + res.id + "/position", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ ply: cur }),
          keepalive: true,
        }).catch(() => toast("棋步位置保存失败"));
      }
    }

    bFirst.onclick = () => renderPly(0);
    bPrev.onclick = () => renderPly(cur - 1);
    bNext.onclick = () => renderPly(cur + 1);
    bLast.onclick = () => renderPly(moves.length);

    // 着法列表
    const rows = Math.ceil(moves.length / 2);
    for (let i = 0; i < rows; i++) {
      const no = el("div", "no", String(moves[i * 2].move_no));
      movelist.appendChild(no);
      for (let k = 0; k < 2; k++) {
        const m = moves[i * 2 + k];
        if (!m) { movelist.appendChild(el("div")); continue; }
        const cls = "mv" + (m.tag === "blunder" ? " bad" : m.tag === "mistake" || m.tag === "inaccuracy" ? " warn" : "");
        const span = el("button", cls, m.san);span.type="button";
        const quality={best:'★ 一选',good:'✓ 好棋',normal:'普通',inaccuracy:'?! 不精确',mistake:'? 失误',blunder:'?? 重大失误'}[m.classification];
        if(quality){span.append(label('small','move-quality '+m.classification,quality));span.title=quality+(m.win_chance_loss!=null?' · 胜率损失 '+m.win_chance_loss+'%':'');}
        span.dataset.ply = m.ply;
        span.onclick = () => renderPly(m.ply);
        movelist.appendChild(span);
      }
    }

    // ---------- 评估曲线 ----------
    function drawChart() {
      chart.innerHTML = "";
      if (!curve.length) return;
      const W = 1000, H = 200, MID = H / 2;
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      svg.setAttribute("preserveAspectRatio", "none");
      const peak = curve.reduce((m, p) => Math.max(m, Math.min(900, Math.abs(p.cp))), 120);
      const span = Math.max(180, peak * 1.15);
      const clamp = (cp) => Math.max(-span, Math.min(span, cp));
      const y = (cp) => MID - (clamp(cp) / span) * (MID - 8) * (analysisIsWhite ? 1 : -1);
      const x = (ply) => (curve.length === 1 ? 0 : (ply / (curve.length - 1)) * W);

      const mid = document.createElementNS("http://www.w3.org/2000/svg", "line");
      mid.setAttribute("x1", 0); mid.setAttribute("x2", W);
      mid.setAttribute("y1", MID); mid.setAttribute("y2", MID);
      mid.setAttribute("stroke", "var(--line-2)"); mid.setAttribute("stroke-width", "1");
      svg.appendChild(mid);

      let d = "";
      curve.forEach((p, i) => { if (p.cp != null) d += (i && curve[i-1].cp != null ? " L" : " M") + x(i) + " " + y(p.cp); });
      const area = document.createElementNS("http://www.w3.org/2000/svg", "path");
      area.setAttribute("d", d + ` L${W} ${MID} L0 ${MID} Z`);
      area.setAttribute("fill", "rgba(47,111,78,.10)");
      svg.appendChild(area);

      const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
      line.setAttribute("d", d);
      line.setAttribute("fill", "none");
      line.setAttribute("stroke", "var(--green)");
      line.setAttribute("stroke-width", "2");
      line.setAttribute("stroke-linejoin", "round");
      svg.appendChild(line);

      tps.forEach((t) => {
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", x(t.ply));
        c.setAttribute("cy", y((curve[t.ply] || {}).cp || 0));
        c.setAttribute("r", t.tag === "blunder" ? 6 : 4.5);
        c.setAttribute("fill", "var(--red)");
        c.setAttribute("stroke", "var(--card)");
        c.setAttribute("stroke-width", "1.5");
        svg.appendChild(c);
      });

      const cursor = document.createElementNS("http://www.w3.org/2000/svg", "line");
      cursor.setAttribute("id", "rvCursor");
      cursor.setAttribute("y1", 0); cursor.setAttribute("y2", H);
      cursor.setAttribute("stroke", "var(--ink)"); cursor.setAttribute("stroke-width", "1.5");
      cursor.setAttribute("stroke-dasharray", "4 3");
      cursor.setAttribute("x1", x(cur)); cursor.setAttribute("x2", x(cur));
      svg.appendChild(cursor);

      svg.onclick = (e) => {
        const r = svg.getBoundingClientRect();
        const ratio = (e.clientX - r.left) / r.width;
        const ply = Math.round(ratio * (curve.length - 1));
        renderPly(ply);
        moveCursor();
      };
      svg.setAttribute("role","img");
      svg.setAttribute("aria-label","评估曲线，点击定位或用棋谱左右方向键逐步查看");
      chart.appendChild(svg);
      chart.appendChild(el("div", "cap", `${analysisIsWhite ? "白" : "黑"}方视角 · 曲线向上表示该方更好`));
    }

    function moveCursor() {
      const svg = chart.querySelector("svg");
      if (!svg) return;
      const line = svg.querySelector("#rvCursor");
      if (!line) return;
      const x = curve.length === 1 ? 0 : (cur / (curve.length - 1)) * 1000;
      line.setAttribute("x1", x);
      line.setAttribute("x2", x);
    }

    // ---------- 右侧：概览 + 转折点 + 学习动作 ----------
    const s = res.stats || {};
    const rightCol = el("div", "rv-side");
    rightCol.style.minWidth = "0";
    const sum = el("div", "rv-sum");
    sum.innerHTML = `
      <div class="s"><b>${res.plies}</b><span>半回合</span></div>
      <div class="s"><b style="color:var(--red)">${s.blunders || 0}</b><span>重大失误</span></div>
      <div class="s"><b style="color:var(--amber)">${s.mistakes || 0}</b><span>明显失误</span></div>
      <div class="s"><b style="color:var(--ink-2)">${s.inaccuracies || 0}</b><span>不够精确</span></div>
      <div class="s"><b>${res.avg_loss == null ? "—" : res.avg_loss}</b><span>平均每步损失（厘兵）</span></div>
      <div class="s"><b>${res.engine && res.engine.used ? "引擎" : "规则"}</b><span>分析来源</span></div>`;
    rightCol.appendChild(sum);
    if (res.player_unknown) {
      const warning = el("div", "card");
      warning.append(label("p", "", "未能从用户名确定你执哪一方。为避免把对手的失误写入画像，本盘暂不写入个人证据。"),
        link("去设置添加平台用户名", "#/settings"),
        label("p", "muted", "也可以关闭这盘复盘，用「我执白/我执黑」重新导入。"));
      rightCol.appendChild(warning);
    }
    if (res.legacy_analysis) {
      const warning = el("div", "card");
      warning.append(label("p", "", "这是旧版分析结果，缺少新分类或完整 PV。需要更新时请重新导入这盘棋并显式分析。"));
      rightCol.appendChild(warning);
    }

    let activeTp = -1;
    let activeTab = 'explanation';
    const pendingExplanations = new Set();
    const turnCard = el("section", "card rv-turn-card");
    const turnHead = el("div", "rv-turn-head");
    const turnTitle = label("h2", "", "转折点分析");
    const turnSelect = el("select", "btn sm");
    turnSelect.setAttribute("aria-label", "选择转折点");
    tps.forEach((t, i) => turnSelect.add(new Option(`转折 ${i+1} · ${t.move_no}${t.side === "white" ? "." : "…"} ${t.san}`, String(i))));
    turnSelect.onchange = () => jumpTurn(Number(turnSelect.value));
    const perspectiveFilter = el("select", "btn sm");
    perspectiveFilter.setAttribute("aria-label", "按执子视角筛选转折点");
    perspectiveFilter.innerHTML = `<option value="all">双方转折点</option><option value="player">只看我方</option><option value="opponent">只看对手</option>`;
    let restoredReviewContext={};try{restoredReviewContext=JSON.parse(sessionStorage.getItem('cc-review-context')||'{}');}catch{}
    perspectiveFilter.value=restoredReviewContext.review_id===res.id?restoredReviewContext.analysis_perspective || 'player':res.player_unknown?'all':'player';
    analysisIsWhite=perspectiveFilter.value==="opponent"?!playerIsWhite:playerIsWhite;
    if(restoredReviewContext.review_id===res.id && restoredReviewContext.orientation)board.setOrientation(restoredReviewContext.orientation);
    perspectiveFilter.onchange = () => {analysisIsWhite=perspectiveFilter.value==="opponent"?!playerIsWhite:playerIsWhite;applyPerspectiveFilter();drawChart();renderPly(cur);};
    turnHead.append(turnTitle, turnSelect, perspectiveFilter);
    const turnMeta = el("div", "rv-turn-meta");
    const turnTabs = el("div", "rv-turn-tabs");
    turnTabs.setAttribute("role", "tablist");
    turnTabs.setAttribute("aria-label","转折点详情");
    turnTabs.addEventListener("keydown",e=>{
      if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
      const list=[...turnTabs.children];
      const i=e.key==="Home"?0:e.key==="End"?list.length-1:(list.indexOf(e.target)+(e.key==="ArrowRight"?1:-1)+list.length)%list.length;
      e.preventDefault();e.stopPropagation();list[i].focus();list[i].click();
    });
    const turnBody = el("div", "rv-turn-body");
    turnBody.id="review-turn-details";turnBody.setAttribute("role","tabpanel");
    const turnNav = el("div", "rv-turn-nav");
    const prevTurn = label("button", "btn sm", "↑ 上个转折点");
    const nextTurn = label("button", "btn sm", "下个转折点 ↓");
    prevTurn.onclick = () => jumpTurn(stepTurn(-1));
    nextTurn.onclick = () => jumpTurn(stepTurn(1));
    turnNav.append(prevTurn, nextTurn);
    for (const [id, text] of [["learning", "关联知识点"], ["explanation", "引擎分析"]]) {
      const button = label("button", "", text);
      button.type = "button";
      button.setAttribute("role", "tab");
      button.id="review-tab-"+id;button.setAttribute("aria-controls",turnBody.id);
      button.dataset.tab = id;
      button.onclick = () => { activeTab = id; renderTurn(); };
      turnTabs.append(button);
    }
    turnCard.append(turnHead, turnMeta, turnTabs, turnBody, turnNav);
    rightCol.append(turnCard);
    if (!tps.length) turnCard.replaceChildren(label("p", "muted", "这盘棋没有找到明显的转折点。"));

    const moveExplanations = new Map();
    const savedDecisions = new Map(),decisionReads=new Map();
    const decodeDialog = el("dialog", "card");
    decodeDialog.style.cssText = "width:min(760px,calc(100% - 32px));max-height:85vh;overflow:auto;";
    decodeDialog.setAttribute("aria-label", "转折点解说");
    const closeDecode = label("button", "btn sm", "关闭");
    closeDecode.type = "button";
    closeDecode.onclick = () => decodeDialog.close();
    const decodeHead = el("div", "board-tools");
    decodeHead.append(label("strong", "", "转折点解说"), closeDecode);
    const decodeStatus = el("p", "muted");
    decodeStatus.setAttribute("aria-live", "polite");
    const decodeResults = el("div");
    decodeDialog.append(decodeHead, decodeStatus, decodeResults);

    function renderMoveExplanation(panel, t, result) {
      if (result.standard && window.CoachPV) {
        const host = el("div"); panel.append(host);
        window.CoachPV.render(host, result.standard, result, async (line, ply, node) => {
          playLineOnBoard(t.ply - 1, line.san, ply);
          activeRole=line.role; activeDecisionPly=t.ply;
          if (node) {
            apiPost("/api/coach-v1/learning-events",{kind:"concept_view",source_key:crypto.randomUUID(),payload:{review_id:res.id,decision_ply:t.ply,node_id:node.id,name:node.name,fen:node.fen}}).catch(()=>{});
            const expected=board.fen;
            try {
              const data=await apiPost("/api/coach-v1/highlights",{fen:node.fen,name:node.name});
              if(board.fen===expected && boardHost.isConnected) {
                board.setMarks(data.squares);
                branchInfo.textContent += " · " + node.text + (data.status === "deferred" ? "（该概念暂无空间见证）" : "（静态见证，不代表因果证明）");
              }
            } catch(e) { toast(e.message); }
          }
        });
        return;
      }
      const selectedConcepts = new Set((result.motifs || []).map(m => m.text));
      function decorated(lines) {
        return lines.map(line => {
          const concepts = line.concepts || result.motifs || [];
          const rows = Object.values(result.round_events || {}).flat().filter(row => row.san.join(" ") === line.san.join(" "));
          return {...line, concepts, conceptMarks: confirmedConceptStartMarks(rows, concepts.map(c=>c.text))};
        });
      }

      function openLines(lines, startIndex = 1) {
        openVariationPlayer({
          title: "推荐着 vs 实战着",
          subtitle: `第 ${t.move_no} 回合${t.side === "white" ? "（白）" : "（黑）"} · 实战 ${t.san}`
            + ` · 推荐 ${t.best.san}`,
          fen: t.fen,
          orientation,
          lines: decorated(lines),
          modalHost: decodeDialog.open ? decodeDialog : undefined,
          onBoard: (sans, step) => {
            decodeDialog.close();
            if (t.onBoard) t.onBoard(sans, step);
            else playLineOnBoard(t.ply - 1, sans, step);
          },
          startIndex,
        });
      }

      function appendLine(parent, title, san, concept = null) {
        const row = el("p", "explanation-line");
        row.append(label("strong", "", title + " "));
        const line = { label: title, san, showArrow: true, ...(concept ? {concepts:[concept]} : {}) };
        lineSteps(t.fen, san).slice(1).forEach((step, i) => {
          const move = label("button", "btn sm", step.token);
          move.type = "button";
          move.onclick = () => openLines([line], i + 1);
          const marks = decorated([line])[0].conceptMarks[i + 1] || [];
          if (marks.length) ConceptTimeline.decorate(move, marks);
          row.append(move, " ");
        });
        parent.append(row);
      }

      if (result.cache) panel.append(label("p", "muted", result.cache.hit ? "已读取本地推理分支缓存" : "推理分支已保存到本地缓存"));
      if (result.coach && window.CoachAnalysis) {
        const coachHost = el("div");
        window.CoachAnalysis.renderCompact(coachHost, result.coach, {onEvidence:(evidence, ply) =>
          playLineOnBoard(t.ply - 1, evidence.san, ply), onConcept: (concept, target) => {
            const groups = Object.fromEntries(Object.entries(result.round_events || {}).map(([key, rows]) => [key, rows.filter(row => (row.concepts || []).some(c => c.text === concept.text)).map(row => ({...row, concepts:(row.concepts || []).filter(c => c.text === concept.text)}))]));
            target.replaceChildren(renderDecodeTree(t, groups, (lines, step) => {
              const line = lines[0]; if (!line) return;
              playLineOnBoard(t.ply - 1, line.san, step || 0);
              visualButton.hidden = false;
              visualButton.onclick = () => { visualOutput.replaceChildren(); renderConceptVisualization(visualOutput, board, board.fen, [concept]); };
            }, new Set([concept.text])));
          }});
        panel.append(coachHost);
        if (result.quality?.errors?.length) panel.append(label("p", "coach-warning", `有 ${result.quality.errors.length} 项规则未成功评估，相应结论标为未知。`));
        const legacy = el("details", "rv-advanced-explanation");
        legacy.append(label("summary", "muted", "更多解释与完整变化"));
        const legacyBody = el("div"); legacy.append(legacyBody); panel.append(legacy); panel = legacyBody;
      }
      if (result.same_move) panel.append(label("p", "", "候选着就是引擎推荐着，展示这一步的变化与概念。"));
      if (result.status !== "ok") {
        panel.append(label("p", "", {
          insufficient: "可比较的分支太少，暂时无法提取稳定的棋理。",
          no_match: "在已分析的分支中，没有找到能稳定区分两手棋的概念。",
          unavailable: "棋理解说暂不可用。",
        }[result.status] || "棋理解说暂不可用。"));
      }
      if (result.mate_outcome) {
        const text = {
          both_win: "引擎判断两步都有将杀；将杀速度仍可能不同。",
          both_lose: "引擎判断两步都会被将死；抵抗长度仍可能不同。",
          played_win: "实战着可以强制将死对方。",
          recommended_lose: "推荐着会被对方强制将死。",
        }[result.mate_outcome];
        panel.append(label("p", "", text));
        appendLine(panel, "推荐着主变化", result.positive_example);
        appendLine(panel, "实战着主变化", result.negative_example);
      }
      if (result.opponent_reply) {
        const reply = result.opponent_reply;
        const effect = reply.kind === "mate"
          ? "引擎判断我方最佳防守也会被将死。"
          : `沿双方的引擎主变化，对方吃掉我方的${reply.target}后仍净赚子力。`;
        const title = el("p");
        title.append(label("strong", "", "实战着允许对方做什么"), " · ", effect);
        panel.append(title);
        const line = reply.branches[0];
        const mateLabel = line.at(-1)?.endsWith("#") ? "最佳防守下的将杀" : "强制将杀的主变化节选";
        appendLine(panel, reply.forced ? mateLabel : "实战着主变化", line);
      }
      if (result.material_gain) {
        const gain = result.material_gain;
        panel.append(label("p", "", `沿双方的引擎主变化，推荐着能吃掉对方的${gain.target}并保住净收益。`));
        appendLine(panel, "推荐着得子", gain.branches[0]);
      }
      if (result.mate) {
        const mate = result.mate;
        const title = el("p");
        if (mate.forced) {
          title.append(label("strong", "", "强制将杀"), " · 引擎判断对方最佳防守也无法避免被将死。");
        } else {
          title.append("这么走的", label("strong", "", "意图"), "是将死对方。");
        }
        panel.append(title);
        if (!mate.forced) {
          panel.append(label("p", "", `推荐着 ${mate.branches.length}/${result.positive_count} 条采样分支走到将死，实战着 ${mate.played_hits}/${result.negative_count} 条。`));
        }
        if (mate.main.length) {
          const mateLabel = mate.main.at(-1).endsWith("#") ? "最佳防守下的将杀" : "强制将杀的主变化节选";
          appendLine(panel, mate.forced ? mateLabel
            : mate.main.at(-1).endsWith("#") ? "引擎主变化"
            : "引擎最佳防守（未发现强制将杀）", mate.main);
        }
        mate.branches.forEach((san, i) => {
          if (san.join(" ") !== mate.main.join(" ")) appendLine(panel, `将杀变化 ${i + 1}`, san);
        });
      }
      for (const motif of result.motifs || []) {
        const details = el("details", "explanation-concept");
        const summary = el("summary");
        const tier = motif.tier || "strict";
        if (tier === "mainline") summary.append(label("strong", "", "主变化说明"));
        else if (tier === "branch_gap") summary.append(label("strong", "", "部分分支中的意图"));
        else if (motif.main_supported) summary.append(label("strong", "", "跨分支支持 · 推荐主变化"));
        else summary.append(label("strong", "", "跨分支支持的意图"));
        summary.append(" · ");
        if (motif.maintained) {
          const maintain = label("strong", "", "起始已触发");
          maintain.style.color = "var(--ink)";
          summary.append(maintain, " ");
        }
        summary.append(motif.text);
        if (motif.description) summary.title = motif.description;
        summary.append(`（去重证据：推荐着 ${motif.positive_hits}/${motif.positive_total ?? result.positive_count} 组，实战着 ${motif.negative_hits}/${motif.negative_total ?? result.negative_count} 组）`);
        details.append(summary);
        details.append(label("p", "muted", `性质：${ConceptTimeline.nature[motif.nature] || "混合"}；逐半步记录，按区间验证。即时检测与本条变化支持均不代表完整战术证明。`));
        if (motif.related_names?.length) details.append(label("p", "muted", "相同证据下归并的相近概念：" + motif.related_names.map(name=>result.concept_names?.[name] || name).join("、")));
        if (motif.description) {
          const help = el("details", "concept-rule-help");
          help.append(label("summary", "muted", "判定说明"), label("p", "", motif.description));
          details.append(help);
        }
        if (tier === "mainline") details.append(label("p", "muted", "沿本次双方最佳应对主线，推荐着后确认出现该概念，实战着主线未确认出现；这不代表所有采样分支都支持。"));
        if (tier === "branch_gap") details.append(label("p", "muted", "推荐采样分支的确认命中数比实战至少多2条；这是部分分支中的意图，不代表多数分支或最佳应对主线都能实现。"));
        if (motif.negative_pending) details.append(label("p", "muted", `实战组还有 ${motif.negative_pending} 条分支待确认。`));
        motif.branches.forEach((san, i) => appendLine(details, `变化 ${i + 1}`, san, motif));
        panel.append(details);
      }
      if (result.concept_descriptions) {
        const help = el("details", "concept-rule-help");
        help.append(label("summary", "muted", "全部 30 个概念的判定说明"));
        for (const [name, description] of Object.entries(result.concept_descriptions)) {
          const item = el("details");
          const title = label("summary", "", result.concept_names?.[name] || name);
          title.title = description;
          item.append(title, label("p", "", description));
          help.append(item);
        }
        panel.append(help);
      }
      if (result.round_events) {
        const tree = renderDecodeTree(t, result.round_events, openLines, selectedConcepts);
        for (const note of tree.querySelectorAll('.decode-tree-note')) {
          if ([...selectedConcepts].some(text => note.textContent.startsWith(text))) {
            note.textContent = '◆ ' + note.textContent;
            note.style.borderLeftColor = 'var(--brass)';
            note.style.fontWeight = 'bold';
          }
        }
        panel.append(tree);
      }
      const lines = variationLines(t, result);
      if (!lines.length) return;
      const view = label("button", "btn sm", lines.length > 1 ? "对比两条变化" : "查看推荐着变化");
      view.onclick = () => openLines(lines);
      const tools = el("div", "board-tools");
      tools.append(view);
      panel.append(tools);
    }

    const decodeTools = el("div", "board-tools");
    decodeTools.append(searchDepth);
    rightCol.prepend(decodeTools);
    rightCol.append(decodeDialog);
    const previousDepthChange = searchDepth.onchange;
    searchDepth.onchange = () => {
      if (previousDepthChange) previousDepthChange();
      renderTurn();
    };

    function visibleIndices() {
      const mode = perspectiveFilter.value;
      return tps.map((t, i) => ({ t, i }))
        .filter(({ t }) => mode === "all" || (mode === "player" ? t.is_player : !t.is_player))
        .map(({ i }) => i);
    }

    function stepTurn(direction) {
      const visible = visibleIndices();
      const position = visible.indexOf(activeTp);
      if (position < 0) return visible[0] ?? -1;
      return visible[position + direction] ?? -1;
    }

    function applyPerspectiveFilter() {
      const visible = visibleIndices();
      turnSelect.replaceChildren();
      for (const i of visible) {
        const t = tps[i];
        turnSelect.add(new Option(`转折 ${i+1} · ${t.move_no}${t.side === "white" ? "." : "…"} ${t.san}`, String(i)));
      }
      host.querySelectorAll(".rv-moment").forEach(button => {
        button.hidden = !visible.includes(Number(button.dataset.turnIndex));
      });
      if(visible.includes(activeTp))return;
      if(visible.length){selectTp(visible[0],false);return;}
      activeTp=-1;
      turnTitle.textContent="当前视角没有转折点";
      turnSelect.disabled=prevTurn.disabled=nextTurn.disabled=true;
      turnMeta.replaceChildren();turnTabs.hidden=true;
      turnBody.replaceChildren(label("p","muted","可以切换执子视角，或直接在棋盘上试走。"));
    }

    function jumpTurn(i) {
      if (i < 0 || i >= tps.length) return;
      renderPly(tps[i].ply);
    }

    function selectTp(i,redraw=true) {
      if (!tps[i]) return;
      activeTp = i;
      host.querySelectorAll(".rv-moment").forEach(button => button.classList.toggle("on", Number(button.dataset.turnIndex) === i));
      if(redraw)renderTurn();
    }

    function renderTurn() {
      if (board._reviewEvidenceDispose) board._reviewEvidenceDispose();
      const t = tps[activeTp];
      if (!t) return;
      turnSelect.value = String(activeTp);
      turnTitle.textContent = `${t.move_no}${t.side === "white" ? "." : "…"} ${t.san} · ${t.title || "转折点"}`;
      turnTabs.hidden=false;turnSelect.disabled=false;
      prevTurn.disabled=stepTurn(-1)<0;
      nextTurn.disabled=stepTurn(1)<0;
      const tag = {blunder:"重大失误",mistake:"明显失误",inaccuracy:"不够精确",rule:"规则检测",best:"最佳",good:"好棋",normal:"正常",missed_opportunity:"错过机会"}[t.tag] || t.classification || "转折点";
      turnMeta.replaceChildren(label("span", "pill", tag), label("span", "pill " + (t.is_player ? "green" : ""), t.is_player ? "我方" : "对手"));
      if (t.win_chance_loss != null) turnMeta.append(label("span", "muted", `胜率损失 ${t.win_chance_loss.toFixed?.(1) ?? t.win_chance_loss}%`));
      if (t.eval_before != null && t.eval_after != null)
        turnMeta.append(label("span", "muted", `白方 ${t.eval_before} → ${t.eval_after}`));
      if (t.best?.san) turnMeta.append(label("span", "best-line", `更好：${t.best.san}`));
      if (branch || cur !== t.ply) turnMeta.append(label("p", "muted rv-turn-context", `当前棋盘${branch ? "正在试走变化" : "停在其他棋步"}；本卡片分析第 ${t.move_no} 回合 ${t.san}。`));
      for (const button of turnTabs.children) {
        const selected = button.dataset.tab === activeTab;
        button.classList.toggle("on", selected);
        button.setAttribute("aria-selected", String(selected));
        button.tabIndex=selected?0:-1;
        if(selected)turnBody.setAttribute("aria-labelledby",button.id);
      }
      turnBody.replaceChildren();
      const selectedDepth = Number(searchDepth.value);
      const cacheKey = `${selectedDepth}:${t.ply}`;
      const pvRow = el("div", "board-tools");
      if (t.played_pv_san?.length || t.recommended_pv_san?.length) {
        const actual = label("button", "btn sm", "实战着最佳应对（假设）");
        actual.type = "button";
        actual.onclick = () => openVariationPlayer({
          title: "实战着 → 引擎推演", subtitle: "首手为实战着，之后为预计算引擎 PV；原始实战棋谱单独保留",
          fen: t.fen, orientation,
          lines: [{ label: "实战着最佳应对（假设）", san: t.played_pv_san || [] }],
        });
        const hypothetical = label("button", "btn sm", "推荐最佳应对（假设）");
        hypothetical.type = "button";
        hypothetical.disabled = !(t.recommended_pv_san?.length);
        hypothetical.onclick = () => openVariationPlayer({
          title: "推荐最佳应对", subtitle: "推荐着之后的引擎最佳应对，属于假设变化",
          fen: t.fen, orientation,
          lines: [{ label: "推荐最佳应对（假设）", san: t.recommended_pv_san || [] }],
        });
        pvRow.append(actual, hypothetical);
        turnBody.append(pvRow);
      }
      if (activeTab === "explanation") {
        const tools = el("div", "board-tools");
        const decode = label("button", "btn sm primary", pendingExplanations.has(cacheKey) ? "Decode 分析中…" : "Decode 这个转折点");
        decode.disabled = pendingExplanations.has(cacheKey) || !t.best?.uci;
        tools.append(decode);
        if (t.best?.san) {
          const view = label("button", "btn sm", "查看完整变化");
          view.onclick = () => openVariationPlayer({title: `更优走法 ${t.best.san}`, subtitle: `第 ${t.move_no} 回合 · 实战 ${t.san}`, fen:t.fen, orientation,
            lines:variationLines(t), onBoard:(sans, step)=>playLineOnBoard(t.ply - 1, sans, step)});
          tools.append(view);
        }
        const tryMove = label("button", "btn sm", "自己试走");
        tryMove.onclick = () => { renderPly(t.ply - 1, {keepTp:true, noArrows:true}); boardCard.scrollIntoView({block:"nearest", behavior:"smooth"}); };
        tools.append(tryMove);
        turnBody.append(tools);
        const result = moveExplanations.get(cacheKey);
        if (result) renderMoveExplanation(turnBody, t, result);
        else {
          if(t.decode) savedDecisions.set(t.ply,t.decode);
          if(savedDecisions.has(t.ply)) renderMoveExplanation(turnBody,t,{standard:savedDecisions.get(t.ply),source:"saved_review"});
          else if(res.id) {
            const target=el("div");turnBody.append(target);
            target.textContent="正在读取已保存的两条变化…";
            if(!decisionReads.has(t.ply)){
              const read=api("/api/coach-v1/reviews/"+res.id+"/decisions/"+t.ply+"?cached_only=true")
                .finally(()=>decisionReads.delete(t.ply));
              decisionReads.set(t.ply,read);
            }
            decisionReads.get(t.ply).then(standard=>{
              if(standard.status==="not_decoded"){if(target.isConnected)target.textContent="尚未执行概念分析，点击 Decode 后计算。";return;}
              savedDecisions.set(t.ply,standard);
              if(target.isConnected)renderMoveExplanation(target,t,{standard,source:"saved_review"});
            }).catch(e=>{if(target.isConnected)target.textContent=e.message;});
          }
          turnBody.append(label("p", "muted rv-decode-hint", pendingExplanations.has(cacheKey) ? "正在分析这个转折点，可以切换查看其他转折点。" : "Decode 可补充逐节点概念证据；未重新分析的旧PV可能被截断。"));
        }
        decode.onclick = async () => {
          if (pendingExplanations.has(cacheKey)) return;
          pendingExplanations.add(cacheKey);
          renderTurn();
          let error = null;
          try {
            const result = await apiPost("/api/analysis/explain-move", {
              fen:t.fen, recommended:t.best.uci, played:t.uci,
              initial:moves[0].fen, history:moves.slice(0,t.ply - 1).map(m=>m.uci), depth:selectedDepth,
              review_id:res.id || null, ply:t.ply,
            });
            if (result.status === "unavailable") error = "棋理解说暂不可用，请重试。";
            else moveExplanations.set(cacheKey,result);
          } catch (e) { error = e.message || "分析失败，请重试。"; }
          finally {
            pendingExplanations.delete(cacheKey);
            if (turnCard.isConnected && tps[activeTp] === t && Number(searchDepth.value) === selectedDepth) {
              renderTurn();
              if (error && activeTab === "explanation") turnBody.append(label("p", "muted", error));
            }
          }
        };
      } else if (activeTab === "features") {
        const result = moveExplanations.get(cacheKey);
        const concepts = result?.motifs || [];
        if (!concepts.length) turnBody.append(label("p", "muted", "请先 Decode 这个转折点；这里仅展示最终解析中实际出现的概念。"));
        else {
          for (const concept of concepts) {
            const show = label("button", "btn sm", "可视化：" + concept.text);
            show.onclick = () => {
              const rows = Object.values(result.round_events || {}).flat();
              const row = rows.find(row => (row.concepts || []).some(c => c.text === concept.text && (c.plies?.length)));
              const evidence = row?.concepts.find(c=>c.text===concept.text);
              if (!row || !evidence) { toast("没有该概念为 true 的局面证据。"); return; }
              const step = evidence.plies?.[0] ?? 0;
              playLineOnBoard(t.ply - 1, row.san, step);
              const target = el("div", "concept-visualization");
              turnBody.append(target);
              renderConceptVisualization(target, board, board.fen, [concept]);
            };
            turnBody.append(show);
          }
        }
      } else {
        turnBody.append(knowledgePanel);
        if (t.kp_name) turnBody.append(label("h3", "", t.kp_name));
        const matches = t.similar_puzzles || [];
        turnBody.append(label("p", "muted", matches.length ? `高度相似题：${matches.length} 道` : "暂未找到足够相似的题"));
        for (const p of matches) {
          const practice = label("button", "btn sm", "练习 #" + p.id);
          practice.onclick = () => openPuzzleModal(p);
          turnBody.append(practice);
        }
        const learn = label("button", "btn sm", "围绕这步学习");
        learn.onclick = () => { state.learningReview = {...t, reviewId:res.id}; location.hash = "#/learning"; };
        turnBody.append(learn);
      }
    }

    // 学习动作（知识点 → 题目）
    const knowledgePanel = el("div", "rv-knowledge-panel");
    const focus = res.focus || {};
    if (focus.review || focus.new) {
      const head = el("div");
      head.innerHTML = `<h2 style="margin:14px 0 10px">从这盘棋练什么</h2>`;
      knowledgePanel.appendChild(head);
      const actions = el("div");
      actions.style.cssText = "display:grid;grid-template-columns:1fr;gap:14px";
      const mk = (f, kind) => {
        if (!f) return el("div");
        const c = el("div", "focus-card" + (kind === "new" ? " new" : ""));
        const kp = f.kp || { name: f.title, summary: "" };
        c.innerHTML = `<div class="eyebrow">${kind === "new" ? "新知识点" : "复习"}</div>
          <div class="focus-kp">${kp.name}</div>
          <div class="focus-why">${state.boot.tutorials_published ? kp.summary || "" : ""}</div>
          <div class="muted" style="margin-bottom:10px">${f.count ? "本局已核验的关联失误 "+f.count+" 次" : "拓展学习 · 与本局失误无关"}</div>`;
        const list = el("div", "quiz-list");
        const pz = (f.puzzles && f.puzzles.review && f.puzzles.review.length ? f.puzzles.review : (f.puzzles && f.puzzles.new) || []);
        pz.slice(0, 2).forEach((p) => {
          const it = el("div", "quiz-item");
          it.innerHTML = `<div class="idx">题</div><div class="meta"><b>难度 ${p.rating}</b>
            ${p.themes.slice(0, 2).map(themeCN).join(" · ")}</div><button class="btn sm">做</button>`;
          it.querySelector("button").onclick = () => openPuzzleModal(p);
          list.appendChild(it);
        });
        if (!pz.length) list.appendChild(el("div", "muted", "这个知识点下暂时没有匹配难度的题。"));
        c.appendChild(list);
        const lessonId = lessonForKp(kp.id || f.kp_id);
        if (lessonId) c.appendChild(link("看这一课", "#/lesson/" + lessonId));
        return c;
      };
      actions.append(mk(focus.review, "review"), mk(focus.new, "new"));
      knowledgePanel.appendChild(actions);
    }

    // 规则检测的完整列表（保留可查）
    if (res.findings && res.findings.length) {
      const det = el("details");
      det.style.cssText = "margin-top:16px;font-size:13px";
      det.innerHTML = `<summary class="muted" style="cursor:pointer">规则检测明细（${res.findings.length} 条）</summary>`;
      const box = el("div");
      box.style.cssText = "margin-top:10px;display:grid;gap:8px";
      res.findings.slice(0, 20).forEach((f) => {
        const row = el("div", "finding");
        row.style.cursor = "default";
        row.innerHTML = `<div class="sev ${SEV_CLASS(f.severity)}"></div>
          <div class="fbody">
            <div class="ftitle">${f.title} <span class="muted" style="font-weight:400">第 ${f.move_no} 回合 ${f.san}</span></div>
            <div class="fdetail">${f.detail}</div>
            <div class="fmeta"><span class="pill">${f.level}</span><span class="pill blue">${f.kp_name}</span></div>
          </div>`;
        box.appendChild(row);
      });
      det.appendChild(box);
      rightCol.appendChild(det);
    }

    const navigation = el("aside", "rv-workbench-nav");
    const header=(field,fallback)=>res.headers?.[field]&&res.headers[field]!=="?"?res.headers[field]:fallback;
    navigation.append(label("div","eyebrow","ANALYSIS / REVIEW"),label("h2","",header("Event","棋局复盘")),
      label("p","muted",[header("White","白方"),header("Black","黑方")].join(" · ")),label("h3","","关键学习局面"));
    const summaryDetails = el("details", "rv-summary-details"); summaryDetails.append(label("summary", "muted", "本盘统计"), sum); navigation.append(summaryDetails);
    tps.forEach((t, i) => { const button = label("button", "rv-moment", `${t.move_no}${t.side === "white" ? "." : "…"} ${t.san} · ${t.title || "转折点"}`); button.dataset.turnIndex = i; button.onclick = () => jumpTurn(i); navigation.append(button); });
    if (!tps.length) navigation.append(label("p", "muted", "未发现明显转折点"));
    const movePanel = el("section", "card rv-workbench-moves"); movePanel.append(label("h3", "", "实战棋谱"), movelist); rightCol.prepend(movePanel);
    boardCard.append(decodeTools);
    host.classList.add("rv-workbench");
    const reviewPage = host.closest("main"); if (reviewPage) reviewPage.classList.add("review-workbench-page");
    host.parentElement?.classList.add("rv-results-container");
    host.append(navigation, leftCol, rightCol);
    rightCol.prepend(chartCard);
    rightCol.prepend(window.AcademyReviewDecisions.create(res,ply=>renderPly(ply,{noArrows:true})));

    applyPerspectiveFilter();
    drawChart();
    const startPly = Number.isFinite(opts.startPly)
      ? Math.max(0, Math.min(moves.length, Math.round(opts.startPly)))
      : 0;
    renderPly(startPly, startPly ? {} : { noArrows: true });
    if(restoredBranches && restoredBranches.cur===startPly){let n=roots.get(cur);for(const uci of restoredBranches.path||[])n=n?.children.find(c=>c.uci===uci);if(n?.parent)showBranch(n);}
    function rememberReviewBranches(){
      const flatten=n=>({fen:n.fen,uci:n.uci,san:n.san,children:n.children.map(flatten)});
      sessionStorage.setItem('cc-review-branches-'+res.id,JSON.stringify({cur,path:chain(branch).map(n=>n.uci),roots:[...roots].map(([ply,r])=>[ply,flatten(r)])}));
    }
    window.CoachBridge?.attach({
      context: () => (rememberReviewBranches(),{review_id:res.id || null, ply:cur, initial:moves[0].fen,
        history:moves.slice(0,cur).map(m=>m.uci).concat(chain(branch).map(m=>m.uci)),
        fen:board.fen, source_pgn:opts.pgn||res.source_pgn,orientation:board.orientation, line_role:activeRole, decision_ply:activeDecisionPly}),
      apply(command) {
        if (!boardHost.isConnected) throw Error("复盘页面已关闭");
        if (command.action === "jump_ply") {
          if (!Number.isInteger(command.ply) || command.ply < 0 || command.ply > moves.length) throw Error("棋步超出范围");
          renderPly(command.ply);
        } else {
          const line=command.line;
          if (!line || !Number.isInteger(command.decision_ply) || command.decision_ply<1 || command.decision_ply>moves.length || !Number.isInteger(command.ply) || command.ply<0 || command.ply>line.san.length) throw Error("变化参数非法");
          playLineOnBoard(command.decision_ply-1,line.san,command.ply);
          activeRole=command.role;activeDecisionPly=command.decision_ply;
          if(command.action === "highlight_concept") board.setMarks((command.squares || []).filter(s=>/^[a-h][1-8]$/.test(s)));
        }
      }
    });
    if (visibleIndices().length && activeTp < 0) selectTp(visibleIndices()[0]);

    // 键盘左右翻步（切到别的页面后自动解绑）
    window.__reviewKeys?.();
    const onKey = (e) => {
      if (!document.body.contains(host)) {
        document.removeEventListener("keydown", onKey);
        return;
      }
      if (e.defaultPrevented || e.isComposing || e.target.closest?.(".coach-sidebar") ||
          rvModalOpen || decodeDialog.open || document.querySelector("dialog[open]")) return;
      const t = e.target;
      if (t && (t.tagName === "TEXTAREA" || t.tagName === "INPUT" || t.tagName === "SELECT")) return;
      if (e.key === "ArrowLeft") { e.preventDefault(); renderPly(cur - 1); }
      if (e.key === "ArrowRight") { e.preventDefault(); renderPly(cur + 1); }
    };
    document.addEventListener("keydown", onKey);
    // Keep the square in sight while reading a long explanation. Even a tall
    // desk can move upwards enough to expose every engine control.
    const deskSize=new ResizeObserver(([entry])=>{
      leftCol.style.setProperty("--desk-height",Math.ceil(entry.contentRect.height)+"px");
    });
    deskSize.observe(leftCol);
    window.__reviewKeys=()=>{deskSize.disconnect();document.removeEventListener("keydown",onKey);};
  }

  function lessonForKp(kpId) {
    const levels = state.boot.levels;
    for (const lv of levels) {
      for (const l of lv.lessons) {
        if ((l.kps || []).includes(kpId)) return l.id;
      }
    }
    return null;
  }

  // ------------------------------------------------------------------
  // 启动
  // ------------------------------------------------------------------
  window.addEventListener("hashchange", route);
  $("#brand").onclick = () => (location.hash = "#/home");

  (async function start() {
    app.innerHTML = `<div class="ui-loading" role="status"><span class="spin" style="display:inline-block;vertical-align:-2px"></span> 正在加载题库…</div>`;
    try {
      await boot();
      if (!location.hash) history.replaceState(null, "", "#/home");
      await route();
    } catch (e) {
      presentFailure(app, e, start, "棋院暂时无法连接");
    }
  })();
})();
