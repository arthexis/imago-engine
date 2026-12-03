import hashlib
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from imago_engine.world import World
from imago_engine.library import Library
from imago_engine.ontology import Invalid
from imago_engine.casting import Casting
from imago_engine.representation import (seed_door_library,door_sprite,resolve_sprite,
                                           ProjectionQueue,PATTERN)

class Representation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        self.w=World(root/"world.db")
        self.l=Library(root/"library.db")
        seed_door_library(self.l)
        self.w.commit("seed","operator",0,[self.l.instantiate(PATTERN,"door.a"),
                                            self.l.instantiate(PATTERN,"door.b")],role="operator")
        self.c=Casting(self.w,self.l)
    def tearDown(self):
        self.l.close();self.w.close();self.tmp.cleanup()
    def preview(self,name):
        return self.c.preview("crack "+name,actor="operator",role="operator")
    def cast(self,p):
        return self.c.cast(p["preview_id"],actor="operator",role="operator")
    def test_png_and_reuse(self):
        for state in ("intact","cracked"):
            b=door_sprite(state)
            self.assertEqual(b[:8],b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II",b[16:24]),(32,32))
            self.assertEqual(hashlib.sha256(b).hexdigest(),resolve_sprite(self.l,state)["hash"])
        self.assertNotEqual(door_sprite("intact"),door_sprite("cracked"))
        a=self.preview("door.a")
        self.assertEqual(a["status"],"planned")
        self.assertEqual(len(a["operations"]),1)
        before=self.w.entity("door.a")
        r=self.cast(a)
        self.assertEqual(r["manifestation"],"pending_projection")
        self.assertEqual(r["projection"]["state"],"pending")
        after=self.w.entity("door.a")
        before["aspects"]["matter"]["properties"]["condition"]=after["aspects"]["matter"]["properties"]["condition"]
        before["aspects"]["time"]=after["aspects"]["time"]
        self.assertEqual(before,after)
        self.assertEqual(self.w.entity("door.b")["aspects"]["matter"]["properties"]["condition"]["value"],"intact")
        b=self.preview("door.b");s=self.cast(b)
        self.assertEqual(r["projection"]["representation"]["hash"],s["projection"]["representation"]["hash"])
        self.assertEqual(self.l.db.execute("SELECT count(*) FROM assets").fetchone()[0],2)
        self.assertEqual(len(ProjectionQueue(self.w).pending()),2)
        self.assertEqual(self.cast(a)["projection"],r["projection"])
        self.assertEqual(self.preview("door.a")["status"],"already_satisfied")
    def test_missing_asset_and_atomicity(self):
        p=self.preview("door.a")
        with patch.object(self.c.projections,"enqueue",side_effect=Invalid("failed staging")):
            with self.assertRaises(Invalid): self.cast(p)
        self.assertEqual(self.w.revision,1)
        self.assertEqual(self.c.projections.pending(),[])
        self.assertEqual(self.w.entity("door.a")["aspects"]["matter"]["properties"]["condition"]["value"],"intact")
        self.l.db.execute("DELETE FROM variants WHERE signature LIKE '%cracked%'")
        self.l.db.commit()
        self.assertEqual(self.preview("door.a")["status"],"capability_gap")
        with self.assertRaises(Invalid): self.cast(p)
        self.assertEqual(self.w.revision,1)
    def test_outbox_independent_of_library(self):
        r=self.cast(self.preview("door.a"))
        self.assertEqual(self.c.projections.bytes_for(r["revision"]),door_sprite("cracked"))
        self.assertEqual(Casting(self.w).projections.for_revision(r["revision"]),r["projection"])

if __name__=="__main__":unittest.main()
