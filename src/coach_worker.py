"""Cancellable process boundary for trusted chess computations only."""
import json
import sys
import chess.engine
from . import engine, review, move_explanation


def main():
    data=json.load(sys.stdin)
    try:
        operation=data["operation"]
        if operation=="position":
            board=engine._replay_history(data["initial"],data.get("history",[]))
            from .coach_analysis import overview
            eng=engine._get()
            if board.is_game_over():
                result={"status":"finished","fen":board.fen(),"result":board.result(),"features":overview(board.fen())}
            elif eng is None:
                result={"status":"unavailable","fen":board.fen()}
            else:
                with engine._lock:
                    raw=eng.analyse(board,chess.engine.Limit(time=.6),game=object())
                result={"status":"ok","fen":board.fen(),"analysis":engine.serialise_info(raw),
                        "engine_id":dict(eng.id),"features":overview(board.fen()),"search":{"time_s":.6,"history_preserved":True}}
        elif operation=="comparison":
            result=move_explanation._explain_complete(data["fen"],data["recommended"],data["played"],
                initial=data.get("initial"),history=data.get("history",[]),depth=data.get("depth",10),reply_counts=(1,1))
        elif operation=="game":
            result=review.analyze_pgn(data["pgn"],data["player"],learner_id=data["learner_id"],engine_depth=data.get("depth",10))
        else:
            raise ValueError("未知计算操作")
        print(json.dumps({"ok":True,"result":result},ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"ok":False,"error":f"{type(exc).__name__}: {exc}"},ensure_ascii=False))
    finally:
        engine.shutdown()


if __name__=="__main__":main()
