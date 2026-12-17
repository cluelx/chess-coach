"""Local, evidence-based learner history. No model has write access to this module."""
from __future__ import annotations
import hashlib
import io
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
import chess
import chess.pgn
from . import db, openings

SCHEMA = """
CREATE TABLE IF NOT EXISTS coach_migration(version INTEGER PRIMARY KEY, applied_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS personal_game(
 id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, fingerprint TEXT NOT NULL, pgn TEXT NOT NULL,
 initial TEXT NOT NULL, headers TEXT NOT NULL, player TEXT NOT NULL, created_at REAL NOT NULL,
 review_id INTEGER, analysis TEXT, analysis_depth INTEGER, analysis_version TEXT, updated_at REAL NOT NULL,
 UNIQUE(learner_id,fingerprint));
CREATE TABLE IF NOT EXISTS personal_position(
 id TEXT PRIMARY KEY, game_id TEXT NOT NULL, ply INTEGER NOT NULL, fen TEXT NOT NULL,
 phase TEXT NOT NULL, features TEXT NOT NULL, evidence TEXT NOT NULL, opening TEXT NOT NULL,
 UNIQUE(game_id,ply));
CREATE INDEX IF NOT EXISTS idx_personal_position_game ON personal_position(game_id,ply);
CREATE TABLE IF NOT EXISTS personal_event(
 id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, kind TEXT NOT NULL, source_key TEXT NOT NULL,
 payload TEXT NOT NULL, created_at REAL NOT NULL, UNIQUE(learner_id,kind,source_key));
CREATE INDEX IF NOT EXISTS idx_personal_event_user ON personal_event(learner_id,kind,created_at);
CREATE TABLE IF NOT EXISTS personal_memory(
 id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL,
 source TEXT NOT NULL, revision INTEGER NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS personal_memory_revision(
 memory_id TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL, changed_at REAL NOT NULL,
 PRIMARY KEY(memory_id,revision));
CREATE TABLE IF NOT EXISTS coach_conversation(id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS coach_message(
 id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
 context TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS coach_job(
 id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
 input TEXT NOT NULL, progress TEXT NOT NULL, result TEXT, error TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS coach_analysis_record(
 id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, review_id INTEGER, ply INTEGER,
 request TEXT NOT NULL, payload TEXT NOT NULL, created_at REAL NOT NULL);
"""


def migrate():
    """Backup via SQLite's live backup API before the first additive migration."""
    path = Path(db.DB_PATH)
    with db.db() as conn:
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='coach_migration'").fetchone()
    backup = None
    if not exists and path.is_file():
        backup = path.with_name(path.name + ".before-coach-v1.bak")
        if not backup.exists():
            with sqlite3.connect(db.DB_PATH) as source, sqlite3.connect(str(backup)) as target:
                source.backup(target)
    with db.db() as conn:
        conn.executescript(SCHEMA)
        # Additive compatibility for databases created before analysis versioning.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(personal_game)")}
        if "analysis_version" not in columns:
            conn.execute("ALTER TABLE personal_game ADD COLUMN analysis_version TEXT")
        conn.execute("INSERT OR IGNORE INTO coach_migration VALUES(1,?)", (time.time(),))
        conn.execute("UPDATE coach_job SET status='interrupted',error='服务重启，请显式重试',updated_at=? WHERE status IN ('running','queued','cancel_requested')", (time.time(),))
    from . import training
    training.migrate()
    from . import learning_system
    learning_system.migrate()
    return str(backup) if backup else None


