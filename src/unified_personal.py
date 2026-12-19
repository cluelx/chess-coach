"""Learner-scoped, non-identifying evidence. No full PGNs, account names or private headers."""
from typing import Annotated, Literal
import json
import chess
from pydantic import Field
from . import db, personal, training, engine, learning_system as store
from .unified_tools import expose,Rejected

Limit=Annotated[int,Field(ge=1,le=30)]
Identifier=Annotated[str,Field(min_length=1,max_length=64)]
Rating=Annotated[int,Field(ge=0,le=4000)]

@expose
def get_learner_context(ctx):
    """学员实际棋局数、已分析数、分阶段失误与答题样本，用户自述与诊断分开。没有历史应按用户目标澄清。"""
    summary=personal.agent_summary(ctx.lid)
    result={k:summary[k] for k in ("games","practice","categories","limitations")}
    result.update(get_coach_memory(ctx))
    return result

@expose
def get_training_results(ctx,limit:Limit=8):
    """独立完成率、提示和按主题统计，附可回查的本地错题。不将历史棋局当题目。"""
    rows=db.query("""SELECT puzzle_id,correct,ms FROM attempt a JOIN puzzle p ON p.id=a.puzzle_id
      WHERE a.learner_id=? AND correct=0 ORDER BY a.created_at DESC LIMIT ?""",(ctx.lid,limit))
    return {"summary":training.summary(ctx.lid),"missed_local_puzzles":[dict(r) for r in rows]}

@expose
def list_games(ctx,losses_only:bool=False,limit:Limit=10,offset:Annotated[int,Field(ge=0)]=0):
    """查询近期个人对局样本，含执色、结果、分析深度、半回合数、匿名 game_id。不返回双方身份。"""
    rows=db.query("""SELECT id,player,analysis_depth,json_extract(headers,'$.Result') result,
        (SELECT max(ply) FROM personal_position WHERE game_id=g.id) plies
        FROM personal_game g WHERE learner_id=? ORDER BY created_at DESC,id""",(ctx.lid,))
    data=[]
    for r in rows:
        loss=r["result"]==("0-1" if r["player"]=="white" else "1-0")
        if losses_only and not loss:continue
        data.append({**dict(r),"loss":loss})
    return {"total":len(data),"games":data[offset:offset+limit],"order":"导入时间倒序"}

@expose
def get_mistakes(ctx,losses_only:bool=False,last_games:Annotated[int,Field(ge=1,le=200)]=20,
                 game_id:Identifier|None=None,phase:Literal["opening","middlegame","endgame"]|None=None,
                 limit:Limit=6):
    """按实际对局日期取样，仅本人已有分析的决策，返回分阶段覆盖及厘兵损失降序局面。id 可传给 analyse_position。"""
    data=store.evidence(ctx.lid,phase=phase,game_id=game_id,losses_only=losses_only,last_games=last_games,limit=limit)
    for row in data["items"]:
        row.pop("opening",None)
        best=row.get("best_uci")
        if isinstance(best,dict):row["best_uci"]=best.get("uci")
    return data

@expose
def analyse_position(ctx,position_id:Identifier|None=None,fen:Annotated[str,Field(max_length=110)]|None=None,
                     depth:Annotated[int,Field(ge=6,le=20)]=12):
    """真实 Stockfish 局面复核。传 position_id 或合法 FEN 其一。cp 按白方视角，depth 为请求深度。"""
    if bool(position_id)==bool(fen):raise ValueError("请选择 position_id 或 FEN 其中一个")
    if position_id:
        pos=store.evidence(ctx.lid,position_id=position_id)
        fen=pos.get("fen")
        if not fen:raise ValueError("局面不存在或不属于本学员")
    if not chess.Board(fen).is_valid():raise ValueError("FEN 不合法")
    rows=engine.analyse_positions([fen],depth=depth)
    if not rows or rows[0].get("cp") is None:raise Rejected("ENGINE_UNAVAILABLE","引擎没有返回有效评估")
    return {"position_id":position_id,"depth":depth,"engine":"Stockfish","fen":fen,
            **{k:rows[0].get(k) for k in ("best_uci","best_san","cp","mate","pv_san")}}

def puzzle(lid,pid):
    if not pid or not pid.isalnum() or len(pid)>16:
        raise Rejected("PUZZLE_NOT_FOUND","请传题库返回的裸题号，区分大小写",field="puzzle_id",actual=str(pid)[:36])
    try:p=training.exercise(lid,"lichess:"+pid)
    except ValueError:
        raise Rejected("PUZZLE_NOT_FOUND","本地题库没有可执行的这道题",field="puzzle_id",actual=pid)
    return {"puzzle_id":pid,"rating":p["rating"],"themes":p["themes"],"fen":p["fen"],"pre":p.get("pre")}

