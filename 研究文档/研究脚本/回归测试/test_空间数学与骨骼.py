"""Regression and unit tests for the deterministic core; run with unittest."""
import unittest
import numpy as np
from scipy.spatial.transform import Rotation
import sys
from pathlib import Path

library = str(Path(__file__).resolve().parents[1] / "算法库")
if library not in sys.path:
    sys.path.insert(0, library)

from kkai.transforms import transform, inverse, point
from kkai.skeleton import Bone, Skeleton, upper_body_model
from kkai.fk import forward, position_task, position_jacobian, finite_difference
from kkai.ik import solve_elbow, reconstruct_rotations, solve_position, nullspace_projector
from kkai.constraints import solve_bounded, center_of_mass, support_margin
from kkai.collision import Capsule, gap, segment_distance
from kkai.anatomy import flexion_angle, relative_anatomical_rotation
from kkai.semantics import relative_position, anatomical_direction, axis_label, gap_label
from kkai.rotations import rotation_angle


class CoreTests(unittest.TestCase):
    def test_transforms(self):
        R=Rotation.from_euler('xyz',[.2,.3,.4]).as_matrix()
        T=transform(R,[1,2,3]); p=np.array([.18,.25,.45])
        np.testing.assert_allclose(point(inverse(T),point(T,p)),p,atol=1e-12)
        self.assertAlmostEqual(rotation_angle(R,R),0)

    def test_fk_rest_and_branches(self):
        m=upper_body_model(); q=np.zeros(7)
        base=forward(m,q); q[1]=-np.pi/2
        state=forward(m,q)
        np.testing.assert_allclose(state.positions[4],[.68,0,.45],atol=1e-12)
        np.testing.assert_allclose(state.world[5:],base.world[5:],atol=1e-12)
        for i,b in enumerate(m.bones[1:],1):
            np.testing.assert_allclose(state.world[b.parent]@state.local[i],state.world[i],atol=1e-12)
            self.assertAlmostEqual(np.linalg.norm(state.positions[i]-state.positions[b.parent]),np.linalg.norm(b.rest[:3,3]))

    def test_jacobian_and_nullspace(self):
        m=upper_body_model(); names=['right_wrist','left_wrist']; q=np.deg2rad([18,-35,10,65,25,20,50])
        T=transform(Rotation.from_euler('xyz',[.2,.3,.4]).as_matrix(),[1,2,3])
        for root in [None,T]:
            J=position_jacobian(m,forward(m,q,root),names)
            Jn=finite_difference(lambda v:position_task(m,v,names,root),q)
            np.testing.assert_allclose(J,Jn,atol=1e-8,rtol=0)
            self.assertEqual(np.linalg.matrix_rank(J),6)
            self.assertLess(np.linalg.norm(J@nullspace_projector(J)),1e-10)
            np.testing.assert_equal(J[:3,4:],0)

    def test_nonidentity_rest(self):
        R=Rotation.from_euler('y',.4).as_matrix()
        m=Skeleton([Bone('root',-1,np.eye(4)),Bone('joint',0,transform(R,[.1,0,0]),([1,0,0],[0,0,1])),Bone('tip',1,transform(translation=[0,.3,0]))])
        q=np.array([.2,-.4]); s=forward(m,q)
        expected=R@Rotation.from_euler('x',q[0]).as_matrix()@Rotation.from_euler('z',q[1]).as_matrix()
        np.testing.assert_allclose(s.world[1,:3,:3],expected,atol=1e-12)
        np.testing.assert_allclose(position_jacobian(m,s,['tip']),finite_difference(lambda v:position_task(m,v,['tip']),q),atol=1e-8,rtol=0)

    def test_analytic_ik(self):
        s=np.zeros(3); h=np.array([.4,0,0])
        status,e=solve_elbow(s,h,.25,.25,[0,1,0]); self.assertEqual(status,'circle')
        np.testing.assert_allclose(e,[.2,.15,0],atol=1e-12)
        R,Q,a=reconstruct_rotations(s,e,h)
        np.testing.assert_allclose(s+R@[0,.25,0]+R@Q@[0,.25,0],h,atol=1e-12)
        self.assertAlmostEqual(np.rad2deg(a),73.739795,places=6)
        self.assertEqual(solve_elbow(s,[.6,0,0],.25,.25,[0,1,0])[0],'outside')
        self.assertEqual(solve_elbow(s,[.05,0,0],.3,.2,[0,1,0])[0],'inside')
        self.assertEqual(solve_elbow(s,s,.25,.25,[0,1,0])[0],'sphere')
        self.assertEqual(solve_elbow(s,h,.25,.25,[1,0,0])[0],'pole_undefined')
        self.assertEqual(solve_elbow(s,[.5,0,0],.25,.25,[0,1,0])[0],'extended')
        self.assertEqual(solve_elbow(s,[.1,0,0],.3,.2,[0,1,0])[0],'folded')

    def test_numerical_ik(self):
        m=upper_body_model(); names=['right_wrist','left_wrist']
        task=lambda q:position_task(m,q,names)
        jac=lambda q:position_jacobian(m,forward(m,q),names)
        q0=np.deg2rad([0,-20,15,35,20,-10,30]); target=task(np.deg2rad([18,-35,10,65,25,20,50]))
        for method in ['transpose','pinv','dls']:
            r=solve_position(task,jac,q0,target,method)
            self.assertEqual(r.status,'converged'); self.assertLessEqual(r.errors[-1],1e-6)
        q0=np.zeros(7); target=task(q0); target[[1,4]]-=.1
        for method in ['transpose','pinv','dls']:
            r=solve_position(task,jac,q0,target,method)
            self.assertEqual(r.status,'stationary'); self.assertAlmostEqual(r.errors[-1],np.sqrt(.02))

    def test_bounded_ik(self):
        X,_,Z=np.eye(3)
        m=Skeleton([Bone('root',-1,np.eye(4)),Bone('shoulder',0,transform(translation=[.18,0,.45]),(Z,X)),Bone('elbow',1,transform(translation=[0,.25,0]),(X,)),Bone('wrist',2,transform(translation=[0,.25,0]))])
        task=lambda q:position_task(m,q,['wrist'])
        a=2*np.arccos(.1/.5); target=task(np.array([np.deg2rad(20),-a/2,a]))
        r,e,ok=solve_bounded(task,np.deg2rad([10,10,20]),target,np.deg2rad([-90,-90,0]),np.deg2rad([90,90,140]))
        self.assertTrue(r.success); self.assertFalse(ok)
        self.assertAlmostEqual(e,.5*np.cos(np.deg2rad(70))-.1,places=7)

    def test_collision(self):
        torso=Capsule([0,0,.05],[0,0,.45],.13)
        for y,expected,label in [(.205,.03,'separated'),(.175,0,'tangent'),(.155,-.02,'overlap')]:
            hand=Capsule([0,y,.3],[0,y,.3],.045)
            g=gap(torso,hand); self.assertAlmostEqual(g,expected); self.assertEqual(gap_label(g),label)
        self.assertAlmostEqual(segment_distance([0,0,0],[1,0,0],[.5,-1,0],[.5,1,0]),0)
        self.assertAlmostEqual(segment_distance([0,0,0],[1,0,0],[0,1,0],[1,1,0]),1)
        self.assertAlmostEqual(segment_distance([0,0,0],[0,0,0],[1,0,0],[1,0,0]),1)

    def test_support(self):
        pts=np.array([[0,0,.45],[0,.36,.95],[0,.36,1.35]])
        c=center_of_mass(pts,[20,30,10]); np.testing.assert_allclose(c,[0,.24,.85])
        hull=[[-.18,-.10],[.18,-.10],[.18,.18],[-.18,.18]]
        self.assertAlmostEqual(support_margin(hull,c[:2]),-.06)
        self.assertAlmostEqual(support_margin(hull,[0,0]),.1)

    def test_semantics(self):
        m=upper_body_model(); q=np.deg2rad([0,-30,0,60,0,0,0]); s=forward(m,q)
        T=transform(Rotation.from_euler('x',np.pi).as_matrix(),[1,2,3]); b=forward(m,q,T)
        d=relative_position(s.positions[4],s.positions[2],s.world[0]); d2=relative_position(b.positions[4],b.positions[2],b.world[0])
        np.testing.assert_allclose(d,d2,atol=1e-12)
        self.assertEqual(axis_label(d[2],'above','below'),'above')
        self.assertEqual(axis_label((b.positions[4]-b.positions[2])[2],'above','below'),'below')
        self.assertAlmostEqual(flexion_angle(*s.positions[2:5]),np.pi/3)
        n=anatomical_direction(s.world[4],np.eye(3),[0,0,1],s.world[0])
        n2=anatomical_direction(b.world[4],np.eye(3),[0,0,1],b.world[0])
        np.testing.assert_allclose(n,n2,atol=1e-12)
        np.testing.assert_allclose(relative_anatomical_rotation(s.world[2,:3,:3],s.world[3,:3,:3],np.eye(3),np.eye(3)),Rotation.from_euler('x',np.pi/3).as_matrix(),atol=1e-12)


if __name__=='__main__':
    unittest.main(verbosity=2)
