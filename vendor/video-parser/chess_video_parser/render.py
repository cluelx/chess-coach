"""One final viewer; FEN boards render in-browser, never as per-node files."""
import json
from .artifacts import read

STYLE='''body{font:16px system-ui;margin:0;background:#f3f5f8;color:#182334}header{background:#173147;color:white;padding:20px}header a{color:white}main{display:grid;grid-template-columns:260px 1fr;gap:20px;padding:20px}aside,section{padding:16px;background:white;border-radius:10px}aside{max-height:85vh;overflow:auto}button,select{font:inherit;padding:8px;margin:3px;cursor:pointer}aside button{display:block;width:100%;text-align:left}.pictures{display:flex;flex-wrap:wrap;gap:24px}.board{display:grid;grid-template-columns:repeat(8,1fr);width:min(440px,80vw);aspect-ratio:1;border:1px solid #567}.square{display:flex;justify-content:center;align-items:center;font:clamp(20px,4vw,44px) 'Segoe UI Symbol',serif}.light{background:#eee4cd}.dark{background:#8aa17b}img{max-width:min(440px,80vw)}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef2f5;padding:12px}details{margin:12px 0}#warning{padding:12px;background:#fff1ce}.active{background:#d9e9f4}@media(max-width:850px){main{grid-template-columns:1fr}aside{max-height:220px}}'''

