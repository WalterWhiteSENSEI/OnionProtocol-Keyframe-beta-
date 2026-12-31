import unittest
from pathlib import Path
import numpy as np
import sys

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.paths import capture_path
from kkai.game_raw import RawCapture, DBC


class GameRawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = capture_path("raw")
        if not (path/'manifest.json').exists(): raise unittest.SkipTest('runtime capture not installed')
        cls.r=RawCapture(path)

    def test_coverage(self):
        r=self.r
        self.assertEqual(len(r.bones),len(r.poses)); self.assertEqual(len(r.colliders),len(r.collider_poses))
        self.assertGreater(len(r.landmarks),0)

    def test_raw_measurements_no_si(self):
        fact=self.r.relative('left_wrist','left_elbow')
        self.assertEqual(fact['unit'],'Unity world unit'); self.assertIsNone(fact['labels'])
        self.assertGreater(fact['distance'],0)

    def test_dynamic_geometry(self):
        for k,c in self.r.colliders.items():
            if c['component_type']!=DBC: continue
            p=self.r.collider_poses[k]; cap=self.r.dynamic_capsule(k); M=np.array(p['world_matrix']); center=np.array(p['center_local_raw'])
            np.testing.assert_allclose((cap.a+cap.b)/2,M[:3,:3]@center+M[:3,3],atol=1e-10)
            self.assertAlmostEqual(cap.radius,p['radius_raw']*abs(p['lossy_scale'][2]))
            self.assertAlmostEqual(np.linalg.norm(cap.b-cap.a),max(0,p['height_raw']-p['radius_raw'])*np.linalg.norm(M[:3,p['direction_raw']['value']]))

    def test_native_geometry_not_assumed(self):
        native=next(k for k,c in self.r.colliders.items() if c['component_type']!=DBC)
        with self.assertRaises(ValueError): self.r.dynamic_capsule(native)

    def test_calibration_required(self):
        with self.assertRaises(ValueError): self.r.to_rigid_snapshot(np.eye(3),1,calibration_evidence='')

    def test_projection_math_only(self):
        # Artificial reflection and scale used to test the algebra, not measured game calibration.
        B=np.array([[1,0,0],[0,0,1],[0,1,0]])
        s=self.r.to_rigid_snapshot(B,.5,calibration_evidence='TEST ONLY; synthetic conversion',verified_landmarks=['left_wrist'])
        np.testing.assert_allclose(s.transform('left_wrist')[:3,3],.5*B@self.r.position('left_wrist'))
        self.assertEqual(s.collision_pairs,()); self.assertEqual(s.anatomical,{})
        for k in s.colliders:
            c=self.r.dynamic_capsule(k); n=s.capsule(k)
            np.testing.assert_allclose(n.a,.5*B@c.a,atol=1e-10); np.testing.assert_allclose(n.b,.5*B@c.b,atol=1e-10)
            self.assertAlmostEqual(n.radius,.5*c.radius)
