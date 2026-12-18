"""Independent acceptance checks for a finished lesson; does not rewrite the sources or generated products."""
from pathlib import Path
from collections import Counter
import sys, ast, base64, hashlib, io, json, re
import chess, chess.pgn
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
UI = REPO / 'web' / 'first-game'
OUT = ROOT / 'out'
QA = ROOT / 'qa'


def read(p):
    return p.read_text(encoding='utf-8-sig')


def load(p):
    return json.loads(read(p))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def valid(fen):
    board = chess.Board(fen)
    assert board.is_valid() and board.fen(en_passant='fen') == fen
    return board


def board_tests(chapters):
    """Include counterexamples: a validator accepting every move would be a failed test."""
    book = {c['id']: c for c in chapters}

    def position(name, step=0):
        ch = book[name]
        return valid((ch['moves'][step-1] if step else ch)['fen'])

    def allowed(b, uci):
        return chess.Move.from_uci(uci) in b.legal_moves

    start = position('setup')
    assert start.fen() == chess.STARTING_FEN
    assert chess.BB_LIGHT_SQUARES & chess.BB_H1 & int(start.pieces(chess.ROOK, chess.WHITE))
    assert start.pieces(chess.QUEEN, chess.WHITE) & chess.BB_LIGHT_SQUARES
    assert start.pieces(chess.QUEEN, chess.BLACK) & chess.BB_DARK_SQUARES
    assert start.turn and len(start.piece_map()) == 32
    assert position('king').is_attacked_by(chess.BLACK, chess.D5)
    assert not allowed(position('king'), 'd4d5')
    assert not allowed(position('rook'), 'd4d7')  # own pawn on the same file
    assert not allowed(position('rook'), 'd4h4')  # an enemy knight stops the rook
    assert allowed(position('knight'), 'g1f3') and position('knight', 1).piece_at(chess.G2)
    bishop = [position('bishop', i) for i in range(4)]
    assert all(int(b.pieces(chess.BISHOP, chess.WHITE)) & chess.BB_DARK_SQUARES for b in bishop)
    pawn = position('pawn', 2)
    assert not allowed(pawn, 'e4e5') and not allowed(pawn, 'e4e3') and not allowed(pawn, 'e4f5')
    assert allowed(pawn, 'e4d5') and not pawn.is_en_passant(chess.Move.from_uci('e4d5'))
    check = position('check', 1)
    assert check.is_check()
    for response in ['e8f8', 'h1e1', 'c8e6']:
        after = check.copy()
        after.push_uci(response)
        assert after.is_valid() and not after.is_attacked_by(chess.WHITE, after.king(chess.BLACK))
    assert position('mate').fen() == position('stalemate').fen()
    assert position('mate', 1).is_checkmate() and position('stalemate', 1).is_stalemate()
    attack = valid('k7/8/8/8/8/5r2/8/4K2R w K - 0 1')
    assert not attack.is_check() and attack.is_attacked_by(chess.BLACK, chess.F1)
    assert attack.has_kingside_castling_rights(chess.WHITE) and not allowed(attack, 'e1g1')
    castle = position('castle', 1)
    assert castle.king(chess.WHITE) == chess.G1 and castle.piece_at(chess.F1).symbol() == 'R'
    assert not castle.piece_at(chess.E1) and not castle.piece_at(chess.H1)
    ep = position('ep', 1)
    assert ep.has_legal_en_passant() and ep.ep_square == chess.D6
    assert not ep.piece_at(chess.D6) and ep.piece_at(chess.D5).symbol() == 'p'
    ep.push_uci('g1f3')
    ep.push_uci('g8f6')
    assert not allowed(ep, 'e5d6')
    assert not position('ep', 2).piece_at(chess.D5) and position('ep', 2).piece_at(chess.D6).symbol() == 'P'
    p = position('promote')
    assert not allowed(p, 'b7b8') and not allowed(p, 'b7b8k')
    assert {m.uci() for m in p.legal_moves if m.from_square == chess.B7} == {'b7b8'+s for s in 'qrbn'}
    assert len(position('promote', 1).pieces(chess.QUEEN, chess.WHITE)) == 2
    assert position('game').fen() == chess.STARTING_FEN
    assert allowed(position('game', 5), 'g7g6')
    assert position('game', 6).fen() == position('hook').fen()
    end = position('game', 7)
    assert end.is_checkmate() and end.fen() == position('hook', 1).fen()
    assert chess.C4 in end.attackers(chess.WHITE, chess.F7) and not allowed(end, 'e8f7')
    assert sum(1 for m in book['game']['moves'] if m['capture']) == 1
    return {'darkSquareBishop': True, 'protectedMate': True,
            'checkResponses': ['e8f8','h1e1','c8e6'], 'castleThroughCheckRejected': True,
            'lateEnPassantRejected': True, 'onlyFourPromotions': True,
            'stalemateNotMate': True, 'blockedRookRejected': True,
            'pawnForwardCaptureRejected': True, 'kingIntoAttackRejected': True}