VIEW='''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>视频棋谱回放与审计</title><style>STYLE</style>
<header><h1>视频棋谱回放与审计</h1><p id="stats"></p><a href="all.pgn" download>下载 PGN</a>　<a href="graph.json">状态图 JSON</a>　<a href="audit.html">审计页</a>　<a href="review.html">回放页</a></header>
<main><aside><label>树 <select id="filter"><option value="all">全部</option><option value="main">主要棋谱（超过3节点）</option><option value="pending">短树（1—3节点）</option></select></label><div id="list"></div></aside><section><h2 id="title"></h2><p id="warning">棋盘按 FEN 绘制，不代表原始视频证据。条件连接与最多三个半回合的推断路径仍待人工审核；歧义或超时保留独立树。</p><div class="pictures"><div><p>棋谱节点（根据 FEN 绘制）</p><div class="board" id="board"></div></div><div><p id="source-label">原始视频截图</p><img id="source" hidden><p id="missing"></p></div></div><p id="meta"></p><label>同节点观察 <select id="occurrence"></select></label><div><button id="prev">← 父节点</button><button id="next">下一步 →</button><button id="play">自动播放</button></div><h3>后续分支</h3><div id="children"></div><h3>当前路径</h3><div id="path"></div><pre id="fen"></pre><details open><summary>当前来源与纠错依据</summary><pre id="evidence"></pre></details><details><summary>全部连接与搜索记录</summary><pre id="graph-evidence"></pre></details><details><summary>缺口候选（尚未自动审批）</summary><pre id="gaps"></pre></details><details><summary>全部观察纠错记录</summary><pre id="corrections"></pre></details></section></main>
<script>const data=DATA;const $=id=>document.getElementById(id);let current=null,timer=null;
const nodes=data.graph.nodes,active=nodes.filter(n=>n.active!==false),roots=active.filter(n=>n.parent===null),kids=id=>active.filter(n=>n.parent===id),group=id=>data.groups.find(g=>g.id===id),fmt=t=>Number.isFinite(t)?`${Math.floor(t/60)}:${(t%60).toFixed(2).padStart(5,'0')}`:'未知';
const symbols={K:'♔',Q:'♕',R:'♖',B:'♗',N:'♘',P:'♙',k:'♚',q:'♛',r:'♜',b:'♝',n:'♞',p:'♟'};
function board(fen){$('board').replaceChildren();let row=0;for(const rank of fen.split(' ')[0].split('/')){let col=0;for(const p of rank){for(const piece of (/\\d/.test(p)?Array(Number(p)).fill(''): [p])){const el=document.createElement('div');el.className='square '+((row+col)%2?'dark':'light');el.textContent=symbols[piece]||'';$('board').append(el);col++}}row++}}
function button(text,fn,on=false){const b=document.createElement('button');b.textContent=text;b.onclick=fn;b.className=on?'active':'';return b}
function stop(){if(timer)clearInterval(timer);timer=null;$('play').textContent='自动播放'}
function go(id){stop();current=id;render()}
function picture(){const n=nodes[current],s=n.sources[Number($('occurrence').value)||0],g=group(s.group),o=g?.observations[s.step],original=o?.observation_id&&data.observations.find(r=>r.id===o.observation_id),inferred=s.image_kind==='inferred_board'||o?.image_kind==='inferred_board';$('source').hidden=true;$('source').removeAttribute('src');$('missing').textContent=inferred?'推断中间局面，没有对应的逐帧视觉确认。':data.keep_images==='none'?'未保留原始截图。可从原视频按观察记录重新提取。':original?'':'该节点没有对应原始截图。';if(original&&data.keep_images==='all'&&!inferred){$('source').src='../'+original.image;$('source').hidden=false;$('source').onerror=()=>{$('source').hidden=true;$('missing').textContent='截图不可用；请检查文件或从原视频重新提取。'}}$('meta').textContent=(s.time_status==='unknown_within_interval'?'推断时间范围 '+s.time_interval_s.map(fmt).join('—'):'视频 '+fmt(s.time_s))+` ｜ 定位片段 ${s.segment} ｜ 来源片段 ${s.group??'推断'} ｜ ${n.sources.length} 次观察`;$('evidence').textContent=JSON.stringify({source:s,observation:o,correction:original?data.corrections.decisions.find(d=>d.observation_id===original.id):null,bridge:n.bridge_assumption},null,2)}
function san(n){return n.san||n.move_uci||'起点'}
function render(){const n=nodes[current];$('title').textContent=`树 #${n.tree} · 节点 #${n.id} · ${san(n)}`;board(n.fen);$('fen').textContent=n.fen+'\\n状态：'+n.state_status;$('list').replaceChildren();for(const r of roots){const size=active.filter(n=>n.tree===r.tree).length;if($('filter').value==='main'&&size<=3||$('filter').value==='pending'&&size>3)continue;$('list').append(button(`树 #${r.tree} · ${fmt(r.sources[0]?.time_s)} · ${size} 节点`,()=>go(r.id),r.tree===n.tree))}$('occurrence').replaceChildren();n.sources.forEach((s,i)=>{const op=document.createElement('option');op.value=i;op.textContent=`${fmt(s.time_s)} · 片段 ${s.group??'推断'}`;$('occurrence').append(op)});picture();$('children').replaceChildren();const children=kids(n.id);for(const c of children)$('children').append(button(`${san(c)} · 节点 ${c.id}`,()=>go(c.id)));$('prev').disabled=n.parent===null;$('next').disabled=children.length!==1;$('path').replaceChildren();let path=[],p=n;while(p){path.unshift(p);p=p.parent===null?null:nodes[p.parent]}for(const p of path)$('path').append(button(san(p),()=>go(p.id),p.id===n.id))}
$('stats').textContent=`${data.graph.summary.trees} 棵树 ｜ ${active.length} 个有效节点 ｜ ${data.graph.summary.branch_nodes} 个分支节点 ｜ 图片策略 ${data.keep_images}`;
$('occurrence').onchange=picture;$('filter').onchange=()=>{if(current!==null)render()};$('prev').onclick=()=>go(nodes[current].parent);$('next').onclick=()=>{if(kids(current).length===1)go(kids(current)[0].id)};$('play').onclick=()=>{if(timer){stop();return}if(kids(current).length!==1)return;$('play').textContent='暂停';timer=setInterval(()=>{const c=kids(current);if(c.length!==1){stop();return}current=c[0].id;render();if(kids(current).length!==1)stop()},800)};
$('graph-evidence').textContent=JSON.stringify(Object.fromEntries(Object.entries(data.graph).filter(([k])=>!['nodes','summary'].includes(k))),null,2);$('gaps').textContent=JSON.stringify(data.gaps,null,2);$('corrections').textContent=JSON.stringify(data.corrections,null,2);if(roots.length)go(roots[0].id);else $('title').textContent='没有可回放的有效棋谱节点';
</script></html>'''

def render(out,source,keep_images):
    graph=read(out/'result/graph.json')
    # SAN is display metadata; preserve the algorithm graph unchanged on disk.
    import chess
    for n in graph['nodes']:
        if n['parent'] is not None:
            parent=chess.Board(graph['nodes'][n['parent']]['fen'])
            n['san']=parent.san(chess.Move.from_uci(n['move_uci']))
    data={'graph':graph,'groups':source['groups'],'observations':read(out/'observations/index.json')['observations'],
          'corrections':read(out/'intermediate/corrections.json'),'gaps':read(out/'intermediate/gap-candidates.json'),
          'keep_images':keep_images}
    if keep_images=='all':
        for row in data['observations']:
            if not (out/row['image']).is_file():raise RuntimeError(f"Missing image {row['id']}")
    html=VIEW.replace('STYLE',STYLE).replace('DATA',json.dumps(data,ensure_ascii=False).replace('</','<\\/'))
    (out/'result/review.html').write_text(html,encoding='utf8')
    (out/'result/audit.html').write_text('<!doctype html><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0;url=review.html#evidence">'
        '<a href="review.html#evidence">打开统一回放与审计页</a>',encoding='utf8')