def parse_batch(text, player="white"):
    if player not in ("white", "black"):
        raise ValueError("批量导入必须明确用户执白或执黑")
    if not text.strip() or len(text) > 2_000_000:
        raise ValueError("PGN 需为 1–2,000,000 字符")
    stream, parsed, errors = io.StringIO(text), [], []
    while True:
        offset = stream.tell()
        try:
            game = chess.pgn.read_game(stream)
        except Exception as exc:
            errors.append({"index": len(parsed)+len(errors), "error": str(exc)[:200]}); break
        if game is None:
            break
        # python-chess skips unknown tokens (e.g. e9) without adding game.errors.
        # Reject unrecognised movetext rather than silently importing a prefix.
        segment=text[offset:stream.tell()]
        segment=re.sub(r'^\s*\[.*\]\s*$', '', segment, flags=re.MULTILINE)
        segment=re.sub(r'\{[^}]*\}|;[^\n]*|^%[^\n]*', ' ', segment, flags=re.MULTILINE)
        segment=re.sub(r'\$\d+|\d+\.(?:\.\.)?|\.\.\.', ' ', segment)
        tokens=re.split(r'[\s()]+',segment)
        # python-chess handles castling separately from SAN_REGEX. Accept its
        # letter-O and digit-zero spellings; game.errors still rejects illegal moves.
        def recognised_token(token):
            token = re.sub(r'[!?]+$', '', token)
            return (chess.SAN_REGEX.fullmatch(token) or
                    re.fullmatch(r'(?:O-O(?:-O)?|0-0(?:-0)?)[+#]?', token))

        unknown=[t for t in tokens if t and t not in ('1-0','0-1','1/2-1/2','*','e.p.') and
                 not recognised_token(t)]
        if unknown:
            errors.append({"offset":offset,"error":"无法识别的棋谱符号："+unknown[0][:80]});continue
        if game.errors or not game.board().is_valid():
            errors.append({"offset": offset, "error": "非法 PGN，已隔离且未导入"}); continue
        raw_moves=list(game.mainline_moves())
        if any(not move for move in raw_moves):
            errors.append({"offset":offset,"error":"个人对局不能包含空着"});continue
        moves = [m.uci() for m in raw_moves]
        if not moves or len(moves) > 800:
            errors.append({"offset": offset, "error": "需要 1–800 半步的完整棋局"}); continue
        initial = game.board().fen()
        fingerprint = hashlib.sha256(json.dumps([initial, moves]).encode()).hexdigest()
        parsed.append({"fingerprint": fingerprint, "pgn": game.accept(chess.pgn.StringExporter(headers=True, variations=True, comments=True)),
                       "initial": initial, "headers": dict(game.headers), "player": player, "moves": moves})
        if len(parsed)+len(errors) >= 100:
            if stream.read().strip():
                raise ValueError("每批最多 100 盘，请拆分导入")
            break
    return parsed, errors


def event(learner_id, kind, source_key, payload):
    with db.db() as conn:
        conn.execute("INSERT OR IGNORE INTO personal_event VALUES(?,?,?,?,?,?)",
                     (uuid.uuid4().hex, learner_id, kind, str(source_key), json.dumps(payload, ensure_ascii=False), time.time()))


def features(board):
    pawns = {chess.COLOR_NAMES[c]: sorted(chess.square_name(s) for s in board.pieces(chess.PAWN,c)) for c in chess.COLORS}
    pieces = {chess.COLOR_NAMES[c]: {chess.piece_name(p): len(board.pieces(p,c)) for p in range(1,7)} for c in chess.COLORS}
    material = sum(len(board.pieces(p,c))*v for c in chess.COLORS for p,v in ((2,3),(3,3),(4,5),(5,9)))
    phase = "endgame" if material <= 20 else "opening" if board.fullmove_number <= 12 else "middlegame"
    tags=[]
    for color in chess.COLORS:
        own=list(board.pieces(chess.PAWN,color));enemy=list(board.pieces(chess.PAWN,not color))
        files=[chess.square_file(s) for s in own]
        if len(set(files))<len(files):tags.extend(("叠兵","doubled_pawns"))
        if any(not any(abs(chess.square_file(p)-f)==1 for f in files) for p in own):tags.extend(("孤兵","isolated_pawns"))
        if any(not any(abs(chess.square_file(p)-chess.square_file(q))<=1 and (chess.square_rank(q)-chess.square_rank(p))*(1 if color else -1)>0 for q in enemy) for p in own):tags.extend(("通路兵","passed_pawns"))
    if not board.queens:tags.extend(("无后局面","queenless"))
    if phase=="endgame" and board.rooks:tags.extend(("车残局","rook_endgame"))
    return {"phase": phase, "pawns": pawns, "pieces": pieces, "tags":sorted(set(tags)),
            "layout":{chess.square_name(s):p.symbol() for s,p in board.piece_map().items()},
            "position_key": " ".join(board.fen().split()[:4])}


