"""Production forest reconstruction: cached candidates, joint choice, relocation, <=3 plies."""
import copy
import io
import json
import time
from collections import defaultdict
import chess
import chess.pgn
from state_graph import build
from reconcile_trees import reconcile
from reconcile_nearby_cached import apply

def relocate(original):
    d=copy.deepcopy(original); nodes=d['nodes']; logs=[]
    def children(i): return [n for n in nodes if n.get('active',True) and n['parent']==i]
    def replay(n,b,states):
        if b.board_fen()!=n['placement']: return False
        states[n['id']]=b.fen(en_passant='fen')
        for c in children(n['id']):
            m=chess.Move.from_uci(c['move_uci'])
            if m not in b.legal_moves: return False
            q=b.copy();q.push(m)
            if not replay(c,q,states): return False
        return True
    # Only replace an unsupported singleton root with exactly one child.
    # Every node is considered, including nodes already assigned a parent.
    for n in nodes:
        if n['parent'] is None: continue
        old=nodes[n['parent']]
        if old['parent'] is not None or len(old['sources'])!=1 or len(children(old['id']))!=1: continue
        if not old.get('active',True): continue
        t=min(s['time_s'] for s in n['sources']); seg=n['sources'][0]['segment']; matches=[]
        for target in nodes:
            if not target.get('active',True) or target['tree']==n['tree']: continue
            times=[s['time_s'] for s in target['sources'] if s['segment']==seg and s['time_s']<t and s.get('time_status')!='unknown_within_interval']
            if len(target['sources'])<2 or not times: continue
            b=chess.Board(target['fen'])
            # Require one-square discrepancy at the suspect root.
            ob=chess.Board(old['fen'])
            if sum(b.piece_at(s)!=ob.piece_at(s) for s in chess.SQUARES)!=1: continue
            for m in list(b.legal_moves):
                q=b.copy();q.push(m); states={}
                if replay(n,q,states): matches.append((target,m,states,b.san(m)))
        if len(matches)!=1: continue
        target,m,states,san=matches[0]
        logs.append({'node':n['id'],'old_parent':old['id'],'new_parent':target['id'],'uci':m.uci(),'san':san,'before_nodes':{str(i):copy.deepcopy(nodes[i]) for i in [old['id'],*states]},'status':'conditional_visual_outlier_relocation'})
        old['active']=False;old['exclusion_reason']='singleton root contradicted by repeated historical state and unique legal continuation'
        n['parent']=target['id'];n['move_uci']=m.uci()
        for i,fen in states.items(): nodes[i].update(fen=fen,tree=target['tree'],state_status='conditional_all_node_relocation')
    d['relocations']=logs
    active=[n for n in nodes if n.get('active',True)]
    d['summary'].update(trees=sum(n['parent'] is None for n in active),active_nodes=len(active),excluded_nodes=len(nodes)-len(active),relocations=len(logs),branch_nodes=sum(len(children(n['id']))>1 for n in active))
    return d

def validate_export(d):
    ns=d['nodes']; games=[];seen=set()
    def visit(n,p):
        assert p.board().fen(en_passant='fen')==n['fen']
        assert n['id'] not in seen;seen.add(n['id'])
        p.comment=json.dumps({'sources':n['sources'],'state_status':n.get('state_status'),'bridge_assumption':n.get('bridge_assumption')},ensure_ascii=False)
        for c in ns:
            if c.get('active',True) and c['parent']==n['id']:
                m=chess.Move.from_uci(c['move_uci']);assert m in p.board().legal_moves
                visit(c,p.add_variation(m))
    for n in ns:
        if n.get('active',True) and n['parent'] is None:
            g=chess.pgn.Game();g.setup(chess.Board(n['fen']));visit(n,g);games.append(g)
    text='\n\n'.join(str(g) for g in games)
    stream=io.StringIO(text)
    while (g:=chess.pgn.read_game(stream)) is not None: assert not g.errors
    assert len(games)==d['summary']['trees']
    assert seen=={n['id'] for n in ns if n.get('active',True)}
    return text


