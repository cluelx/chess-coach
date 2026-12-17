"""Reversible second-pass conditional root reconciliation."""
import copy
import hashlib
import io
import json
import chess
import chess.pgn
from reconstruct import ROOT

def reconcile(original,source):
    graph=copy.deepcopy(original);nodes={n['id']:n for n in graph['nodes']};logs=[]
    groups={g['id']:g for g in source['groups']}
    def children(nid):return [n for n in nodes.values() if n['parent']==nid]
    def subtree(nid):
        yield nid
        for n in children(nid):yield from subtree(n['id'])
    def move_between(parent,child):
        b=chess.Board(parent['fen'])
        for m in list(b.legal_moves):
            b.push(m);match=b.fen(en_passant='fen')==child['fen'];b.pop()
            if match:return m.uci()
        raise AssertionError('Missing source edge')
    for n in list(nodes.values()):
        if n['parent'] is not None:n['move_uci']=move_between(nodes[n['parent']],n)
    def trial(root,target):
        proposed={}
        def check(nid,b):
            n=nodes[nid]
            if b.board_fen()!=n['placement']:return False
            for s in n['sources']:
                g=groups[s['group']]
                if s['step']==0 and not g['assumed_state'] and g['root_fen']:
                    known=chess.Board(g['root_fen'])
                    if (b.turn,b.castling_rights,b.ep_square)!=(known.turn,known.castling_rights,known.ep_square):return False
            proposed[nid]=b.fen(en_passant='fen')
            for c in children(nid):
                m=chess.Move.from_uci(c['move_uci'])
                if m not in b.legal_moves:return False
                following=b.copy();following.push(m)
                if not check(c['id'],following):return False
            return True
        return proposed if check(root['id'],chess.Board(target['fen'])) else None
    # One merge per round, then recompute candidates and all descendant states.
    changed=True
    while changed:
        changed=False
        for root in sorted([n for n in nodes.values() if n['parent'] is None],key=lambda n:min(s['time_s'] for s in n['sources'])):
            start=min(s['time_s'] for s in root['sources']);desc=set(subtree(root['id']))
            candidates=[]
            for target in list(nodes.values()):
                if target['id'] in desc or target['tree']==root['tree'] or target['placement']!=root['placement']:continue
                if not any(s['time_s']<start and s['segment']==root['sources'][0]['segment'] and s.get('time_status')!='unknown_within_interval' for s in target['sources']):continue
                proposal=trial(root,target)
                if proposal is not None:candidates.append((target,proposal))
            if len(candidates)!=1:continue
            target,proposal=candidates[0]
            before={str(i):copy.deepcopy(nodes[i]) for i in desc}
            log={'status':'conditional_merge','root_node':root['id'],'target_node':target['id'],
                 'source_tree':root['tree'],'target_tree':target['tree'],'candidate_count':1,
                 'basis':'same placement, unique earlier compatible node, all subtree branches replay legally',
                 'uncertainty':'Does not prove UI undo or castling history; source visual errors remain possible.',
                 'before_nodes':before,'inherited_fens':proposal}
            logs.append(log)
            rid=root['id'];tid=target['id']
            for i in desc:
                nodes[i]['fen']=proposal[i];nodes[i]['tree']=target['tree']
                nodes[i]['state_status']='conditional_second_pass_merge'
                if nodes[i]['parent']==rid:nodes[i]['parent']=tid
            target['sources'].extend(root['sources']);target['conditional_merges']=target.get('conditional_merges',[])+[len(logs)-1]
            for key,ids in graph['group_nodes'].items():graph['group_nodes'][key]=[tid if i==rid else i for i in ids]
            for e in graph['events']:
                if e.get('node')==rid:e['node']=tid
                if e['source_group'] in [s['group'] for s in root['sources'] if s['step']==0]:
                    e['first_pass_action']=e['action'];e.update(action='second_pass_conditional',node=tid,conditional_merge=len(logs)-1)
            del nodes[rid];changed=True;break
    ids={old:i for i,old in enumerate(sorted(nodes))};trees={old:i for i,old in enumerate(sorted({n['tree'] for n in nodes.values()}))}
    for n in nodes.values():
        n['original_node_id']=n['id'];n['id']=ids[n['id']];n['tree']=trees[n['tree']]
        if n['parent'] is not None:n['parent']=ids[n['parent']]
    graph['nodes']=sorted(nodes.values(),key=lambda n:n['id'])
    graph['group_nodes']={str(k):[ids[i] for i in v] for k,v in graph['group_nodes'].items()}
    for e in graph['events']:
        for key in ('historical_nodes','compatible_nodes'):
            e['first_pass_'+key]=e[key];e[key]=list(dict.fromkeys(ids[i] for i in e[key] if i in ids))
        if 'node' in e:e['node']=ids[e['node']]
    graph['conditional_merges']=logs
    graph.setdefault('summary',{}).update(trees=len(trees),nodes=len(nodes),second_pass_merges=len(logs))
    graph['summary']['actions']={a:sum(e['action']==a for e in graph['events']) for a in {e['action'] for e in graph['events']}}
    graph['summary']['branch_nodes']=sum(sum(c['parent']==n['id'] for c in graph['nodes'])>1 for n in graph['nodes'])
    return graph

def export(graph,source):
    games=[];nodes=graph['nodes']
    def append(n,p):
        p.comment=json.dumps({'sources':n['sources'],'state_status':n['state_status'],'conditional_merges':n.get('conditional_merges',[]),'bridge_assumption':n.get('bridge_assumption')},ensure_ascii=False)
        for c in nodes:
            if c['parent']==n['id']:
                m=chess.Move.from_uci(c['move_uci']);assert m in p.board().legal_moves
                child=p.add_variation(m);assert child.board().fen(en_passant='fen')==c['fen'];append(c,child)
    for n in nodes:
        if n['parent'] is None:
            g=chess.pgn.Game();g.setup(chess.Board(n['fen']));g.headers['Event']=f"Conditionally reconciled tree {n['tree']}";append(n,g);games.append(g)
    for g in source['groups']:
        mapped=graph['group_nodes'][str(g['id'])]
        if not mapped:assert not g['moves'];continue
        assert len(mapped)==len(g['observations'])
        for nid,o in zip(mapped,g['observations'],strict=True):assert nodes[nid]['placement']==source['positions'][o['position']]['placement']
        for a,b,m in zip(mapped[:-1],mapped[1:],g['moves'],strict=True):assert nodes[b]['parent']==a and nodes[b]['move_uci']==m['uci']
    return '\n\n'.join(str(g) for g in games)+'\n'