def index_positions(conn, game_id, parsed, analysis=None):
    board = chess.Board(parsed["initial"])
    moves = parsed["moves"]
    analysed = (analysis or {}).get("moves", [])
    probe=board.copy(); opening_moves=[]
    for uci in moves:
        opening_moves.append({"uci":uci,"fen":probe.fen()});probe.push_uci(uci)
    opening = openings.identify(opening_moves) or "未知开局"
    if not isinstance(opening,str):
        opening = json.dumps(opening,ensure_ascii=False)
    for ply in range(len(moves)+1):
        f = features(board)
        evidence = {"findings": [x for x in (analysis or {}).get("findings", []) if x.get("ply") == ply+1]}
        if ply < len(analysed):
            m = analysed[ply]
            evidence.update(loss_cp=m.get("loss"), tag=m.get("tag"), classification=m.get("classification"),
                            win_chance_loss=m.get("win_chance_loss"),analysis_version=(analysis or {}).get("analysis_version"),is_player=m.get("is_player"),
                            best=m.get("best"), played=m.get("uci"), cp_before=m.get("cp_before"), cp_after=m.get("cp_after"))
        turn=next((t for t in (analysis or {}).get("turning_points",[]) if t.get("ply")==ply+1),None)
        if turn and turn.get("decode"):
            evidence["decode_ref"]={"review_id":(analysis or {}).get("id"),"ply":turn["ply"],"decision_id":turn["decode"].get("decision_id")}
            evidence["concept_quality"]=turn["decode"].get("concept_quality")
        conn.execute("INSERT INTO personal_position VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(game_id,ply) DO UPDATE SET features=excluded.features,evidence=excluded.evidence,opening=excluded.opening",
                     (f"{game_id}:{ply}",game_id,ply,board.fen(),f["phase"],json.dumps(f),json.dumps(evidence,ensure_ascii=False),opening))
        if ply < len(moves):
            board.push_uci(moves[ply])


