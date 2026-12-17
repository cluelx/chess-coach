"""Reversible local stitching of strictly adjacent exported fragments."""
import copy
import hashlib
import json
from pathlib import Path
import chess
import chess.pgn
from reconstruct import ROOT,roots


def core(board):
    return board.board_fen(),board.turn,board.castling_rights,board.ep_square

def replay(board,group,positions):
    b=board.copy()
    for move,obs in zip(group['moves'],group['observations'][1:],strict=True):
        m=chess.Move.from_uci(move['uci'])
        if m not in b.legal_moves:return None
        b.push(m)
        if b.board_fen()!=positions[obs['position']]['placement']:return None
    return b

def initialize(group,positions):
    layout=positions[group['observations'][0]['position']]['placement']
    if group['root_fen'] and (not group['assumed_state'] or group['moves']):
        candidates=[chess.Board(group['root_fen'])]
    else:candidates,_=roots(layout)
    states=[]
    for b in candidates:
        if not b.is_valid():continue
        end=replay(b,group,positions)
        if end is not None:states.append({'root_fen':b.fen(),'end':end})
    observations=copy.deepcopy(group['observations'])
    for i,o in enumerate(observations):o.update(source_group=group['id'],source_step=i)
    actions=[{**copy.deepcopy(m),'source_group':group['id'],'source_step':i+1,'origin':'original'} for i,m in enumerate(group['moves'])]
    return {'source_ids':[group['id']],'segment':group['segment'],'observations':observations,
            'actions':actions,'states':states,'assumed_state':group['assumed_state'],
            'root_aliases':[],'last_original_end_s':max(o['time_s'] for o in group['observations'])}

def trial(chain,right,positions):
    left_time=chain['last_original_end_s'];right_time=right['observations'][0]['time_s']
    log={'left_original_id':chain['source_ids'][-1],'right_original_id':right['id'],
         'left_source_ids':chain['source_ids'][:],'left_end_s':left_time,'right_start_s':right_time,
         'right_original_root_fen':right['root_fen'],'accepted':False,'assumptions':[]}
    log['left_position_id']=chain['observations'][-1]['position']
    log['right_position_id']=right['observations'][0]['position']
    log['source_root_observation']=copy.deepcopy(right['observations'][0])
    if chain['segment']!=right['segment']:log['reason']='different_localization_segment';return None,log
    if left_time>right_time:log['reason']='overlapping_time_ranges';return None,log
    if not chain['states']:log['reason']='no_valid_left_state';return None,log
    layout=positions[right['observations'][0]['position']]['placement']
    same=chain['states'][0]['end'].board_fen()==layout
    candidates=[]
    for state in chain['states']:
        end=state['end']
        if same:candidates.append((state,None,end.copy()))
        else:
            for move in end.legal_moves:
                b=end.copy();b.push(move)
                if b.board_fen()==layout:candidates.append((state,move,b))
    log['kind']='duplicate' if same else 'legal_one'
    log['matching_move_uci']=sorted({m.uci() for _,m,_ in candidates if m})
    if not candidates:
        log['reason']='no_single_legal_connection_preserving_left_state'
        # Diagnose a turn flip, but never accept or silently perform it.
        proposals=[]
        for state in chain['states']:
            b=state['end'].copy();b.turn=not b.turn
            if b.is_valid():
                for m in b.legal_moves:
                    q=b.copy();q.push(m)
                    if q.board_fen()==layout:proposals.append(m.uci())
        diagnostic={}
        if proposals:diagnostic.update(requires_turn_flip=True,moves=sorted(set(proposals)))
        supplements=[]
        for state in chain['states']:
            before=state['end']
            variants=[]
            castle=before.copy()
            castle.castling_rights=before.rooks & (chess.BB_RANK_1|chess.BB_RANK_8)
            castle.castling_rights=castle.clean_castling_rights()
            if castle.castling_rights!=before.castling_rights:variants.append(('castling_rights',castle))
            for file in range(8):
                ep=before.copy();ep.ep_square=chess.square(file,5 if ep.turn else 2)
                if ep.ep_square!=before.ep_square and ep.is_valid():variants.append(('en_passant_right',ep))
            for kind,b in variants:
                if not b.is_valid():continue
                for move in b.legal_moves:
                    q=b.copy();q.push(move)
                    if q.board_fen()==layout:supplements.append({'requires':kind,'move':move.uci(),'hypothetical_fen':b.fen(en_passant='fen')})
        if supplements:diagnostic['rights_supplements_not_applied']=supplements
        if diagnostic:log['unapplied_assumption']=diagnostic
        return None,log
    if not same and len(log['matching_move_uci'])!=1:
        log['reason']='ambiguous_single_step';return None,log
    surviving=[]
    conflicts=[]
    for state,move,start in candidates:
        if not right['assumed_state'] and right['root_fen'] and core(start)!=core(chess.Board(right['root_fen'])):
            conflicts.append('known_right_state_conflict');continue
        after=replay(start,right,positions)
        if after is not None:surviving.append((state,move,start,after))
    if not surviving:
        log['reason']='known_right_state_conflict' if conflicts else 'right_moves_illegal_under_carried_state'
        return None,log
    if len(surviving)<len(chain['states']):
        log['assumptions'].append({'type':'unknown_left_turn_resolved_by_legal_continuation',
                                   'root_fens':[s[0]['root_fen'] for s in surviving]})
    for state,move,start,after in surviving:
        if right['root_fen'] and start.fen()!=right['root_fen']:
            fields=['placement','turn','castling','en_passant','halfmove','fullmove']
            original=right['root_fen'].split();inherited=start.fen().split()
            log['assumptions'].append({'type':'retain_left_state_instead_of_right_placeholder',
              'differences':{k:{'right_original':a,'inherited':b} for k,a,b in zip(fields,original,inherited) if a!=b}})
    log.update(accepted=True,reason='duplicate_endpoint' if same else 'unique_legal_one',
               left_fens=[s[0]['end'].fen() for s in surviving],
               right_start_carried_fens=[s[2].fen() for s in surviving],
               source_root_observation=copy.deepcopy(right['observations'][0]))
    result=copy.deepcopy(chain)
    result['source_ids'].append(right['id'])
    result['states']=[{'root_fen':s[0]['root_fen'],'end':s[3]} for s in surviving]
    result['assumed_state']=chain['assumed_state'] or right['assumed_state']
    obs=copy.deepcopy(right['observations'])
    for i,o in enumerate(obs):o.update(source_group=right['id'],source_step=i)
    if same:
        result['root_aliases'].append({'merged_step':len(result['actions']),'observation':obs[0],
                                       'source_group':right['id'],'reason':'duplicate'})
        log['removed_duplicate_start']=True
    else:
        move=surviving[0][1]
        result['actions'].append({'uci':move.uci(),'origin':'local_bridge','source_group':right['id'],
                                  'source_step':0,'boundary':[chain['source_ids'][-1],right['id']]})
        result['observations'].append(obs[0])
        log['removed_duplicate_start']=False
    result['actions'].extend([{**copy.deepcopy(m),'source_group':right['id'],'source_step':i+1,'origin':'original'}
                               for i,m in enumerate(right['moves'])])
    result['observations'].extend(obs[1:])
    result['last_original_end_s']=max(o['time_s'] for o in right['observations'])
    return result,log

