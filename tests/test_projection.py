import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from imago_engine.world import World,Conflict
from imago_engine.library import Library
from imago_engine.casting import Casting
from imago_engine.projection import Delivery
from imago_engine.representation import seed_door_library,door_sprite,PATTERN

ROOT=Path(__file__).resolve().parents[1]
RUNTIME="a"*32
GUEST=r"""
require ARGV[0]
root=ARGV[1]
data=File.binread(ARGV[2])
count=0
renderer=lambda{|bytes| count+=1; File.write(File.join(root,"render_count"),count.to_s)}
guest=ImagoProjection.new(root,ARGV[3],"door.north",data,ARGV[4],renderer)
STDOUT.sync=true
puts "ready"
while line=STDIN.gets
  break if line.strip=="exit"
  guest.poll
  puts "#{guest.sequence} #{guest.revision} #{guest.condition} #{guest.error || 'ok'}"
end
"""

class Projection(unittest.TestCase):
    def test_real_ruby_consumer_and_durable_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);mail=root/"mail";mail.mkdir(mode=0o700)
            asset=root/"reference.png";asset.write_bytes(door_sprite("cracked"))
            w=World(root/"world.db");l=Library(root/"library.db")
            seed_door_library(l)
            w.commit("seed","operator",0,[l.instantiate(PATTERN,"door.north")],role="operator")
            c=Casting(w,l)
            # World revision can advance without a projection; stream has its own counter.
            w.commit("other","operator",1,[{"op":"create","id":"room","kind":"area"}],role="operator")
            p=c.preview("crack door",actor="operator",role="operator")
            receipt=c.cast(p["preview_id"],actor="operator",role="operator")
            proc=subprocess.Popen(["ruby","-e",GUEST,str(ROOT/"probes/projection/consumer.rb"),str(mail),str(asset),RUNTIME,hashlib.sha256(asset.read_bytes()).hexdigest()],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            def poll():
                proc.stdin.write("poll\n");proc.stdin.flush()
                return proc.stdout.readline().strip()
            try:
                self.assertEqual(proc.stdout.readline().strip(),"ready")
                d=Delivery(w,mail);d.bind(RUNTIME,"door.north")
                sent=d.publish()
                self.assertEqual((sent["sequence"],sent["revision"]),(1,3))
                (mail/"sprite.png").write_bytes(b"corrupt")
                self.assertEqual(poll(),"0 0 intact asset_mismatch")
                self.assertFalse((mail/"receipt").exists())
                self.assertEqual(d.publish(),sent)
                self.assertEqual(poll(),"1 3 cracked ok")
                # Drop receipt before server consumes it. Recover same guest/command.
                (mail/"receipt").unlink()
                self.assertEqual(d.publish(),sent)
                self.assertEqual(poll(),"1 3 cracked ok")
                self.assertEqual((mail/"render_count").read_text(),"1")
                actual=(mail/"receipt").read_bytes()
                (mail/"receipt").write_bytes(actual.replace(b" 1 3 ",b" 1 4 "))
                with self.assertRaises(Conflict):d.reconcile()
                (mail/"receipt").write_bytes(actual)
                self.assertEqual(d.reconcile()["state"],"applied")
                self.assertTrue(d.reconcile()["duplicate"])
                self.assertIsNone(d.publish())
                self.assertEqual(w.revision,receipt["revision"])
                w.close();w=World(root/"world.db")
                self.assertEqual(Delivery(w,mail).status()[0]["state"],"applied")
            finally:
                proc.stdin.write("exit\n");proc.stdin.flush();proc.wait(timeout=5)
                proc.stdin.close();proc.stdout.close();l.close();w.close()

if __name__=="__main__":unittest.main()