def import_games(learner_id, text, player, *, review_id=None, analysis=None):
    parsed, errors = parse_batch(text, player)
    added, duplicates, ids = 0, 0, []
    with db.db() as conn:
        for game in parsed:
            old = conn.execute("SELECT id,player FROM personal_game WHERE learner_id=? AND fingerprint=?", (learner_id,game["fingerprint"])).fetchone()
            if old:
                game_id = old["id"]; duplicates += 1
                if old["player"] != player:
                    errors.append({"game_id":game_id,"error":"相同棋局的执棋颜色不同，保留原归属，未覆盖分析"}); continue
            else:
                game_id=uuid.uuid4().hex; now=time.time(); added+=1
                conn.execute("INSERT INTO personal_game(id,learner_id,fingerprint,pgn,initial,headers,player,created_at,updated_at,review_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                             (game_id,learner_id,game["fingerprint"],game["pgn"],game["initial"],json.dumps(game["headers"],ensure_ascii=False),player,now,now,review_id))
            ids.append(game_id)
            if not old:
                index_positions(conn,game_id,game)
                from .learning_system import update_game_opening
                update_game_opening(conn,game_id,game['pgn'])
            if analysis is not None:
                version = analysis.get("analysis_version") or "legacy"
                conn.execute("UPDATE personal_game SET analysis=?,analysis_depth=?,analysis_version=?,updated_at=?,review_id=COALESCE(?,review_id) WHERE id=?",
                             (json.dumps(analysis,ensure_ascii=False),(analysis.get("engine") or {}).get("depth"),version,time.time(),review_id,game_id))
                index_positions(conn,game_id,game,analysis)
    return {"imported":added,"duplicates":duplicates,"game_ids":ids,"errors":errors}


def store_analysis(learner_id,game_id,analysis,depth):
    row=db.one("SELECT * FROM personal_game WHERE id=? AND learner_id=?",(game_id,learner_id))
    if not row:
        raise ValueError("棋局不存在")
    games,_=parse_batch(row["pgn"],row["player"])
    review_id=row["review_id"]
    summary={"headers":analysis["headers"],"result":analysis["result"],"stats":analysis["stats"],
             "player":analysis["player"],"verified_topics":sorted({f["kp_id"] for f in analysis.get("findings",[])})}
    if review_id is None or not db.saved_review(learner_id,review_id):
        review_id=db.save_review(learner_id,summary,row["pgn"],row["player"],depth,analysis)
    analysis["id"]=review_id
    with db.db() as conn:
        conn.execute("UPDATE personal_game SET analysis=?,analysis_depth=?,analysis_version=?,updated_at=?,review_id=? WHERE id=? AND learner_id=?",
                     (json.dumps(analysis,ensure_ascii=False),depth,analysis.get("analysis_version") or "legacy",time.time(),review_id,game_id,learner_id))
        conn.execute("UPDATE review_detail SET analysis=?,depth=? WHERE review_id=?",(json.dumps(analysis,ensure_ascii=False),depth,review_id))
        conn.execute("UPDATE review_log SET payload=? WHERE id=? AND learner_id=?",(json.dumps(summary,ensure_ascii=False),review_id,learner_id))
        index_positions(conn,game_id,games[0],analysis)
    from . import training
    training.reconcile(learner_id,'history_analysis_finished')


def games(learner_id):
    return [{**dict(r),"headers":json.loads(r["headers"])} for r in db.query(
        "SELECT id,headers,player,created_at,updated_at,review_id,analysis_depth,analysis_version,analysis IS NOT NULL AS analysed FROM personal_game WHERE learner_id=? ORDER BY created_at DESC",(learner_id,))]


def agent_summary(learner_id):
    """Small fact-only overview; never materialize all positions or game PGNs."""
    games = dict(db.one("SELECT COUNT(*) total, COALESCE(SUM(analysis IS NOT NULL),0) analysed FROM personal_game WHERE learner_id=?", (learner_id,)))
    practice = dict(db.one("SELECT COUNT(*) total, COALESCE(SUM(correct),0) correct FROM attempt WHERE learner_id=?", (learner_id,)))
    memory_rows = db.query("SELECT id,kind,text FROM personal_memory WHERE learner_id=? ORDER BY updated_at DESC LIMIT 11", (learner_id,))
    from . import learning_system
    active=db.one("SELECT id,goal,revision FROM training_plan WHERE learner_id=? AND status='active'",(learner_id,))
    progress=dict(db.one('SELECT COALESCE(SUM(completed),0) completed,COALESCE(SUM(target),0) target FROM training_task WHERE plan_id=?',(active['id'] if active else '',)))
    return {"schema_version": "agent-summary-v1", "games": games, "practice": practice,
            "preferences": learning_system.preferences(learner_id),
            "categories":learning_system.category_stats(learner_id),
            "active_plan":dict(active) if active else None,"plan_progress":progress,
            "memories": [{"id": r["id"], "kind": r["kind"], "text": r["text"][:500],
                          "text_shortened": len(r["text"]) > 500} for r in memory_rows[:10]],
            "has_more_memories": len(memory_rows) > 10,
            "limitations": ["摘要不包含能力诊断；弱点需查询具体历史证据。", "练习正确数包含重复作答，不代表独立掌握题数。"]}


def profile(learner_id):
    from . import training
    positions=db.query("SELECT p.*,g.updated_at FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE g.learner_id=? AND g.analysis IS NOT NULL",(learner_id,))
    groups={k:{"name":k,"samples":0,"games":set(),"evidence":[],"updated_at":None} for k in ("opening","middlegame","endgame","tactics","strategy","decision_habits")}
    for row in positions:
        e=json.loads(row["evidence"])
        if not e.get("is_player") or e.get("loss_cp") is None:
            continue
        for key in (row["phase"],"tactics","strategy","decision_habits"):
            # Decision patterns require verified missed/allowed mates, never psychological guesses.
            forcing_omissions=[f for f in e["findings"] if f.get("motif") in ("missed_mate","allowed_mate","missed_short_mate","allowed_short_mate")]
            if (key=="strategy" and not e.get("concept_evidence")) or (key=="tactics" and not e["findings"]):
                continue
            group=groups[key]; group["samples"]+=1;group["games"].add(row["game_id"])
            group["updated_at"]=max(group["updated_at"] or 0,row["updated_at"])
            has_problem=(bool(forcing_omissions) if key=="decision_habits" else
                         (key=="tactics" and bool(e["findings"])) or e.get("loss_cp",0)>=120 or (key=="strategy" and e.get("concept_evidence")))
            if has_problem:
                group["evidence"].append({"position_id":row["id"],"game_id":row["game_id"],"ply":row["ply"]+1,"position_ply":row["ply"],"fen":row["fen"],"loss_cp":e["loss_cp"],"findings":e["findings"],"concept_evidence":e.get("concept_evidence",[]),"opening":row["opening"]})
    result=[]
    for group in groups.values():
        n=group["samples"]; errors=len(group["evidence"]); weak_games=len({e["game_id"] for e in group["evidence"]})
        status="insufficient_evidence" if n<6 or weak_games<3 else "candidate" if errors/n>=.2 else "no_repeated_signal"
        group.update(games=len(group["games"]), affected_games=weak_games, error_count=errors,
                     error_rate=round(errors/n,3) if n else None,status=status,
                     confidence=round(min(.85,weak_games/(weak_games+5)*n/(n+10)),3) if status=="candidate" else 0,
                     confidence_kind="heuristic_not_calibrated",window="all_saved_current_analyses",
                     interpretation="尚无可验证的战略/决策习惯证据" if group["name"] in ("strategy","decision_habits") and not errors else "统计候选，不是长期弱点定论")
        if group["name"]=="decision_habits" and errors:
            group["interpretation"]="重复遗漏可验证强制着的观察模式；不推断时间管理、注意力或心理原因。"
        if group["name"] in ("tactics","strategy"):
            group.update(status="insufficient_evidence",confidence=0,error_rate=None,
                         denominator_kind="opportunities_unknown",observed_events=errors,
                         interpretation="仅记录已发现事件，缺少完整机会分母，不能推断掌握率或长期弱点")
        else:
            group["denominator_kind"]="analysed_player_moves"
        result.append(group)
    attempts=db.one("SELECT COUNT(*) n,COALESCE(SUM(correct),0) correct,COALESCE(AVG(ms),0) mean_ms FROM attempt WHERE learner_id=?",(learner_id,))
    return {"schema_version":"learner-profile-v1","metrics":result,"practice":dict(attempts),"training":training.summary(learner_id),"games":games(learner_id),
            "memories":memories(learner_id),"updated_at":max((g["updated_at"] or 0 for g in result),default=0),
            "limitations":["至少三个不同棋局的重复证据才形成候选。","置信度为保守启发式；评价下降不证明心理原因。","战略和决策习惯缺少证据时保留未知。"]}


def memories(learner_id,query=""):
    rows=db.query("SELECT * FROM personal_memory WHERE learner_id=? ORDER BY updated_at DESC",(learner_id,))
    terms=re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]",query.lower())
    return [dict(r) for r in rows if not terms or any(t in r["text"].lower() for t in terms)]


