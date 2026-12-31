import unittest
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
import sys

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.paths import capture_path
from kkai.game_control import GameControl, B, unity_euler

class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (capture_path("control") / "manifest.json").is_file():
            raise unittest.SkipTest('phase-three capture not installed')
        cls.c=GameControl(); cls.r=cls.c.audit()
    def test_coverage(self):
        r=self.r; self.assertEqual((r['frames'],r['nodes'],r['colliders'],r['controllers'],r['verified'],r['tentative']),(31,994,60,141,14,16))
    def test_order(self):
        self.assertLess(self.r['order_errors_deg']['zxy'],1e-4)
        self.assertGreater(min(v for k,v in self.r['order_errors_deg'].items() if k!='zxy'),6)
        x,y,z=np.deg2rad([15,25,35]); a=Rotation.from_rotvec([0,y,0])*Rotation.from_rotvec([x,0,0])*Rotation.from_rotvec([0,0,z]); np.testing.assert_allclose(a.as_matrix(),unity_euler([15,25,35]).as_matrix())
    def test_fk_replay(self):
        f=self.r['fk']; self.assertEqual(len(f),12)
        self.assertLess(max(max(x['rotation_errors_deg'].values()) for x in f),1e-4)
        self.assertLess(max(max(x['landmark_errors'].values()) for x in f),2e-6)
        self.assertGreater(max(x['max_node_error'] for x in f),.1)
    def test_gates(self):
        c=self.c
        with self.assertRaises(ValueError):c.fk_plan('baseline',{'right_elbow':[0,0,15]})
        with self.assertRaises(ValueError):c.fk_plan('fk_extended_enabled',{'right_hip':[0,0,15]})
        with self.assertRaises(ValueError):c.fk_plan('ik_transformed_reference',{'right_elbow':[0,0,15]})
        self.assertFalse(c.fk_plan('fk_enabled',{'right_elbow':[15,25,35]})['executable'])
    def test_ik(self):
        r=self.r['ik']; self.assertEqual(len(r),7)
        self.assertLess(max(x['input_error'] for x in r),1e-6);self.assertLess(max(x['target_prediction_error'] for x in r),1e-6)
        self.assertLess(max(x['snapshot_effector_error'] for x in r),1e-6)
        self.assertGreater(r[1]['pre_error'],.06);self.assertLess(max(x['restored_guide_error'] for x in r),1e-6)
    def test_nonconnect_unverified(self):
        o=next(o for o in self.c.operations if o['kind']=='IK'); g=dict(o['before_guide'],nonconnect=True,explicit_parent=o['before_guide']['target_parent'])
        with self.assertRaises(ValueError):self.c.ik_input(g,[1,2,3])
    def test_body_reference(self):
        self.assertLess(max(x['angle_error_deg'] for x in self.r['body_frame']),1e-4)
        c=self.c; a=c.relative('baseline','right_wrist','pelvis'); b=c.relative('root_transformed_ik_off','right_wrist','pelvis'); np.testing.assert_allclose(a['value'],b['value'],atol=2e-6)
    def test_inverse_candidate(self):
        c=self.c; target=B@c.frame('fk_chain_shoulder_elbow').position('right_wrist'); s=c.solve_wrist_fk('fk_nonzero_reference','right',target)
        self.assertTrue(s['position_met']); self.assertFalse(s['plan']['executable']); self.assertLess(s['predicted_position_error'],1e-5)
        edits={x['semantic']:x['value'] for x in s['plan']['commands']}; w=c.fk_replay('fk_nonzero_reference',edits); np.testing.assert_allclose(B@w[c.landmarks['right_wrist']][:3,3],target,atol=1e-5)
    def test_restoration(self):
        r=self.r['restoration'];self.assertTrue(r['controller_inputs_restored']);self.assertTrue(r['modes_restored']);self.assertLess(r['max_landmark_error'],1e-6);self.assertGreater(r['max_node_error'],.001)
