import tempfile
import unittest
from pathlib import Path
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.workbench_edits import EditWorkspace
from imago_engine.manifestation import capture, frame, Replica
from imago_engine.world import Conflict
from imago_engine.ontology import Invalid


class WorkbenchEditManifestationTests(unittest.TestCase):
    def test_preview_fence_and_atomic_projection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"new"
            ws=EditWorkspace(root,playable_apartment_operations())
            try:
                with self.assertRaises(FileExistsError):EditWorkspace(root,[])
                before=capture(root/"world.db")
                edit={"entity":"book","property":"condition","value":"cracked"}
                p=ws.preview(edit,revision=1)
                other=ws.preview({"entity":"book","property":"mass","value":2},revision=1)
                self.assertEqual(ws.world.revision,1)
                self.assertEqual(capture(root/"world.db"),before)
                self.assertEqual(p["changes"][0]["after"]["value"],"cracked")
                # Returned preview cannot mutate stored intent.
                p["operations"][0]["value"]["value"]="broken"
                r=ws.apply(p["preview"])
                self.assertEqual(r,{"preview":p["preview"],"state":"committed","revision":2})
                self.assertEqual(ws.reconcile(p["preview"]),r)
                with self.assertRaises(Conflict):ws.apply(p["preview"])
                with self.assertRaises(Conflict):ws.apply(other["preview"])
                with self.assertRaises(Invalid):ws.preview({"entity":"sleeper.body","property":"condition","value":"broken"},revision=2)
                self.assertEqual(ws.world.revision,2)
                after=capture(root/"world.db")
                self.assertEqual(after["entities"]["book"]["matter"]["condition"]["value"],"cracked")
                stream="a"*32
                with self.assertRaises(Invalid):Replica(stream,[2])
                replica=Replica(stream,[1])
                snap=frame(stream,1,before)
                ack=replica.stage(snap)
                self.assertEqual(ack["status"],"received")
                self.assertIsNone(replica.state())
                self.assertFalse(replica.apply(ack["frame_digest"])["durable"])
                self.assertEqual(replica.state(),before)
                delta=frame(stream,2,after,before)
                self.assertEqual(set(delta["payload"]["upsert"]),{"book"})
                broken=frame(stream,2,after,before)
                broken["target_digest"]="0"*64
                with self.assertRaises(Conflict):replica.stage(broken)
                self.assertEqual(replica.state(),before)
                ack=replica.stage(delta)
                with self.assertRaises(Conflict):replica.apply("0"*64)
                self.assertEqual(replica.state(),before)
                replica.discard()
                ack=replica.stage(delta)
                self.assertEqual(replica.apply(ack["frame_digest"])["status"],"applied_in_memory")
                self.assertEqual(replica.state(),after)
                with self.assertRaises(Conflict):replica.stage(delta)
                fresh=Replica("b"*32,[1])
                with self.assertRaises(Conflict):fresh.stage(delta)
                receipt=fresh.stage(frame("b"*32,1,after))
                fresh.apply(receipt["frame_digest"])
                self.assertEqual(fresh.state(),after)
                self.assertEqual(ws.world.revision,2)
            finally:
                ws.close()

    def test_uncertain_apply_reconciles_without_second_commit(self):
        with tempfile.TemporaryDirectory() as d:
            ws=EditWorkspace(Path(d)/"new",playable_apartment_operations())
            try:
                preview=ws.preview({"entity":"book","property":"condition","value":"cracked"},revision=1)
                original=ws.world.commit
                def commit_then_lose_response(*args,**kwargs):
                    original(*args,**kwargs)
                    raise OSError("simulated lost response")
                ws.world.commit=commit_then_lose_response
                with self.assertRaises(OSError):ws.apply(preview["preview"])
                self.assertEqual(ws.world.revision,2)
                with self.assertRaises(Conflict):ws.apply(preview["preview"])
                self.assertEqual(ws.reconcile(preview["preview"])["state"],"committed")
                self.assertEqual(ws.world.revision,2)
            finally:ws.close()

    def test_delta_removal_and_wrong_base(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"new"
            ws=EditWorkspace(root,playable_apartment_operations())
            try:
                before=capture(root/"world.db")
                # Derived protocol fixture only: simulate a removal from view,
                # not deletion from the canonical world.
                import copy
                after=copy.deepcopy(before)
                after["revision"]+=1
                del after["entities"]["book"]
                stream="c"*32
                replica=Replica(stream,[1])
                ack=replica.stage(frame(stream,1,before))
                replica.apply(ack["frame_digest"])
                delta=frame(stream,2,after,before)
                self.assertEqual(delta["payload"]["remove"],["book"])
                bad=copy.deepcopy(delta)
                bad["base_digest"]="0"*64
                with self.assertRaises(Conflict):replica.stage(bad)
                self.assertEqual(replica.state(),before)
                ack=replica.stage(delta)
                replica.apply(ack["frame_digest"])
                self.assertEqual(replica.state(),after)
                self.assertEqual(capture(root/"world.db"),before)
            finally:ws.close()