def package_tests():
    names = {x.relative_to(UI).as_posix() for x in UI.rglob('*') if x.is_file()}
    expected = {'player.js', 'player.css', 'course.zh-CN.json'}
    expected.update('pieces/' + x + y + '.svg' for x in 'wb' for y in 'KQRBNP')
    assert names == expected and not any((UI/x).is_symlink() for x in names)
    assert not ROOT.is_relative_to(REPO/'web')
    assert not any(re.search(r'\.(mp4|webm|wav|mp3|m4a|onnx|ogg)\b', read(UI/p), re.I) for p in names)
    result = {'newStaticFiles': len(names), 'staticBytes': sum((UI/n).stat().st_size for n in names),
              'mediaInLessonUI': 0, 'installerRebuilt': False, 'scope': 'standalone source kit'}
    spec = REPO / 'desktop' / 'chess_coach_backend.spec'
    if not spec.exists():
        return result
    recipe = read(spec)
    # Compare ASTs instead of executing the PyInstaller spec on a developer's machine.
    reference = """
for path in sorted((ROOT / 'web').rglob('*')):
    if not path.is_file():
        continue
    rel = path.relative_to(ROOT / 'web')
    if rel.parts and (rel.parts[0] == 'tutorials' or rel.as_posix() == 'vendor/tmp.js'):
        continue
    if '__pycache__' in rel.parts:
        continue
    datas.append((str(path), str((Path('web') / rel).parent)))
"""
    expected_loop = ast.dump(ast.parse(reference).body[0])
    assert any(ast.dump(n) == expected_loop for n in ast.parse(recipe).body)
    included = [p.relative_to(REPO/'web') for p in (REPO/'web').rglob('*') if p.is_file()]
    selected = {p.as_posix() for p in included if p.parts[0] != 'tutorials'
                and p.as_posix() != 'vendor/tmp.js' and '__pycache__' not in p.parts}
    assert {'first-game/' + n for n in names} <= selected
    ps = read(REPO / 'scripts/build-windows.ps1')
    yml = read(REPO / 'desktop/electron-builder.yml')
    for text in [recipe, ps, yml]:
        assert 'lessons' not in text.lower()
    assert 'desktop/chess_coach_backend.spec' in ps and "files = @('main.js', 'preload.js', 'package.json')" in ps
    scope = ps.split('extraResources = @(', 1)[1].split('\n    )', 1)[0]
    assert re.findall(r"\bto = '([^']+)'", scope) == [
        'THIRD_PARTY_NOTICES.md', 'backend', 'models', 'engine', 'knowledge', 'notices', 'seed']
    assert 'frozen/chess-coach-backend' in scope
    assert re.findall(r'^\s+to:\s+(.+)$', yml, re.M) == [
        'THIRD_PARTY_NOTICES.md', 'backend', 'models', 'engine', 'knowledge', 'notices', 'seed']
    result.update(scope='source manifest: PyInstaller, build-windows.ps1 and electron-builder.yml',
                  selectedCourseFiles=len(names), containsProductionDirectory=False)
    return result


