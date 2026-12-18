from publish_catalog import *
import ast,html,platform,importlib.metadata as im,datetime
def verify_spec():
    spec=REPO/'desktop/chess_coach_backend.spec';tree=ast.parse(spec.read_text(encoding='utf8'));webloop=next(n for n in tree.body if isinstance(n,ast.For) and 'ROOT / \'web\'' in ast.unparse(n.iter))
    env={'ROOT':REPO,'Path':Path,'datas':[]};exec(compile(ast.Module(body=[webloop],type_ignores=[]),str(spec),'exec'),env)
    paths=[Path(n).relative_to(REPO).as_posix() for n,_ in env['datas']];assert not any(x.startswith(('web/tutorials/','lessons/')) or x.lower().endswith(('.mp4','.srt','.onnx','.wav','.mp3','.ttf','.ttc')) for x in paths)
    additions=[p for p in paths if p.startswith('web/field-guide/')];assert set(additions)=={'web/field-guide/player.js','web/field-guide/style.css','web/field-guide/courses.json'}
    locked=[REPO/f for f in additions];dump(ROOT/'qa/packaging.json',dict(examinedSpec=str(spec.relative_to(REPO)),mode='Executed actual web datas loop; no formal build as instructed.',webFileCount=len(paths),addedStatic={p:(REPO/p).stat().st_size for p in additions},addedBytes=sum(p.stat().st_size for p in locked),allWeb=paths,excluded='All lesson MP4, SRT, cover, WAV, tool and model files under lessons/academy. Educational videos never requested by website. Existing resources of other application features unchanged.'))
    out=ROOT/'qa/toolchain.json';import render
    dump(out,dict(platform=platform.platform(),python=sys.version,packages={n:im.version(n) for n in ['python-chess','imageio-ffmpeg','skia-python','sherpa-onnx','numpy','soundfile','av']},ffmpeg=subprocess.check_output([render.ffmpeg(),'-version'],encoding='utf8').splitlines()[0],stockfish=js(ROOT/'qa/logic.json')['engine'],compiler=dig(ROOT/'build.py'),renderer=dig(ROOT/'film.py')))
def release():
    data=js(WEB/'courses.json');rows=[];figures=[];allart=[]
    for d in data:
        id=d['id'];out=ROOT/'out'/id;pc=[('交互教程','academy-offline.html#/academy-courses/'+id),('注释棋谱',id+'/'+id+'.pgn'),('设计与研究',id+'/research.md'),('资料来源',id+'/sources.json')]
        if d['num']:
            m=js(ROOT/'qa/media'/id/'result.json');info=js(ROOT/'qa/media'/id/'playback.json') if (ROOT/'qa/media'/id/'playback.json').exists() else {}
            if id=='first-game':orig='../../first-game/out/';mp=orig+'first-game.mp4';srt=orig+'first-game.zh-CN.srt';originalPGN=orig+'first-game.pgn';sc=js(REPO/'web/first-game/course.zh-CN.json')['chapters'];script=orig+'script.md';story=orig+'storyboard.md'
            else:mp=id+'/'+id+'.mp4';srt=id+'/'+id+'.srt';originalPGN=id+'/'+id+'.pgn';sc=js(out/'timeline.json')['scenes'];script=id+'/script.md';story=id+'/storyboard.md'
            hints=d['keywords'].split()[:4];cover=id+'/cover.jpg';pub='# '+d['title']+'\n\n## 介绍\n\n'+d['sub']+' '+d['goal']+' 打开配套棋谱课，可以自己走一步，再把判断放到新局面检验。\n\n## 章节\n\n'+'\n'.join('- '+stamp(s['start'])[:8]+' '+s['title'] for s in sc)+'\n\n## 标签\n\n国际象棋 · 入门 · 原创棋课 · '+' · '.join(hints)+'\n\n## 制作与素材\n\n棋盘、棋子、口播文案、程序动画与原创配乐/落子声：Chess Coach。普通话为离线 Kokoro v1.1-zh 合成，音色 76。参见同目录 sources.json 与 ../../RIGHTS.md；勿附原片、模型或字体。区分平台的合成音频标识与权重许可，发布前由发布者核查实际平台要求。\n\n成片 SHA-256：'+m['sha256'];txt(out/'publication.md',pub)
            pc+=[('MP4',mp),('SRT',srt),('影片棋谱',originalPGN),('16:9 封面',cover),('发布资料',id+'/publication.md'),('脚本',script),('分镜',story)]
            figures.append({'id':id,'num':d['num'],'title':d['title'],**m,'playback':info.get('ended',False),'dropped':info.get('dropped'),'fileLinks':pc})
        allart+=pc;rows.append('<article><small>'+html.escape(d['group'])+' · '+html.escape(d['difficulty'])+'</small><h2>'+html.escape(d['title'])+'</h2><p>'+html.escape(d['goal'])+'</p>'+''.join('<a href="'+html.escape(url,quote=True)+'">'+html.escape(label)+'</a>' for label,url in pc)+'</article>')
    for _,url in allart:assert (ROOT/'out'/url.split('#')[0]).is_file(),url
    txt(ROOT/'out/index.html','<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>私人棋院 · 本期成品</title><style>body{margin:4% auto;max-width:1100px;background:#faf7ee;color:#1c3f3c;font:16px/1.65 system-ui;padding:0 2%}main{display:grid;gap:1em;grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}article{border:1px solid #cdc8ae;border-radius:12px;padding:1.1em}a{display:inline-block;margin:.2em .8em .2em 0;color:#215d4e}h1,h2{line-height:1.25}</style><h1>私人棋院 · 第一期成品</h1><p>7 部中文成片，25 节独立可学棋课。视频留在本地制作目录，不随网站安装包分发。</p><p><a href="academy-offline.html">打开离线课程中心</a><a href="../../first-game/out/first-game.html">打开原版入门播放器</a></p><main>'+''.join(rows)+'</main></html>')
    dump(ROOT/'qa/films.json',sorted(figures,key=lambda x:x['num']))
    sums=['%s  %s'%(dig(p),p.relative_to(ROOT/'out').as_posix()) for p in sorted((ROOT/'out').rglob('*')) if p.is_file() and p.name!='SHA256SUMS.txt'];txt(ROOT/'out/SHA256SUMS.txt','\n'.join(sums));print('release',len(rows),len(figures),len(allart),'links verified')
if __name__=='__main__':
    verify_spec()
    if '--release' in sys.argv:release()
