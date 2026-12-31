import unittest,json
from pathlib import Path
from collections import Counter
import numpy as np
import sys

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.paths import capture_path
from kkai.game_master import MasterCapture
from kkai.master_benchmark import build, geometric_angle, split_samples
from kkai.benchmark import score

class MasterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (capture_path("master") / "manifest.json").is_file():
            raise unittest.SkipTest('master capture not installed')
        cls.m=MasterCapture(); cls.a,cls.c=cls.m.audit(); cls.rows,cls.splits,cls.groups=build(cls.m.samples,cls.m.pairs,cls.c)
    def test_integrity(self):
        self.assertEqual((self.a['hashes'],self.a['frames'],self.a['nodes'],self.a['controllers'],self.a['colliders']),(428,371,994,141,60)); self.assertLess(self.a['max_affine_component_error'],1e-5)
    def test_fk(self):
        rows=[x for x in self.a['fk'] if x['status']=='replayed']; self.assertEqual(len(rows),37); self.assertEqual(sum(x['status']=='observed_failure' for x in self.a['fk']),2); self.assertLess(max(x['max_landmark_u'] for x in rows),2e-6); self.assertLess(max(x['max_rotation_deg'] for x in rows),1e-4); self.assertGreater(max(x['max_all_u'] for x in rows),.1)
    def test_ik(self):
        self.assertEqual(self.a['ik'],{'input_success':10,'target_success':10,'effector_success':3,'restore_success':11})
    def test_candidate(self):
        plan=self.a['candidate']; self.assertFalse(plan['executable']); self.assertLess(plan['predicted_residual_u'],1e-6); self.assertEqual(plan['session'],self.m.session)
        with self.assertRaises(ValueError): self.m.replay(self.m.frame('master_baseline'),{plan['commands'][0]['controller_id']:[1,2,3]})
    def test_split(self):
        self.assertEqual(len(self.c),200); self.assertEqual(len(self.m.pairs),100); self.assertEqual(len({c['local_key'] for c in self.c.values()}),160)
        keys={}; families={}
        for s in self.m.samples:
            sid=s['sample_id']; split=self.splits[sid]; key=self.c[sid]['local_key']; fam=s['pose_family_id']; self.assertEqual(keys.setdefault(key,split),split); self.assertEqual(families.setdefault(fam,split),split)
        self.assertEqual(set(self.splits.values()),{'train','dev','test'})
    def test_questions(self):
        self.assertEqual(len(self.rows),2000); self.assertEqual(len({r['id'] for r in self.rows}),2000)
        for r in self.rows:
            self.assertIn(r['answer'],r['options']); self.assertEqual(r['representations']['B']['raw'],r['representations']['A']); self.assertEqual(r['representations']['C']['geometry'],r['representations']['B']['geometry'])
            if r['category'] in ('frame_agreement','bilateral_relation'): self.assertNotIn(r['answer'],r['representations']['C']['semantic'].values())
    def test_scoring(self):
        key=[r for r in self.rows if r['split']=='test']; self.assertEqual(score(key,[{'id':r['id'],'answer':r['answer']} for r in key])['all']['accuracy'],1.); self.assertEqual(score(key,[])['all']['accuracy'],0.)
