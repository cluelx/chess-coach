"""Offline human-vs-Stockfish sessions and a small editable repertoire."""
import io,secrets,threading,time,uuid
import chess,chess.engine,chess.pgn
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from . import db,engine
from .academy import init,get,save,entries,event
router=APIRouter(prefix='/api/academy')
GAME_LOCK=threading.RLock()
LEVELS={'gentle':('初识棋盘',0,1),'club':('日常练习',4,4),'challenge':('认真较量',12,9),'expert':('深入计算',20,15)}
LINES={
 'italian':('意大利开局','white','e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3','先出王翼轻子，保护 e4，准备易位。白象瞄准 f7；不要过早用后追兵。','对称王兵，c3 支援日后 d4。'),
 'london':('伦敦体系','white','d4 d5 Bf4 Nf6 e3 e6 Nf3 Bd6 Bg3','先让黑格象出兵链，再稳固 d4。注意对手用 ...c5 冲击中心。','d4/e3/c3 兵链，先确认象的退路。'),
 'queens':('后兵开局的执黑应对','black','d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7','保住 d5 支点，准备易位；不要把暂时吃到的弃兵当作稳赢一兵。','d5/e6 支点；...c5 可挑战白方中心。'),
 'classical':('开放性开局的执黑应对','black','e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6','发展轻子并准备易位；白方威胁并不总是立刻吃 e5。','对称王兵，...b5 的时间影响中心安全。')}
EXAMPLES={
 'italian':('开放局的诱后陷阱','示例从王兵开局进入菲利多防御：不要为了吃后而忽略王的安全。这不是所有意大利局面都能套用的强制线。','e4 e5 Nf3 d6 Bc4 Bg4 Nc3 g6 Nxe5 Bxd1 Bxf7+ Ke7 Nd5#'),
 'london':('伦敦体系：象先出兵链','黑方以 ...c5 压 d4，白方不能只顾摆阵；检查 b2 兵是否被后攻击。','d4 d5 Bf4 Nf6 e3 c5 c3 Nc6 Nf3 Qb6 Qb3 c4 Qc2'),
 'queens':('后兵弃兵：支持中心','守住 d5 不等于必须保住 c4 弃兵；过早 ...b5 可能让后翼结构受冲。','d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4'),
 'classical':('西班牙开局：换象并非白赚一兵','若白方立刻吃 e5，黑后可出 d4，反攻白马和 e4 兵。','e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6 Nxe5 Qd4 Nf3 Qxe4+')
}
def valid(fen):
    try:b=chess.Board(fen)
    except (ValueError,TypeError):raise HTTPException(400,'FEN 格式错误') from None
    if not b.is_valid():raise HTTPException(400,'此局面不符合棋规')
    return b
def line_data(sans):
    b=chess.Board();moves=[];positions=[b.fen()]
    try:
        for s in sans.split():
            if len(moves)>=120:raise ValueError()
            m=b.parse_san(s)
            if not m:raise ValueError()
            moves.append({'uci':m.uci(),'san':b.san(m)});b.push(m);positions.append(b.fen())
    except ValueError:raise HTTPException(400,'变化包含非法 SAN，或超过 120 半步') from None
    if not moves:raise HTTPException(400,'请至少填写一步合法 SAN')
    return moves,positions
class Line(BaseModel):
    title:str=Field(min_length=1,max_length=100)
    side:str=Field(pattern='^(white|black)$')
    sans:str=Field(min_length=1,max_length=1600)
    idea:str=Field(max_length=700,default='')
    structure:str=Field(max_length=350,default='')
@router.get('/study-board')
def study_board(fen:str):
    b=valid(fen);pieces=[]
    for sq,p in sorted(b.piece_map().items()):
        if p.piece_type==chess.KING:continue
        pieces.append({'square':chess.square_name(sq),'side':'white' if p.color else 'black','piece':p.symbol(),'attacked':b.is_attacked_by(not p.color,sq),'defended':b.is_attacked_by(p.color,sq)})
    return {'pieces':pieces,'rule':'几何攻击线；被牵制棋子也算攻击。无保护不等于能被安全吃掉。'}
