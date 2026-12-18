"""Pure course compiler. Validate and derive SAN/FEN/PGN/timing from the canonical JSON and local narration."""
from pathlib import Path
import io, json, hashlib, math, sys, wave, re
import chess, chess.pgn
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]
JSONFILE=REPO/'web'/'first-game'/'course.zh-CN.json'
def load():
    return json.loads(JSONFILE.read_text(encoding='utf-8-sig'))
def save(data):
    JSONFILE.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n', encoding='utf8',newline='\n')
def raw(board):
    if not board.is_valid(): raise ValueError(board.fen()+' '+str(board.status()))
    return board.fen(en_passant='fen')
def check(data):
    if len({c['id'] for c in data['chapters']})!=len(data['chapters']): raise ValueError('duplicate chapters')
    result=[]
    for i,ch in enumerate(data['chapters']):
        pos=ch.get('position','')
        if '/' in pos:
            b=chess.Board(pos)
        else:
            b=chess.Board()
            if pos!='start':
                for m in pos.split(): b.push_uci(m)
        ch['fen']=raw(b)
        game=chess.pgn.Game()
        game.headers.update(Event='Chess Coach '+str(i+1),Site='?',Date='????.??.??',Round=str(i+1),White='White',Black='Black')
        game.setup(b)
        game.comment=ch['note']
        g=game
        for mi,m in enumerate(ch['moves'],1):
            move=chess.Move.from_uci(m['uci'])
            if move not in b.legal_moves:
                raise ValueError(f'{ch["id"]} invalid: {m["uci"]} {raw(b)}')
            m.update(san=b.san(move),side='white' if b.turn else 'black',
                moveNumber=b.fullmove_number, capture=b.is_capture(move),castle=b.is_castling(move),ep=b.is_en_passant(move),
                piece=b.piece_at(move.from_square).symbol())
            b.push(move)
            m.update(fen=raw(b),check=b.is_check(),mate=b.is_checkmate(),stalemate=b.is_stalemate())
            g=g.add_main_variation(move);g.comment=m['comment']
        if ch['id'] in ('hook','mate','game'): assert b.is_checkmate() and b.turn==chess.BLACK
        if ch['id']=='stalemate': assert b.is_stalemate()
        if ch['id']=='check':
            test=chess.Board(ch['moves'][0]['fen'])
            assert test.is_check() and not b.is_check()
            for uc in ('e8f8','h1e1','c8e6'):
                assert chess.Move.from_uci(uc) in test.legal_moves,uc
        if ch['id']=='ep': assert m['ep']
        if ch['id']=='castle': assert m['castle']
        if ch['id']=='promote': assert move.promotion==chess.QUEEN
        if ch['id']=='king':
            position=chess.Board(ch['fen'])
            assert chess.Move.from_uci('d4d5') not in position.legal_moves
        if ch['id']=='game':
            assert chess.Move.from_uci('g7g6') in chess.Board(ch['moves'][4]['fen']).legal_moves
            assert ch['moves'][-2]['fen']==data['chapters'][0]['fen']
        game.headers['Result']=b.result()
        pgn=str(game.accept(chess.pgn.StringExporter(headers=True, variations=False,comments=True,columns=None)))
        ch['pgn']=pgn
        result.append(pgn)
        parsed=chess.pgn.read_game(io.StringIO(pgn))
        assert not parsed.errors
        assert [m.uci() for m in parsed.mainline_moves()]==[m['uci'] for m in ch['moves']]
        assert raw(parsed.end().board())==raw(b)
        steps=0
        for j,cue in enumerate(ch['cues']):
            if cue['step'] not in (steps,steps+1): raise ValueError('step skipped')
            steps=cue['step']
            cue['id']=f"{ch['id']}-{j+1:02}"
            assert len(cue['text'])<=34, cue
        assert steps==len(ch['moves'])
        for row in [ch,*ch['moves']]:
            pos=chess.Board(row['fen'])
            for s in row.get('marks',[]): chess.parse_square(s)
            for a in row.get('arrows',[]):
                assert chess.parse_square(a['to']) in pos.attacks(chess.parse_square(a['from'])),(ch['id'],a)
                assert a['color'] in ('red','green')
        print(ch['id'],ch['fen'],[m['san'] for m in ch['moves']],game.headers['Result'])
    (ROOT/'out'/'first-game.pgn').write_text('\n\n'.join(result)+'\n',encoding='utf8',newline='\n')
    return data
if __name__=='__main__':
    data=check(load());save(data)

