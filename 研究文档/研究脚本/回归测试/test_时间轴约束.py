import json, unittest
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
import sys

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.paths import capture_path
from kkai.motion_solver import Goal,solve_pose
from kkai.motion_model import ResearchRig,GameRig
from kkai.game_master import MasterCapture
from kkai.timeline_native import NativeGuideMotion,guide_rotation,nearby_euler

class BoundaryTests(unittest.TestCase):
    def test_soft_priority_strict(self):
        r=ResearchRig();n='right_elbow.x'; goals=[Goal('parameter',n,target=.7,tolerance=.01),Goal('parameter',n,target=1.3,tolerance=.01,hard=False,weight=10)]
        s=solve_pose(r,goals,active=[n]);self.assertTrue(s['feasible']);self.assertLessEqual(abs(s['q'][r.index[n]]-.7),.01)
    def test_conflicting_hard(self):
        r=ResearchRig();n='right_elbow.x';goals=[Goal('parameter',n,target=.3,tolerance=.01),Goal('parameter',n,target=1.3,tolerance=.01)]
        self.assertFalse(solve_pose(r,goals,active=[n])['feasible'])
    def test_euler_wrap_and_alternate_chart(self):
        for a in [[10,350,-30],[105,10,15],[-100,365,-370]]:
            rot=guide_rotation(a); b=nearby_euler(rot,np.array(a));np.testing.assert_allclose(b,a,atol=1e-9);self.assertLess((rot.inv()*guide_rotation(b)).magnitude(),1e-10)

class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = capture_path("motion")
        if not (p/'manifest.json').exists():raise unittest.SkipTest('motion bridge capture missing')
        cls.r=GameRig(MasterCapture(p/'capture'),'motion_baseline');cls.d=json.loads((p/'generated/game_motion.json').read_text(encoding='utf-8-sig'));cls.m=NativeGuideMotion(cls.r,cls.d['times_s'],cls.d['parameters'])
    def test_tracks_and_exact_keys(self):
        m=self.m; self.assertEqual(len(self.r.controls),54);self.assertEqual(len(m.changed),3)
        for t,q in zip(m.times,m.q):np.testing.assert_array_equal(m.sample(t),q)
        p=m.plan();self.assertFalse(p['executable']);self.assertEqual(len(p['tracks']),3)
    def test_midpoint_orientation(self):
        m=self.m;t=(m.times[1]+m.times[2])/2;q=m.sample(t)
        for i in m.changed:
            a,b=guide_rotation(m.q[1:3,3*i:3*i+3]);expected=a*Rotation.from_rotvec((a.inv()*b).as_rotvec()/2);self.assertLess((expected.inv()*guide_rotation(q[3*i:3*i+3])).magnitude(),1e-10)
    def test_outside_time_and_invalid_keys(self):
        with self.assertRaises(ValueError):self.m.sample(-.01)
        with self.assertRaises(ValueError):NativeGuideMotion(self.r,[0,0],self.m.q[:2])
