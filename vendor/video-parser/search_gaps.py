"""Bounded two-ply gap explanations, never commits inferred moves."""
import hashlib
import json
import time
import html
import chess
from reconstruct import ROOT
from stitch_local import initialize, replay, core

def search(starts,target,compatible=lambda b:True,max_nodes=100000,seconds=5):
    begun=time.monotonic();visited=0;solutions={};complete=True
    def visit(board,path,start):
        nonlocal visited,complete
        if visited>=max_nodes or time.monotonic()-begun>=seconds:
            complete=False;return
        visited+=1
        if path and board.board_fen()==target and compatible(board):
            key=tuple(path)
            entry=solutions.setdefault(key,{'uci':path[:],'start_fens':[],'end_fens':[]})
            if start not in entry['start_fens']:entry['start_fens'].append(start)
            fen=board.fen(en_passant='fen')
            if fen not in entry['end_fens']:entry['end_fens'].append(fen)
        if len(path)==2:return
        for move in list(board.legal_moves):
            if not complete:return
            board.push(move);visit(board,path+[move.uci()],start);board.pop()
    for b in starts:
        if not complete:break
        if b.is_valid():visit(b.copy(),[],b.fen(en_passant='fen'))
    matches=list(solutions.values())
    return {'complete':complete,'visited_nodes':visited,'elapsed_s':time.monotonic()-begun,
            'status':'incomplete' if not complete else 'unique_within_two_ply' if len(matches)==1 else 'ambiguous' if matches else 'no_path_within_two_ply',
            'paths':matches,'depth_limit_plies':2,'committed':False}

def find_gaps(source, graph, source_sha256):
    events={e['source_group']:e for e in graph['events']}
    groups=sorted(source['groups'],key=lambda g:(g['observations'][0]['time_s'],g['id']))
    rows=[]
    for left,right in zip(groups,groups[1:]):
        entry={'left_group':left['id'],'right_group':right['id'],
               'left_time_s':max(o['time_s'] for o in left['observations']),
               'right_time_s':right['observations'][0]['time_s'],
               'left_image':left['observations'][-1]['image'],'right_image':right['observations'][0]['image'],
               'history_event':events[right['id']], 'committed':False}
        if left['segment']!=right['segment']:entry['status']='different_localization_segment'
        elif entry['left_time_s']>entry['right_time_s']:entry['status']='overlapping_time_ranges'
        elif events[right['id']]['historical_nodes']:
            entry['status']='historical_recurrence_deferred'
        else:
            states=initialize(left,source['positions'])['states']
            target=source['positions'][right['observations'][0]['position']]['placement']
            def compatible(b):
                if not right['assumed_state'] and right['root_fen'] and core(b)!=core(chess.Board(right['root_fen'])):return False
                return replay(b,right,source['positions']) is not None
            if not states:entry['status']='no_valid_left_state'
            else:
                entry.update(search([s['end'] for s in states],target,compatible))
                entry['left_state_assumed']=left['assumed_state']
                entry['right_state_assumed']=right['assumed_state']
                entry['endpoint_visual_support']=[bool((g['observations'][i].get('correction') or {}).get('accepted') or (g['observations'][i].get('correction') or {}).get('new_anchor')) for g,i in ((left,-1),(right,0))]
                for p in entry.get('paths',[]):
                    b=chess.Board(p['start_fens'][0]);sans=[];fens=[]
                    for uci in p['uci']:
                        m=chess.Move.from_uci(uci);assert m in b.legal_moves
                        sans.append(b.san(m));b.push(m);fens.append(b.fen(en_passant='fen'))
                    assert b.board_fen()==target and compatible(b)
                    p.update(san=sans,hypothetical_fens=fens,evidence='endpoint-constrained inference; intermediate frames not verified')
        rows.append(entry)
    summary={s:sum(r['status']==s for r in rows) for s in sorted({r['status'] for r in rows})}
    result={'summary':summary,'source_sha256':source_sha256,'policy':'2 plies; 100000 nodes; 5 seconds per boundary; history matches deferred; no moves committed','boundaries':rows}
    return result