def attach_comparison(learner_id,review_id,ply,record_id,result):
    """Only paired, available concept changes become strategic evidence."""
    evidence=[]
    if not result.get("quality",{}).get("errors"):
        for concept in result.get("coach",{}).get("concepts",[]):
            if not concept.get("available") or concept.get("kind")!="strategic":continue
            moves=concept.get("moves",{})
            if moves.get("positive",{}).get("trend")=="improved" and moves.get("negative",{}).get("trend")=="worsened":
                evidence.append({"name":concept["name"],"family":concept["family"],"analysis_record_id":record_id,
                                 "claim":"paired_immediate_rule_changes","scope":"this_decision_only"})
    with db.db() as conn:
        rows=conn.execute("SELECT p.id,p.evidence FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE g.learner_id=? AND g.review_id=? AND p.ply=?",(learner_id,review_id,ply-1)).fetchall()
        for row in rows:
            payload=json.loads(row["evidence"])
            if not payload.get("is_player"): continue
            payload.update(concept_evidence=evidence,comparison_record_id=record_id)
            conn.execute("UPDATE personal_position SET evidence=? WHERE id=?",(json.dumps(payload,ensure_ascii=False),row["id"]))


def weakness_priorities(learner_id):
    p=profile(learner_id);values=set()
    for metric in p["metrics"]:
        if metric["status"]!="candidate":continue
        if metric["name"]=="tactics":values.update(("forcing","capture","threats","king"))
        elif metric["name"]=="opening":values.add("development")
        for e in metric["evidence"]:
            values.update(c["name"] for c in e.get("concept_evidence",[]))
    return sorted(values)


