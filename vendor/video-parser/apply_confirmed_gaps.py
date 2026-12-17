"""Apply the eight user-reviewed paths before historical-node restoration."""
import copy
import json
import hashlib
import chess
from reconstruct import ROOT
from stitch_local import initialize,replay

def apply_paths(source, accepted):
    source=copy.deepcopy(source)
    edges={(r['left_group'],r['right_group']):(i,r) for i,r in enumerate(accepted)}
    groups=[];logs=[]
    for original in sorted(source['groups'],key=lambda g:(g['observations'][0]['time_s'],g['id'])):
        right=copy.deepcopy(original)
        right['source_stitched_groups']=[right['id']]
        if groups and (groups[-1]['source_stitched_groups'][-1],right['id']) in edges:
            left=groups[-1];i,row=edges[(left['source_stitched_groups'][-1],right['id'])];p=row['paths'][0]
            states=initialize(left,source['positions'])['states']
            valid=[]
            for s in states:
                b=s['end'].copy();steps=[]
                for uci in p['uci']:
                    m=chess.Move.from_uci(uci)
                    if m not in b.legal_moves:break
                    san=b.san(m);b.push(m);steps.append((uci,san,b.copy()))
                if len(steps)==2 and b.board_fen()==source['positions'][right['observations'][0]['position']]['placement'] and replay(b,right,source['positions']) is not None:valid.append((s,steps))
            assert valid,(left['id'],right['id'])
            state,steps=valid[0];left['root_fen']=state['root_fen']
            offset=len(left['moves'])+2
            left['root_aliases'].extend({**a,'merged_step':a['merged_step']+offset} for a in right.get('root_aliases',[]))
            for j,(uci,san,b) in enumerate(steps):
                if j==0:
                    pid=len(source['positions']);source['positions'].append({'id':pid,'placement':b.board_fen(),'provisional_fen':b.fen(),'valid_with_some_turn':True,'occurrences':[], 'origin':'user_confirmed_gap_inference'})
                    observation={'position':pid,'segment':left['segment'],'time_s':row['right_time_s'],
                        'time_status':'unknown_within_interval','time_interval_s':[row['left_time_s'],row['right_time_s']],
                        'image':None,'image_kind':'inferred_board',
                        'correction':{'accepted':True,'action':'move','reason':'user_confirmed_gap_inference'},
                        'origin':'user_confirmed_gap_inference'}
                else:observation=right['observations'][0]
                left['observations'].append(observation)
                left['moves'].append({'uci':uci,'san':san,'fen':b.fen(),'origin':'user_confirmed_gap_inference','confirmation':'user approved candidate path','interval_s':[row['left_time_s'],row['right_time_s']]})
            left['moves'].extend(right['moves']);left['observations'].extend(right['observations'][1:])
            left['source_ids'].extend(right['source_ids']);left['source_stitched_groups'].extend(right['source_stitched_groups'])
            left['assumed_state']=left['assumed_state'] or right['assumed_state']
            logs.append({'left':row['left_group'],'right':row['right_group'],'path':p,'confirmation':'user confirmed','committed':True})
        else:groups.append(right)
    for i,g in enumerate(groups):g['id']=i
    source['groups']=groups;source['confirmed_gap_joins']=logs
    source['summary']['linked_moves']=sum(len(g['moves']) for g in groups)

    return source
