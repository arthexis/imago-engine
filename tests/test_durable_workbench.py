import tempfile
import unittest
from pathlib import Path
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.workbench_edits import EditWorkspace
from imago_engine.manifestation import capture,frame
from imago_engine.durable_manifestation import DurableReplica,envelope,select_asset
from imago_engine.library import Library
from imago_engine.ontology import Invalid
from imago_engine.world import Conflict


class DurableWorkbenchTests(unittest.TestCase):
    def test_preview_restart_and_unknown_dispatch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"world"
            ws=EditWorkspace(root,playable_apartment_operations())
            p=ws.preview({"entity":"book","property":"condition","value":"cracked"},revision=1)
            ws.close()
            ws=EditWorkspace.reopen(root)
            original=ws.world.commit
            def lost(*args,**kwargs):
                original(*args,**kwargs)
                raise OSError("lost response")
            ws.world.commit=lost
            with self.assertRaises(OSError):ws.apply(p["preview"])
            ws.close()
            ws=EditWorkspace.reopen(root)
            try:
                with self.assertRaises(Conflict):ws.apply(p["preview"])
                self.assertEqual(ws.reconcile(p["preview"])["revision"],2)
                q=ws.preview({"entity":"book","property":"condition","value":"broken"},revision=2)
                def lost_before(*args,**kwargs):raise OSError("unknown before commit")
                ws.world.commit=lost_before
                with self.assertRaises(OSError):ws.apply(q["preview"])
            finally:ws.close()
            ws=EditWorkspace.reopen(root)
            try:
                self.assertEqual(ws.reconcile(q["preview"])["state"],"unknown")
                with self.assertRaises(Conflict):ws.apply(q["preview"])
                self.assertEqual(ws.world.revision,2)
            finally:ws.close()

    def test_asset_bound_receipt_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ws=EditWorkspace(root/"world",playable_apartment_operations())
            lib=Library(root/"library.db")
            stream="a"*32
            replica=DurableReplica(root/"replica",stream)
            try:
                lib.register_pattern("book.v1","book",{})
                sig={"condition":"intact"}
                lib.register_variant("book.v1",sig,"sprite","fixture",b"synthetic sprite",
                                     provenance="synthetic",license="PolyForm-Noncommercial-1.0.0")
                ref,data=select_asset(root/"library.db","book","book.v1",sig,"sprite","fixture")
                before=capture(root/"world"/"world.db")
                message=envelope(frame(stream,1,before),[ref])
                with self.assertRaises(Conflict):replica.stage(message)
                with self.assertRaises(Invalid):replica.put_asset(ref["hash"],b"wrong")
                replica.put_asset(ref["hash"],data)
                ack=replica.stage(message)
                self.assertFalse(ack["applied"])
                self.assertIsNone(replica.receipt(ack["envelope_digest"]))
                replica.close()
                replica=DurableReplica.reopen(root/"replica",stream)
                self.assertIsNone(replica.state()["state"])
                receipt=replica.apply(ack["envelope_digest"])
                self.assertTrue(receipt["durable"])
                self.assertFalse(receipt["native_applied"])
                replica.close()
                replica=DurableReplica.reopen(root/"replica",stream)
                self.assertEqual(replica.receipt(ack["envelope_digest"]),receipt)
                with self.assertRaises(Conflict):replica.apply(ack["envelope_digest"])
                p=ws.preview({"entity":"book","property":"condition","value":"cracked"},revision=1)
                ws.apply(p["preview"])
                after=capture(root/"world"/"world.db")
                delta=envelope(frame(stream,2,after,before),[])
                ack2=replica.stage(delta)
                replica.discard(ack2["envelope_digest"])
                self.assertEqual(replica.state()["state"],before)
                ack2=replica.stage(delta)
                replica.apply(ack2["envelope_digest"])
                self.assertEqual(replica.state()["state"],after)
                self.assertEqual(replica.state()["assets"],[])
                self.assertEqual(ws.world.revision,2)
            finally:
                replica.close()
                lib.close()
                ws.close()
