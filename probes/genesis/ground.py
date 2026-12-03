"""Reviewed native ground targeting, separate from eye-level object selection.

Floor identity is the canonical slab; tile coordinates locate a patch, not
invented per-tile entities. Surface interaction is non-mutating tactile
inspection, not a spell, mining, or a generic geometry write.
"""
import re
from imago_engine.ontology import Invalid
from imago_engine.gameplay import known,bounds,gap_squared,REACH_MM
from probes.genesis.map_contract import snapshot,ROOMS,ADJACENT,OX,OY

MATERIALS={
    "wood":("Wooden floor","It looks like wood.","The surface feels like wood."),
    "ceramic tile":("Tiled floor","It looks like ceramic tile.","The surface feels like ceramic tile."),
    "concrete":("Concrete floor","It looks like concrete.","The surface feels like concrete."),
}
PATCH=re.compile(r"ground\.(bedroom|living|landing)\.([0-9])\.([0-9])")
def resolve(game,actor,context,selection,*,touch=False):
    s=snapshot(game,actor,context);room=next(k for k,v in ROOMS.items() if v[0]==s["map"])
    ax,ay=s["x"]-OX,s["y"]-OY
    if touch:
        m=PATCH.fullmatch(selection)
        if not m or m[1]!=room:raise Invalid("ground unavailable")
        x,y=int(m[2]),int(m[3])
    else:
        parts=selection.split(".")
        if len(parts)!=2 or parts[0] not in ADJACENT or parts[1] not in ("here","aim"):
            raise Invalid("invalid ground selection")
        dx,dy=ADJACENT[parts[0]]
        x,y=(ax,ay) if parts[1]=="here" else (ax+dx,ay+dy)
    _,w,h=ROOMS[room]
    if not (0<=x<w and 0<=y<h and max(abs(x-ax),abs(y-ay))<=1):
        raise Invalid("ground unavailable")
    with game.w.tx():
        if game.w.revision!=s["revision"]:raise Invalid("selection changed")
        p=game._body(actor,context)
        id=room+".floor";q=game.g.placement(id)
        if not q or q["frame"]!=room or q["plane"]!="physical" or q["layer"]!="terrain":
            raise Invalid("ground unavailable")
        lo,hi=q["bounds"]
        if not (lo[0]<=x and hi[0]>=x+1 and lo[1]<=y and hi[1]>=y+1):
            raise Invalid("ground unavailable")
        # Tile center, not reach to the entire slab. Feet are at the existing
        # walking plane; ordinary physical reach is still enforced.
        patch=((x*1000,y*1000,0),((x+1)*1000,(y+1)*1000,10))
        reachable=gap_squared(bounds(p),patch)<=REACH_MM**2
        material=known(game.w.entity(id),"matter","material")
        title,description,feel=MATERIALS.get(material,("Ground","The material is not obvious.","The material is difficult to identify."))
        rows=list(game.db.execute("""SELECT p.entity,v.label FROM spatial_placements p
            JOIN ordinary_visible v ON p.entity=v.entity
            WHERE p.frame=? AND p.plane='physical' AND p.layer IN ('objects','inhabitants','architecture')
            AND p.min_x<? AND p.max_x>? AND p.min_y<? AND p.max_y>?
            AND p.entity<>? ORDER BY p.entity LIMIT 129""",
            (room,(x+1)*1000,x*1000,(y+1)*1000,y*1000,p["entity"])))
        if len(rows)>128:raise Invalid("ground visibility budget exceeded")
        # Brief labels only; never reveal profiles, internals or hidden items.
        labels=[]
        for r in rows:
            try:game._view_target(p,r["entity"])
            except Invalid:continue
            labels.append(r["label"])
        # A visible solid obstruction between feet and patch blocks direct
        # touch; allow the actor to feel the surface directly underfoot.
        if (x,y)!=(ax,ay) and reachable:
            from imago_engine.geometry import add,sub
            from imago_engine.traversal import envelope,swept_overlap
            origin=tuple((a+b)//2 for a,b in zip(*bounds(p)))
            dest=(x*1000+500,y*1000+500,10)
            ray=(origin,add(origin,(1,1,1)));end=(dest,add(dest,(1,1,1)))
            for eid,obstacle in game.t._obstacles(room,"physical",envelope(ray,end),p["entity"]):
                if swept_overlap(ray,sub(dest,origin),obstacle):
                    reachable=False;break
        standing=(x,y)==(ax,ay)
        if labels:description+="\nOver it: "+", ".join(labels[:5])+("." if len(labels)<=5 else ", and others.")
        else:description+="\nNothing obvious rests on it."
        from imago_engine.posture import state,Postures
        pose=state(game.w,p["entity"])
        if standing:description+="\n"+{"standing":"You are standing over it.","crouching":"You are crouching over it.","sitting":"You are sitting on it.","lying":"You are lying on it."}[pose]
        poses=Postures(game).available(p) if standing else []
        return {"revision":s["revision"],"id":id,"patch":"ground.%s.%d.%d"%(room,x,y),
                "cell":[x,y],"title":title,"description":description,"feel":feel,
                "reachable":reachable,"standing":standing,"poses":poses}