@router.get('/repertoire')
def book():
    lid=db.local_learner_id()
    values=[dict(id=k,title=v[0],side=v[1],sans=v[2],idea=v[3],structure=v[4],editable=False) for k,v in LINES.items()]
    with db.db() as c:
        init(c);values.extend({**x['value'],'editable':True} for x in entries(c,lid,'line',120))
    for v in values:
        v['moves'],v['positions']=line_data(v['sans'])
        if v['id'] in EXAMPLES:
            name,warning,notation=EXAMPLES[v['id']];moves,positions=line_data(notation)
            game=chess.pgn.Game();game.headers.update(Event=name,White='教学示例 · 白',Black='教学示例 · 黑',Result=chess.Board(positions[-1]).result());node=game
            for move in moves:node=node.add_variation(chess.Move.from_uci(move['uci']))
            v['example']={'name':name,'warning':warning,'pgn':str(game),'plies':len(moves),'finished':chess.Board(positions[-1]).is_game_over()}
    return {'lines':values}
@router.put('/repertoire/{ref}')
def put_line(ref:str,x:Line):
    import re
    if not re.fullmatch('[a-f0-9]{32}',ref):raise HTTPException(400,'个人变化标识非法')
    line_data(x.sans);lid=db.local_learner_id()
    with db.db() as c:init(c);save(c,lid,'line',ref,{'id':ref,**x.model_dump()})
    return {'id':ref}
@router.get('/repertoire/{ref}/deviations')
def deviations(ref:str):
    lid=db.local_learner_id();line=next((x for x in book()['lines'] if x['id']==ref),None)
    if not line:raise HTTPException(404,'变化不存在')
    source=db.query('SELECT id,pgn,player FROM personal_game WHERE learner_id=? ORDER BY updated_at DESC LIMIT 250',(lid,));hits=[];checked=0;repeat={}
    for row in source:
        if row['player']!=line['side']:continue
        g=chess.pgn.read_game(io.StringIO(row['pgn']))
        if not g or g.errors or g.board().fen()!=chess.STARTING_FEN:continue
        checked+=1;actual=list(g.mainline_moves());expected=[m['uci'] for m in line['moves']]
        matched=0
        for a,b in zip(actual,expected):
            if a.uci()!=b:break
            matched+=1
        if not matched:continue
        divergence=matched<len(actual) and matched<len(expected)
        key=expected[matched] if divergence else None
        if key:repeat[(matched+1,key)]=repeat.get((matched+1,key),0)+1
        hits.append({'game_id':row['id'],'matched':matched,'first_deviation_ply':matched+1 if divergence else None,'expected':key,'actual':actual[matched].uci() if divergence else None})
    return {'checked':checked,'hits':hits,'repeated':[{'ply':k[0],'uci':k[1],'count':v} for k,v in repeat.items() if v>1],'note':'按相同执子方、标准起点与原始主线匹配；偏离准备不等于失误。少量样本不作趋势判断。'}
def board(g):
    b=valid(g['initial'])
    for u in g['moves']:b.push_uci(u)
    return b
def done(g,b):
    o=b.outcome(claim_draw=True)
    if o:g.update(result=o.result(),reason=o.termination.name)
def tick(g,b):
    now=time.time()
    if g['limit'] and not g['result']:
        s='white' if b.turn else 'black';g['clock'][s]=max(0,g['clock'][s]-max(0,now-g['since']))
        if g['clock'][s]==0:
            g.update(result='1/2-1/2' if b.has_insufficient_material(not b.turn) else '0-1' if b.turn else '1-0',reason='TIMEOUT')
    g['since']=now
def push(g,b,m):
    g['clock_history'].append(dict(g['clock']));g['moves'].append(m.uci());b.push(m);done(g,b)
def reply(g,b):
    if g['result'] or b.turn==(g['side']=='white'):return
    _,skill,depth=LEVELS[g['level']]
    with engine._lock:
        eng=engine._get()
        if not eng:raise HTTPException(503,'本地 Stockfish 不可用，未提交本步')
        try:result=eng.play(b,chess.engine.Limit(depth=depth,time=.55),options={'Skill Level':skill})
        except chess.engine.EngineError:raise HTTPException(503,'引擎回复失败，请重试') from None
    tick(g,b)
    if not g['result'] and result.move in b.legal_moves:push(g,b,result.move)
