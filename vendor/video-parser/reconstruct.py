"""Stage 4 baseline: exact placements, consecutive one-ply legal links."""
import io
import json
from pathlib import Path
import chess
import chess.pgn
import chess.svg

ROOT=Path(__file__).resolve().parent


def placement(matrix):
    board=chess.Board(None)
    if len(matrix)!=8 or any(len(row)!=8 for row in matrix): raise ValueError('Expected 8x8')
    for r,row in enumerate(matrix):
        for c,p in enumerate(row):
            if p!='1': board.set_piece_at(chess.square(c,7-r),chess.Piece.from_symbol(p))
    return board.board_fen()


def roots(layout):
    if layout==chess.Board().board_fen(): return [chess.Board()],False
    boards=[chess.Board(f'{layout} {turn} - - 0 1') for turn in ('w','b')]
    return [b for b in boards if b.is_valid()],True


def link(boards,layout):
    matches=[]
    for board in boards:
        for move in list(board.legal_moves):
            following=board.copy()
            following.push(move)
            if following.board_fen()==layout: matches.append((board,move,following))
    return matches


def build_fragments(raw, stage2):
    event_segment={e['id']:e['segment'] for e in stage2['events']}
    selected=[]
    for item in raw:
        if item['kind']=='before': continue  # These repeat previous stable baselines.
        item['segment']=item.get('segment',event_segment.get(item.get('event')))
        item['placement']=placement(item['matrix'])
        selected.append(item)
    selected.sort(key=lambda x:(x['segment'],x['time_s'],x['kind']=='after'))
    positions=[]
    ids={}
    observations=[]
    for item in selected:
        layout=item['placement']
        if layout not in ids:
            pid=len(positions)
            ids[layout]=pid
            boards,assumed=roots(layout)
            positions.append({'id':pid,'placement':layout,'provisional_fen':chess.Board().fen() if not assumed else f'{layout} w - - 0 1',
                              'valid_with_some_turn':bool(boards),'occurrences':[]})
        pid=ids[layout]
        obs={'position':pid,'segment':item['segment'],'time_s':item['time_s'],
             'image':item['image'],'observation_id':item['observation_id'],
             'event':item.get('event'),'min_confidence':min(min(row) for row in item['confidence'])}
        obs['correction']=item.get('correction')
        positions[pid]['occurrences'].append({'time_s':obs['time_s'],'segment':obs['segment']})
        if (observations and observations[-1]['segment']==obs['segment'] and observations[-1]['position']==pid
                and not (obs['correction'] or {}).get('new_anchor')
                and not ((obs['correction'] or {}).get('accepted') and (obs['correction'] or {}).get('action')=='move')):
            continue
        observations.append(obs)
    groups=[]
    current=None
    for obs in observations:
        layout=positions[obs['position']]['placement']
        correction=obs['correction']
        if (correction is not None and correction['accepted'] and correction['action']=='unchanged'
                and current and current['segment']==obs['segment']
                and any(b.board_fen()==layout for b in current['boards'])):
            continue
        if correction is not None and not correction['accepted'] and not correction.get('new_anchor'):
            # Preserve the unresolved observation separately without replacing the
            # previous reliable board. The next accepted frame may still be its
            # unchanged state or exactly one supported legal successor.
            groups.append({'id':len(groups),'segment':obs['segment'],'boards':[],
                           'root_fen':None,'assumed_state':True,'moves':[],
                           'observations':[obs],'break_reason':'unsupported_observation'})
            continue
        allow_link=obs['correction'] is None or obs['correction']['accepted']
        matches=link(current['boards'],layout) if current and current['segment']==obs['segment'] and allow_link else []
        if len(matches)==1:
            previous,move,following=matches[0]
            if not current['moves']: current['root_fen']=previous.fen()
            current['moves'].append({'uci':move.uci(),'san':previous.san(move),'fen':following.fen()})
            current['boards']=[following]
            current['observations'].append(obs)
        else:
            boards,assumed=roots(layout)
            if obs['correction'] is not None and not (obs['correction']['accepted'] or obs['correction'].get('new_anchor')):
                boards=[]
            current={'id':len(groups),'segment':obs['segment'],'boards':boards,
                     'root_fen':boards[0].fen() if boards else None,'assumed_state':assumed,
                     'moves':[],'observations':[obs],
                     'break_reason':'start' if not groups else ('ambiguous_link' if len(matches)>1 else 'no_single_legal_move_or_segment_change')}
            groups.append(current)
    pgns=[]
    for group in groups:
        group.pop('boards')
        group['kind']='pgn' if group['moves'] else 'fen'
        if group['moves']:
            game=chess.pgn.Game()
            game.setup(chess.Board(group['root_fen']))
            game.headers['Event']=f"Video fragment {group['id']}"
            game.headers['StateAssumptions']='turn inferred; no castling or en-passant rights assumed' if group['assumed_state'] else 'standard initial state'
            node=game
            node.comment=f"video {group['observations'][0]['time_s']}s"
            for move,obs in zip(group['moves'],group['observations'][1:]):
                node=node.add_variation(chess.Move.from_uci(move['uci']))
                node.comment=f"video {obs['time_s']}s"
            text=str(game)+'\n\n'
            group['pgn']=text
            pgns.append(text)
    solitary=sorted({g['observations'][0]['position'] for g in groups if g['kind']=='fen'})
    summary={'input_predictions':len(raw),'timeline_samples':len(selected),'unique_positions':len(positions),
             'consecutive_duplicates_removed':len(selected)-len(observations),'timeline_positions':len(observations),
             'pgn_fragments':len(pgns),'linked_moves':sum(len(g['moves']) for g in groups),
             'standalone_occurrences':sum(g['kind']=='fen' for g in groups),'standalone_unique_positions':len(solitary),
             'invalid_unique_positions':sum(not p['valid_with_some_turn'] for p in positions),
             'longest_fragment_moves':max((len(g['moves']) for g in groups),default=0)}
    result={'summary':summary,'positions':positions,'groups':groups}
    return result
