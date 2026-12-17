"""Conservative score-based one-ply correction with explicit cursor occlusion."""
import json
import math
from pathlib import Path
import cv2
import numpy as np
import chess
import chess.svg
from reconstruct import ROOT,placement,roots
from cursor_detection import CursorDetector
from recognize_tiles import LABELS

POLICY={'occluded_weight':.05,'margin_log_units':2.,'min_visible_probability':.35,
        'mean_visible_probability':.85,'strong_disagreement':.70,'move_visible_support':.70,
        'seed_min_probability':.65,'seed_masked_probability':.95}

def labels(board):
    return np.array([[LABELS.index(board.piece_at(chess.square(c,7-r)).symbol())
                      if board.piece_at(chess.square(c,7-r)) else 0 for c in range(8)] for r in range(8)])

def choose(boards,probabilities,occluded):
    probs=np.array(probabilities,dtype=float)
    weights=np.ones((8,8))
    for r,c in occluded: weights[r,c]=POLICY['occluded_weight']
    visible=weights==1
    candidates={}
    for board in boards:
        options=[(None,board.copy())]
        for move in board.legal_moves:
            following=board.copy();following.push(move);options.append((move,following))
        for move,following in options:
            key=following.board_fen()
            if key not in candidates:
                ids=labels(following)
                chosen=np.take_along_axis(probs,ids[:,:,None],axis=2)[:,:,0]
                score=float((weights*np.log(np.maximum(chosen,1e-9))).sum())
                candidates[key]={'placement':key,'score':score,'ids':ids,'chosen':chosen,'options':[]}
            candidates[key]['options'].append((board,move,following))
    if not candidates: return None,{'accepted':False,'reason':'no_reliable_previous_position','action':'unresolved','corrected_cells_rc':[]}
    ranked=sorted(candidates.values(),key=lambda x:x['score'],reverse=True)
    best=ranked[0]
    margin=best['score']-ranked[1]['score'] if len(ranked)>1 else None
    chosen=best['chosen']
    raw=probs.argmax(axis=2)
    min_visible=float(chosen[visible].min()) if visible.any() else 0
    mean_visible=float(chosen[visible].mean()) if visible.any() else 0
    strong=((raw!=best['ids'])&(probs.max(axis=2)>=POLICY['strong_disagreement'])&visible)
    reasons=[]
    if margin is not None and margin<POLICY['margin_log_units']: reasons.append('ambiguous_candidates')
    if min_visible<POLICY['min_visible_probability']: reasons.append('unsupported_unoccluded_square')
    if mean_visible<POLICY['mean_visible_probability']: reasons.append('weak_overall_visible_support')
    if strong.any(): reasons.append('strong_unoccluded_disagreement')
    previous,move,following=best['options'][0]
    changed=best['ids']!=labels(previous)
    if move is not None and not ((changed&visible)&(chosen>=POLICY['move_visible_support'])).any():
        reasons.append('move_only_supported_under_cursor')
    decisive=[]
    if len(ranked)>1:
        different=best['ids']!=ranked[1]['ids']
        decisive=np.argwhere(different&visible&(chosen>=.65)).tolist()
        if not decisive: reasons.append('no_visible_discriminating_square')
    detail={'accepted':not reasons,'reason':','.join(reasons) if reasons else 'unique_supported_candidate',
            'action':'unchanged' if move is None else 'move','margin':margin,
            'min_visible_probability':min_visible,'mean_visible_probability':mean_visible,
            'candidate_count':len(ranked),'decisive_cells_rc':decisive,
            'top_candidates':[{'placement':c['placement'],'weighted_log_score':c['score']} for c in ranked[:3]],
            'corrected_cells_rc':np.argwhere(raw!=best['ids']).tolist() if not reasons else []}
    return best if not reasons else None,detail


def correct(raw, stage2, annotations=None):
    annotations=annotations or {}
    segments={e['id']:e['segment'] for e in stage2['events']}
    items=[r for r in raw if r['kind']!='before']
    for r in items: r['segment']=r.get('segment',segments.get(r.get('event')))
    items.sort(key=lambda r:(r['segment'],r['time_s'],r['kind']=='after'))
    boards=[];segment=None;decisions=[];corrected=[]
    for i,item in enumerate(items):
        if segment!=item['segment']: boards=[];segment=item['segment']
        cursor=annotations.get(item['observation_id'],{'status':'disabled','detections':[],'occluded_cells_rc':[],'unknown_if_not_detected':True})
        raw_layout=placement(item['matrix'])
        best,detail=choose(boards,item['probabilities'],cursor['occluded_cells_rc'])
        result=dict(item)
        if best is not None:
            boards=[x[2] for x in best['options']]
            result['raw_matrix']=item['matrix']
            result['matrix']=np.array(LABELS)[best['ids']].tolist()
            result['confidence']=best['chosen'].tolist()
            used_layout=best['placement']
        else:
            used_layout=raw_layout
            options,assumed=roots(raw_layout)
            confidence=np.array(item['confidence'])
            mask_ok=all(confidence[r,c]>=POLICY['seed_masked_probability'] for r,c in cursor['occluded_cells_rc'])
            reliable=bool(options) and confidence.min()>=POLICY['seed_min_probability'] and (mask_ok or not assumed)
            if reliable:
                boards=options
                detail['new_anchor']=True
            else: detail['new_anchor']=False
        result['cursor']=cursor
        result['correction']=detail
        corrected.append(result)
        decision={'id':i,'time_s':item['time_s'],'segment':segment,'event':item.get('event'),
                  'observation_id':item['observation_id'],'raw_placement':raw_layout,'used_placement':used_layout,'cursor':cursor,**detail}
        decisions.append(decision)
    summary={'observations':len(items),'cursor_detected':sum(bool(x['cursor']['detections']) for x in decisions),
             'accepted_unchanged':sum(x['accepted'] and x['action']=='unchanged' for x in decisions),
             'accepted_moves':sum(x['accepted'] and x['action']=='move' for x in decisions),
             'corrected_observations':sum(bool(x['corrected_cells_rc']) for x in decisions),
             'corrected_cells':sum(len(x['corrected_cells_rc']) for x in decisions),
             'rejected_observations':sum(not x['accepted'] for x in decisions)}
    return corrected, {'policy':POLICY,'summary':summary,'decisions':decisions}
