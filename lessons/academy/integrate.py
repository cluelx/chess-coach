"""Idempotent anchors: refuse ambiguous targets; preserve full working copies, WIP and line endings."""
from pathlib import Path
import re
R=Path(__file__).resolve().parents[2]
def replace(p,a,b):
    p=R/p; raw=p.read_bytes();n=b'\r\n' if b'\r\n' in raw else b'\n';s=raw.replace(b'\r\n',b'\n').decode('utf8')
    if b in s:return
    if s.count(a)!=1:raise RuntimeError((p,a,s.count(a)))
    p.write_bytes(s.replace(a,b).encode().replace(b'\n',n))
def run():
    a='<script src="/static/first-game/player.js?v=1"></script>'
    replace('web/index.html',a,a+'\n<script src="/static/field-guide/player.js?v=1"></script>')
    a='<link rel="stylesheet" href="/static/first-game/player.css?v=1" />'
    replace('web/index.html',a,a+'\n<link rel="stylesheet" href="/static/field-guide/style.css?v=1" />')
    a='[/^#\\/first-game$/, () => window.FirstGame.mount(app)],'
    replace('web/js/app.js',a,a+'\n    [/^#\\/academy-courses(?:\\/([a-z0-9-]+))?$/, id => window.FieldGuide.mount(app,id)],')
    a='const parentNav = {"first-game":"favorites",'
    replace('web/js/app.js',a,a+'"academy-courses":"favorites",')
    a='const entry=link("入门棋谱课：只吃一个兵，怎么就赢了？","#/first-game");'
    replace('web/js/app.js',a,'const academyEntry=link("私人棋院 · 本地课程中心","#/academy-courses");\n      const entry=link("入门棋谱课：只吃一个兵，怎么就赢了？","#/first-game");\n      academyEntry.className="reading-link";')
    replace("web/js/app.js", "?.after(entry);", "?.after(entry,academyEntry);")
    a="['note','#/first-game','国际象棋入门']"
    replace('web/academy/home.js',a,a+",['courses','#/academy-courses','本地课程中心']")
    a='from .tutorial_routes import router as tutorial_router'
    replace('src/app.py',a,'from .academy_progress import router as academy_progress_router\napp.include_router(academy_progress_router)\n'+a)
if __name__=='__main__':run()
