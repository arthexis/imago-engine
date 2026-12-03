"""Reviewed finite ordinary food/water and an ordinary clock instrument."""
from .ontology import Invalid,identifier
from .physiology import Physiology

def install(db):
    db.execute("""CREATE TABLE ordinary_consumables(
        item TEXT PRIMARY KEY REFERENCES ordinary_visible(entity),
        need TEXT NOT NULL CHECK(need IN ('hunger','thirst')),
        portions INTEGER NOT NULL CHECK(portions>=0),
        relief INTEGER NOT NULL CHECK(relief BETWEEN 1 AND 100))""")

def watch_text(world):
    minute=world.db.execute("SELECT minute FROM simulation_clock").fetchone()[0]
    h,m=divmod(minute%1440,60)
    return "%02d:%02d"%(h,m)

def configure(game,op,revision):
    if set(op)!={"op","id","need","portions","relief"}:raise Invalid("invalid consumable")
    id=identifier(op["id"]);need=op["need"];portions=op["portions"];relief=op["relief"]
    label=game._label(id)
    if not label or not label["portable"] or game.w.entity(id)["kind"] not in ("object","item"):
        raise Invalid("consumable requires portable object")
    if need not in ("hunger","thirst") or type(portions) is not int or not 0<=portions<=100 or type(relief) is not int or not 1<=relief<=100:
        raise Invalid("invalid portions or relief")
    if game.db.execute("SELECT 1 FROM ordinary_consumables WHERE item=?",(id,)).fetchone():
        raise Invalid("consumable already configured")
    game.db.execute("INSERT INTO ordinary_consumables VALUES(?,?,?,?)",(id,need,portions,relief))
    game.w._touch(game.w.entity(id),revision)
    return {"op":"ordinary.consumable","subjects":[id],"before":None,"after":{"need":need,"portions":portions,"relief":relief}}

def available(game,actor,p,id,action):
    from .interactions import Interactions
    from .carrying import held
    body,_,_,carried=Interactions(game).target(actor,p,id)
    if not carried:game._near(p,id)
    if held(game.db,actor):raise Invalid("hands occupied")
    row=game.db.execute("SELECT * FROM ordinary_consumables WHERE item=?",(id,)).fetchone()
    if row is None or row["portions"]==0 or action!={"hunger":"eat","thirst":"drink"}[row["need"]]:
        raise Invalid("nothing to consume")
    return row

def consume(game,actor,p,id,action,revision):
    from .gameplay import known
    row=available(game,actor,p,id,action)
    value=known(game.w.entity(p["entity"]),"life",row["need"])
    value=value if type(value) is int else 0
    new=max(0,value-row["relief"])
    minute=game.db.execute("SELECT minute FROM simulation_clock").fetchone()[0]
    life=Physiology(game.w).apply_needs({"op":"life.tick","body":p["entity"],"minute":minute,"needs":{row["need"]:new}},revision,scheduled=False)
    game.db.execute("UPDATE ordinary_consumables SET portions=portions-1 WHERE item=?",(id,))
    game.w._touch(game.w.entity(id),revision)
    return {"op":"ordinary.consume","subjects":sorted(set(life["subjects"])|{id,actor}),
            "before":{"portions":row["portions"],"pressure":value},
            "after":{"portions":row["portions"]-1,"pressure":new},"effects":[life]}

def live_items(game,actor,context):
    """Trusted demo initializer; caller commits once, never regenerates stock."""
    from .genesis_fixture import create,place
    from .ontology import property_value
    p=game._body(actor,context)
    ops=[]
    for id,label,mass,dim,size,frame,pos in (
        ("wristwatch","Wristwatch",.08,[.08,.04,.02],50,p["frame"],p["position"]),
        ("water.bottle","Water bottle",.6,[.09,.09,.23],100,"living",[3,3,0]),
        ("food.packet","Food packet",.3,[.16,.12,.08],100,"living",[3,4,0])):
        ops.extend([create(id,"object",properties={"matter":{"mass":property_value("known",mass,"fixture")}}),
                    place(id,frame,pos,dim,solid=False,size=size),
                    {"op":"ordinary.present","id":id,"label":label,"portable":True}])
    ops.extend([
        {"op":"ordinary.describe","id":"wristwatch","description":"A simple working wristwatch.","profile":"watch.read.v1","response":"The watch shows the current time."},
        {"op":"ordinary.describe","id":"water.bottle","description":"A bottle of drinking water.","profile":"none","response":None},
        {"op":"ordinary.describe","id":"food.packet","description":"A packet of food.","profile":"none","response":None},
        {"op":"ordinary.consumable","id":"water.bottle","need":"thirst","portions":3,"relief":35},
        {"op":"ordinary.consumable","id":"food.packet","need":"hunger","portions":2,"relief":40},
        {"op":"ordinary.action","actor":actor,"context":context,"intent":{"action":"take","target":"wristwatch"},"version":1}])
    return ops


