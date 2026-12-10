"""Cancellable process boundary for trusted chess computations only."""
import json
import sys
import chess.engine
from . import engine, engine_service, review, move_explanation


def main():
    data=json.load(sys.stdin)
    try:
        operation=data["operation"]
        if operation=="position":
            board=engine_service.replay(data.get("initial"),data.get("history",[]),data.get("fen"))
            from .coach_analysis import overview
            if board.is_game_over(claim_draw=False):
                result={"status":"finished","fen":board.fen(),"result":board.result(),"features":overview(board.fen())}
            else:
                result=engine_service.analyse_position(
                    data.get("fen"), initial=data.get("initial"), history=data.get("history",[]),
                    depth=data.get("depth", engine_service.DEFAULT_REVIEW_DEPTH),
                    multipv=1, use_cache=True, priority="realtime")
                result["features"]=overview(board.fen())
        elif operation=="comparison":
            result=move_explanation._explain_complete(data["fen"],data["recommended"],data["played"],
                initial=data.get("initial"),history=data.get("history",[]),depth=data.get("depth",20),reply_counts=(1,1))
        elif operation=="game":
            result=review.analyze_pgn(data["pgn"],data["player"],learner_id=data["learner_id"],engine_depth=data.get("depth",engine_service.DEFAULT_REVIEW_DEPTH))
        else:
            raise ValueError("未知计算操作")
        print(json.dumps({"ok":True,"result":result},ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"ok":False,"error":f"{type(exc).__name__}: {exc}"},ensure_ascii=False))
    finally:
        engine.shutdown()


if __name__=="__main__":main()