def remove_review(learner_id,review_id):
    with db.db() as c:
        rows=c.execute("SELECT id FROM personal_game WHERE learner_id=? AND review_id=?",(learner_id,review_id)).fetchall()
        for r in rows:
            c.execute('DELETE FROM game_opening WHERE game_id=?',(r['id'],))
            for resource in c.execute("SELECT id,payload FROM learning_resource WHERE learner_id=? AND kind='game'",(learner_id,)).fetchall():
                if json.loads(resource['payload']).get('source_id')==r['id']:
                    c.execute("UPDATE learning_task SET status='archived',updated_at=? WHERE resource_id=? AND learner_id=?",(time.time(),resource['id'],learner_id))
                    c.execute('DELETE FROM learning_resource WHERE id=?',(resource['id'],))
            c.execute("DELETE FROM personal_position WHERE game_id=?",(r["id"],))
            c.execute("DELETE FROM personal_game WHERE id=?",(r["id"],))
        c.execute("DELETE FROM coach_analysis_record WHERE learner_id=? AND review_id=?",(learner_id,review_id))


def save_memory(learner_id,kind,text,memory_id=None):
    if kind not in ("preference","goal","important_dialogue") or not text.strip() or len(text)>4000:
        raise ValueError("记忆类型或文本不合法")
    with db.db() as conn:
        row=conn.execute("SELECT * FROM personal_memory WHERE id=? AND learner_id=?",(memory_id,learner_id)).fetchone() if memory_id else None
        if memory_id and not row:
            raise ValueError("记忆不存在")
        memory_id=memory_id or uuid.uuid4().hex; revision=row["revision"]+1 if row else 1;now=time.time()
        if row:
            conn.execute("INSERT INTO personal_memory_revision VALUES(?,?,?,?)",(memory_id,row["revision"],json.dumps(dict(row),ensure_ascii=False),now))
        conn.execute("INSERT INTO personal_memory VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET kind=excluded.kind,text=excluded.text,revision=excluded.revision,updated_at=excluded.updated_at",
                     (memory_id,learner_id,kind,text.strip(),"user_confirmed",revision,row["created_at"] if row else now,now))
    return {"id":memory_id,"revision":revision}


