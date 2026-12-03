"""Reviewed dependency catalog and bounded, read-only semantic graph discovery.

Dependencies describe potential downstream effects, never grant permission to
mutate a subject or execute a rule. Only registered code executes operations.
"""
import hashlib
import json
from collections import deque
from .ontology import Invalid, identifier, RELATIONS

VERSION=1
# A subsystem's implementation status is distinct from a specific capability's.
SUBSYSTEMS=(
    ("ledger","implemented"),("semantic_state","implemented"),
    ("library","implemented"),("sprite_projection","partial"),
    ("spatial_graph","implemented"),("spatial_projection","planned"),
    ("geometry","planned"),("occupancy","planned"),("movement","planned"),
    ("collision","planned"),("material_constraints","planned"),
    ("lighting","planned"),("visibility","planned"),("wind","planned"),
    ("local_clocks","planned"),("behavior","planned"),("physiology","planned"),
    ("spiritual_resonance","planned"),("music","planned"),
    ("spell_maintenance","planned"),("effect_expiration","planned"),
)
# (signal, subsystem, kind). Signals may be prospective: this does not
# register an executable property or add it to entity documents.
SIGNALS=(
    ("matter.condition","sprite_projection","projection"),
    ("matter.condition","material_constraints","consequence"),
    ("matter.integrity","material_constraints","consequence"),
    ("matter.fracture_resistance","material_constraints","consequence"),
    ("matter.hinge_resistance","material_constraints","consequence"),
    ("matter.material","sprite_projection","projection"),
    ("matter.mass","movement","consequence"),
    ("forces.velocity","movement","consequence"),
    ("forces.angular_velocity","movement","consequence"),
    ("forces.applied_force","movement","consequence"),
    ("forces.applied_force","material_constraints","consequence"),
    ("forces.friction","movement","consequence"),
    ("forces.illumination","lighting","projection"),
    ("forces.wind","wind","consequence"),
    ("space.position","occupancy","consequence"),
    ("space.position","spatial_projection","projection"),
    ("space.dimensions","geometry","consequence"),
    ("space.traversable","collision","consequence"),
    ("relation.destination","spatial_graph","index"),
    ("relation.destination","spatial_projection","projection"),
    ("relation.iris_destination","spatial_graph","index"),
    ("relation.iris_destination","spatial_projection","projection"),
    ("entity.create","semantic_state","index"),
    ("entity.create","library","lookup"),
    ("entity.create","sprite_projection","projection"),
    ("time.rate","local_clocks","consequence"),
    ("life.health","physiology","consequence"),
    ("mind.intent","behavior","consequence"),
    ("spirit.essence","spiritual_resonance","consequence"),
    ("prime.energy","spell_maintenance","consequence"),
)
# Directed acyclic graph: feedback in future simulations must be explicitly
# scheduled, not expressed as recursive same-tick dependency execution.
EDGES=(
    ("geometry","occupancy"),("geometry","spatial_projection"),
    ("occupancy","collision"),("occupancy","visibility"),
    ("movement","collision"),("movement","spatial_projection"),
    ("material_constraints","collision"),
    ("lighting","visibility"),("wind","movement"),
    ("local_clocks","movement"),("local_clocks","behavior"),
    ("local_clocks","physiology"),
    ("physiology","behavior"),
    ("spiritual_resonance","music"),
    ("spell_maintenance","effect_expiration"),
)
# Capability registration is descriptive; explicit planner branches and
# independent frame validators remain the only execution authority.
CAPABILITIES=(
    ("query_property","implemented","knowing"),
    ("query_history","implemented","knowing"),
    ("directed_scalar","implemented","fraying/perfecting"),
    ("redirect","implemented","weaving"),
    ("instantiate_pattern","implemented","making"),
    ("brittleness_threshold","planned","weaving"),
    ("crack_material","partial","fraying"),
    ("impulse_simulation","planned","ruling"),
)
SCHEMA=(
    "CREATE TABLE dependency_meta(singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL)",
    "CREATE TABLE subsystems(id TEXT PRIMARY KEY, status TEXT NOT NULL CHECK(status IN ('implemented','partial','planned')))",
    "CREATE TABLE dependency_signals(signal TEXT NOT NULL, subsystem TEXT NOT NULL REFERENCES subsystems(id), kind TEXT NOT NULL CHECK(kind IN ('projection','consequence','index','lookup')), PRIMARY KEY(signal,subsystem,kind))",
    "CREATE TABLE subsystem_dependencies(source TEXT NOT NULL REFERENCES subsystems(id), target TEXT NOT NULL REFERENCES subsystems(id), PRIMARY KEY(source,target), CHECK(source<>target))",
    "CREATE TABLE capability_registry(id TEXT PRIMARY KEY, status TEXT NOT NULL CHECK(status IN ('implemented','partial','planned')), practices TEXT NOT NULL)",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)
    db.execute("INSERT INTO dependency_meta VALUES(1,?)",(VERSION,))
    for table,rows in (("subsystems",SUBSYSTEMS),("dependency_signals",SIGNALS),
                       ("subsystem_dependencies",EDGES),("capability_registry",CAPABILITIES)):
        db.executemany("INSERT INTO "+table+" VALUES("+",".join("?" for _ in rows[0])+")",rows)
    verify(db)

def catalog(db):
    return {"version":db.execute("SELECT version FROM dependency_meta WHERE singleton=1").fetchone()[0],
            "subsystems":[list(r) for r in db.execute("SELECT * FROM subsystems ORDER BY id")],
            "signals":[list(r) for r in db.execute("SELECT * FROM dependency_signals ORDER BY signal,subsystem,kind")],
            "edges":[list(r) for r in db.execute("SELECT * FROM subsystem_dependencies ORDER BY source,target")],
            "capabilities":[list(r) for r in db.execute("SELECT * FROM capability_registry ORDER BY id")]}

