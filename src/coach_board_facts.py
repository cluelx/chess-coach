"""Authoritative facts for the currently displayed position, distinct from hypothetical lines."""
import re
import chess

_PIECE={chess.KING:'王',chess.QUEEN:'后',chess.ROOK:'车',chess.BISHOP:'象',chess.KNIGHT:'马',chess.PAWN:'兵'}
def _label(piece):
    return ('白' if piece.color else '黑')+_PIECE[piece.piece_type] if piece else '空格'

def grounded(context):
    # The coach SPA supplies the starting FEN as a placeholder on ordinary pages.
    # Do not add board facts/token cost or rewrite a lesson about a hypothetical line.
    fen=context.get('fen')
    if not fen:return False
    return bool((context.get('history') and context.get('ply',len(context.get('history',[])))) or
                fen.split()[:2]!=chess.STARTING_FEN.split()[:2] or
                str(context.get('route','')).split('?')[0] in ('#/analysis','#/review'))

def board_facts(context):
    if not grounded(context):return {}
    board=chess.Board(context['fen'])
    pieces={}
    for color in [chess.WHITE,chess.BLACK]:
        for typ in [chess.KING,chess.QUEEN,chess.ROOK,chess.BISHOP,chess.KNIGHT,chess.PAWN]:
            places=board.pieces(typ,color)
            if places:pieces[('白' if color else '黑')+_PIECE[typ]]=[chess.square_name(sq) for sq in places]
    result={'pieces':pieces,'facts_scope':'只描述当前显示的 FEN；假设变化请先合法回放，不能沿用当前格子的占用。'}
    moves=context.get('history') or [];ply=context.get('ply',len(moves))
    # On the free analysis board, 'ply' is a selected review marker and may be 0
    # even though the displayed FEN and the full history are already at ply 3.
    # Replay before making ANY claim about the last move. A repeated position
    # respects an explicitly matching displayed prefix rather than a later branch.
    shown=None
    if not moves:return result
    for length in dict.fromkeys((ply,len(moves))):
        if not isinstance(length,int) or not 0<length<=len(moves):continue
        try:
            check=chess.Board(context.get('initial') or chess.STARTING_FEN)
            for token in moves[:length]:check.push_uci(token)
            if check.fen().split()[:4]==board.fen().split()[:4]:shown=length;break
        except (ValueError,TypeError):continue
    if shown is None:return result
    move=chess.Move.from_uci(moves[shown-1])
    # The public API validates the initial position and history. A partial FEN alone
    # cannot tell us the last move; never infer it from a vacancy or orientation.
    piece=board.piece_at(move.to_square)
    if not piece or piece.color==board.turn:return result
    grouped={'empty_controlled':[],'friendly_occupied':[],'enemy_occupied':[]}
    for sq in board.attacks(move.to_square):
        target=board.piece_at(sq);name=chess.square_name(sq)
        if target is None:grouped['empty_controlled'].append(name)
        else:grouped['friendly_occupied' if target.color==piece.color else 'enemy_occupied'].append(name+':'+_label(target))
    result['last_move']={'uci':move.uci(),'from':chess.square_name(move.from_square),'from_now':_label(board.piece_at(move.from_square)),
       'to':chess.square_name(move.to_square),'to_now':_label(piece),**grouped}
    return result

# Do not rewrite arbitrary chess commentary. Only check an explicit list of squares asserted
# to be occupied by one side, in a clause about the *current* verified piece/position.
_GROUP=re.compile(r'(?<![a-z0-9])((?:[a-h][1-8][ \t]*(?:、|，|,|和|与|及)[ \t]*){1,7}[a-h][1-8])[ \t]*(?:均为|都是|均是|全是|全为|均有|是|为)(?:己方|我方|白方|黑方|对方)(?:的)?(?:棋子|子力|棋|兵)[^。；;\n!?！？]*')
def verify_occupancy(text,context):
    if not text or not _GROUP.search(text) or not grounded(context):return text,0
    board=chess.Board(context['fen']);facts=board_facts(context);last=facts.get('last_move',{});changed=0;result=[]
    for line in text.splitlines(keepends=True):
        plain=line.replace('**','')
        if not _GROUP.search(plain) or re.search('假设|如果|假如|若|倘若|变例|替代线路|对照选择|假想|如果改走',plain):
            result.append(line);continue
        token=re.escape(last.get('to_now','XYZ'));sq=re.escape(last.get('to','ZZ'))
        if not re.search('当前(?:真实)?(?:棋盘|局面)|本局实战|'+token+r'\s*(?:在)?\s*'+sq+'|'+sq+r'(?:的)?\s*'+token,plain):
            result.append(line);continue
        def checked(m):
            nonlocal changed
            names=re.findall('[a-h][1-8]',m[1]);found=[(s,board.piece_at(chess.parse_square(s))) for s in names]
            target_color=chess.WHITE if re.search(r'(?:为|是|有)白方',m[0]) else chess.BLACK if re.search(r'(?:为|是|有)黑方',m[0]) else None
            if all(p is not None and (target_color is None or p.color==target_color) for _,p in found):return m[0]
            changed+=1
            return '按当前棋盘核对：'+'、'.join(s+'为'+_label(p) for s,p in found)
        replaced=_GROUP.sub(checked,plain)
        result.append(replaced if replaced!=plain else line)
    return ''.join(result),changed

