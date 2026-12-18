"""Bundle the project's own Board, embedded SVG set, player and JSON into one offline HTML."""
from course import *
import base64,html,shutil
OUT=ROOT/'out'
def read(p):
    return p.read_text(encoding='utf8')
def safe_json(o):
    return json.dumps(o,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
def inline(text):
    assert '</script' not in text.lower()
    return '<script>\n'+text+'\n</script>'
def build():
    ui=JSONFILE.parent
    d=load()
    # chess.js retains the upstream copyright, redistribution terms and disclaimer verbatim.
    chessjs=read(REPO/'web/vendor/chess.min.js')
    assert 'Jeff Hlywa' in chessjs and 'Redistribution and use' in chessjs
    scripts=[chessjs,read(REPO/'web/js/board.js'),read(ui/'player.js')]
    assert 'typeof this.pieceBase === "function"' in scripts[1]
    sizes={p.stem:'data:image/svg+xml;base64,'+base64.b64encode(p.read_bytes()).decode('ascii') for p in sorted((ui/'pieces').glob('*.svg'))}
    assert set(sizes)=={s+t for s in 'wb' for t in 'KQRBNP'}
    page='''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; connect-src 'none'">
<title>'''+html.escape(d['title'])+'''</title>
<link rel="icon" href="'''+sizes['bN']+'''">
<style>
html{background:#f1ede4;color:#103836;}
body{margin:0 auto;max-width:1120px;padding:clamp(18px,5vh,65px) clamp(14px,4vw,66px);}
#app{margin:auto;}
'''+read(ui/'player.css')+'''
</style>
</head>
<body>
<main id="app"><noscript>请使用开启了 JavaScript 的浏览器查看互动棋谱。</noscript></main>
<script type="application/json" id="fg-data">'''+safe_json(d)+'''</script>
<script type="application/json" id="fg-art">'''+safe_json(sizes)+'''</script>
'''+ '\n'.join(inline(text) for text in scripts) + '\n'+inline('''(function(){
 const data=JSON.parse(document.getElementById("fg-data").textContent);
 const art=JSON.parse(document.getElementById("fg-art").textContent);
 FirstGame.mount(document.getElementById("app"),{data,pieces:id=>art[id]});
})();''')+'''
</body>
</html>
'''
    p=OUT/'first-game.html'
    p.write_text(page,encoding='utf8',newline='\n')
    shutil.copyfile(JSONFILE,OUT/JSONFILE.name)
    match=re.search(r'id="fg-data">(.+?)</script>',read(p),re.S)
    assert json.loads(match.group(1))==d
    print(p,p.stat().st_size,'bytes')
if __name__=='__main__':build()