@expose
def search_puzzles(ctx,theme:Annotated[str,Field(max_length=64)]="",rating_min:Rating=0,rating_max:Rating=4000,
                   limit:Limit=12,offset:Annotated[int,Field(ge=0,le=1000000)]=0):
    """从真实 Lichess 本地库按单个英文主题及难度查题。返回大小写敏感的 puzzle_id 和合法主题。可分页，不含个人对局。"""
    if rating_min>rating_max:raise ValueError("难度下限大于上限")
    tags=[r[0] for r in db.query("SELECT DISTINCT theme FROM puzzle_theme ORDER BY theme")]
    if theme and theme not in tags:raise Rejected("THEME","无此主题，请从可用值中选择",allowed=tags)
    sql=" FROM puzzle p WHERE rating BETWEEN ? AND ?"
    args=[rating_min,rating_max]
    if theme:
        sql+=" AND EXISTS(SELECT 1 FROM puzzle_theme pt WHERE pt.puzzle_id=p.id AND pt.theme=?)"
        args.append(theme)
    total=db.one("SELECT count(*)"+sql,args)[0]
    rows=db.query("SELECT id"+sql+" ORDER BY popularity DESC,nb_plays DESC,id LIMIT ? OFFSET ?",[*args,limit,offset])
    items=[]
    for row in rows:
        try:p=puzzle(ctx.lid,row[0])
        except Rejected:continue
        items.append({k:p[k] for k in ("puzzle_id","rating","themes")})
    return {"total":total,"items":items,"available_themes":tags if not theme else [theme]}

@expose
def get_puzzle(ctx,puzzle_id:Identifier):
    """核实本地题号、主题、难度、起始局面与预走，不泄露答案。"""
    return puzzle(ctx.lid,puzzle_id)

@expose
def get_coach_memory(ctx):
    """读取当前学员允许使用的已确认记忆、问卷和偏好。只作自述资料。"""
    from .unified_runtime import memory_enabled
    if not memory_enabled(ctx.lid):return {"enabled":False}
    data=personal.agent_summary(ctx.lid)
    return {"enabled":True,"preferences":data["preferences"],"memories":data["memories"]}

def selected_review(lid,review_id,ply,selected_fen=None):
    """Return only the saved move and its checked position, never the whole PGN."""
    saved=db.saved_review(lid,review_id)
    if not saved:
        raise Rejected("REVIEW","该复盘不存在或不属于当前学员")
    moves=saved["res"].get("moves",[])
    if not 1<=ply<=len(moves):
        raise Rejected("PLY","复盘着法超出已存范围")
    row=moves[ply-1]
    try:
        board=chess.Board(row.get("fen_before") or row["fen"])
    except (KeyError,TypeError,ValueError) as exc:
        raise Rejected("REVIEW_INVALID","存档没有可验证的起始局面") from exc
    move=chess.Move.from_uci(row["uci"])
    if move not in board.legal_moves:
        raise Rejected("REVIEW_INVALID","存档着法与局面不匹配")
    fen_before=board.fen();san=board.san(move)
    board.push(move)
    after=board.fen()
    best=row.get("best") or {}
    recommended=best.get("uci") or next(iter(best.get("pv_uci") or []),None)
    line={"requested_ply":ply,"uci":move.uci(),"san":san,"before":fen_before,"after":after,
          "selected_matches":[key for key,fen in (("before",fen_before),("after",after)) if selected_fen and chess.Board(selected_fen).epd()==chess.Board(fen).epd()]}
    if recommended:
        start=chess.Board(fen_before)
        try:hint=chess.Move.from_uci(recommended)
        except (ValueError,TypeError):hint=None
        if hint in start.legal_moves:line["stored_first_choice"]={"uci":recommended,"san":start.san(hint)}
    return line


@expose
def get_saved_review(ctx, game_id:Identifier, ply:Annotated[int,Field(ge=1,le=2000)]):
    """核查本人已存棋局指定半回合的局面、着法和复盘事实。game_id 来自 list_games。"""
    g=db.one("SELECT review_id,pgn FROM personal_game WHERE learner_id=? AND id=?",(ctx.lid,game_id))
    if not g:raise Rejected("GAME","没有该棋局")
    import io,chess.pgn
    game=chess.pgn.read_game(io.StringIO(g["pgn"]))
    board=game.board()
    for i,m in enumerate(game.mainline_moves(),1):
        if i==ply:
            record=db.one("SELECT payload FROM coach_analysis_record WHERE learner_id=? AND review_id=? AND ply=? ORDER BY created_at DESC LIMIT 1",(ctx.lid,g["review_id"],ply))
            data=json.loads(record[0]) if record else {}
            return {"ply":i,"fen":board.fen(),"move":m.uci(),"san":board.san(m),"stored":{k:data[k] for k in ("best","played","loss_cp","classification","motifs","phase") if k in data}}
        board.push(m)
    raise Rejected("PLY","超出已存棋局")
