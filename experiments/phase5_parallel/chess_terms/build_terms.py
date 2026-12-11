"""Build ``terms.json`` -- the reviewable Chinese/English chess term table.

Design notes
------------
* The table below is the single source of truth. ``terms.json`` is generated from
  it so every entry carries machine-checked provenance instead of a hand-typed
  claim: English names are matched against the downloaded datasets (Lichess
  ``chess-openings`` TSVs and the Lichess puzzle-theme XML shipped in
  ``chess_kb_collection.zip``), Chinese names are matched against the project's
  own vocabulary (``src/knowledge.py`` ``THEME_CN`` / ``KPS`` and
  ``src/openings.py``).
* Anything that cannot be matched to an existing source is labelled
  ``human_maintained`` -- it is *not* presented as coming from a dataset.
* Relations are deliberately split:
    - surface synonyms  -> ``aliases`` (same concept, different spelling)
    - related concepts  -> ``relations.related``
    - sub/super concepts -> ``relations.broader`` / ``relations.narrower``
  A concrete variation (e.g. Najdorf) is never an alias of its opening family;
  it is a *narrower* term. This is asserted by ``validate()``.

Run:  python experiments/phase5_parallel/chess_terms/build_terms.py
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ZIP = ROOT / "chess_kb_collection.zip"
OUT = HERE / "terms.json"

sys.path.insert(0, str(ROOT))
from src import knowledge, openings  # noqa: E402

SCHEMA = "chess-terms-v1"
VERSION = "2026-12-11.1"

DATASET_OPENINGS = "chess_kb_collection.zip!raw/openings/{a,b,c,d,e}.tsv"
DATASET_THEMES = "chess_kb_collection.zip!raw/themes/source.xml"
PROJECT_VOCAB = "src/knowledge.py, src/openings.py"

CATEGORIES = {
    "rule": {"zh": "规则与基础", "en": "Rules and basics"},
    "phase": {"zh": "局面阶段", "en": "Game phase"},
    "tactic": {"zh": "战术", "en": "Tactics"},
    "strategy": {"zh": "战略", "en": "Strategy"},
    "mate": {"zh": "杀法", "en": "Checkmate pattern"},
    "endgame": {"zh": "残局", "en": "Endgame"},
    "opening": {"zh": "开局", "en": "Opening"},
}


# ---------------------------------------------------------------------------
# Dataset readers (streaming, no extraction)
# ---------------------------------------------------------------------------
def read_openings() -> dict[str, str]:
    """Full official opening name -> ECO code. Streamed member by member."""
    names: dict[str, str] = {}
    with zipfile.ZipFile(ZIP) as z:
        names_in_zip = set(z.namelist())
        for letter in "abcde":
            member = f"raw/openings/{letter}.tsv"
            if member not in names_in_zip:  # guard against a changed archive layout
                raise SystemExit(f"missing dataset member: {member}")
            with z.open(member) as fh:
                for line in fh.read().decode("utf-8-sig").splitlines()[1:]:
                    if not line.strip():
                        continue
                    parts = line.split("\t")
                    if len(parts) < 2:
                        continue
                    names.setdefault(parts[1], parts[0])
    return names


def read_themes() -> dict[str, str]:
    """Lichess puzzle theme id -> English display name."""
    with zipfile.ZipFile(ZIP) as z:
        with z.open("raw/themes/source.xml") as fh:
            root = ElementTree.parse(fh).getroot()
    out: dict[str, str] = {}
    for node in root.findall("string"):
        key = node.get("name") or ""
        if not key or key.endswith("Description"):
            continue
        out[key] = (node.text or "").strip()
    return out


# ---------------------------------------------------------------------------
# Term table
# ---------------------------------------------------------------------------
def T(tid, zh, en, cat, kind="concept", zh_alias=(), en_alias=(), theme=None, kp=None,
      dataset=None, broader=None, related=(), note=None, ambiguous=False, slug=None):
    return {
        "id": tid, "zh": zh, "en": en, "category": cat, "kind": kind,
        "zh_alias": list(zh_alias), "en_alias": list(en_alias),
        "theme": theme, "kp": kp, "dataset": dataset,
        "broader": broader, "related": list(related), "note": note,
        "ambiguous": ambiguous, "slug": slug,
    }


TERMS = [
    # ---------------- 局面阶段 ----------------
    T("phase.opening", "开局", "Opening", "phase", "phase", theme="opening", kp="k09",
      en_alias=["openings"],
      note="指对局的前 10-15 回合；与具体开局名称不同，后者见 opening.* 条目。"),
    T("phase.middlegame", "中局", "Middlegame", "phase", "phase", theme="middlegame", kp="k15"),
    T("phase.endgame", "残局", "Endgame", "phase", "phase", theme="endgame"),

    # ---------------- 规则与基础 ----------------
    T("rule.check", "将军", "Check", "rule", zh_alias=["将军了"], en_alias=["check"],
      note="Lichess 主题表没有独立的 check 主题，此条不绑定主题。"),
    T("rule.checkmate", "将杀", "Checkmate", "rule", theme="mate",
      zh_alias=["将死", "杀棋"], en_alias=["checkmate"]),
    T("rule.castling", "易位", "Castling", "rule", theme="castling",
      zh_alias=["王车易位"], en_alias=["castle"]),
    T("rule.castling_short", "短易位", "Short castling", "rule", theme="shortCastling",
      zh_alias=["王翼易位"], en_alias=["kingside castling"], broader="rule.castling"),
    T("rule.castling_long", "长易位", "Long castling", "rule", theme="longCastling",
      zh_alias=["后翼易位"], en_alias=["queenside castling"], broader="rule.castling"),
    T("rule.en_passant", "吃过路兵", "En passant", "rule", theme="enPassant",
      en_alias=["en-passant"]),
    T("rule.promotion", "升变", "Promotion", "rule", theme="promotion",
      zh_alias=["兵升变"], en_alias=["queening"]),
    T("rule.underpromotion", "低升变", "Underpromotion", "rule", theme="underPromotion",
      zh_alias=["弱升变"], en_alias=["under-promotion"], related=("rule.promotion",),
      note="升变为马/象/车而非后。与升变是并列概念，不是同义词。"),
    T("rule.stalemate", "逼和", "Stalemate", "rule", zh_alias=["僵局"],
      note="无子可动且未被将军判和；与「和棋」是下位关系。"),
    T("rule.draw", "和棋", "Draw", "rule", zh_alias=["和局"], en_alias=["draw"],
      related=("rule.stalemate",)),

    # ---------------- 战术 ----------------
    T("tactic.double_attack", "双重攻击", "Double attack", "tactic",
      en_alias=["double attacks"], related=("tactic.fork",),
      note="上位概念：同时攻击两个目标，包含击双、闪击、牵制等手段。"),
    T("tactic.fork", "击双", "Fork", "tactic", theme="fork", kp="k06",
      zh_alias=["叉子", "双叉", "捉双"], broader="tactic.double_attack"),
    T("tactic.pin", "牵制", "Pin", "tactic", theme="pin", kp="k07"),
    T("tactic.pin_absolute", "绝对牵制", "Absolute pin", "tactic",
      en_alias=["absolute pins"], broader="tactic.pin"),
    T("tactic.pin_relative", "相对牵制", "Relative pin", "tactic",
      en_alias=["relative pins"], broader="tactic.pin"),
    T("tactic.skewer", "串击", "Skewer", "tactic", theme="skewer",
      zh_alias=["穿击"], related=("tactic.pin",),
      note="与牵制方向相反：大子在前、被保护的小目标在后。中文另有「穿透攻击」的说法，未收录。"),
    T("tactic.discovered_attack", "闪击", "Discovered attack", "tactic",
      theme="discoveredAttack", kp="k11", zh_alias=["闪露攻击"]),
    T("tactic.discovered_check", "闪将", "Discovered check", "tactic",
      theme="discoveredCheck", broader="tactic.discovered_attack"),
    T("tactic.double_check", "双将", "Double check", "tactic", theme="doubleCheck",
      related=("tactic.discovered_check",)),
    T("tactic.hanging_piece", "白吃子", "Hanging piece", "tactic", theme="hangingPiece",
      kp="k08", zh_alias=["悬子", "无保护子"]),
    T("tactic.capturing_defender", "消除保护", "Capture the defender", "tactic",
      theme="capturingDefender", kp="k12", zh_alias=["清除保护子"]),
    T("tactic.deflection", "引离", "Deflection", "tactic", theme="deflection", kp="k13",
      zh_alias=["调离"]),
    T("tactic.attraction", "引入", "Attraction", "tactic", theme="attraction", kp="k13",
      zh_alias=["诱入"], en_alias=["decoy"]),
    T("tactic.intermezzo", "过渡着", "Intermezzo", "tactic", theme="intermezzo", kp="k14",
      zh_alias=["中间着", "中间棋"], en_alias=["zwischenzug", "in-between move"]),
    T("tactic.clearance", "腾挪", "Clearance", "tactic", theme="clearance", kp="k14",
      zh_alias=["清道"]),
    T("tactic.interference", "拦截", "Interference", "tactic", theme="interference",
      zh_alias=["挡隔"]),
    T("tactic.overloading", "过载", "Overloading", "tactic", theme="overloading",
      zh_alias=["过载子"], en_alias=["overloaded piece"]),
    T("tactic.xray", "X 光", "X-Ray attack", "tactic", theme="xRayAttack",
      zh_alias=["X光", "X光攻击", "透视"], en_alias=["xray attack", "x-ray"]),
    T("tactic.sacrifice", "弃子", "Sacrifice", "tactic", theme="sacrifice",
      zh_alias=["牺牲"]),
    T("tactic.trapped_piece", "困子", "Trapped piece", "tactic", theme="trappedPiece",
      kp="k17", zh_alias=["被困的子"]),
    T("tactic.quiet_move", "静着", "Quiet move", "tactic", theme="quietMove",
      zh_alias=["安静着法"]),
    T("tactic.defensive_move", "防守着", "Defensive move", "tactic", theme="defensiveMove",
      zh_alias=["防守着法"]),

    # ---------------- 战略 ----------------
    T("strategy.pawn_structure", "兵形", "Pawn structure", "strategy",
      zh_alias=["兵型", "兵结构"], en_alias=["pawn skeleton"]),
    T("strategy.isolated_pawn", "孤兵", "Isolated pawn", "strategy", kp="k20",
      zh_alias=["孤立的兵"], en_alias=["isolani"], broader="strategy.pawn_structure"),
    T("strategy.doubled_pawns", "叠兵", "Doubled pawns", "strategy", kp="k20",
      zh_alias=["重叠兵"], en_alias=["doubled pawn"], broader="strategy.pawn_structure"),
    T("strategy.backward_pawn", "落后兵", "Backward pawn", "strategy", kp="k20",
      broader="strategy.pawn_structure"),
    T("strategy.passed_pawn", "通路兵", "Passed pawn", "strategy",
      note=("项目 THEME_CN 把 Lichess 的 advancedPawn 译作「通路兵」，但 advancedPawn 指"
            "深入对方阵地的兵，与 passed pawn 不是同一概念，故本条不绑定该主题。")),
    T("strategy.outpost", "前哨", "Outpost", "strategy", kp="k16",
      zh_alias=["前哨站", "前哨格"]),
    T("strategy.weak_square", "弱格", "Weak square", "strategy", kp="k16",
      zh_alias=["弱点格"]),
    T("strategy.open_file", "开放线", "Open file", "strategy", kp="k15"),
    T("strategy.half_open_file", "半开放线", "Half-open file", "strategy",
      en_alias=["semi-open file"], related=("strategy.open_file",)),
    T("strategy.two_bishops", "双象", "Bishop pair", "strategy", kp="k21",
      en_alias=["two bishops"],
      note="指双象对马象/双马的优势，与杀法「双象杀」不同，勿混。"),
    T("strategy.initiative", "主动权", "Initiative", "strategy", zh_alias=["主动"]),
    T("strategy.tempo", "先手", "Tempo", "strategy", ambiguous=True,
      note="中文「先手」既可指先行之利，也可指一着棋的节奏（tempo）；英文 tempo 也可能指走子单位。"),
    T("strategy.space", "空间", "Space", "strategy", zh_alias=["空间优势"]),

    # ---------------- 杀法 ----------------
    T("mate.mate_in_1", "一步杀", "Mate in 1", "mate", theme="mateIn1", kp="k03",
      en_alias=["mate in one"]),
    T("mate.mate_in_2", "两步杀", "Mate in 2", "mate", theme="mateIn2",
      en_alias=["mate in two"]),
    T("mate.mate_in_3", "三步杀", "Mate in 3", "mate", theme="mateIn3",
      en_alias=["mate in three"]),
    T("mate.back_rank", "底线杀", "Back rank mate", "mate", theme="backRankMate",
      kp="k10", zh_alias=["底线将杀", "后门杀"], en_alias=["back-rank mate"]),
    T("mate.smothered", "闷杀", "Smothered mate", "mate", theme="smotheredMate", kp="k19"),
    T("mate.arabian", "阿拉伯杀", "Arabian mate", "mate", theme="arabianMate", kp="k19"),
    T("mate.anastasia", "阿纳斯塔西娅杀", "Anastasia's mate", "mate",
      theme="anastasiaMate", kp="k19", zh_alias=["阿纳斯塔西娅将杀"]),
    T("mate.boden", "博登杀", "Boden's mate", "mate", theme="bodenMate", kp="k19"),
    T("mate.dovetail", "燕尾杀", "Dovetail mate", "mate", theme="dovetailMate", kp="k19"),
    T("mate.hook", "钩子杀", "Hook mate", "mate", theme="hookMate", kp="k19"),
    T("mate.kill_box", "杀箱", "Kill box mate", "mate", theme="killBoxMate", kp="k19"),
    T("mate.support", "支撑杀", "Support mate", "mate", theme="supportMate", kp="k19"),
    T("mate.double_bishop", "双象杀", "Double bishop mate", "mate",
      theme="doubleBishopMate", kp="k19", related=("strategy.two_bishops",),
      note="杀法名称；与战略概念「双象」（bishop pair）不同。"),

    # ---------------- 残局 ----------------
    T("endgame.opposition", "对王", "Opposition", "endgame", kp="k22",
      related=("endgame.zugzwang",)),
    T("endgame.key_square", "关键格", "Key square", "endgame", kp="k22",
      en_alias=["critical square"]),
    T("endgame.lucena", "卢塞纳局面", "Lucena position", "endgame", kp="k23",
      zh_alias=["卢塞纳", "架桥"], en_alias=["lucena"]),
    T("endgame.philidor", "菲利多尔局面", "Philidor position", "endgame", kp="k23",
      zh_alias=["菲利多尔"], en_alias=["philidor"],
      note="与开局「菲利多尔防御」同名的两个不同概念，查询时需按上下文区分。"),
    T("endgame.fortress", "堡垒", "Fortress", "endgame", zh_alias=["堡垒局面"],
      related=("rule.draw",)),
    T("endgame.perpetual_check", "长将", "Perpetual check", "endgame",
      theme="perpetualCheck", kp="k24"),
    T("endgame.zugzwang", "楚茨旺格", "Zugzwang", "endgame", theme="zugzwang", kp="k24",
      zh_alias=["楚格茨旺格", "逼走"], related=("endgame.opposition",)),
    T("endgame.pawn_endgame", "兵残局", "Pawn endgame", "endgame", theme="pawnEndgame",
      kp="k22", en_alias=["king and pawn endgame"], broader="phase.endgame"),
    T("endgame.rook_endgame", "车残局", "Rook endgame", "endgame", theme="rookEndgame",
      kp="k23", broader="phase.endgame"),
    T("endgame.queen_endgame", "后残局", "Queen endgame", "endgame",
      theme="queenEndgame", kp="k24", broader="phase.endgame"),
    T("endgame.bishop_endgame", "象残局", "Bishop endgame", "endgame",
      theme="bishopEndgame", kp="k21", broader="phase.endgame"),
    T("endgame.knight_endgame", "马残局", "Knight endgame", "endgame",
      theme="knightEndgame", broader="phase.endgame"),

    # ---------------- 开局：体系 ----------------
    T("opening.italian", "意大利开局", "Italian Game", "opening", "opening_family",
      dataset="Italian Game", slug="italian"),
    T("opening.spanish", "西班牙开局", "Ruy Lopez", "opening", "opening_family",
      dataset="Ruy Lopez", slug="spanish", zh_alias=["路易·洛佩斯开局"],
      en_alias=["Spanish Game", "Spanish Opening"],
      note="英文资料里 Ruy Lopez 与 Spanish Game 同为该开局的名称。"),
    T("opening.two_knights", "双马防御", "Two Knights Defense", "opening",
      "opening_variation", dataset="Italian Game: Two Knights Defense",
      broader="opening.italian", zh_alias=["双马防御开局"],
      note="在 Lichess 数据中是意大利开局下的分支，故记为变例而非独立体系。"),
    T("opening.fried_liver", "炸肝进攻", "Fried Liver Attack", "opening",
      "opening_variation", dataset="Italian Game: Two Knights Defense, Fried Liver Attack",
      broader="opening.two_knights", zh_alias=["油炸肝脏进攻"]),
    T("opening.evans_gambit", "埃文斯弃兵", "Evans Gambit", "opening",
      "opening_variation", dataset="Italian Game: Evans Gambit", broader="opening.italian"),
    T("opening.berlin", "柏林防御", "Berlin Defense", "opening", "opening_variation",
      dataset="Ruy Lopez: Berlin Defense", broader="opening.spanish"),
    T("opening.morphy_defense", "莫菲防御", "Morphy Defense", "opening",
      "opening_variation", dataset="Ruy Lopez: Morphy Defense", broader="opening.spanish"),
    T("opening.scotch", "苏格兰开局", "Scotch Game", "opening", "opening_family",
      dataset="Scotch Game"),
    T("opening.four_knights", "四马开局", "Four Knights Game", "opening",
      "opening_family", dataset="Four Knights Game", slug="four"),
    T("opening.petrov", "俄罗斯防御", "Petrov's Defense", "opening", "opening_family",
      dataset="Petrov's Defense", slug="petrov",
      zh_alias=["彼得罗夫防御", "彼得罗夫"], en_alias=["Russian Game", "Petroff Defense"]),
    T("opening.sicilian", "西西里防御", "Sicilian Defense", "opening", "opening_family",
      dataset="Sicilian Defense", slug="sicilian"),
    T("opening.najdorf", "纳道尔夫变例", "Sicilian Defense: Najdorf Variation", "opening",
      "opening_variation", dataset="Sicilian Defense: Najdorf Variation",
      broader="opening.sicilian", zh_alias=["纳道尔夫", "纳依道夫变例"],
      note="是西西里防御的一个变例，不能当作西西里防御的同义词。"),
    T("opening.dragon", "龙式变例", "Sicilian Defense: Dragon Variation", "opening",
      "opening_variation", dataset="Sicilian Defense: Dragon Variation",
      broader="opening.sicilian", zh_alias=["龙式", "龙变"],
      note="西西里防御的变例；与「加速龙式」等其他分支并列。"),
    T("opening.alapin", "阿拉平变例", "Sicilian Defense: Alapin Variation", "opening",
      "opening_variation", dataset="Sicilian Defense: Alapin Variation",
      broader="opening.sicilian", zh_alias=["阿拉平"]),
    T("opening.rossolimo", "罗索利莫变例",
      "Sicilian Defense: Nyezhmetdinov-Rossolimo Attack", "opening",
      "opening_variation", dataset="Sicilian Defense: Nyezhmetdinov-Rossolimo Attack",
      broader="opening.sicilian", zh_alias=["罗斯索利莫", "罗索利莫"],
      note="项目 openings.py 写作「罗斯索利莫」，通行译名「罗索利莫」，两者都收录为别名。"),
    T("opening.french", "法兰西防御", "French Defense", "opening", "opening_family",
      dataset="French Defense", slug="french"),
    T("opening.winawer", "温纳维尔变例", "French Defense: Winawer Variation", "opening",
      "opening_variation", dataset="French Defense: Winawer Variation",
      broader="opening.french", zh_alias=["温纳维尔"]),
    T("opening.caro_kann", "卡罗康防御", "Caro-Kann Defense", "opening", "opening_family",
      dataset="Caro-Kann Defense", slug="caro", zh_alias=["卡罗-康防御", "卡罗康"]),
    T("opening.panov", "潘诺夫进攻", "Caro-Kann Defense: Panov Attack", "opening",
      "opening_variation", dataset="Caro-Kann Defense: Panov Attack",
      broader="opening.caro_kann", zh_alias=["潘诺夫攻法", "潘诺夫变例"]),
    T("opening.scandinavian", "斯堪的纳维亚防御", "Scandinavian Defense", "opening",
      "opening_family", dataset="Scandinavian Defense", slug="scandi",
      zh_alias=["斯堪地那维亚防御", "斯堪的纳维亚开局"]),
    T("opening.queens_gambit", "后翼弃兵", "Queen's Gambit", "opening", "opening_family",
      dataset="Queen's Gambit", slug="qg", en_alias=["Queens Gambit"]),
    T("opening.qgd", "拒绝后翼弃兵", "Queen's Gambit Declined", "opening",
      "opening_variation", dataset="Queen's Gambit Declined",
      broader="opening.queens_gambit", zh_alias=["后翼弃兵拒绝", "QGD"]),
    T("opening.qga", "接受后翼弃兵", "Queen's Gambit Accepted", "opening",
      "opening_variation", dataset="Queen's Gambit Accepted",
      broader="opening.queens_gambit", zh_alias=["后翼弃兵接受", "QGA"]),
    T("opening.slav", "斯拉夫防御", "Slav Defense", "opening", "opening_variation",
      dataset="Slav Defense", broader="opening.queens_gambit",
      note="常与拒绝后翼弃兵并列讲授；本表按 1.d4 d5 2.c4 c6 归入后翼弃兵家族。"),
    T("opening.semi_slav", "半斯拉夫防御", "Semi-Slav Defense", "opening",
      "opening_variation", dataset="Semi-Slav Defense",
      broader="opening.queens_gambit", zh_alias=["半斯拉夫"]),
    T("opening.tarrasch", "塔拉什防御", "Tarrasch Defense", "opening",
      "opening_variation", dataset="Tarrasch Defense",
      broader="opening.queens_gambit", zh_alias=["塔拉什"]),
    T("opening.london", "伦敦体系", "London System", "opening", "opening_family",
      dataset="London System", slug="london", zh_alias=["伦敦系统"]),
    T("opening.indian", "印度防御", "Indian Defense", "opening", "opening_family",
      dataset="Indian Defense", slug="indian"),
    T("opening.nimzo_indian", "尼姆佐印度防御", "Nimzo-Indian Defense", "opening",
      "opening_variation", dataset="Nimzo-Indian Defense", broader="opening.indian",
      zh_alias=["尼姆佐-印度防御", "尼姆佐印度"]),
    T("opening.kings_indian", "王翼印度防御", "King's Indian Defense", "opening",
      "opening_variation", dataset="King's Indian Defense", broader="opening.indian",
      zh_alias=["王翼印度", "KID"]),
    T("opening.queens_indian", "后翼印度防御", "Queen's Indian Defense", "opening",
      "opening_variation", dataset="Queen's Indian Defense", broader="opening.indian",
      zh_alias=["后翼印度", "QID"]),
    T("opening.bogo_indian", "波戈印度防御", "Bogo-Indian Defense", "opening",
      "opening_variation", dataset="Bogo-Indian Defense", broader="opening.indian",
      zh_alias=["波戈-印度防御", "博戈印度防御"]),
    T("opening.grunfeld", "格林菲尔德防御", "Grünfeld Defense", "opening",
      "opening_family", dataset="Grünfeld Defense",
      zh_alias=["格林费尔德防御", "格林菲尔德"], related=("opening.indian",),
      note="多数中文教材把格林菲尔德归入印度防御大类，Lichess 数据中它是独立体系，故记为并列而非下位。"),
    T("opening.catalan", "卡塔兰开局", "Catalan Opening", "opening", "opening_family",
      dataset="Catalan Opening", zh_alias=["卡塔龙开局", "卡塔兰"]),
    T("opening.reti", "列蒂开局", "Réti Opening", "opening", "opening_family",
      dataset="Réti Opening", zh_alias=["雷蒂开局", "列蒂"]),
    T("opening.english", "英国式开局", "English Opening", "opening", "opening_family",
      dataset="English Opening", slug="english", zh_alias=["英国式", "英式开局"]),
    T("opening.dutch", "荷兰防御", "Dutch Defense", "opening", "opening_family",
      dataset="Dutch Defense", zh_alias=["荷兰防御开局"]),
    T("opening.benoni", "别诺尼防御", "Benoni Defense", "opening", "opening_family",
      dataset="Benoni Defense", zh_alias=["贝诺尼防御", "别诺尼"]),
    T("opening.benko", "本柯弃兵", "Benko Gambit", "opening", "opening_variation",
      dataset="Benko Gambit", broader="opening.benoni", zh_alias=["本柯"]),
    T("opening.alekhine", "阿廖欣防御", "Alekhine Defense", "opening", "opening_family",
      dataset="Alekhine Defense", zh_alias=["阿列亨防御", "阿廖欣"]),
    T("opening.vienna", "维也纳开局", "Vienna Game", "opening", "opening_family",
      dataset="Vienna Game", zh_alias=["维也纳"]),
    T("opening.kings_gambit", "王翼弃兵", "King's Gambit", "opening", "opening_family",
      dataset="King's Gambit", zh_alias=["王翼弃兵开局"]),
    T("opening.philidor_defense", "菲利多尔防御", "Philidor Defense", "opening",
      "opening_family", dataset="Philidor Defense",
      note="与残局「菲利多尔局面」同名，含义不同。"),
    T("opening.pirc", "皮尔茨防御", "Pirc Defense", "opening", "opening_family",
      dataset="Pirc Defense", zh_alias=["皮尔茨"]),
    T("opening.modern", "现代防御", "Modern Defense", "opening", "opening_family",
      dataset="Modern Defense"),
    T("opening.trompowsky", "特罗姆波夫斯基攻击", "Trompowsky Attack", "opening",
      "opening_family", dataset="Trompowsky Attack", zh_alias=["特罗姆波夫斯基"]),
    T("opening.queen_pawn_game", "后兵开局", "Queen's Pawn Game", "opening",
      "opening_family", dataset="Queen's Pawn Game", zh_alias=["后兵"]),
    T("opening.kings_indian_attack", "王翼印度进攻", "King's Indian Attack", "opening",
      "opening_family", dataset="King's Indian Attack", zh_alias=["王翼印度进攻体系"],
      note="白方的布阵体系，与黑方的「王翼印度防御」不是同一概念。"),
    T("opening.nimzowitsch_defense", "尼姆佐维奇防御", "Nimzowitsch Defense", "opening",
      "opening_family", dataset="Nimzowitsch Defense", zh_alias=["尼姆佐维奇"]),
]


# ---------------------------------------------------------------------------
# Build + validate
# ---------------------------------------------------------------------------
ID_RE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9_]+$")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").strip()


def build() -> dict:
    dataset_names = read_openings()
    themes = read_themes()
    kp_by_id = knowledge.KP_BY_ID
    project_openings = {o["id"]: o for o in openings.OPENINGS}
    theme_cn = knowledge.THEME_CN

    by_id: dict[str, dict] = {}
    terms: list[dict] = []
    missing_dataset: list[str] = []
    missing_theme: list[str] = []

    for raw in TERMS:
        tid = raw["id"]
        zh, en = _norm(raw["zh"]), _norm(raw["en"])

        # ---- provenance: English ----
        eco = None
        if raw["dataset"]:
            eco = dataset_names.get(raw["dataset"])
            if eco is None:
                missing_dataset.append(f"{tid}: {raw['dataset']}")
        theme_en = themes.get(raw["theme"]) if raw["theme"] else None
        if raw["theme"] and theme_en is None:
            missing_theme.append(f"{tid}: {raw['theme']}")

        if eco and _norm(raw["dataset"]) == en:
            en_origin = {"origin": "dataset_verbatim",
                         "ref": f"{DATASET_OPENINGS} -> {eco} {raw['dataset']}"}
        elif theme_en and _norm(theme_en).lower() == en.lower():
            en_origin = {"origin": "dataset_verbatim",
                         "ref": f"{DATASET_THEMES} -> {raw['theme']}"}
        else:
            en_origin = {"origin": "human_maintained", "ref": PROJECT_VOCAB + " (人工整理的英文名)"}

        # ---- provenance: Chinese ----
        zh_origin = None
        if raw["theme"] and theme_cn.get(raw["theme"]) == zh:
            zh_origin = {"origin": "project_code_verbatim",
                         "ref": f"src/knowledge.py THEME_CN[{raw['theme']!r}]"}
        elif raw["slug"] and project_openings.get(raw["slug"], {}).get("name") == zh:
            zh_origin = {"origin": "project_code_verbatim",
                         "ref": f"src/openings.py DATA[{raw['slug']!r}]"}
        elif raw["kp"] and raw["kp"] in kp_by_id and zh in kp_by_id[raw["kp"]]["name"]:
            zh_origin = {"origin": "project_code_verbatim",
                         "ref": f"src/knowledge.py KPS[{raw['kp']!r}].name"}
        else:
            zh_origin = {"origin": "human_maintained",
                         "ref": PROJECT_VOCAB + " (人工维护的中文译名)"}

        # ---- links ----
        if raw["kp"] and raw["kp"] not in kp_by_id:
            raise SystemExit(f"unknown knowledge point in {tid}: {raw['kp']}")
        if raw["slug"] and raw["slug"] not in project_openings:
            raise SystemExit(f"unknown opening slug in {tid}: {raw['slug']}")

        term = {
            "id": tid,
            "zh": zh,
            "en": en,
            "aliases": {"zh": [_norm(a) for a in raw["zh_alias"]],
                        "en": [_norm(a) for a in raw["en_alias"]]},
            "category": raw["category"],
            "kind": raw["kind"],
            "relations": {"broader": raw["broader"], "narrower": [],
                          "related": list(raw["related"])},
            "links": {"theme": raw["theme"],
                      "theme_in_package": bool(theme_en),
                      "knowledge_point": raw["kp"],
                      "project_opening": raw["slug"], "dataset_eco": eco,
                      "dataset_name": raw["dataset"]},
            "provenance": {
                "zh": zh_origin,
                "en": en_origin,
                "aliases": {"origin": "human_maintained",
                            "ref": "experiments/phase5_parallel/chess_terms/ (人工整理)"},
            },
            "flags": {"ambiguous": bool(raw["ambiguous"])},
            "note": raw["note"],
        }
        if tid in by_id:
            raise SystemExit(f"duplicate term id: {tid}")
        by_id[tid] = term
        terms.append(term)

    # ---- relations ----
    for term in terms:
        b = term["relations"]["broader"]
        if b:
            if b not in by_id:
                raise SystemExit(f"{term['id']}: unknown broader {b}")
            by_id[b]["relations"]["narrower"].append(term["id"])
    for term in terms:
        for r in term["relations"]["related"]:
            if r not in by_id:
                raise SystemExit(f"{term['id']}: unknown related {r}")
            term["relations"]["related"] = sorted(set(term["relations"]["related"]))
    # related must be symmetric
    for term in terms:
        for r in term["relations"]["related"]:
            if term["id"] not in by_id[r]["relations"]["related"]:
                by_id[r]["relations"]["related"] = sorted(
                    set(by_id[r]["relations"]["related"]) | {term["id"]})
    for term in terms:
        term["relations"]["narrower"].sort()

    # ---- alias table + conflicts ----
    alias_owner: dict[tuple[str, str], list[str]] = {}
    for term in terms:
        for lang, key in (("zh", "zh"), ("en", "en")):
            names = [term[key]] + term["aliases"][key]
            for name in names:
                alias_owner.setdefault((lang, name.casefold()), []).append(term["id"])
    conflicts = [
        {"lang": lang, "alias": alias, "terms": sorted(set(owners))}
        for (lang, alias), owners in alias_owner.items() if len(set(owners)) > 1
    ]
    conflicts.sort(key=lambda c: (c["lang"], c["alias"]))

    stats = {
        "terms": len(terms),
        "by_category": {},
        "by_kind": {},
        "with_theme": sum(1 for t in terms if t["links"]["theme"]),
        "with_knowledge_point": sum(1 for t in terms if t["links"]["knowledge_point"]),
        "with_dataset": sum(1 for t in terms if t["links"]["dataset_name"]),
        "human_maintained_zh": sum(1 for t in terms
                                   if t["provenance"]["zh"]["origin"] == "human_maintained"),
        "human_maintained_en": sum(1 for t in terms
                                   if t["provenance"]["en"]["origin"] == "human_maintained"),
    }
    for term in terms:
        stats["by_category"][term["category"]] = stats["by_category"].get(term["category"], 0) + 1
        stats["by_kind"][term["kind"]] = stats["by_kind"].get(term["kind"], 0) + 1

    doc = {
        "schema": SCHEMA,
        "version": VERSION,
        "generated_by": "experiments/phase5_parallel/chess_terms/build_terms.py",
        "languages": ["zh", "en"],
        "sources": {
            "openings": {"ref": DATASET_OPENINGS,
                         "note": "Lichess chess-openings，CC0；只用于核对英文标准名与 ECO 号。"},
            "themes": {"ref": DATASET_THEMES,
                       "note": "Lichess 题库主题字符串表；只用于核对主题 ID 与英文名。"},
            "project_vocab": {"ref": PROJECT_VOCAB,
                              "note": "项目已有的中文术语命名，优先复用。"},
            "human": {"ref": "experiments/phase5_parallel/chess_terms/",
                      "note": "人工整理的中文译名与别名，逐条标记，不冒充原始数据。"},
        },
        "categories": CATEGORIES,
        "stats": stats,
        "alias_conflicts": conflicts,
        "unresolved_sources": {"dataset": missing_dataset, "theme": missing_theme},
        "terms": terms,
    }
    validate(doc)
    return doc


def validate(doc: dict) -> None:
    terms = doc["terms"]
    by_id = {t["id"]: t for t in terms}
    errors: list[str] = []

    for term in terms:
        tid = term["id"]
        if not ID_RE.match(tid):
            errors.append(f"{tid}: id 不符合 <category>.<name> 形式")
        if term["category"] not in CATEGORIES:
            errors.append(f"{tid}: 未知类别 {term['category']}")
        if not term["zh"] or not term["en"]:
            errors.append(f"{tid}: 缺少中英文名")
        if term["kind"] not in ("concept", "phase", "opening_family", "opening_variation"):
            errors.append(f"{tid}: 未知 kind {term['kind']}")
        for alias in term["aliases"]["zh"]:
            if len(alias) < 2:
                errors.append(f"{tid}: 中文别名过短（会误命中）：{alias!r}")
        for alias in term["aliases"]["en"]:
            if len(alias) < 3:
                errors.append(f"{tid}: 英文别名过短：{alias!r}")
        if term["provenance"]["zh"]["origin"] not in (
                "project_code_verbatim", "dataset_verbatim", "human_maintained"):
            errors.append(f"{tid}: 中文来源标记不合法")
        if term["provenance"]["en"]["origin"] not in (
                "project_code_verbatim", "dataset_verbatim", "human_maintained"):
            errors.append(f"{tid}: 英文来源标记不合法")

    # broader/narrower must be consistent and acyclic
    for term in terms:
        b = term["relations"]["broader"]
        if b and term["id"] not in by_id[b]["relations"]["narrower"]:
            errors.append(f"{term['id']}: narrower 未反向记录")
        seen, cur = {term["id"]}, term["relations"]["broader"]
        while cur:
            if cur in seen:
                errors.append(f"{term['id']}: 上下位关系成环")
                break
            seen.add(cur)
            cur = by_id[cur]["relations"]["broader"] if cur in by_id else None

    # a variation must never be an alias/synonym of an ancestor (变例 ≠ 体系)
    for term in terms:
        ancestor = term["relations"]["broader"]
        names = {term["zh"], term["en"].casefold(),
                 *[a.casefold() for a in term["aliases"]["en"]],
                 *term["aliases"]["zh"]}
        while ancestor:
            parent = by_id[ancestor]
            if parent["zh"] in names or parent["en"].casefold() in names:
                errors.append(
                    f"{term['id']}: 把上位概念 {ancestor} 的名称当作自己的别名/同义词")
            ancestor = parent["relations"]["broader"]

    if errors:
        raise SystemExit("term table validation failed:\n  " + "\n  ".join(errors))


def main() -> None:
    doc = build()
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stats = doc["stats"]
    print(f"wrote {OUT}  terms={stats['terms']}")
    print("by_category:", json.dumps(stats["by_category"], ensure_ascii=False))
    print("by_kind:", json.dumps(stats["by_kind"], ensure_ascii=False))
    print("alias_conflicts:", len(doc["alias_conflicts"]))
    print("unresolved dataset:", doc["unresolved_sources"]["dataset"])
    print("unresolved theme:", doc["unresolved_sources"]["theme"])


if __name__ == "__main__":
    main()