def pgn(g):
    b=valid(g['initial']);p=chess.pgn.Game();p.setup(b);p.headers.update(Event='Chess Coach 本地对弈',White='我' if g['side']=='white' else 'Stockfish',Black='我' if g['side']=='black' else 'Stockfish',Result=g['result'] or '*')
    cur=p
    for u in g['moves']:m=b.parse_uci(u);cur=cur.add_variation(m);b.push(m)
    return str(p)
def public(g):
    x=dict(g);x.pop('clock_history',None);x['fen']=board(g).fen();x['pgn']=pgn(g);x['level_config']=LEVELS[g['level']];return x
class Start(BaseModel):
    fen:str=chess.STARTING_FEN
    side:str=Field(default='white',pattern='^(white|black|random)$')
    level:str=Field(default='gentle',pattern='^(gentle|club|challenge|expert)$')
    clock:int=Field(default=0,ge=0,le=10800)
class Move(BaseModel):
    revision:int=Field(ge=0)
    uci:str=Field(default='',max_length=5)
@router.post('/games')
def create(x:Start):
    b=valid(x.fen);lid=db.local_learner_id()
    if x.clock not in (0,180,300,600,900,1800):raise HTTPException(400,'不支持的时限')
    g=dict(id=uuid.uuid4().hex,initial=b.fen(),moves=[],side=secrets.choice(['white','black']) if x.side=='random' else x.side,level=x.level,limit=x.clock,clock=dict(white=x.clock,black=x.clock),clock_history=[],since=time.time(),result=None,reason=None,saved=False,rev=0)
    done(g,b);reply(g,b)
    with db.db() as c:init(c);save(c,lid,'game',g['id'],g);save(c,lid,'play','current',{'id':g['id']})
    return public(g)
@router.get('/games/{gid}')
def load_game(gid:str):
    with GAME_LOCK,db.db() as c:
        init(c);lid=db.local_learner_id();g=get(c,lid,'game',gid)
        if not g:raise HTTPException(404,'没有找到这盘棋')
        b=board(g);tick(g,b);save(c,lid,'game',gid,g);return public(g)
@router.post('/games/{gid}/{action}')
def act(gid:str,action:str,x:Move):
    lid=db.local_learner_id()
    with GAME_LOCK:
        with db.db() as c:init(c);g=get(c,lid,'game',gid)
        if not g:raise HTTPException(404,'没有找到这盘棋')
        if x.revision!=g['rev']:raise HTTPException(409,'棋局已变化，请刷新后重试')
        b=board(g);tick(g,b)
        if action=='move':
            if not g['result']:
                if b.turn!=(g['side']=='white'):raise HTTPException(409,'尚未轮到你')
                try:m=b.parse_uci(x.uci)
                except ValueError:raise HTTPException(400,'非法走法') from None
                if not m:raise HTTPException(400,'不能走空着')
                push(g,b,m);reply(g,b)
        elif action=='undo':
            if g['saved'] or not g['moves'] or (g['side']=='black' and len(g['moves'])==1):raise HTTPException(409,'没有可以撤回的己方着法')
            while g['moves']:
                g['moves'].pop();b.pop();g['clock']=g['clock_history'].pop()
                if b.turn==(g['side']=='white'):break
            g.update(result=None,reason=None,since=time.time())
        elif action=='resign':
            if not g['result']:g.update(result='0-1' if g['side']=='white' else '1-0',reason='RESIGNED')
        elif action=='save':
            if not g['moves'] or not g['result']:raise HTTPException(409,'需完成非空棋局，取消开局不会记作完成')
            g['saved']=True
        else:raise HTTPException(404,'未知操作')
        g['rev']+=1
        with db.db() as c:
            init(c);save(c,lid,'game',gid,g)
            if g['saved']:save(c,lid,'play','last-finished',{'id':gid});event(c,lid,'game:'+gid,'game',gid,{'side':g['side'],'result':g['result']})
        return public(g)

