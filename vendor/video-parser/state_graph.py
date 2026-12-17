"""Historical node restoration without inventing moves or merging transpositions."""
import hashlib
import io
import json
from pathlib import Path
import chess
import chess.pgn
from reconstruct import ROOT

def supported(obs):
    c=obs.get('correction') or {}
    return bool(c.get('accepted') or c.get('new_anchor'))

def replay(board,group,positions):
    b=board.copy()
    if not b.is_valid(): return None
    for move,obs in zip(group['moves'],group['observations'][1:],strict=True):
        m=chess.Move.from_uci(move['uci'])
        if m not in b.legal_moves: return None
        b.push(m)
        if b.board_fen()!=positions[obs['position']]['placement']: return None
    return b

def build(source):
    nodes=[];events=[];games=[];lookup={};bindings={};mapping={}
    def register(pgn_node,board,tree,parent,origin):
        nid=len(nodes)
        nodes.append({'id':nid,'tree':tree,'parent':parent,'fen':board.fen(en_passant='fen'),
                      'placement':board.board_fen(),'sources':[origin],
                      'state_status':'conditional_on_source_state'})
        bindings[nid]=pgn_node
        lookup.setdefault(board.board_fen(),[]).append(nid)
        return nid
    for group in sorted(source['groups'],key=lambda g:(g['observations'][0]['time_s'],g['id'])):
        obs=group['observations'][0];layout=source['positions'][obs['position']]['placement']
        prior=lookup.get(layout,[])[:]
        candidates=[]
        for nid in prior:
            n=nodes[nid]
            if not any(s['segment']==group['segment'] for s in n['sources']): continue
            board=chess.Board(n['fen'])
            if not group['assumed_state'] and group['root_fen']:
                r=chess.Board(group['root_fen'])
                if (board.turn,board.castling_rights,board.ep_square)!=(r.turn,r.castling_rights,r.ep_square): continue
            if replay(board,group,source['positions']) is not None: candidates.append(nid)
        event={'source_group':group['id'],'time_s':obs['time_s'],'placement':layout,
               'historical_nodes':prior,'compatible_nodes':candidates,'root_supported':supported(obs)}
        origin={'group':group['id'],'step':0,'time_s':obs['time_s'],'segment':group['segment']}
        if len(candidates)==1 and supported(obs):
            nid=candidates[0];node=bindings[nid];board=chess.Board(nodes[nid]['fen']);tree=nodes[nid]['tree']
            nodes[nid]['sources'].append(origin)
            event.update(action='restore_conditional',node=nid,
                         note='Historical node assignment under source assumptions; recurrence does not prove UI undo.')
        else:
            event['action']='ambiguous_recurrence' if len(candidates)>1 else 'unsupported_recurrence' if prior else 'new_root'
            fen=group['root_fen']
            if not fen or replay(chess.Board(fen),group,source['positions']) is None:
                event['action']='unresolved';events.append(event);mapping[group['id']]=[];continue
            board=chess.Board(fen);game=chess.pgn.Game();game.setup(board)
            game.headers['Event']=f'Conditional teaching tree {len(games)}'
            game.headers['StateAssumptions']='Source state inherited; historical restoration conditional; no missing moves inferred'
            games.append(game);tree=len(games)-1;node=game
            nid=register(node,board,tree,None,origin)
        ids=[nid]
        node.comment+=f"; video {obs['time_s']}s source group {group['id']} root"
        for step,(move,o) in enumerate(zip(group['moves'],group['observations'][1:],strict=True),1):
            m=chess.Move.from_uci(move['uci']);assert m in board.legal_moves
            board.push(m)
            child=next((v for v in node.variations if v.move==m),None)
            origin={'group':group['id'],'step':step,'time_s':o['time_s'],'segment':group['segment']}
            for key in ('time_status','time_interval_s','image_kind','origin'):
                if key in o:origin[key]=o[key]
            if child is None:
                child=node.add_variation(m);child_id=register(child,board,tree,nid,origin)
            else:
                child_id=next(k for k,v in bindings.items() if v is child)
                nodes[child_id]['sources'].append(origin)
            stamp=f"inferred time interval {o['time_interval_s']}; user confirmed gap" if o.get('time_status')=='unknown_within_interval' else f"video {o['time_s']}s"
            child.comment+=f"; {stamp} source {group['id']}:{step}"
            nid=child_id;node=child;ids.append(nid)
        mapping[group['id']]=ids;events.append(event)
    return {'nodes':nodes,'events':events,'group_nodes':mapping},games

