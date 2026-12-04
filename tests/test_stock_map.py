import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.gameplay import Gameplay
from probes.genesis.context_bridge import Bridge
from probes.genesis.map_contract import floor_cells,OX,OY

class StockMapTest(unittest.TestCase):
    def test_map13_visit_request(self):
        from imago_engine.genesis_fixture import place
        from imago_engine.period1967 import state
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1};clock=[0.0]
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True,clock=lambda:clock[0])
                n=0
                def send(verb,target,base=None):
                    nonlocal n
                    n+=1
                    return b.process(f"IMAGOC1 {b.runtime} {n} {w.revision if base is None else base} {verb} {target}\n".encode())
                self.assertIn(b"map\n",send("sync","map13",0))
                self.assertEqual(state(w.db)["year"],1967)
                self.assertEqual(Gameplay(w).g.placement("neighbor.body")["position"],[2,12,0])
                responses=[]
                for _ in range(5):
                    clock[0]+=2
                    responses.append(send("pulse","map13"))
                self.assertTrue(any(b"AUDIO apartment knock" in q for q in responses))
                w.commit("doorway","operator",w.revision,[place("sleeper.body","living",[4,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
                self.assertIn(b"visit_request ",send("menu","door.entrance",0))
                self.assertIn(b"visit_refuse ",send("visit_request","door.entrance"))
                self.assertIn(b"message\n",send("visit_fetch","door.entrance"))
                self.assertIn(b"item:neighbor.jug ",send("menu","inventory",0))
                self.assertIn(b"visit_return ",send("menu","door.entrance",0))
                self.assertIn(b"message\n",send("visit_return","door.entrance"))
            finally:w.close()
    def test_tv_realtime_visit_and_minutes_pause_independently(self):
        from imago_engine.period1967 import minute,state
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                clock=[0.0]
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True,clock=lambda:clock[0],period_realtime=True)
                n=0
                def send(verb,target):
                    nonlocal n
                    n+=1
                    return b.process(f"IMAGOC1 {b.runtime} {n} {w.revision} {verb} {target}\n".encode())
                self.assertIn(b"map\n",send("sync","map13"))
                self.assertIn(b"map\n",send("pulse","map13"))
                knocks=0
                for tick in range(1,120):
                    clock[0]=tick*.5
                    response=send("pulse","map13")
                    knocks+=int(b"AUDIO apartment knock" in response)
                    if tick==22:self.assertEqual(state(w.db)["phase"],"approaching")
                    if tick==34:self.assertEqual(state(w.db)["phase"],"knocking")
                self.assertEqual(knocks,1)
                self.assertEqual(minute(w.db),540)
                clock[0]=60.0;self.assertIn(b"map\n",send("pulse","map13"))
                self.assertEqual(minute(w.db),541)
                self.assertIn(b"menu\n",send("menu","inner"))
                clock[0]+=300.0;self.assertIn(b"map\n",send("pulse","map13"))
                self.assertEqual(minute(w.db),541)
                self.assertEqual(state(w.db)["phase"],"knocking")
            finally:w.close()

    def test_map12_memories_peek_recall_and_isolation(self):
        from imago_engine.thoughts import Thoughts
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True,clock=lambda:0.0)
                n=0
                def send(verb,target,base=None):
                    nonlocal n
                    n+=1
                    return b.process(f"IMAGOC1 {b.runtime} {n} {w.revision if base is None else base} {verb} {target}\n".encode())
                send("sync","map12",0)
                self.assertIn(b"memories ",send("menu","inner",0))
                menu=send("menu","memories",0)
                self.assertIn(b"memory:1 ",menu)
                self.assertNotIn(b"536c656570",menu)
                old=w.revision
                preview=send("memory_peek","memory.1")
                self.assertIn(b"look\n",preview)
                self.assertEqual(w.revision,old)
                before=Thoughts(w).recent("sleeper.actor",context=ctx,role="adapter")
                self.assertIn(b"message\n",send("memory_recall","memory.1"))
                after=Thoughts(w).recent("sleeper.actor",context=ctx,role="adapter")
                self.assertEqual(after[0]["subject"],before[1]["subject"])
                self.assertEqual(len(after),len(before))
                self.assertEqual(w.revision,old+1)
                self.assertIn(b"error\n",send("memory_recall","memory.1",old))
                self.assertEqual(w.revision,old+1)
                send("menu","memories",0)
                self.assertIn(b"error\n",send("memory_recall","memory.99"))
            finally:w.close()
    def test_map11_refill_projection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True,clock=lambda:0.0)
                n=0
                def send(verb,target,base=None):
                    nonlocal n
                    n+=1
                    return b.process(f"IMAGOC1 {b.runtime} {n} {w.revision if base is None else base} {verb} {target}\n".encode())
                self.assertIn(b"0 0 0 0\n",send("sync","map11",0))
                from imago_engine.genesis_fixture import place
                w.commit("near","operator",w.revision,[place("sleeper.body","living",[3,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
                self.assertIn(b"message\n",send("take","water.bottle"))
                self.assertIn(b"message\n",send("drink","water.bottle"))
                self.assertNotIn(b"refill ",send("menu","water.bottle",0))
                w.commit("landing","operator",w.revision,[place("sleeper.body","landing",[1,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
                self.assertIn(b"3 6 4 0\n",send("sync","map11",0))
                self.assertIn(b"refill ",send("menu","water.bottle",0))
                self.assertIn(b"message\n",send("refill","water.bottle"))
                self.assertEqual(w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],23)
                send("sync","map11",0)
                self.assertEqual(w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0],23)
            finally:w.close()
    def test_map10_wristwatch_inventory_and_supplies(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True,clock=lambda:0.0)
                n=0
                def send(verb,target,base=None):
                    nonlocal n
                    n+=1
                    return b.process(f"IMAGOC1 {b.runtime} {n} {w.revision if base is None else base} {verb} {target}\n".encode())
                self.assertIn(b"0 0 0 0 0 0 0 0 0\n",send("sync","map10",0))
                self.assertIn(b"item:wristwatch ",send("menu","inventory",0))
                self.assertIn(b"read ",send("menu","wristwatch",0))
                self.assertIn(b"30303a3030\n",send("read","wristwatch"))
                self.assertIn(b"drop_auto ",send("menu","wristwatch",0))
                self.assertIn(b"message\n",send("drop_auto","wristwatch"))
                self.assertIsNotNone(Gameplay(w).g.placement("wristwatch"))
                self.assertNotIn(b"item:wristwatch ",send("menu","inventory",0))
                send("sync","map10",0)
                self.assertNotIn(b"item:wristwatch ",send("menu","inventory",0))
            finally:w.close()
    def test_live_map9_pulse_and_npc_projection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                w.commit("start","operator",1,[{"op":"time.advance","minute":1319}],role="operator")
                clock=[0.0]
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True,clock=lambda:clock[0])
                def send(n,verb,target,base):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {base} {verb} {target}\n".encode())
                self.assertIn(b"1319 0 0 0 0\n",send(1,"sync","map9",0))
                before=w.revision
                self.assertIn(b"1319 0 0 0 0\n",send(2,"pulse","map9",before))
                self.assertEqual(w.revision,before)
                clock[0]=2.0
                self.assertIn(b"1320 0 0 0 0\n",send(3,"pulse","map9",before))
                self.assertEqual(w.revision,before+1)
                self.assertEqual(send(3,"pulse","map9",before),b.response)
                self.assertEqual(w.revision,before+1)
                for n in range(4,34):
                    clock[0]+=2.0
                    response=send(n,"pulse","map9",w.revision)
                self.assertIn(b"1350 1 ",response)
                self.assertIn(b" 3\n",response)
                self.assertEqual(Gameplay(w).g.placement("neighbor.body")["frame"],"bedroom")
            finally:w.close()
    def test_map8_slide_receipt(self):
        from imago_engine.genesis_fixture import place
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                w.commit("approach","operator",1,[place("sleeper.body","living",[3,2,0],[.6,.6,1.75],layer="inhabitants"),
                    place("chair","living",[3,1,0],[.7,.7,.45],size=400)],role="operator")
                b=Bridge(w,mail,"sleeper.actor",{"controller":"sleeper.npc","principal":None,"generation":1},native_map=True)
                def send(n,verb,target,base):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {base} {verb} {target}\n".encode())
                self.assertIn(b"8 4\n",send(1,"sync","map8",0))
                self.assertIn(b"9 4\n",send(2,"slide","chair:right",2))
                self.assertEqual(Gameplay(w).g.placement("chair")["position"],[4,1,0])
                self.assertIn(b"error\n",send(3,"slide","chair:right",3))
                self.assertEqual(w.revision,3)
            finally:w.close()
    def test_map7_inventory_and_hand_load(self):
        from imago_engine.genesis_fixture import place
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True)
                n=0
                def send(verb,target,base=None):
                    nonlocal n
                    n+=1
                    return b.process(f"IMAGOC1 {b.runtime} {n} {w.revision if base is None else base} {verb} {target}\n".encode())
                self.assertIn(b"0 3 6 6\n",send("sync","map7",0))
                self.assertIn(b"message\n",send("take","book"))
                self.assertIn(b"item:book ",send("menu","inventory"))
                self.assertIn(b"drop_auto ",send("menu","book"))
                self.assertIn(b"message\n",send("drop_auto","book"))
                w.commit("approach","operator",w.revision,[place("sleeper.body","landing",[1,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
                self.assertIn(b"1 0 0 0\n",send("take","crate"))
                self.assertIn(b"1 0 0 0\n",send("move","down"))
                self.assertIn(b"0 3 ",send("drop_held","self"))
                self.assertIsNotNone(Gameplay(w).g.placement("crate"))
            finally:w.close()
    def test_native_map_bridge(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True)
                def send(n,rev,verb,target):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode())
                self.assertIn(b"MAP 1 6 5 0 0 1",send(1,0,"sync","map"))
                self.assertIn((OX+1,OY+2),floor_cells(w,"bedroom"))
                self.assertNotIn((OX+1,OY+1),floor_cells(w,"bedroom"))
                self.assertIn(b"MAP 1 7 5 0 0 1",send(2,1,"move","right"))
                self.assertIn(b"MAP 1 8 5 0 0 1",send(3,2,"move","right"))
                self.assertIn(b"open ",send(4,0,"menu","door.bedroom"))
                self.assertIn(b"MAP 1 8 5 1 0 1",send(5,3,"open","door.bedroom"))
                self.assertIn(b"MAP 2 5 5 1 0 1",send(6,4,"traverse","door.bedroom"))
                self.assertEqual(w.revision,5)
                self.assertIn(b"MAP 2 5 5 1 0 1",send(7,4,"move","right"))
                self.assertEqual(w.revision,5)
                self.assertEqual(Gameplay(w).g.placement("sleeper.body")["frame"],"living")
            finally:w.close()
    def test_inner_menu_is_read_only_and_requires_extended_session(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True)
                def send(n,rev,verb,target):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode())
                send(1,0,"sync","map3")
                self.assertIn(b"posture ",send(2,0,"menu","inner"))
                self.assertIn(b"inventory ",send(3,0,"menu","inner"))
                self.assertIn(b"crouch ",send(4,0,"menu","self"))
                self.assertIn(b"look\n",send(5,0,"look","inventory"))
                self.assertEqual(w.revision,1)
                self.assertIsNone(send(6,1,"posture","self"))
                self.assertEqual(w.revision,1)
            finally:w.close()
    def test_audio_session_and_resonance(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True)
                def request(n,rev,verb,target):
                    return f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode()
                def send(n,rev,verb,target):
                    return b.process(request(n,rev,verb,target))
                self.assertIn(b"AUDIO restful none",send(1,0,"sync","map3"))
                self.assertIn(b"AUDIO restful step",send(2,1,"move","right"))
                self.assertIn(b"AUDIO restful step",send(3,2,"move","right"))
                self.assertIn(b"AUDIO restful menu",send(4,0,"menu","door.bedroom"))
                self.assertIn(b"AUDIO restful door_open",send(5,3,"open","door.bedroom"))
                data=request(6,4,"traverse","door.bedroom")
                response=b.process(data)
                self.assertIn(b"AUDIO domestic transition",response)
                self.assertEqual(b.process(data),response)
                self.assertEqual(w.revision,5)
                self.assertIn(b"AUDIO domestic error",send(7,4,"move","right"))
                self.assertEqual(w.revision,5)
            finally:w.close()
    def test_extended_posture_and_book_projection(self):
        from imago_engine.genesis_fixture import place
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True)
                def send(n,rev,verb,target):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode())
                self.assertIn(b"MAP 1 6 5 0 0 1 0 1 7 5 0",send(1,0,"sync","map2"))
                self.assertIn(b"crouch ",send(2,0,"menu","self"))
                self.assertIn(b"MAP 1 6 5 0 0 1 1 1 7 5 0",send(3,1,"crouch","self"))
                self.assertIn(b"stand ",send(4,0,"menu","self"))
                self.assertIn(b"MAP 1 6 5 0 0 1 0 1 7 5 0",send(5,2,"stand","self"))
                self.assertIn(b"lie ",send(6,0,"menu","bed"))
                self.assertIn(b"MAP 1 6 4 0 0 1 3",send(7,3,"lie","bed"))
                self.assertIn(b"MAP 1 6 5 0 0 1 0",send(8,4,"stand","self"))
                self.assertIn(b"MAP 1 6 5 0 0 0 0 0 0 0 0",send(9,5,"take","book"))
                # Move to a clear, grid-aligned position near the table.
                w.commit("approach2","operator",w.revision,[place("sleeper.body","living",[2,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
                self.assertIn(b"place_book ",send(10,0,"menu","table"))
                self.assertIn(b"MAP 2 7 5 0 0 1 0 2 7 4 1",send(11,w.revision,"place_book","table"))
                w.commit("near.chair","operator",w.revision,[place("sleeper.body","living",[3,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
                self.assertIn(b"sit ",send(12,0,"menu","chair"))
                self.assertIn(b"MAP 2 8 4 0 0 1 2",send(13,w.revision,"sit","chair"))
                self.assertIn(b"MAP 2 8 5 0 0 1 0",send(14,w.revision,"stand","self"))
            finally:w.close()
if __name__=="__main__":unittest.main()
