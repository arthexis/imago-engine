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
    if need not in ("hunger","thirst") or type(portions) is not int or not 1<=portions<=100 or type(relief) is not int or not 1<=relief<=100:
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