def verify(db):
    c=catalog(db)
    expected={"version":VERSION,"subsystems":sorted(map(list,SUBSYSTEMS)),
              "signals":sorted(map(list,SIGNALS)),"edges":sorted(map(list,EDGES)),
              "capabilities":sorted(map(list,CAPABILITIES))}
    if c!=expected:
        raise Invalid("dependency registry differs from reviewed source; migration required")
    graph={n:[] for n,_ in SUBSYSTEMS}
    for s,t in EDGES:graph[s].append(t)
    visiting=set();done=set()
    def visit(n):
        if n in visiting:raise Invalid("cyclic subsystem registry")
        if n in done:return
        visiting.add(n)
        for t in graph[n]:visit(t)
        visiting.remove(n);done.add(n)
    for n in graph:visit(n)
    return hashlib.sha256(json.dumps(c,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def footprint(db,signals):
    if not isinstance(signals,(list,tuple)) or len(signals)>128:
        raise Invalid("invalid signal selection")
    signals=sorted(set(identifier(s) for s in signals))
    fingerprint=verify(db)
    rows=[];seen=set();pending=deque();edges=set();unmapped=[]
    for signal in signals:
        matches=list(db.execute("SELECT subsystem,kind FROM dependency_signals WHERE signal=? ORDER BY subsystem,kind",(signal,)))
        if not matches:unmapped.append(signal)
        for node,kind in matches:
            rows.append({"signal":signal,"subsystem":node,"kind":kind})
            pending.append(node)
    while pending:
        node=pending.popleft()
        if node in seen:continue
        seen.add(node)
        if len(seen)>64:raise Invalid("dependency traversal budget exceeded")
        for target, in db.execute("SELECT target FROM subsystem_dependencies WHERE source=? ORDER BY target",(node,)):
            edges.add((node,target));pending.append(target)
    return {"registry_version":VERSION,"registry_hash":fingerprint,"signals":signals,
            "direct_dependencies":rows,"transitive_edges":[list(x) for x in sorted(edges)],
            "potential_subsystems":[{"id":n,"status":db.execute("SELECT status FROM subsystems WHERE id=?",(n,)).fetchone()[0]} for n in sorted(seen)],
            "unmapped_signals":unmapped,
            "semantics":"advisory_only_not_authorization_or_execution"}

def annotate(db,plan):
    # Do not convert missing capabilities or requested effects into committed
    # mutations. Only actual proposed operations establish direct write signals.
    signals=[];subjects=set()
    for op in plan.get("operations",[]):
        action=op["op"]
        if action=="set":
            signals.append(op["arcanum"]+"."+op["property"]);subjects.add(op["id"])
        elif action=="create":
            signals.append("entity.create");subjects.add(op["id"])
        elif action in ("link","unlink"):
            signals.append("relation."+op["kind"]);subjects.update((op["source"],op["target"]))
        else:raise Invalid("unregistered operation footprint")
    impact=footprint(db,signals)
    impact["direct_subjects"]=sorted(subjects)
    impact["ledger_required"]=bool(signals)
    impact["capability"]=plan.get("imago",{}).get("capability")
    plan["dependency_impact"]=impact
    return plan

def related(db,entity,*,kinds,direction="both",depth=2,max_nodes=64,max_edges=128):
    """Bounded BFS, indexed per endpoint; cycle-aware, explicit truncation.

    Discovery only, not implicit spell targets. Result excludes the root.
    """
    identifier(entity)
    if not db.execute("SELECT 1 FROM entities WHERE id=?",(entity,)).fetchone():
        raise Invalid("unknown entity")
    if not isinstance(kinds,(tuple,list)) or not kinds or any(k not in RELATIONS for k in kinds):
        raise Invalid("explicit registered relation kinds required")
    if direction not in ("out","in","both") or type(depth) is not int or not 1<=depth<=4 or type(max_nodes) is not int or not 1<=max_nodes<=128 or type(max_edges) is not int or not 1<=max_edges<=256:
        raise Invalid("invalid graph bounds")
    kinds=sorted(set(kinds))
    placeholders=",".join("?" for _ in kinds)
    visited={entity:0};todo=deque([entity]);edges=set();truncated=False
    while todo:
        node=todo.popleft();d=visited[node]
        if d>=depth:continue
        endpoints=("source","target") if direction=="both" else ("source",) if direction=="out" else ("target",)
        for column in endpoints:
            sql="SELECT source,kind,target FROM relations WHERE "+column+"=? AND kind IN ("+placeholders+") ORDER BY kind,"+("target" if column=="source" else "source")+" LIMIT ?"
            records=db.execute(sql,[node,*kinds,max_edges+1])
            for row in records:
                edge=tuple(row)
                if edge in edges:continue
                if len(edges)>=max_edges:
                    truncated=True;break
                neighbor=edge[2] if column=="source" else edge[0]
                if neighbor not in visited:
                    if len(visited)-1>=max_nodes:
                        truncated=True;break
                    visited[neighbor]=d+1;todo.append(neighbor)
                edges.add(edge)
            if truncated:break
        if truncated:break
    return {"root":entity,"nodes":[{"id":n,"distance":d} for n,d in sorted(visited.items(),key=lambda x:(x[1],x[0])) if n!=entity],
            "edges":[list(e) for e in sorted(edges)],"truncated":truncated,"depth":depth}
