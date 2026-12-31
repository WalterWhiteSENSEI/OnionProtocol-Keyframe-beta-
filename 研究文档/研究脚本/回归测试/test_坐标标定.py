import unittest
from pathlib import Path
import numpy as np
import sys

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.paths import capture_path
from kkai.game_calibration import Calibration

class CalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (capture_path("calibration") / "manifest.json").is_file():
            raise unittest.SkipTest('controlled capture not installed')
        cls.c=Calibration();cls.r=cls.c.validate()

    def test_coverage_and_units(self):
        self.assertEqual(self.r['frames'],35);self.assertEqual(self.r['nodes'],994);self.assertEqual(self.r['controllers'],141);self.assertEqual(self.r['colliders'],60);self.assertIsNone(self.r['metres_per_unit'])
    def test_basis_affine(self):
        c=self.c;self.assertAlmostEqual(np.linalg.det(c.B),-1);np.testing.assert_allclose(c.vector([1,2,3]),[1,3,2]);r=c.frame('baseline');k=c.verified['right_shoulder'];T=c.matrix(r.poses[k]['world_matrix']);np.testing.assert_allclose(T[:3,3],c.position('baseline',k));self.assertAlmostEqual(np.linalg.det(c.rotation(r.poses[k]['world_rotation_xyzw'])),1)
        a=c.relative('baseline','right_wrist','right_shoulder','character_root');b=c.relative('root_rotate_y','right_wrist','right_shoulder','character_root');np.testing.assert_allclose(a['delta'],b['delta'],atol=2e-5)
    def test_root(self):
        self.assertLess(max(x['error'] for x in self.r['root_translation']),1e-6);self.assertLess(max(x['error_deg'] for x in self.r['root_rotation']),1e-4)
    def test_fk(self):
        self.assertEqual(len(self.r['fk']),19);self.assertLess(max(x['local_rotation_error_deg'] for x in self.r['fk']),1e-4);self.assertLess(max(max(x['landmark_position_errors'].values()) for x in self.r['fk']),2e-6)
        self.assertGreater(max(x['maximum_node_position_error'] for x in self.r['fk']),.01) # not whole-body exact
    def test_gates(self):
        self.assertFalse(self.c.fk_gate('baseline','right_elbow'));self.assertTrue(self.c.fk_gate('fk_right_arm_enabled','right_elbow'));self.assertLess(self.r['fk_off_world_rotation_delta_deg'],1e-4)
        with self.assertRaises(ValueError):self.c.replay_fk('baseline','right_elbow',[0,0,15])
        with self.assertRaises(ValueError):self.c.replay_fk('fk_right_arm_enabled','right_elbow',[15,25,35])
    def test_ik_feedback(self):
        np.testing.assert_allclose([x['error_norm'] for x in self.r['ik']],[.021317590493,.000927978853,.000927990159],atol=1e-8);self.assertGreater(self.r['ik'][0]['error_norm'],.02)
    def test_restore(self):
        self.assertTrue(self.r['restoration']['controller_inputs_restored']);self.assertTrue(self.r['restoration']['modes_restored']);self.assertLess(self.r['restoration']['maximum_landmark_displacement'],1e-6);self.assertLess(self.r['repeat_maximum_displacement'],1e-6)
    def test_capsule_conversion(self):
        r=self.c.frame('baseline');k=next(k for k,v in r.colliders.items() if v['component_type'].startswith('DynamicBoneCollider'));a=r.dynamic_capsule(k);b=self.c.capsule('baseline',k);np.testing.assert_allclose(b.a,self.c.vector(a.a));self.assertEqual(a.radius,b.radius)