def joint(source):
 d,games=build(source);d['summary']={'trees':len(games)};d=reconcile(d,source)
 proposals=apply(d,source,window=-1)['nearby_merges']
 options=[(e['root'],m) for e in proposals for m in e['all_candidates'] if m['gap_s']<=30]
 best=None;best_count=-1;tested=0;complete=True;start=time.perf_counter()
 def trial(selected):
  q=copy.deepcopy(d);ns=q['nodes']
  for rid,m in selected: ns[rid].update(parent=m['target'],move_uci=m['uci'])
  seen=set();groups={g['id']:g for g in source['groups']}
  def visit(n,b,tree):
   if n['id'] in seen or b.board_fen()!=n['placement']:raise ValueError()
   for s in n['sources']:
    g=groups[s['group']]
    if s['step']==0 and not g['assumed_state'] and g['root_fen']:
     known=chess.Board(g['root_fen'])
     if (b.turn,b.castling_rights,b.ep_square)!=(known.turn,known.castling_rights,known.ep_square):raise ValueError()
   seen.add(n['id']);n.update(fen=b.fen(en_passant='fen'),tree=tree)
   for c in ns:
    if c['parent']==n['id']:
     m=chess.Move.from_uci(c['move_uci'])
     if m not in b.legal_moves:raise ValueError()
     following=b.copy();following.push(m);visit(c,following,tree)
  roots=[n for n in ns if n['parent'] is None]
  for i,n in enumerate(roots):visit(n,chess.Board(n['fen']),i)
  if len(seen)!=len(ns):raise ValueError()
  q['summary']['trees']=len(roots);q['joint_selected']=selected
  return q
 def search(i,selected,used):
  nonlocal best,best_count,tested,complete
  if time.perf_counter()-start>15:complete=False;return
  if i==len(options):
   tested+=1
   if len(selected)<=best_count:return
   try:q=trial(selected)
   except ValueError:return
   best=q;best_count=len(selected);return
  rid,m=options[i]
  if rid not in used:search(i+1,selected+[(rid,m)],used|{rid})
  search(i+1,selected,used)
 search(0,[],set())
 best=relocate(best or d);best['joint_search']={'candidate_edges':len(options),'tested_combinations':tested,'complete':complete,'selected_edges':best_count,'scope':'one-ply, same segment, 30 seconds; fixed observed layouts; root attachments plus conservative relocation'}
 return best


def key(b):return (b.pawns,b.knights,b.bishops,b.rooks,b.queens,b.kings,*b.occupied_co)

