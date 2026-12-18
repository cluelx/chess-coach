"""Selected real CC0 tactical exercises and independent original study positions."""
from workbook import *
DB=REPO/'desktop-resources/seed/chess_coach.db'
def add(id,title,goal,pid,captions,body,pid2,hint,tg):
    db=sqlite3.connect(DB.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    def get(p):
        z=db.execute('select fen,moves,rating,themes from puzzle where id=?',(p,)).fetchone();f,m,elo,t=z;b=chess.Board(f);moves=[]
        for u in m.split():mo=b.parse_uci(u);moves.append((b.san(mo),u[:2]+'>'+u[2:4]));b.push(mo)
        return f,moves,elo,t
    f,seq,elo,t=get(pid);assert len(captions)==len(seq)==len(body),(id,seq)
    f2,seq2,elo2,t2=get(pid2);q=chess.Board(f2);q.push_san(seq2[0][0]);answer=[seq2[1][0]]
    if id=='mate-one':answer=[q.san(m) for m in q.legal_moves if q.gives_check(m) and (lambda x:x.is_checkmate())(after(q,m))]
    rr='\n'.join(a+'~'+arrow+'~'+c+'~'+b for (a,arrow),c,b in zip(seq,captions,body))
    card(id,title,'战术',goal,f,rr,q.fen(),hint,'|'.join(answer),'参考续着：'+' '.join(x[0] for x in seq2[1:])+'。'+goal,tg,dict(example=pid,exercise=pid2,setup=seq2[0][0],source='Lichess puzzles · CC0',rating=elo2));db.close()
def after(b,m):
    c=b.copy(stack=False);c.push(m);return c
def write():
    add('mate-one','一步杀：先列将军，再删掉逃生办法','列出将军、吃掉将军者、垫子和逃王四项，验证最后答案。','0erah',['先还原对手上一手','马不怕中间垫子'],['白马堵到 e2。先看黑马可以从哪里将军，再查白王的格子是不是都被己方棋子占住。','黑马从 c5 跳到 d3，将军而不受白兵直接攻击；白王无法逃离，马将也不能挡。'],'21XO3','白方走，找一种一步将死。等价的一步杀也接受。','一步杀 mate in one')
    add('fork','叉击：哪两个目标不能同时逃？','识别带将的双攻，并在应将后兑现第二个目标。','00DPI',['对手把车放到叉点','同时攻击','强制先应将','再拿第二个目标'],['黑车吃兵后站在 g4。把黑王和车都看作潜在目标，而不是直接去追车。','白马用 f6 同时攻击 g8 王与 g4 车。轮到黑方时，王的安全优先。','黑王走开，但车还在原地。','马吃车。叉击不必每次都带将；这个例子利用了应将的优先级。'],'01pZn','这次不是马：找白象带将、又瞄准黑车的那一手。','叉击 双攻 knight fork')
    add('pin','牵制：子能走，不等于走得起','区别绝对牵制与相对牵制，找出直线后的目标。','03uD9',['先看到两枚黑子','把黑后钉在斜线上','一种防守：拿象','再吃黑后'],['黑后来到 d6，和 f8 王落在同一条斜线上。找出白象应占哪格才能穿过黑后指向黑王。','白象从 e1 到 b4，隔着 d6 的黑后瞄准王。黑后不能离开这条线让王受将。','黑后吃象仍在原斜线上，暂时消掉进攻者，但落入白兵的攻击范围。','白兵回吃，将牵制转成真实子力。答案不是「任何被牵制的子一概不能动」。'],'07qkq','黑方走：把象放到能隔着白后指向白王的格子。','钉住 牵制 pin')
    add('discovery','闪击：是谁移开，谁真正发动攻击？','区分移走的棋子和原来被它堵住的远程进攻者。','0CKaK',['先找被遮住的线','以将军掀开线路','应将有代价','后方车入侵'],['白车来到 d2。黑马挡在 e8 黑车与 e1 白车之间，挪开它有双重用途。','马到 f3 将军，与此同时 e 线被掀开。真正攻击 e1 的是后面的车，不是刚走的马。','这条参考线由 g 兵吃马来应将。请检查黑车这时还能否通行。','车沿打开的线吃掉 e1 车并将军。其他应法也要看棋盘，不能把题库单线当作所有防守。'],'0EeKQ','白方走：挪走挡路的 c 兵，揭开 b3 后通向 g8 的斜线。','闪击 闪将 discovered attack')
    add('backrank','底线杀：为何有三枚兵还会透不过气？','利用逃生格被己方兵占住的事实，并检查第一辆进攻车会不会被兑掉。','0AYZ9',['对方吃了马','先诱走防守车','接受交换','第二波才是将死'],['黑象吃 f3 马，却没有替 g8 王打开出路。沿底线看，阻挡援军的黑车还在。','白后到 e8 将军。白后有 e1 车作为后援，所以第一波并非无人接应。','黑车横向回吃，没有同时清出逃生格。','白车回吃将死。如果先前已经给黑王留出安全空格，就不能照搬这个组合。'],'01rfL','白方走：让后先登上底线，引开防守车。','底线杀 后排杀 back rank')
    card('skewer','串击：前面的王一动，后面还剩什么？','战术','沿直线寻找较重要的前方目标与其后面的棋子。','8/8/8/3k4/8/8/6K1/3r3B w - - 0 1',"""-~h1 d5 d1~不要只盯逃王格~黑王和黑车在同一条直线上，但白象走斜线，不能凭空在 d 线上串击。这是反例：排成一线还缺合适的进攻者。""",'3r4/8/8/3k4/8/8/8/R5K1 w - - 0 1','用白车在 d1 将军，串起 d5 王与 d8 车。','Rd1+','黑王必须离开 d 线或挡住将军；在这个简化摆例中，避开将军后白车会看到 d8 车。','串击 串打 skewer')
    p=ROOT/'content/skewer.json';d=js(p);d['scenes'].append(dict(title='有远程进攻者时',start='3r4/8/8/3k4/8/8/8/R5K1 w - - 0 1',branch=None,rows=[dict(move='Rd1+',marks=['d1>d5','d5>d8'],label='王在前，车在后',text='先将军迫使王作决定。和牵制不同，重点不在限制前方棋子不动，而在让它先挪开。'),dict(move='Ke6',marks=['d1>d8'],label='打开纵线',text='黑王向旁边走，白车获得整条 d 线。'),dict(move='Rxd8',marks=['d8'],label='兑现后方目标',text='白车沿线吃掉黑车；这是一个具体变化，不是所有串击都必定得车。')]))
    # A reversed-file transfer task distinct from the demonstration position.
    d['exercise']=dict(start='5r2/8/8/5k2/8/8/8/R5K1 w - - 0 1',question='在新的 f 线上重复同一机制：白车从哪个格子将军？',answers=['Rf1+'],feedback='f1 车隔着 f5 王瞄准 f8 车；先顺着同一条线找两个目标。');dump(p,d)
if __name__=='__main__':
    authored();write()
    # Distinct but closely related protective-piece vignette is a real second scene, not a separate course count.
    a=js(ROOT/'content/exchange.json');b=js(ROOT/'content/guard.json');a['scenes']+=b['scenes'];a['scenes'][-1]['title']='反例：有保护却不能回吃';a['goal']+='能识别被牵制的保护者。';dump(ROOT/'content/exchange.json',a)