def stitch(source):
    source_bytes=json.dumps(source,ensure_ascii=False,sort_keys=True).encode()
    ordered=sorted(source['groups'],key=lambda g:(g['observations'][0]['time_s'],g['id']))
    chains=[];logs=[]
    if not ordered:
        return {**copy.deepcopy(source), 'joins':[], 'source_sha256':hashlib.sha256(source_bytes).hexdigest()}
    current=initialize(ordered[0],source['positions'])
    for right in ordered[1:]:
        combined,log=trial(current,right,source['positions']);logs.append(log)
        if combined is not None:current=combined
        else:chains.append(current);current=initialize(right,source['positions'])
    chains.append(current)
    groups=[];pgns=[]
    for i,chain in enumerate(chains):
        root_fen=chain['states'][0]['root_fen'] if chain['states'] else None
        moves=[]
        if chain['actions']:
            assert root_fen is not None
            board=chess.Board(root_fen)
            game=chess.pgn.Game();game.setup(board)
            game.headers['Event']=f'Locally stitched fragment {i}'
            game.headers['SourceFragments']=','.join(map(str,chain['source_ids']))
            game.headers['StateAssumptions']='conditional source state; inherited without turn flips or adding castling/en-passant rights' if chain['assumed_state'] else 'source known state preserved'
            node=game;node.comment=f"video {chain['observations'][0]['time_s']}s"
            for action,obs in zip(chain['actions'],chain['observations'][1:],strict=True):
                move=chess.Move.from_uci(action['uci']);assert move in board.legal_moves
                san=board.san(move);board.push(move)
                assert board.board_fen()==source['positions'][obs['position']]['placement']
                moves.append({**action,'san':san,'fen':board.fen()})
                node=node.add_variation(move);node.comment=f"video {obs['time_s']}s; source {obs['source_group']}:{obs['source_step']}; {action['origin']}"
            for alias in chain['root_aliases']:
                n=game
                for _ in range(alias['merged_step']):n=n.variation(0)
                n.comment+=f"; duplicate root source {alias['source_group']} at {alias['observation']['time_s']}s"
            text=str(game)+'\n\n';pgns.append(text)
        else:text=None
        group={'id':i,'kind':'pgn' if moves else 'fen','segment':chain['segment'],
               'source_ids':chain['source_ids'],'root_fen':root_fen,'root_state_alternatives':[s['root_fen'] for s in chain['states']],
               'assumed_state':chain['assumed_state'],'moves':moves,'observations':chain['observations'],
               'root_aliases':chain['root_aliases'],'pgn':text}
        groups.append(group)
    accepted=[l for l in logs if l['accepted']]
    summary={'original_groups':len(ordered),'stitched_groups':len(groups),'original_pgn_fragments':source['summary']['pgn_fragments'],
             'pgn_fragments':len(pgns),'linked_moves':sum(len(g['moves']) for g in groups),
             'original_moves':source['summary']['linked_moves'],'duplicate_joins':sum(l['kind']=='duplicate' for l in accepted),
             'single_move_joins':sum(l['kind']=='legal_one' for l in accepted),'rejected_boundaries':sum(not l['accepted'] for l in logs),
             'longest_fragment_moves':max(len(g['moves']) for g in groups),
             'standalone_unique_positions':len({g['observations'][0]['position'] for g in groups if g['kind']=='fen'}),
             'unique_positions':len(source['positions'])}
    result={'summary':summary,'source_sha256':hashlib.sha256(source_bytes).hexdigest(),
            'positions':source['positions'],'groups':groups,'joins':logs,
            'original_order':[g['id'] for g in ordered]}
    return result
