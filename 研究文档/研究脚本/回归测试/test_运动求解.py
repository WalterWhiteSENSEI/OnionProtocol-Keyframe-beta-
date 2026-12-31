import json,unittest
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
import sys

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.paths import capture_path
from kkai.motion_model import ResearchRig,GameRig
from kkai.motion_solver import Goal,solve_pose,evaluate
from kkai.motion_timeline import Timeline,generate,validate,refine,slerp_xyzw,smooth_candidate,retime
from kkai.motion_tools import MotionSession,tool_manifest
from kkai.game_master import MasterCapture,B
from kkai.collision import gap

class MotionTests(unittest.TestCase):
    def setUp(self): self.r=ResearchRig()
    def test_model_and_lengths(self):
        r=self.r;q=r.initial.copy();q[r.index['right_elbow.x']]=1.2; p=r.pose(q)
        self.assertEqual(len(r.channels),76);self.assertEqual(len(r.landmarks),63)
        self.assertAlmostEqual(np.linalg.norm(p.positions['right_wrist']-p.positions['right_elbow']),.25)
        self.assertAlmostEqual(np.linalg.norm(p.positions['right_knee']-p.positions['right_hip']),.4)
        self.assertTrue(np.isfinite(p.com).all())
    def test_multi_position_orientation(self):
        r=self.r; q=r.initial.copy(); names=['right_shoulder.x','right_elbow.x','left_shoulder.x','left_elbow.x'];q[[r.index[n] for n in names]]=[.5,1.2,.4,.8];p=r.pose(q);goals=[]
        for s in ('right_wrist','left_wrist'):
            goals.extend([Goal('position',s,target=p.positions[s],tolerance=1e-3),Goal('orientation',s,target=Rotation.from_matrix(p.rotations[s]).as_quat(),tolerance=.005)])
        sol=solve_pose(r,goals,active=names); self.assertTrue(sol['feasible']); self.assertTrue(evaluate(r,sol['q'],goals)['feasible'])
        fixed=[i for i,n in enumerate(r.channels) if n not in names];np.testing.assert_array_equal(np.array(sol['q'])[fixed],r.initial[fixed])
    def test_unreachable_and_soft_priority(self):
        r=self.r;n='right_elbow.x';goals=[Goal('parameter',n,target=.7,tolerance=.01),Goal('parameter',n,target=1.3,tolerance=.01,hard=False,weight=10)]
        s=solve_pose(r,goals,active=[n]);self.assertTrue(s['feasible']);self.assertFalse(s['goals'][1]['met'])
        s=solve_pose(r,[Goal('position','right_wrist',target=[50,0,0])],active=[n],max_nfev=12);self.assertFalse(s['feasible'])
    def test_sparse_keys_and_roundtrip(self):
        r=self.r;t=Timeline(r,2,10,'pchip');t.set_keyframe(.3,{'right_elbow.x':.8});t.set_keyframe(1.6,{'left_elbow.x':1.2});t.set_keyframe(2,{'right_elbow.x':r.initial[r.index['right_elbow.x']],'left_elbow.x':r.initial[r.index['left_elbow.x']]});t.add_interval(0,2,Goal('height','left_foot',target=0.,tolerance=.001));b=Timeline.from_dict(r,json.loads(json.dumps(t.to_dict())))
        for x in t.times():np.testing.assert_allclose(t.sample(x),b.sample(x));self.assertGreaterEqual(min(t.sample(x)-r.lower),-1e-10)
        self.assertTrue(any(abs(t.times()-.3)<1e-12));self.assertAlmostEqual(t.repeat(2).duration,4);self.assertAlmostEqual(t.sample(.3)[r.index['right_elbow.x']],.8)
        with self.assertRaises(ValueError):t.set_keyframe(.4,{'right_elbow.x':-1})
        t.remove_keyframe(.3,['right_elbow.x']);self.assertNotIn('right_elbow.x',t.key_channels(.3))
    def test_slerp_track(self):
        a=Rotation.from_euler('z',170,degrees=True).as_quat();b=Rotation.from_euler('z',-170,degrees=True).as_quat();q=slerp_xyzw([0,1],[a,b],.5);self.assertAlmostEqual(Rotation.from_quat(q).magnitude(),np.pi)
        t=Timeline(self.r,1,10);t.add_goal_track(Goal('orientation','head',target=a.tolist()),[dict(time_s=0,value=a.tolist()),dict(time_s=1,value=b.tolist())]);np.testing.assert_allclose(t.goals_at(.5)[0].target,q)
        b=Timeline.from_dict(self.r,t.to_dict());np.testing.assert_allclose(b.goals_at(.5)[0].target,q)
    def test_collision_intermediate(self):
        r=self.r;names=['right_shoulder.z','right_shoulder.x','right_shoulder.y','right_elbow.x'];t=Timeline(r,1,1,'linear')
        for x,v in [(0,[-76.3403,-53.5534,-30.0111,9.866]),(1,[-74.8083,-40.6338,47.6448,85.1338])]: t.set_keyframe(x,dict(zip(names,np.deg2rad(v))))
        t.add_interval(0,1,Goal('clearance','right_hand','torso',.015,.001));m=generate(t,names,correct=False)
        self.assertTrue(validate(t,m,1)['feasible']);self.assertFalse(validate(t,m,2)['feasible']);n,a=refine(t,m,names,1);self.assertGreater(len(n.times),2);np.testing.assert_allclose(n.q[[0,-1]],m.q)
    def test_contact_foot_and_support(self):
        r=self.r;p=r.pose(r.initial);self.assertAlmostEqual(p.positions['left_foot'][2],0.)
        t=Timeline(r,.2,10);t.set_keyframe(.2,{'root.tx':.02});t.add_interval(0,.2,Goal('position','left_foot',target=p.positions['left_foot'].tolist(),tolerance=.002));m=generate(t,correct=False);self.assertFalse(validate(t,m)['feasible']);
        g=Goal('support',target=['left_foot','left_heel','right_foot','right_heel']);self.assertTrue(evaluate(r,r.initial,[g])['feasible'])
    def test_tools_revision_and_failed_export(self):
        s=MotionSession(self.r);self.assertTrue(s.dispatch('create_timeline',dict(duration_s=1,fps=2))['ok']);self.assertFalse(s.dispatch('exec',{})['ok']);self.assertTrue(s.dispatch('set_keyframe',dict(time_s=1,values={'right_elbow.x':1.}))['ok']);self.assertTrue(s.dispatch('generate_motion',dict(active=[],refine_passes=0))['ok']);self.assertTrue(s.dispatch('export_motion',{})['ok'])
        s.dispatch('set_keyframe',dict(time_s=1,values={'right_elbow.x':.5}));self.assertFalse(s.dispatch('export_motion',{})['ok'])
        s.dispatch('add_interval',dict(start_s=0,end_s=1,goal=dict(kind='parameter',subject='right_elbow.x',target=2.,tolerance=.001)));s.dispatch('generate_motion',dict(active=[],refine_passes=0));self.assertFalse(s.dispatch('export_motion',{})['ok']);self.assertTrue(s.dispatch('export_motion',dict(allow_failed=True))['ok']);self.assertEqual(len(tool_manifest()),17)
    def test_commit(self):
        s=MotionSession(self.r);s.create_timeline(1,10);n='right_elbow.x';sol=s.solve_pose(.5,[dict(kind='parameter',subject=n,target=.8)],active=[n]);self.assertTrue(sol['feasible']);s.commit_solution([n]);self.assertAlmostEqual(s.timeline.sample(.5)[self.r.index[n]],.8,places=5)
    def test_smooth_and_retime(self):
        r=self.r;t=Timeline(r,1,10,'linear');n='right_elbow.x';t.set_keyframe(.5,{n:1.2});t.set_keyframe(1,{n:.5});m=generate(t,correct=False);s,a=smooth_candidate(t,m,[n],strength=1.);self.assertTrue(a['accepted']);self.assertLess(a['energy_after'],a['energy_before']);self.assertAlmostEqual(s.sample(.5)[r.index[n]],1.2)
        t2,m2,a2=retime(t,s,2);np.testing.assert_allclose(m2.q,s.q);self.assertAlmostEqual(t2.duration,2);self.assertTrue(a2['feasible']);v=validate(t,s)['derivative_metrics']['rad'];w=a2['derivative_metrics']['rad'];self.assertAlmostEqual(w['max_abs_velocity'],v['max_abs_velocity']/2);self.assertAlmostEqual(w['max_abs_acceleration'],v['max_abs_acceleration']/4)
    def test_hold_and_invalid_time(self):
        t=Timeline(self.r,1,10,'hold');t.set_keyframe(.5,{'right_elbow.x':1.});m=generate(t,correct=False);self.assertAlmostEqual(m.sample(.45)[self.r.index['right_elbow.x']],self.r.initial[self.r.index['right_elbow.x']]);self.assertAlmostEqual(m.sample(.5)[self.r.index['right_elbow.x']],1.)
        with self.assertRaises(ValueError):t.sample(-.1)

class MotionGameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (capture_path("master") / "manifest.json").is_file():
            raise unittest.SkipTest('master capture missing')
        cls.m=MasterCapture();cls.r=GameRig(cls.m)
    def test_affine_backend_and_gate(self):
        r=self.r;self.assertEqual(len(r.controls),20);self.assertEqual(len(r.channels),60);W,R=r.arrays(r.initial);self.assertLess(np.max(np.abs(W-r.frame['world'])),2e-6)
        for n,i in self.m.landmarks.items():np.testing.assert_allclose(r.pose(r.initial).positions[n],B@r.frame['world'][i,:3,3],atol=2e-6)
        with self.assertRaises(ValueError):GameRig(self.m,'master_baseline')
        self.assertFalse(r.metadata()['executable']);self.assertIsNone(r.pose(r.initial).com)
    def test_recorded_replay(self):
        r=self.r;after=self.m.frame('p0_fk_positive_chain');q=r.initial.copy();edits={}
        for k in r.controls:
            v=after['controls'][k]['parameters']['rot'];i=r.controls.index(k)*3
            if not np.allclose(q[i:i+3],v):edits[k]=v;q[i:i+3]=v
        pred=r.arrays(q)[0];expected=self.m.replay(r.frame,edits);np.testing.assert_allclose(pred,expected,atol=1e-9);err=np.linalg.norm(pred[:,:3,3]-after['world'][:,:3,3],axis=1);self.assertLess(max(err[list(self.m.landmarks.values())]),2e-6)
    def test_game_ik_and_proxy(self):
        r=self.r;q=r.initial.copy();q[r.index['fk:159:15.z']]+=15;goal=Goal('position','right_wrist',target=r.pose(q).positions['right_wrist'],tolerance=.002);names=[n for n in r.channels if n.startswith(('fk:159:15','fk:160:16'))];s=solve_pose(r,[goal],active=names);self.assertTrue(s['feasible']);self.assertGreater(len(r.pose(q).proxies),0)
        with self.assertRaises(ValueError):evaluate(r,q,[Goal('support',target=['left_foot','right_foot','pelvis'])])

if __name__=='__main__':unittest.main()
