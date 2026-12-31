import unittest
import copy
import tempfile
from pathlib import Path
import numpy as np
import sys

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.skeleton import upper_body_model
from kkai.fk import forward
from kkai.transforms import transform
from kkai.rotations import axis_rotation
from kkai.snapshot import Snapshot, from_fk, Collider
from kkai.query import Query
from kkai.benchmark import generate, export, score

class Integration(unittest.TestCase):
    def setUp(self):
        self.m=upper_body_model(); self.q=np.deg2rad([0,-30,0,60,0,0,0]); self.s=self.make()
    def make(self,root=None):
        return from_fk(self.m,forward(self.m,self.q,root),id='test',anatomical={'right_wrist':np.eye(3)},colliders={'a':Collider('a','pelvis','sphere',[0,0,0],[0,0,0],.1),'b':Collider('b','pelvis','capsule',[.3,0,0],[.3,0,.2],.1)},collision_pairs=(('a','b'),))
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'s.json'; self.s.save(p); t=Snapshot.load(p)
            self.assertEqual(self.s.to_dict(),t.to_dict())
            np.testing.assert_allclose(t.local('right_elbow'),forward(self.m,self.q).local[3],atol=1e-12)
    def test_reference_invariance(self):
        s2=self.make(transform(axis_rotation([1,0,0],np.pi),[1,2,3])); a,b=Query(self.s),Query(s2)
        np.testing.assert_allclose(a.relative('right_wrist','right_shoulder')['value'],b.relative('right_wrist','right_shoulder')['value'],atol=1e-12)
        self.assertNotEqual(a.relative('right_wrist','right_shoulder','world')['labels'],b.relative('right_wrist','right_shoulder','world')['labels'])
        self.assertAlmostEqual(a.compare(s2,'right_wrist')['rotation_rad'],0)
    def test_geometry(self):
        Q=Query(self.s); self.assertAlmostEqual(Q.flexion('right_shoulder','right_elbow','right_wrist')['value'],np.pi/3); self.assertAlmostEqual(Q.distance('right_shoulder','right_elbow')['value'],.25); self.assertAlmostEqual(Q.collision('a','b')['value'],.1)
        self.assertEqual(Q.collisions()[0]['label'],'separated'); self.assertAlmostEqual(np.linalg.norm(Q.orientation('right_wrist',[0,0,1])['value']),1)
    def test_unmapped_anatomy(self):
        with self.assertRaises(ValueError): Query(self.s).orientation('left_wrist',[0,0,1])
    def test_reject_scaled_and_cycle(self):
        d=self.s.to_dict(); d['bones'][1]['world'][0][0]*=2
        with self.assertRaises(ValueError): Snapshot.from_dict(d)
        d=self.s.to_dict(); d['bones'][1]['parent']='right_elbow'
        with self.assertRaises(ValueError): Snapshot.from_dict(d)
    def test_benchmark(self):
        rows=generate(3); self.assertEqual(len(rows),18); self.assertEqual(rows,generate(3)); self.assertEqual(len({r['id'] for r in rows}),18)
        self.assertEqual(score(rows,rows)['all']['accuracy'],1); self.assertEqual(score(rows,[])['all']['missing'],18)
        with tempfile.TemporaryDirectory() as d: self.assertEqual(export(d,3),18)

if __name__=='__main__': unittest.main()
