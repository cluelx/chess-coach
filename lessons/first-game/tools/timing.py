"""Lock voice takes, chapter marks, board events, subtitles and web data to a single 30 fps clock."""
from course import *
import soundfile as sf
FPS=30
RATE=24000
SAMPLES=RATE//FPS
TITLE={
 'hookMove':'白后飞向 f7，黑兵消失，开场问题锁定黑王。','kingNo':'特写 e8 与 f7，红色禁入标记；不演示非法吃子。','bishopRay':'从 c4 沿斜线描到 f7，预埋答案。',
 'grid':'横竖各亮起八格，棋盘坐标显现。','corner':'聚焦右下 h1 的浅格，淡出格上的车让浅色露出来。','pawns':'依次点亮双方的兵。','flanks':'从两端往中心依次标出车、马、象。','royals':'同色格上的后和相邻的王。',
 'push':'高亮起止格，沿直线推出棋子。','take':'沿线落子，原位守子退出棋盘。','move':'对比刚才的禁入格，移王到安全格。','quiet':'保留对方回合，随后切回主讲棋子。',
 'kingSteps':'依次点亮王周围可以安全落脚的格子。','danger':'由黑兵画出攻击路径，d5 禁入。','queenRay':'从后向外延伸八条射线，遇子即停。','slide':'沿无遮挡的直线平移，保留起止高亮。','rookRay':'横竖十字，遇到己兵和黑马时截止。','rookBlock':'标出阻挡的己兵与其后的目标，路径不穿过兵。','bishopRays':'白象沿斜线展开视野。','bishopTake':'呼应同色格的规律；象沿斜线吃车。',
 'horseLine':'镜头回到开局，点亮 g1 马与前排。','jump':'白马抬起，越过兵，显示两格加一格的轨迹。','horseTrace':'重描 L 形；起终点高亮，中间的兵不消失。','jumpTake':'马越过前方空格，落在 e5 吃子。',
 'pawnPath':'用直线和两个对角标记分开说明走和吃。','double':'第一步，在两格都空时前进两格。','pawnBlock':'e5 有棋子，正前方被堵。','pawnCapture':'标出斜前方，占领 d5。','opposite':'白向上、黑向下，镜头不翻转。',
 'checkLine':'白车横走后从 e1 沿直线照向 e8。','checkTarget':'黑王受攻击，突出将军标记。','runKing':'显示可行应对 e8–f8，只画箭头。','eatRook':'显示可行应对 h1×e1，只画箭头。','defend':'真正走出 c8–e6，攻击线缩短，黑王安全。',
 'mate':'白后贴近黑王将军，追踪黑王周围格子。','mateCover':'封住 g8 和 h7；白王保护 g7。','mateWin':'将军且无合法应对，白方胜。','draw':'回到同一初始位置，后只走到 f7。','drawCover':'封住三个出口但未将军，结果是和棋。','otherEnds':'保留逼和局面，区分认输和协议和棋。',
 'castlePrep':'标出参与短易位的王和车。','castleSafe':'依次检查 e1、f1、g1。','castleMove':'王先走到 g1，车移至 f1；同一个复合着法。',
 'enPassPrep':'标出 d7–d5 途经的 d6。','enPassTake':'移到空格 d6，拿走不同格子 d5 的黑兵。','enPassAfter':'回顾 d6 的落点和 d5 的吃子位置。',
 'promotion':'兵到 b8，变成后。','promotionChoice':'展示可以选择的四种棋子和棋盘上的两个后。',
 'game':'开局以中心兵争夺空间。','gameBishop':'斜线母题第二次出现，终点是黑兵。','gameKnight':'跳马，保护 e5。','gameQueen':'两条线汇聚于 f7。','gameAttack':'标出黑马对 h5 的威胁，f7 依然没有防住。','gameMate':'复现开头，留一个思考间隙。','gameFinish':'揭示 c4–f7 的保护线，王不能吃后。','gameGoal':'保留最后局面与四回合棋谱。','end':'回到开场问题，以将死为结论。'
}
# Delay from cue start, duration in seconds. Physical piece events are separate from pedagogical arrows.
TIMES={'hook-01':(.57,.75),'setup-06':(.12,.47),'setup-07':(.20,.62),'setup-08':(.40,.59),
 'king-03':(.29,.47),'queen-03':(.05,.47),'bishop-03':(.1,.5),
 'knight-02':(.75,.85),'knight-05':(.53,.86),'pawn-02':(3.02,.73),'pawn-04':(.37,.62),'pawn-05':(1.5,.63),
 'check-01':(.84,.76),'check-05':(1.68,.85),'mate-01':(1.1,.69),'stalemate-01':(.46,.59),'castle-03':(.3,2.84),
 'ep-01':(2.37,.74),'ep-02':(.75,.74),'promote-01':(1.37,.75),'game-01':(1.76,.77),
 'game-03':(.17,.77),'game-04':(.19,.77),'game-05':(.24,.73),'game-06':(.12,.79),'game-07':(.1,.72)}