def delete_memory(learner_id,memory_id):
    with db.db() as conn:
        row=conn.execute("SELECT id FROM personal_memory WHERE id=? AND learner_id=?",(memory_id,learner_id)).fetchone()
        if not row:raise ValueError("记忆不存在")
        conn.execute("DELETE FROM personal_memory_revision WHERE memory_id=?",(memory_id,))
        conn.execute("DELETE FROM personal_memory WHERE id=? AND learner_id=?",(memory_id,learner_id))
    return {"deleted":True}


def search_positions(learner_id,fen=None,query="",phase=None,opening=None,mistake=None,limit=5,per_game_limit=None,offset=0):
    if phase not in (None,"opening","middlegame","endgame"):
        raise ValueError("阶段不合法")
    target=features(chess.Board(fen)) if fen else None
    rows=db.query("SELECT p.*,g.headers,g.player AS learner_side FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE g.learner_id=?",(learner_id,))
    found=[]
    terms=query.lower().split()
    for row in rows:
        e=json.loads(row["evidence"]); f=json.loads(row["features"])
        if phase and row["phase"]!=phase:continue
        if opening and opening.lower() not in row["opening"].lower():continue
        if mistake and mistake not in json.dumps(e,ensure_ascii=False):continue
        hay=(row["opening"]+row["phase"]+json.dumps(e,ensure_ascii=False)+json.dumps(f.get("tags",[]),ensure_ascii=False)).lower()
        if terms and not all(t in hay for t in terms):continue
        scores={"exact":0,"pawn_structure":0,"material":0,"phase":0,"query":len(terms),"structural_tags":0,"layout":0}
        if target:
            scores["exact"]=10*int(f["position_key"]==target["position_key"])
            scores["phase"]=int(f["phase"]==target["phase"])
            for side in ("white","black"):
                a,b=set(f["pawns"][side]),set(target["pawns"][side]);scores["pawn_structure"]+=len(a&b)/max(1,len(a|b))
                scores["material"]+=sum(min(f["pieces"][side][p],n) for p,n in target["pieces"][side].items())/16
            scores["structural_tags"]=len(set(f.get("tags",[]))&set(target["tags"]))/max(1,len(set(f.get("tags",[]))|set(target["tags"])))
            scores["layout"]=sum(p==target["layout"].get(s) for s,p in f.get("layout",{}).items())/32
        h=json.loads(row['headers'])
        found.append({"id":row["id"],"game_date":h.get("UTCDate") or h.get("Date"),"learner_side":row["learner_side"],"game_id":row["game_id"],"ply":row["ply"],"fen":row["fen"],"phase":row["phase"],"opening":row["opening"],"evidence":e,"score":round(sum(scores.values()),4),"score_components":scores})
    found.sort(key=lambda r:(-r["score"],r["id"]))
    # Avoid five identical opening positions from one game monopolising Top-5.
    selected=[];seen=set();game_counts={}
    for r in found:
        key=(r["game_id"]," ".join(r["fen"].split()[:4]))
        if key in seen:continue
        if per_game_limit is not None and game_counts.get(r['game_id'],0)>=per_game_limit:continue
        game_counts[r['game_id']]=game_counts.get(r['game_id'],0)+1
        seen.add(key);selected.append(r)
        if len(selected)>offset+min(20,max(1,limit)):break
    exact_games={r["game_id"] for r in found if r["score_components"]["exact"]==10}
    return {"items":selected[offset:offset+limit],"has_more":len(selected)>offset+limit,"offset":offset,"method":"deterministic_structure_and_evidence","total_candidates":len(found),
            "total_exact_games":len(exact_games) if target else None}