def install_refills(db):
    db.execute("""CREATE TABLE ordinary_refillable(
        item TEXT PRIMARY KEY REFERENCES ordinary_consumables(item),
        capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 100))""")
    db.execute("""CREATE TABLE ordinary_water_sources(
        item TEXT PRIMARY KEY REFERENCES ordinary_visible(entity),
        units INTEGER NOT NULL CHECK(units>=0))""")

def configure_refill(game,op,revision):
    id=identifier(op.get("id"))
    if op["op"]=="ordinary.refillable":
        if set(op)!={"op","id","capacity"}:raise Invalid("invalid refillable")
        capacity=op["capacity"]
        row=game.db.execute("SELECT need,portions FROM ordinary_consumables WHERE item=?",(id,)).fetchone()
        if row is None or row["need"]!="thirst" or type(capacity) is not int or not max(1,row["portions"])<=capacity<=100:
            raise Invalid("invalid water container capacity")
        game.db.execute("INSERT INTO ordinary_refillable VALUES(?,?)",(id,capacity))
        after={"capacity":capacity}
    else:
        if set(op)!={"op","id","units"}:raise Invalid("invalid water source")
        units=op["units"];label=game._label(id)
        if not label or label["portable"] or not game.g.placement(id) or type(units) is not int or not 1<=units<=10000:
            raise Invalid("invalid fixed water source")
        game.db.execute("INSERT INTO ordinary_water_sources VALUES(?,?)",(id,units))
        after={"units":units}
    game.w._touch(game.w.entity(id),revision)
    return {"op":op["op"],"subjects":[id],"before":None,"after":after}

def refill_check(game,actor,p,id):
    from .interactions import Interactions
    from .carrying import held
    Interactions(game).target(actor,p,id)
    if not game.db.execute("SELECT 1 FROM ordinary_carried WHERE item=? AND actor=?",(id,actor)).fetchone():
        game._near(p,id)
    if held(game.db,actor):raise Invalid("hands occupied")
    row=game.db.execute("""SELECT r.capacity,c.portions FROM ordinary_refillable r
        JOIN ordinary_consumables c ON c.item=r.item WHERE r.item=?""",(id,)).fetchone()
    if row is None or row["portions"]>=row["capacity"]:raise Invalid("container cannot be refilled")
    sources=game.db.execute("""SELECT s.item,s.units FROM ordinary_water_sources s
        JOIN spatial_placements q ON q.entity=s.item WHERE q.frame=? AND q.plane=? AND s.units>0
        ORDER BY s.item LIMIT 129""",(p["frame"],p["plane"])).fetchall()
    if len(sources)>128:raise Invalid("water source search budget")
    for source in sources:
        try:game._near(p,source["item"])
        except Invalid:continue
        return row,source
    raise Invalid("no accessible water source")

def refill(game,actor,p,id,revision):
    row,source=refill_check(game,actor,p,id)
    units=min(row["capacity"]-row["portions"],source["units"])
    game.db.execute("UPDATE ordinary_consumables SET portions=portions+? WHERE item=?",(units,id))
    game.db.execute("UPDATE ordinary_water_sources SET units=units-? WHERE item=?",(units,source["item"]))
    for subject in (id,source["item"]):game.w._touch(game.w.entity(subject),revision)
    return {"op":"ordinary.refill","subjects":[actor,id,source["item"]],
            "before":{"portions":row["portions"],"source_units":source["units"]},
            "after":{"portions":row["portions"]+units,"source_units":source["units"]-units},"source":source["item"]}

def live_refills(game):
    """One-time authored resource knowledge and a finite landing water dispenser."""
    from .genesis_fixture import create,place
    return [
        create("water.dispenser","object"),
        place("water.dispenser","landing",[1,1,0],[.35,.35,.8],solid=False,size=400),
        {"op":"ordinary.present","id":"water.dispenser","label":"Water dispenser","portable":False},
        {"op":"ordinary.describe","id":"water.dispenser","description":"A dispenser for filling water bottles.","profile":"none","response":None},
        {"op":"ordinary.water_source","id":"water.dispenser","units":24},
        {"op":"ordinary.refillable","id":"water.bottle","capacity":3},
        {"op":"mind.knowledge","mind":"neighbor.mind","subject":"living","label":"Living room",
         "facts":[{"property":"food","value":"Food may be found in the living room."},{"property":"water","value":"A water bottle is usually in the living room."}]},
        {"op":"mind.knowledge","mind":"neighbor.mind","subject":"landing","label":"Landing",
         "facts":[{"property":"water_source","value":"The landing has a water dispenser."}]},
    ]
