import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations,place
from imago_engine.gameplay import Gameplay
from imago_engine.period1967 import state,JUG
from imago_engine.ontology import Invalid

class PeriodTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=World(Path(self.tmp.name)/"world")
        self.n=0;self.ctx={"controller":"sleeper.npc","principal":None,"generation":1}
        self.commit(playable_apartment_operations())
        self.commit([{"op":"period.setup","actor":"sleeper.actor","context":self.ctx}])
        self.game=Gameplay(self.w)
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,ops):
        self.n+=1;return self.w.commit("p."+str(self.n),"operator",self.w.revision,ops,role="operator")
    def tick(self):
        m=self.w.db.execute("SELECT minute FROM simulation_clock").fetchone()[0]
        self.commit([{"op":"simulation.step","minute":m+1}])
    def phase(self):return state(self.w.db)["phase"]
    def until(self,phase,limit=90):
        for _ in range(limit):
            if self.phase()==phase:return
            self.tick()
        self.assertEqual(self.phase(),phase)
    def act(self,action,target):
        self.n+=1;return self.game.execute("a."+str(self.n),"sleeper.actor",self.w.revision,{"action":action,"target":target},context=self.ctx,role="adapter")
    def doorway(self):
        self.commit([place("sleeper.body","living",[4,2,0],[.6,.6,1.75],layer="inhabitants")])
    def test_realtime_motion_wait_and_quiet_needs_are_separate(self):
        from imago_engine.period1967 import minute
        from imago_engine.gameplay import known
        self.commit([{"op":"simulation.enable"}])
        for _ in range(5):self.commit([{"op":"period.walk"}])
        self.assertEqual(self.phase(),"knocking")
        self.assertEqual(minute(self.w.db),540)
        for _ in range(11):self.commit([{"op":"period.minute"}])
        self.assertEqual(self.phase(),"knocking")
        self.assertEqual(minute(self.w.db),551)
        self.commit([{"op":"period.minute"}])
        self.assertEqual(self.phase(),"leaving")
        self.assertEqual(minute(self.w.db),552)
        self.assertEqual(self.w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],72)
        body=self.w.entity("sleeper.body")
        self.assertEqual([known(body,"life",k) for k in ("hunger","thirst","fatigue")],[2,3,1])
        self.assertFalse(self.w.db.execute("SELECT 1 FROM mind_influences WHERE source LIKE 'life.%'").fetchone())

    def test_realtime_visit_walks_and_fills_without_advancing_clock(self):
        from imago_engine.period1967 import minute
        self.commit([{"op":"simulation.enable"}])
        for _ in range(5):self.commit([{"op":"period.walk"}])
        self.doorway()
        self.act("visit_invite","door.entrance")
        previous=self.game.g.placement("neighbor.body")
        self.commit([{"op":"period.minute"}])
        self.assertEqual(self.game.g.placement("neighbor.body"),previous)
        self.commit([place("sleeper.body","living",[3,2,0],[.6,.6,1.75],layer="inhabitants")])
        for _ in range(48):
            if self.phase()=="chatting":break
            self.commit([{"op":"period.walk"}])
        self.assertEqual(self.phase(),"chatting")
        self.assertEqual(minute(self.w.db),541)
        self.assertEqual(self.w.db.execute("SELECT portions FROM ordinary_consumables WHERE item=?",(JUG,)).fetchone()[0],15)
        self.assertEqual(self.w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],57)

    def test_long_corridor_and_interior(self):
        self.assertEqual(self.game.g.frame("landing")["upper"],[3,18,3])
        self.assertEqual(self.game.g.frame("bedroom")["upper"],[4,8,3])
        self.assertEqual(self.game.g.frame("living")["upper"],[5,8,3])
        self.assertEqual(self.game.g.placement("apartment.door.1")["position"],[2.8,12,0])
        self.assertEqual(self.game.g.placement("apartment.door.2")["position"],[0,4,0])
        self.assertEqual(self.game.g.placement("apartment.door.3")["position"],[2.8,4,0])
        self.assertEqual(self.w.db.execute("SELECT COUNT(*) FROM entities WHERE id LIKE 'apartment.door.%'").fetchone()[0],3)
        self.assertEqual(self.game.g.placement("terminal")["frame"],"bedroom")
        self.assertEqual(self.game.g.placement("neighbor.body")["position"],[2,12,0])
        self.assertEqual(self.game.g.placement("stairs.exit")["position"],[0,1,0])
        self.assertEqual(self.game.g.frame("living")["translation"],[4,10,0])
        self.assertEqual(self.game.g.placement("water.dispenser")["position"],[2.18,6.05,0])
        self.assertEqual(self.game.g.placement("water.glass")["position"],[1.69,7.10,.85])
        self.assertEqual(self.game.g.placement("study.shelf")["frame"],"bedroom")
        self.assertEqual([r[0] for r in self.w.db.execute("SELECT entity FROM spatial_portals WHERE (source='living' AND target='landing') OR (source='landing' AND target='living')")],["door.entrance"])
    def test_circulation_one_tile_and_native_map(self):
        from probes.genesis.map_contract import PERIOD_EVENTS,OX,OY,WIDTH
        from probes.genesis.build_stock import map_tiles,assets
        from probes.genesis.period_art import WALKABLE
        from imago_engine.interactions import Interactions
        ids=("stairs.exit","lift.broken","stairs.up")
        for x,id in enumerate(ids):
            q=self.game.g.placement(id)
            self.assertEqual(q["position"],[x,1,0])
            self.assertEqual(q["dimensions"][:2],[1,1])
        events=[e for e in PERIOD_EVENTS["landing"] if e[0] in ids]
        self.assertEqual([(e[0],e[1],e[2]) for e in events],[(id,x,1) for x,id in enumerate(ids)])
        self.assertEqual(len({(e[1],e[2]) for e in events}),3)
        height,tiles=map_tiles(self.w,"landing")
        self.assertEqual(height,24)
        self.assertEqual(len(tiles),WIDTH*height*4)
        self.assertIn(tiles[OX+(OY+1)*WIDTH]-1536,WALKABLE)
        self.assertNotIn(tiles[OX+1+(OY+1)*WIDTH]-1536,WALKABLE)
        self.assertIn(tiles[OX+2+(OY+1)*WIDTH]-1536,WALKABLE)
        graphics=dict(assets())
        import struct
        for name in ("StairsDown","Elevator","StairsUp"):
            data=graphics["Graphics/Characters/$Imago"+name+".png"]
            self.assertEqual(struct.unpack(">II",data[16:24]),(96,128))
        self.commit([place("sleeper.body","landing",[0,1,0],[.6,.6,1.75],layer="inhabitants")])
        with self.assertRaises(Invalid):self.act("traverse","stairs.exit")
        with self.assertRaises(Invalid):self.act("close","stairs.exit")
        self.commit([place("sleeper.body","landing",[1,2,0],[.6,.6,1.75],layer="inhabitants")])
        with self.assertRaises(Invalid):
            self.game.execute("blocked.lift","sleeper.actor",self.w.revision,{"action":"move","position":[1,1,0]},context=self.ctx,role="adapter")
    def test_native_scale_passages(self):
        from probes.genesis.map_contract import floor_cells,OX,OY
        # All three internal openings must admit the actual standing body,
        # not only be visible decorative tiles.
        def move(x,y):
            self.n+=1
            return self.game.execute("a."+str(self.n),"sleeper.actor",self.w.revision,
                    {"action":"move","position":[x,y,0]},context=self.ctx,role="adapter")
        for y in (3,4,5,6):move(1,y)
        self.assertEqual(self.game.g.placement("sleeper.body")["position"],[1,6,0])
        self.commit([place("sleeper.body","living",[1,2,0],[.6,.6,1.75],layer="inhabitants")])
        for y in (3,4,5):move(1,y)
        self.assertEqual(self.game.g.placement("sleeper.body")["position"],[1,5,0])
        self.commit([place("sleeper.body","living",[3,3,0],[.6,.6,1.75],layer="inhabitants")])
        for y in (4,5):move(3,y)
        self.assertEqual(self.game.g.placement("sleeper.body")["position"],[3,5,0])
        self.assertIn((OX+1,OY+8),floor_cells(self.w,"landing",period=True))
        self.assertNotIn((OX+1,OY+8),floor_cells(self.w,"landing"))
    def test_radio_reports_through_native_menu(self):
        from probes.genesis.context_bridge import Bridge
        from imago_engine.period1967 import minute

        bridge=Bridge(self.w,self.tmp.name,"sleeper.actor",self.ctx,native_map=True)
        bridge.extended=bridge.carrying=bridge.manipulation=True
        bridge.live=bridge.supplies=bridge.refills=bridge.period=True
        def request(seq,verb,revision):
            return f"IMAGOC1 {bridge.runtime} {seq} {revision} {verb} living.radio\n".encode()

        with self.assertRaises(Invalid):self.act("operate","living.radio")
        self.doorway()
        from probes.genesis.map_contract import move_intent
        step=move_intent(self.game,"sleeper.actor",self.ctx,"down",period=True)
        self.game.execute("approach.radio","sleeper.actor",self.w.revision,step,context=self.ctx,role="adapter")
        self.assertEqual(self.game.g.placement("sleeper.body")["position"],[4,3,0])
        self.commit([{"op":"simulation.enable"}])
        rev=self.w.revision
        self.assertIn(b"operate 557365\n",bridge.process(request(1,"menu",0)))
        self.assertEqual(self.w.revision,rev)
        use=request(2,"operate",rev)
        reply=bridge.process(use)
        self.assertIn(b" message\n",reply)
        self.assertIn(b"tanker is due".hex().encode(),reply)
        self.assertEqual(bridge.process(use),reply)
        self.assertEqual(self.w.revision,rev+1)
        self.assertEqual(minute(self.w.db),540)
        for _ in range(9):self.commit([{"op":"period.minute"}])
        self.assertIn("due",self.act("operate","living.radio")["outcome"]["message"])
        old=self.w.revision
        self.commit([{"op":"period.minute"}])
        self.assertIn(b" error\n",bridge.process(request(3,"operate",old)))
        reply=bridge.process(request(4,"operate",self.w.revision))
        self.assertIn(b"delayed".hex().encode(),reply)
        for _ in range(50):self.commit([{"op":"period.minute"}])
        self.assertIn("No word",self.act("operate","living.radio")["outcome"]["message"])
        self.assertEqual(self.w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],72)

    def test_period_props_and_refusal(self):
        self.assertEqual(state(self.w.db)["year"],1967)
        self.assertEqual(self.game._label("terminal")["label"],"Typewriter")
        self.assertEqual(self.game._label("water.bottle")["label"],"Thermos")
        self.assertEqual(self.game.g.placement("water.dispenser")["frame"],"living")
        self.until("knocking");self.doorway()
        self.act("visit_refuse","door.entrance")
        self.until("departed")
        self.assertEqual(self.game.g.placement("neighbor.body")["frame"],"stairs.lower")
        self.assertEqual(self.w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],72)
    def test_fetch_handoff_refill_return(self):
        self.until("knocking");self.doorway()
        self.act("visit_fetch","door.entrance")
        self.assertEqual(self.phase(),"waiting_fetch")
        self.assertIn(JUG,[x["id"] for x in self.game.inventory("sleeper.actor")])
        self.commit([place("sleeper.body","living",[3,2,0],[.6,.6,1.75],layer="inhabitants")])
        with self.assertRaises(Invalid):self.act("refill",JUG)
        self.commit([place("sleeper.body","living",[1,5,0],[.6,.6,1.75],layer="inhabitants")])
        self.act("refill",JUG)
        self.assertEqual(self.w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],57)
        self.doorway();self.act("visit_return","door.entrance")
        self.assertNotIn(JUG,[x["id"] for x in self.game.inventory("sleeper.actor")])
        self.until("departed")
    def test_invite_then_leave(self):
        self.until("knocking");self.doorway()
        self.act("visit_invite","door.entrance")
        self.commit([place("sleeper.body","living",[2,2,0],[.6,.6,1.75],layer="inhabitants")])
        self.until("chatting")
        self.assertEqual(self.game.g.placement("neighbor.body")["frame"],"living")
        self.assertGreater(self.w.db.execute("SELECT portions FROM ordinary_consumables WHERE item=?",(JUG,)).fetchone()[0],0)
        self.until("departed")
    def test_glass_and_water_conservation(self):
        self.commit([place("sleeper.body","living",[1,6,0],[.6,.6,1.75],layer="inhabitants")])
        self.act("pour_glass","water.dispenser")
        self.assertEqual(self.w.db.execute("SELECT portions FROM ordinary_consumables WHERE item='water.glass'").fetchone()[0],1)
        self.assertEqual(self.w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],71)
        with self.assertRaises(Invalid):self.act("pour_glass","water.dispenser")
        self.act("drink","water.glass")
        self.act("pour_glass","water.dispenser")
        self.assertEqual(self.w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],70)
    def test_stove_has_no_gas(self):
        self.commit([place("sleeper.body","living",[1,5,0],[.6,.6,1.75],layer="inhabitants")])
        result=self.act("operate","kitchen.stove")["outcome"]
        self.assertEqual(result["result"],"failure")
        self.assertIn("no gas",result["message"])
    def test_seat_and_service_aisles_are_physically_usable(self):
        from probes.genesis.map_contract import snapshot, floor_cells, OX, OY, PERIOD_EVENTS
        from imago_engine.postures import Postures
        from probes.genesis.period_cutaway import fixture_offsets
        def mover(x,y):
            self.commit([place("sleeper.body","living",[x,y,0],[.6,.6,1.75],layer="inhabitants")])
        mover(2,2)
        self.act("sit","chair")
        p=self.game.g.placement("sleeper.body")
        self.assertEqual(p["position"],[2.4,.71,.45])
        self.assertEqual(Postures(self.game).state(p)["support"],"chair")
        frame=snapshot(self.game,"sleeper.actor",self.ctx,extended=True,carrying=True,manipulation=True,live=True,supplies=True,refills=True,period=True)
        self.assertEqual((frame["x"],frame["y"],frame["extension"][0]),(OX+2,OY+1,2))
        self.assertEqual(fixture_offsets(self.w),((6,-20),(6,-24),(OX+2,OY+7,-25,-36)))
        self.game.execute("seat.stand","sleeper.actor",self.w.revision,{"action":"stand"},context=self.ctx,role="adapter")
        self.assertEqual(self.game.g.placement("sleeper.body")["position"],[2,2,0])
        cells=floor_cells(self.w,"living",period=True)
        for x,y in ((1,5),(1,6),(2,6),(3,5),(3,6),(3,7)):
            self.assertIn((OX+x,OY+y),cells)
        for x,y in ((1,7),(4,6),(4,7)):
            self.assertNotIn((OX+x,OY+y),cells)
        ids={"chair","table","kitchen.stove","kitchen.counter","bath.sink","bath.toilet","water.dispenser"}
        coords=[(x,y) for id,x,y,_,_ in PERIOD_EVENTS["living"] if id in ids]
        self.assertEqual(len(set(coords)),len(ids))

    def test_cannot_answer_from_bedroom(self):
        self.until("knocking")
        with self.assertRaises(Invalid):self.act("visit_invite","door.entrance")
if __name__=="__main__":unittest.main()