def stamp(sec,sep='.'):
    t=round(sec*1000)
    return '%02d:%02d:%02d%s%03d'%(t//3600000,t//60000%60,t//1000%60,sep,t%1000)
def secs(k):return round(k/FPS,6)
def align(d):
    assert d['fps']==FPS
    takes=json.loads((ROOT/'audio/takes.json').read_text(encoding='utf-8'))
    last=0;rows=[]
    for i,ch in enumerate(d['chapters']):
        previous=0
        for j,c in enumerate(ch['cues']):
            cid=c['id'];path=ROOT/'audio'/(cid+'.wav')
            info=sf.info(path)
            assert info.channels==1 and info.samplerate==RATE and info.subtype=='PCM_16'
            target=dict(voice=d['speaker']['sid'],speed=c.get('speed',d['speaker']['speed']),text=c.get('talk',c['text']))
            assert takes[cid]['settings']==target and takes[cid]['sha256']==hashlib.sha256(path.read_bytes()).hexdigest(),f'{cid} changed; record before timing'
            gap=20 if not j else (3 if cid=='queen-04' else 8)
            gap={'game-08':24,'hook-01':14,'game-10':15}.get(cid,gap)
            line=last+gap
            frame=max(0,line-(12 if not j else min(5,gap)))
            if rows: rows[-1].update(untilFrame=frame)
            if not j:
                if i:d['chapters'][i-1].update(end=secs(frame))
                else:frame=0
                ch.update(start=secs(frame),frame=frame)
                print('%s  %s'%(stamp(ch['start']),ch['title']))
            last=line+math.ceil(info.frames/SAMPLES)
            c.update(frame=frame,voiceFrame=line,start=secs(line),end=round(secs(line)+info.duration,6),samples=info.frames)
            assert c['effect'] in TITLE,c
            if c['step']!=previous:
                m=ch['moves'][c['step']-1]
                delay,length=TIMES.get(cid,(.3,.68))
                k0=line+round(delay*FPS);k1=k0+round(length*FPS)
                assert k1<=last+1,(cid,info.duration,k1-last)
                m.update(cue=cid,start=secs(k0),end=secs(k1),startFrame=k0,endFrame=k1)
                previous=c['step']
            rows.append(c)
    last+=56
    d['chapters'][-1].update(end=secs(last))
    d.update(duration=secs(last),totalFrames=last)
    rows[-1].update(untilFrame=last)
    assert 240<=d['duration']<360
    print('Frames:',last,stamp(d['duration']),'cues:',len(rows))
    return d
def export(d):
    items=[];story=['# 分镜与时间轴 · '+d['title'],'','30 fps；时间为片头起算。起止为语音和烧录字幕时段，画面会提前准备、延后留白。箭头表示说明，只有着法栏的棋步真正落子。','','| 起始 | 结束 | 编号 | 棋步 | 画面 | 旁白 |','|---|---|---|---|---|---|']
    text=['# '+d['title'],'','**中文解说全稿 / 片长 '+stamp(d['duration'])+'**','']
    for i,ch in enumerate(d['chapters']):
        text+=['## %d　%s（%s）'%(i+1,ch['title'],stamp(ch['start'])[3:8]),'']
        for c in ch['cues']:
            a,b=c['start'],c['end']
            m=next((m for m in ch['moves'] if m['cue']==c['id']),None)
            san=('白' if m['side']=='white' else '黑')+' '+m['san'] if m else '·'
            text+=[chr(96)+stamp(a)[3:8]+chr(96)+' '+c['text'],'']
            story+=['| '+' | '.join([stamp(a)[3:],stamp(b)[3:],c['id'],san,TITLE[c['effect']],c['text']])+' |']
            items.append('%s\n%s --> %s\n%s'%(len(items)+1,stamp(a,','),stamp(b,','),c['text']))
    for file,body in [('first-game.zh-CN.srt','\n\n'.join(items)+'\n'),('script.md','\n'.join(text)),('storyboard.md','\n'.join(story)+'\n')]:
        (ROOT/'out'/file).write_text(body,encoding='utf8',newline='\n')
if __name__=='__main__':
    d=align(check(load()))
    save(d);export(d)

