from pathlib import Path
import tempfile
import unittest

from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.world import World
from probes.genesis.context_bridge import Bridge
from probes.genesis.map_contract import OX, OY, PERIOD_EVENTS, PERIOD_ROOMS, WIDTH
from probes.genesis.period_cutaway import backdrops, fixed_offsets


class PeriodCutawayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.world = World(self.root/"world")
        self.addCleanup(self.world.close)
        self.world.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        self.ctx = {"controller":"sleeper.npc","principal":None,"generation":1}

    def test_only_period_uses_invisible_b_sheet(self):
        from probes.genesis.build_stock import native_tileset_names
        self.assertEqual(native_tileset_names(False),[b""]*4+[b"ImagoCollision"]+[b""]*4)
        self.assertEqual(native_tileset_names(True),[b""]*4+[b"ImagoFloor"]+[b""]*4)

    def test_actual_metric_assets_are_anchored_to_floor_not_event_cell(self):
        self.world.commit("period","operator",1,[{"op":"period.setup","actor":"sleeper.actor","context":self.ctx}],role="operator")
        offsets = fixed_offsets(self.world,PERIOD_EVENTS,PERIOD_ROOMS)
        def pivot(room, entity):
            mid = PERIOD_ROOMS[room][0]
            i,(name,x,y,*_) = next((i,event) for i,event in enumerate(PERIOD_EVENTS[room],1) if event[0]==entity)
            dx,dy = offsets[mid,i]
            return x*32 + 16 + dx, (y+1)*32 + dy
        self.assertEqual(pivot("bedroom","study.shelf"),(18,237))
        self.assertEqual(pivot("living","kitchen.counter"),(43,224))
        self.assertEqual(pivot("bedroom","door.bedroom"),(125,96))
        self.assertEqual(pivot("living","door.bedroom"),(-3,96))
        for room,(_,_,h) in PERIOD_ROOMS.items():
            r = backdrops(self.world,room,h+2*OY)
            self.assertEqual((r.width,r.height),(WIDTH*32,(h+2*OY)*32))
        self.assertEqual(self.world.revision,2)

    def test_period_inner_menu_keeps_contextual_recovery_but_not_posture_browser(self):
        p=self.root/"mail";p.mkdir(mode=0o700)
        bridge=Bridge(self.world,p,"sleeper.actor",self.ctx,native_map=True)
        n=0
        def send(verb,target,base=None):
            nonlocal n
            n+=1
            raw=f"IMAGOC1 {bridge.runtime} {n} {self.world.revision if base is None else base} {verb} {target}\n".encode()
            return bridge.process(raw)
        self.assertIn(b"map\n",send("sync","map13",0))
        menu=send("menu","inner",0)
        self.assertNotIn(b"posture ",menu)
        self.assertIn(b"inventory ",menu)
        self.assertIn(b"memories ",menu)
        self.assertNotIn(b"crouch ",send("menu","self",0))
        self.assertNotIn(b"stand ",menu)
        # A restored/canonical non-standing state retains one obvious exit.
        self.assertIn(b"message\n",send("crouch","self"))
        self.assertIn(b"stand ",send("menu","inner",0))
        self.assertIn(b"message\n",send("stand","self"))
        self.assertNotIn(b"stand ",send("menu","inner",0))

    def test_visible_bedroom_wall_and_study_partition_match_canonical_motion(self):
        from imago_engine.gameplay import Gameplay
        from imago_engine.genesis_fixture import place
        from imago_engine.ontology import Invalid
        self.world.commit("period","operator",1,[{"op":"period.setup","actor":"sleeper.actor","context":self.ctx}],role="operator")
        game=Gameplay(self.world)
        def move(label,x,y):
            return game.execute(label,"sleeper.actor",self.world.revision,{"action":"move","position":[x,y,0]},context=self.ctx,role="adapter")
        def blocked(label,x,y,dx,dy,entity):
            actor=game.g.placement("sleeper.body")
            with self.assertRaisesRegex(Invalid,entity):
                game.t._clear(actor["frame"],actor["plane"],game.t._bounds(actor),actor["entity"],(dx,dy,0))
            with self.assertRaisesRegex(Invalid,"ordinary action unavailable"):
                move(label,x,y)
        # The old visually filled notch was not physical. This is the exact
        # approach from the bedroom's initial tile.
        before=self.world.revision
        blocked("blocked.west",0,2,-1000,0,r"bedroom\.wall\.west\.infill")
        self.assertEqual(self.world.revision,before)
        self.assertEqual(game.g.placement("sleeper.body")["position"],[1,2,0])
        for label,x in (("solid",2),("opening",1)):
            self.world.commit("approach."+label,"operator",self.world.revision,[place("sleeper.body","bedroom",[x,4,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
            if label=="solid":
                blocked("blocked.partition",x,5,0,1000,r"study\.partition\.right")
            else:
                move("through.opening",x,5)
                self.assertEqual(game.g.placement("sleeper.body")["position"],[1,5,0])

    def test_directional_moves_use_only_open_reviewed_apertures(self):
        from imago_engine.gameplay import Gameplay
        from imago_engine.genesis_fixture import place
        mail=self.root/"directions";mail.mkdir(mode=0o700)
        bridge=Bridge(self.world,mail,"sleeper.actor",self.ctx,native_map=True)
        game=Gameplay(self.world)
        n=0
        def send(verb,target,base=None):
            nonlocal n
            n+=1
            seq=f"IMAGOC1 {bridge.runtime} {n} {self.world.revision if base is None else base}"
            return bridge.process(f"{seq} {verb} {target}\n".encode())
        def state(room,x,y):
            p=game.g.placement("sleeper.body")
            self.assertEqual((p["frame"],p["position"]),(room,[x,y,0]))
        send("sync","map13",0)
        send("move","right")
        send("move","right")
        state("bedroom",3,2)
        before=self.world.revision
        self.assertIn(b"error\n",send("move","right"))
        self.assertEqual(self.world.revision,before)
        state("bedroom",3,2)
        self.assertIn(b"message\n",send("open","door.bedroom"))
        before=self.world.revision
        self.assertIn(b"error\n",send("move","right",before-1))
        self.assertEqual(self.world.revision,before)
        self.assertIn(b"MAP 2 5 5 ",send("move","right"))
        state("living",0,2)
        self.assertIn(b"MAP 1 8 5 ",send("move","left"))
        state("bedroom",3,2)
        self.world.commit("approach.entrance","operator",self.world.revision,[
            place("sleeper.body","living",[4,2,0],[.6,.6,1.75],layer="inhabitants")
        ],role="operator")
        self.assertIn(b"error\n",send("move","right"))
        self.assertIn(b"message\n",send("open","door.entrance"))
        self.assertIn(b"MAP 3 5 15 ",send("move","right"))
        state("landing",0,12)
        self.assertIn(b"MAP 2 9 5 ",send("move","left"))
        state("living",4,2)

    def test_bed_target_coverage_collision_and_mattress_pose_agree(self):
        from imago_engine.gameplay import Gameplay
        from probes.genesis.map_contract import floor_cells,snapshot
        from probes.genesis.period_art import bed_pixel,resident_lying_pixel
        from probes.genesis.period_cutaway import lying_offset
        from imago_engine.postures import Postures
        from imago_engine.ontology import Invalid
        self.world.commit("period","operator",1,[{"op":"period.setup","actor":"sleeper.actor","context":self.ctx}],role="operator")
        game=Gameplay(self.world)
        def act(request,action,**args):
            return game.execute(request,"sleeper.actor",self.world.revision,dict(action=action,**args),
                                context=self.ctx,role="adapter")
        def pose():
            return game.g.placement("sleeper.body")
        cells=floor_cells(self.world,"bedroom",period=True)
        beds=[(x,y,sprite) for entity,x,y,sprite,_ in PERIOD_EVENTS["bedroom"] if entity=="bed"]
        self.assertEqual(beds,[(1,1,"Bed"),(2,1,"")])
        with self.assertRaises(Invalid):
            act("bed.blocked.left","move",position=[1,1,0])
        act("bed.approach","move",position=[2,2,0])
        with self.assertRaises(Invalid):
            act("bed.blocked.right","move",position=[2,1,0])
        for x in (1,2):
            self.assertNotIn((x+OX,1+OY),cells)
            self.assertIn((x+OX,2+OY),cells)
        self.assertIn((3+OX,1+OY),cells)
        act("bed.lie","lie",target="bed")
        self.assertEqual(Postures(game).state(pose())["support"],"bed")
        self.assertEqual(pose()["position"],[1.125,1.2,.6])
        out=snapshot(game,"sleeper.actor",self.ctx,extended=True,carrying=True,manipulation=True,live=True,period=True)
        self.assertEqual((out["x"],out["y"],out["extension"][0]),(1+OX,1+OY,3))
        self.assertEqual(lying_offset(self.world,PERIOD_EVENTS),(16,-7))
        opaque=[(x,y) for x in range(64) for y in range(32) if resident_lying_pixel(x,y)[3]]
        self.assertGreater(len(opaque),240)
        for x,y in opaque:
            self.assertTrue(4<=x<60 and 3<=y-7<27)
            self.assertEqual(bed_pixel(x,y-7)[3],255)
        act("bed.stand","stand")
        self.assertEqual(pose()["position"],[2,2,0])

    def test_shared_horizontal_stage_and_muted_inactive_furniture(self):
        from imago_engine.geometry import Geometry
        from probes.genesis.period_cutaway import (
            camera_x, local_offset, furniture_pivot, CONTEXT_FURNITURE,
        )
        from probes.genesis.build_stock import assets
        from probes.genesis.period_art import subdued
        self.world.commit("period","operator",1,[{"op":"period.setup","actor":"sleeper.actor","context":self.ctx}],role="operator")
        g=Geometry(self.world)
        expected={"bedroom":80,"living":208,"landing":368}
        for view in PERIOD_ROOMS:
            for room,x in expected.items():
                self.assertEqual(local_offset(g,view,room)[0]+camera_x(g,view),x)
        bed=g.placement("bed")
        anchors=[]
        for view in ("bedroom","living"):
            left,front=furniture_pivot(g,view,bed)
            anchors.append((left+camera_x(g,view)-32,front-36))
        self.assertEqual(anchors[0],anchors[1])
        frames={}
        for _ in assets(period=True,furniture_frames=frames):
            pass
        self.assertEqual(set(frames),set(CONTEXT_FURNITURE.values()))
        self.assertNotIn("GlassJug",frames)
        self.assertNotIn("Person",frames)
        self.assertNotIn("Chair",frames)
        self.assertNotIn("Door",frames)
        on=backdrops(self.world,"bedroom",14,frames)
        off=backdrops(self.world,"living",14,frames)
        plain_on=backdrops(self.world,"bedroom",14)
        plain_off=backdrops(self.world,"living",14)
        x,y=anchors[0]
        self.assertEqual(on.color(x+10,y+10),plain_on.color(x+10,y+10))
        self.assertEqual(off.color(x+10,y+10),(*subdued(frames["Bed"][10][10][:3]),255))
        self.assertNotEqual(off.color(x+10,y+10),plain_off.color(x+10,y+10))
        # Both sills paint the physical opening. Nearby wall faces stay walls.
        self.assertEqual(on.color(208,176),(171,151,117,255))
        self.assertEqual(off.color(252,252),(171,151,117,255))
        self.assertNotEqual(off.color(281,252),(171,151,117,255))
        self.assertEqual(self.world.revision,2)
