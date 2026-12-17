"""One-ply conditional attachment: 30s proposal window, global ambiguity veto."""
import copy
import hashlib
import io
import json
import chess
import chess.pgn
from reconstruct import ROOT
from reconcile_trees import export

def apply(original,source,window=30):
    successor_cache={}
    def layout_key(b):
        return (b.pawns,b.knights,b.bishops,b.rooks,b.queens,b.kings,b.occupied_co[0],b.occupied_co[1])
    def successors(board):
        key=(layout_key(board),board.turn,board.castling_rights,board.ep_square,board.halfmove_clock,board.fullmove_number)
        if key not in successor_cache:
            result=[]
            for move in list(board.legal_moves):
                q=board.copy();q.push(move);result.append((move,q,layout_key(q)))
            successor_cache[key]=result
        return successor_cache[key]
    d=copy.deepcopy(original);nodes=d['nodes'];groups={g['id']:g for g in source['groups']};logs=[]
    children=lambda nid:[n for n in nodes if n['parent']==nid]
    def replay(n,b,states):
        if b.board_fen()!=n['placement']:return False
        for s in n['sources']:
            g=groups[s['group']]
            if s['step']==0 and not g['assumed_state'] and g['root_fen']:
                known=chess.Board(g['root_fen'])
                if (b.turn,b.castling_rights,b.ep_square)!=(known.turn,known.castling_rights,known.ep_square):return False
        states[n['id']]=b.fen(en_passant='fen')
        for c in children(n['id']):
            m=chess.Move.from_uci(c['move_uci'])
            if m not in b.legal_moves:return False
            q=b.copy();q.push(m)
            if not replay(c,q,states):return False
        return True
    # Fixed initial roots: one measured pass; do not bootstrap new proposals recursively.
    roots=sorted([n['id'] for n in nodes if n['parent'] is None],key=lambda i:min(s['time_s'] for s in nodes[i]['sources']))
    for rid in roots:
        root=nodes[rid];root_key=layout_key(chess.Board(root['fen']));t=min(s['time_s'] for s in root['sources']);segment=root['sources'][0]['segment'];matches=[]
        for target in nodes:
            if target['tree']==root['tree']:continue
            times=[s['time_s'] for s in target['sources'] if s['time_s']<t and s['segment']==segment and s.get('time_status')!='unknown_within_interval' and s.get('image_kind')!='inferred_board']
            if not times:continue
            b=chess.Board(target['fen'])
            for m,q,qkey in successors(b):
                if qkey!=root_key:continue
                states={}
                if replay(root,q,states):matches.append({'target':target['id'],'uci':m.uci(),'gap_s':t-max(times),'states':states})
        near=[m for m in matches if m['gap_s']<=window]
        entry={'root':rid,'window_s':window,'all_candidates':[{k:v for k,v in m.items() if k!='states'} for m in matches],
               'action':'no_near_candidate' if not near else 'ambiguous_global' if len(matches)!=1 else 'conditional_nearby_merge'}
        if near and len(matches)==1:
            m=near[0];target=nodes[m['target']]
            entry['before_nodes']={str(i):copy.deepcopy(nodes[i]) for i in m['states']}
            entry['selected']={k:v for k,v in m.items() if k!='states'}
            for nid,fen in m['states'].items():
                nodes[nid]['fen']=fen;nodes[nid]['tree']=target['tree'];nodes[nid]['state_status']='conditional_nearby_one_ply'
            root.update(parent=target['id'],move_uci=m['uci'],nearby_merge=len(logs))
            root['bridge_assumption']={'kind':'one_ply_inferred_connection','time_status':'unknown','confirmation':'conditional, not manually verified','window_s':window}
        logs.append(entry)
    trees={old:i for i,old in enumerate(sorted({n['tree'] for n in nodes}))}
    for n in nodes:n['tree']=trees[n['tree']]
    d['nearby_merges']=logs;count=sum(x['action']=='conditional_nearby_merge' for x in logs)
    d['summary'].update(trees=len(trees),nearby_conditional_merges=count,nearby_window_s=window,
                        branch_nodes=sum(len(children(n['id']))>1 for n in nodes))
    return d
