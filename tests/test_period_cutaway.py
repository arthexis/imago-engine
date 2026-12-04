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