def verify():
    data = load(UI/'course.zh-CN.json')
    assert not sys.flags.optimize, 'Run the verifier without python -O'
    assert sha(UI/'course.zh-CN.json') == sha(OUT/'course.zh-CN.json')
    html = read(OUT/'first-game.html')
    get = lambda kind: json.loads(re.search('id="fg-'+kind+'">(.+?)</script>', html, re.S).group(1))
    assert get('data') == data and 'connect-src \'none\'' in html and '<video' not in html
    pieces = get('art')
    assert len(pieces) == 12
    for name, uri in pieces.items():
        svg = base64.b64decode(uri.split(',',1)[1], validate=True)
        assert svg == (UI/'pieces'/(name+'.svg')).read_bytes()
        assert ET.fromstring(svg).tag.endswith('svg')
    assert all(read(p) in html for p in [UI/'player.js',UI/'player.css',REPO/'web/js/board.js',REPO/'web/vendor/chess.min.js'])
    pg = read(OUT/'first-game.pgn')
    assert pg == '\n\n'.join(ch['pgn'] for ch in data['chapters']) + '\n'
    stream = io.StringIO(pg)
    board_count = edges = 0
    results = Counter()
    fens = set()
    fps = data['fps']
    d = data['duration']
    assert fps == 30 and 240 <= d <= 300 and abs(d-data['totalFrames']/fps) < .000002
    scene = 0
    cues = set()
    takes = load(ROOT/'audio/takes.json')
    story, script = read(OUT/'storyboard.md'), read(OUT/'script.md')
    from motion import Film
    for n, ch in enumerate(data['chapters'], 1):
        game = chess.pgn.read_game(stream)
        assert game and not game.errors and game.headers['Round'] == str(n)
        board = game.board()
        assert valid(ch['fen']).fen() == board.fen()
        assert game.comment == ch['note']
        assert ch['title'] in script and ch['frame'] == scene
        assert abs(ch['start']-scene/fps) < .000002
        assert len(ch['moves']) == sum(1 for _ in game.mainline_moves())
        if board.fen() != chess.STARTING_FEN:
            assert game.headers['SetUp'] == '1' and game.headers['FEN'] == ch['fen']
        fens.add(ch['fen'])
        board_count += 1
        for row in [ch, *ch['moves']]:
            state = valid(row['fen'])
            for arrow in row.get('arrows',[]):
                assert chess.parse_square(arrow['to']) in state.attacks(chess.parse_square(arrow['from']))
            assert all(s in chess.SQUARE_NAMES for s in row.get('marks',[]))
        for j, (step,node) in enumerate(zip(ch['moves'], game.mainline()), 1):
            move = board.parse_san(step['san'])
            assert move == node.move == board.parse_uci(step['uci']) and move in board.legal_moves
            assert node.comment == step['comment'] and step['comment'].strip()
            assert board.is_capture(move) == step['capture'] and board.is_en_passant(move) == step['ep']
            assert board.is_castling(move) == step['castle']
            assert board.san(move) == step['san'] and board.fullmove_number == step['moveNumber']
            assert board.piece_at(move.from_square).symbol() == step['piece']
            assert ('white' if board.turn else 'black') == step['side']
            if step['piece'].lower() in 'rqb':
                assert not board.occupied & chess.between(move.from_square,move.to_square)
            board.push(move)
            assert valid(step['fen']).fen() == board.fen() and step['fen'] == board.fen(en_passant='fen')
            assert (step['check'],step['mate'],step['stalemate']) == (board.is_check(),board.is_checkmate(),board.is_stalemate())
            board_count += 1
            fens.add(step['fen'])
            c, = [q for q in ch['cues'] if q['id'] == step['cue']]
            assert c['step'] == j and c['voiceFrame'] <= step['startFrame'] < step['endFrame'] < c['untilFrame']
            assert abs(step['start']-step['startFrame']/fps) < .000002 and abs(step['end']-step['endFrame']/fps) < .000002
            edges += 1
        assert board.result() == game.headers['Result']
        results[board.result()] += 1
        step = 0
        for q in ch['cues']:
            assert q['id'] not in cues and q['frame'] == scene
            assert q['text'] in story and q['text'] in script and q['id'] in story
            assert scene <= q['voiceFrame'] < q['untilFrame'] <= data['totalFrames']
            assert abs(q['voiceFrame']/fps-q['start']) < .000002 and q['end'] <= q['untilFrame']/fps+.000002
            assert q['step'] in (step, step+1)
            assert takes[q['id']]['sha256'] == sha(ROOT/'audio'/(q['id']+'.wav'))
            assert takes[q['id']]['settings']['text'] == q.get('talk',q['text'])
            step = q['step']
            cues.add(q['id'])
            scene = q['untilFrame']
        assert abs(ch['end']-scene/fps) < .000002 and step == len(ch['moves'])
    assert scene == data['totalFrames'] and chess.pgn.read_game(stream) is None
    assert len(cues) == 68 and len(data['chapters']) == 15 and edges == 37
    # Every animation tick refers to the expected board; no illegal intermediate position is a playable state.
    idx = 0
    for k in range(data['totalFrames']):
        if k >= round(data['chapters'][idx]['end']*fps):
            idx += 1
        ch = data['chapters'][idx]
        expected = ch['fen']
        for m in ch['moves']:
            if k >= m['endFrame']:
                expected = m['fen']
        film = Film(k)
        assert film.sid == ch['id'] and film.fen == expected, (k, film.sid, expected)
    result = dict(chapters=len(data['chapters']), pgnGames=n, plies=edges, fenPositions=board_count,
                  distinctPositions=len(fens), resultCounts=dict(results), originalVectors=len(pieces),
                  timelineFrames=scene, cues=len(cues), courseHash=sha(UI/'course.zh-CN.json'),
                  htmlBytes=(OUT/'first-game.html').stat().st_size,
                  boardTests=board_tests(data['chapters']), packaging=package_tests())
    QA.mkdir(exist_ok=True)
    (QA/'course-check.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
    print(json.dumps(result,indent=2))

if __name__ == '__main__':
    verify()