def extend(graph,source,max_depth,budget=2.0):
 d=copy.deepcopy(graph);ns=d['nodes'];groups={g['id']:g for g in source['groups']};logs=[]
 def adjacency():
  ch=defaultdict(list)
  for n in ns:
   if n.get('active',True) and n['parent'] is not None:ch[n['parent']].append(n)
  return ch
 ch=adjacency()
 def replay(n,b,states):
  if key(b)!=key(chess.Board(n['fen'])):return False
  for s in n['sources']:
   if s.get('group') not in groups:continue
   g=groups[s['group']]
   if s['step']==0 and not g['assumed_state'] and g['root_fen']:
    known=chess.Board(g['root_fen'])
    if (known.turn,known.castling_rights,known.ep_square)!=(b.turn,b.castling_rights,b.ep_square):return False
  states[n['id']]=b.fen(en_passant='fen')
  for c in ch[n['id']]:
   m=chess.Move.from_uci(c['move_uci'])
   if m not in b.legal_moves:return False
   q=b.copy();q.push(m)
   if not replay(c,q,states):return False
  return True
 roots=sorted([n for n in ns if n.get('active',True) and n['parent'] is None],key=lambda n:min(s['time_s'] for s in n['sources']))
 for root in roots:
  t=min(s['time_s'] for s in root['sources']);seg=root['sources'][0]['segment'];target=chess.Board(root['fen']);tk=key(target)
  sources=[]
  for n in ns:
   if not n.get('active',True) or n['tree']==root['tree']:continue
   times=[s['time_s'] for s in n['sources'] if s['segment']==seg and s.get('image_kind')!='inferred_board' and s.get('time_status')!='unknown_within_interval' and 0<t-s['time_s']<=30]
   if times:sources.append((n,max(times)))
  if not sources:continue
  for depth in range(1,max_depth+1):
   start=time.perf_counter();matches=[];visited=0;complete=True;ambiguous=False
   for origin,ot in sources:
    b=chess.Board(origin['fen'])
    def dfs(left,path):
     nonlocal visited,complete,ambiguous
     if not complete or ambiguous:return
     visited+=1
     if visited%256==0 and time.perf_counter()-start>budget:complete=False;return
     if left==0:
      if key(b)==tk:
       states={}
       if replay(root,b,states):
        matches.append((origin,ot,path[:],states));ambiguous=len(matches)>1
      return
     delta=b.occupied.bit_count()-target.occupied.bit_count()
     if delta<0 or delta>left:return
     for color in chess.COLORS:
      moves=(left+int(b.turn==color))//2
      missing=sum((target.pieces_mask(pt,color)&~b.pieces_mask(pt,color)).bit_count() for pt in chess.PIECE_TYPES)
      if missing>2*moves:return
     for m in list(b.legal_moves):
      b.push(m);dfs(left-1,path+[m.uci()]);b.pop()
      if not complete or ambiguous:return
    dfs(depth,[])
    if not complete or ambiguous:break
   log={'root':root['id'],'depth':depth,'seconds':time.perf_counter()-start,'visited':visited,'sources':len(sources),'status':'ambiguous' if ambiguous else 'incomplete' if not complete else 'unique' if matches else 'no_path'};log['candidate_examples']=[{'source_node':m[0]['id'],'uci':m[2]} for m in matches];logs.append(log)
   if ambiguous or not complete:break
   if not matches:continue
   origin,ot,path,states=matches[0];b=chess.Board(origin['fen']);parent=origin['id'];sans=[]
   for j,u in enumerate(path):
    m=chess.Move.from_uci(u);sans.append(b.san(m));b.push(m)
    if j==len(path)-1:root.update(parent=parent,move_uci=u)
    else:
     nid=len(ns);ns.append({'id':nid,'tree':origin['tree'],'parent':parent,'fen':b.fen(en_passant='fen'),'placement':b.board_fen(),'move_uci':u,'sources':[{'segment':seg,'time_s':t,'time_status':'unknown_within_interval','time_interval_s':[ot,t],'image_kind':'inferred_board','origin':'bounded_deep_search'}],'state_status':'inferred_not_visually_verified'});parent=nid
   for nid,fen in states.items():ns[nid].update(fen=fen,tree=origin['tree'],state_status='conditional_deep_attachment')
   root['bridge_assumption']={'kind':'inferred_multi_ply','time_interval_s':[ot,t],'confirmation':'not visually verified','depth':depth}
   log.update(source_node=origin['id'],uci=path,san=sans,interval_s=[ot,t]);ch=adjacency();break
 active=[n for n in ns if n.get('active',True)]
 d['summary'].update(trees=sum(n['parent'] is None for n in active),active_nodes=len(active),branch_nodes=sum(len(ch[n['id']])>1 for n in active))
 d['deep_search']=logs;return d


def reconstruct(source):
    """Preserve raw evidence; only commit complete unique shortest-depth bridges."""
    result=extend(joint(source),source,max_depth=3)
    result['algorithm']={'version':1,'max_depth_plies':3,'window_s':30,'seconds_per_boundary_depth':2.0,'ambiguity_policy':'retain independent tree','four_ply_enabled':False}
    result['summary']['nodes']=len(result['nodes'])
    result['summary']['source_groups']=len(source['groups'])
    result['summary']['deep_connections']=sum(x['status']=='unique' for x in result['deep_search'])
    result['summary']['pending_deep_ambiguities']=sum(x['status']=='ambiguous' for x in result['deep_search'])
    validate_export(result)
    return result
