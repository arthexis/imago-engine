import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from imago_engine.world import World,Conflict
from imago_engine.ontology import Invalid,property_value
from imago_engine.geometry import Geometry
from imago_engine.embodiment import Embodiment,HUMAN,component_id
from imago_engine.genesis_fixture import inhabited_apartment_operations,create,human_body
from imago_engine.library import Library
from imago_engine.casting import Casting

class EmbodimentTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.e=Embodiment(self.w)
        self.commit("seed",inhabited_apartment_operations())
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,req,ops):return self.w.commit(req,"operator",self.w.revision,ops,role="operator")
    def detach(self,aspect,actor="sleeper.actor"):
        return self.commit("detach."+aspect,[{"op":"embodiment.detach","actor":actor,"aspect":aspect}])
    def materialize(self,req,owner,slot,arcanum="life",practice="patterning"):
        return self.commit(req,[{"op":"embodiment.component","owner":owner,"slot":slot,"arcanum":arcanum,"practice":practice}])
    def claim_op(self,controller="player.ctrl",principal="account.one"):
        return {"op":"embodiment.claim","actor":"sleeper.actor","controller":controller,"principal":principal,"generation":1}
    def test_identity_and_uninhabited_body(self):
        a=self.e.actor("sleeper.actor")
        self.assertEqual((a["body"],a["mind"],a["soul"],a["autonomy"]),("sleeper.body","sleeper.mind","sleeper.soul","volitional"))
        self.assertEqual(self.e.selectable()["items"],[{"actor":"sleeper.actor"}])
        self.commit("empty",[human_body("empty.body")])
        self.assertIsNone(self.w.db.execute("SELECT actor FROM embodiment_actors WHERE body='empty.body'").fetchone())
        self.commit("other",[create("other.actor","actor")])
        op={"op":"embodiment.bind","actor":"other.actor","body":"sleeper.body","mind":None,"controller":"other.npc","selectable":False}
        rev=self.w.revision
        with self.assertRaises(Invalid):self.commit("duplicate.body",[op])
        self.assertEqual(self.w.revision,rev)
        op["body"]="empty.body";op["mind"]="sleeper.mind"
        with self.assertRaises(Invalid):self.commit("duplicate.mind",[op])
        op["mind"]=None
        self.commit("mindless",[op])
        self.assertEqual(self.e.actor("other.actor")["autonomy"],"instinct")
        self.assertIsNone(self.e.actor("other.actor")["soul"])
    def test_soulless_and_mindless(self):
        self.detach("soul")
        a=self.e.actor("sleeper.actor")
        self.assertEqual(a["autonomy"],"volitional");self.assertIsNone(a["soul"])
        self.assertEqual(self.w.entity("sleeper.soul")["kind"],"soul")
        self.assertEqual(self.e.controlled_body("sleeper.actor",controller="sleeper.npc",principal=None,generation=1),"sleeper.body")
        with self.assertRaises(Invalid):self.commit("replace.soul",[{"op":"embodiment.recognize_soul","actor":"sleeper.actor","soul":"new.soul","origin":"natural_development","provenance":"history"}])
        self.detach("mind","neighbor.actor")
        n=self.e.actor("neighbor.actor")
        self.assertEqual(n["autonomy"],"instinct");self.assertEqual(n["soul"],"neighbor.soul")
        self.assertIsNone(n["mind"])
        self.commit("new.actor",[human_body("new.body"),create("new.actor","actor")])
        with self.assertRaises(Invalid):self.commit("rebind.detached",[{"op":"embodiment.bind","actor":"new.actor","body":"new.body","mind":"neighbor.mind","controller":"new.npc","selectable":True}])
        with self.assertRaises(Invalid):self.e.controlled_body("neighbor.actor",controller="neighbor.npc",principal=None,generation=2)
    def test_no_generic_or_magical_soul_creation(self):
        rev=self.w.revision
        with self.assertRaises(Invalid):self.commit("raw.soul",[create("raw.soul","soul")])
        with self.assertRaises(Invalid):self.commit("case.soul",[create("case.soul","Soul")])
        self.assertEqual(self.w.revision,rev)
        l=Library(Path(self.tmp.name)/"library")
        try:
            l.register_pattern("soul.test.v1","soul",{})
            # Library defaults do not convey authority. Even a trusted
            # pattern instantiation cannot bypass the world creation guard.
            with self.assertRaises(Invalid):self.commit("pattern.soul",[l.instantiate("soul.test.v1","magic.soul")])
            plan=Casting(self.w,l).preview("create magic.soul from soul.test.v1",actor="operator",role="operator")
            self.assertEqual(plan["status"],"rejected")
            self.assertEqual(plan["operations"],[])
        finally:l.close()
        self.assertEqual(self.w.revision,rev)
    def test_claim_preserves_everything_except_control(self):
        a=self.e.actor("sleeper.actor");parts={x:self.w.entity(a[x]) for x in ("body","mind","soul")}
        placement=Geometry(self.w).placement(a["body"]);rev=self.w.revision
        op=self.claim_op();r=self.commit("claim",[op])
        self.assertEqual(self.e.actor("sleeper.actor")["control"],{"controller":"player.ctrl","mode":"player","principal":"account.one","generation":2,"selectable":False})
        self.assertEqual(parts,{x:self.w.entity(a[x]) for x in parts})
        self.assertEqual(placement,Geometry(self.w).placement(a["body"]))
        self.assertTrue(self.w.commit("claim","operator",rev,[op],role="operator")["duplicate"])
        self.assertEqual(self.w.revision,r["revision"])
        self.assertEqual(self.e.controlled_body("sleeper.actor",controller="player.ctrl",principal="account.one",generation=2),a["body"])
        for controller,principal,generation in (("sleeper.npc",None,1),("player.ctrl","wrong",2),("player.ctrl","account.one",1)):
            with self.assertRaises(Invalid):self.e.controlled_body("sleeper.actor",controller=controller,principal=principal,generation=generation)
        with self.assertRaises(Invalid):self.commit("steal",[self.claim_op("steal.ctrl","account.two")])
        self.assertEqual(self.e.selectable()["items"],[])
    def test_concurrent_claims(self):
        base=self.w.revision
        def attempt(n):
            w=World(self.path)
            try:
                try:w.commit("claim."+str(n),"operator",base,[self.claim_op("ctrl."+str(n),"acct."+str(n))],role="operator");return True
                except Invalid:return False
            finally:w.close()
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sorted(pool.map(attempt,(1,2))),[False,True])
        self.assertEqual(self.w.revision,base+1)
        self.assertEqual(self.e.control("sleeper.actor")["generation"],2)
    def test_lazy_components(self):
        owner="sleeper.body";slot="heart"
        self.assertIsNone(self.e.component(owner,slot))
        before=Geometry(self.w).placement(owner);count=len(self.w.entities());rev=self.w.revision
        with self.assertRaises(Invalid):self.materialize("ordinary",owner,slot,practice="knowing")
        with self.assertRaises(Invalid):self.materialize("wrong.arcana",owner,slot,arcanum="matter")
        self.assertEqual(self.w.revision,rev)
        self.materialize("heart",owner,slot);cid=self.e.component(owner,slot)
        self.assertEqual(cid,component_id(owner,HUMAN,slot))
        self.assertEqual(self.w.entity(cid)["kind"],"organ")
        self.assertEqual(self.w.relations(cid),[{"source":cid,"kind":"part_of","target":owner}])
        self.assertEqual(Geometry(self.w).placement(owner),before)
        self.assertEqual(len(self.w.entities()),count+1)
        self.assertIsNone(self.e.component(owner,"brain"))
        self.materialize("again",owner,slot)
        self.assertEqual(self.e.component(owner,slot),cid);self.assertEqual(len(self.w.entities()),count+1)
        with self.assertRaises(Invalid):self.commit("unlink",[{"op":"unlink","source":cid,"kind":"part_of","target":owner}])
        self.commit("book",[create("book","book",pattern="book.v1")])
        self.materialize("page","book","page.7",arcanum="matter")
        self.assertEqual(self.w.entity(self.e.component("book","page.7"))["kind"],"page")
        self.assertIsNone(self.e.component("book","page.8"))
        self.w.close();self.w=World(self.path);self.e=Embodiment(self.w)
        self.assertEqual(self.e.component(owner,slot),cid)
    def test_atomic_and_operator_only(self):
        rev=self.w.revision
        with self.assertRaises(Invalid):self.commit("rollback",[self.claim_op(),create("bad","soul")])
        self.assertEqual(self.w.revision,rev);self.assertEqual(self.e.control("sleeper.actor")["mode"],"npc")
        with self.assertRaises(Invalid):self.w.commit("player","account.one",rev,[self.claim_op()],role="player")
        self.assertEqual(self.w.revision,rev)
if __name__=="__main__":unittest.main()
