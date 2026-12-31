"""Calibrated read-only scene coordinates and restricted affine FK replay.
No SI conversion, anatomy axes, live game writes or Final IK simulation.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from .game_raw import RawCapture, read_json, affine, UNIT
from .collision import Capsule
from .anatomy import flexion_angle
from .paths import capture_path


class Calibration:
    def __init__(self, directory=None):
        self.root = capture_path("calibration", directory)
        self.data = read_json(self.root, 'calibration.json')
        self.manifest = read_json(self.root, 'manifest.json')
        if self.data['schema'] != 'kkai.calibration.v1' or self.data['capture_session'] != self.manifest['capture_session']:
            raise ValueError('calibration session mismatch')
        self.B = np.asarray(self.data['basis_raw_to_kkai'], float)
        if self.B.shape != (3,3) or not np.allclose(self.B @ self.B.T, np.eye(3), atol=1e-10):
            raise ValueError('invalid basis')
        self.H = np.eye(4); self.H[:3,:3] = self.B
        self.frames = {}
        self.verified = {r['name']: r['bone_id'] for r in self.data['verified_landmarks']}
        self.operations = {r['result_snapshot']:r for r in self.data['operations']}
        self.fk_controllers = {r['bone_id']:r['target_id'] for r in self.data['controller_calibration'] if 'axis_mapping' in r and r['target_id'].startswith('fk:')}

    def frame(self, name):
        if name not in self.frames:
            self.frames[name] = RawCapture(self.root, name)
        return self.frames[name]

    def vector(self, raw):
        return self.B @ np.asarray(raw,float)

    def matrix(self, raw):
        return self.H @ affine(raw) @ self.H.T

    def rotation(self, raw_xyzw):
        return self.B @ Rotation.from_quat(raw_xyzw).as_matrix() @ self.B.T

    def position(self, snapshot, bone):
        return self.vector(self.frame(snapshot).position(bone))

    def capsule(self, snapshot, key):
        cap = self.frame(snapshot).dynamic_capsule(key)
        return Capsule(self.vector(cap.a), self.vector(cap.b), cap.radius)

    def relative(self, snapshot, subject, reference, frame='world'):
        """Scene basis or character-root orientation; latter is NOT pelvis anatomy."""
        r = self.frame(snapshot)
        d = self.position(snapshot,subject)-self.position(snapshot,reference)
        if frame == 'character_root':
            root = self.operations['root_translate_x']['affected_bone_id']
            d = (self.B @ r.rotation(root) @ self.B.T).T @ d
        elif frame != 'world':
            raise ValueError('unverified reference frame')
        return dict(snapshot=snapshot, subject=subject,reference=reference,frame=frame,delta=d.tolist(),distance=float(np.linalg.norm(d)),unit=UNIT,landmark_status={n:self.data['landmark_status'].get(n,'raw_id') for n in (subject,reference)})

    def fk_gate(self, snapshot, bone):
        r=self.frame(snapshot); k=r.bone_id(bone); ctl=r.controllers[self.fk_controllers[k]]; m=r.frame['kinematic_modes']
        return bool(m['studio_enable_fk'] and m['studio_fk_groups_raw'][3] and m['fk_component_enabled'] and ctl['enabled'] and not m['final_ik_component_enabled'])

    def replay_fk(self, baseline, bone, degrees):
        """Predict hierarchy with captured local affine TRS; only verified axes/order.
        Absolute controller rotation (not anatomical delta), frozen other locals.
        Does not model procedural updates, dynamics or simultaneous IK.
        """
        r=self.frame(baseline); k=r.bone_id(bone)
        if not self.fk_gate(baseline,k): raise ValueError('FK gate not satisfied')
        q=np.asarray(degrees,float)
        if q.shape!=(3,) or not np.isfinite(q).all(): raise ValueError('expected finite Euler triplet')
        if np.count_nonzero(q)>1 and not (k==self.verified['right_elbow'] and q[2]==0):
            raise ValueError('multi-axis order not calibrated for this target')
        R=Rotation.from_euler('xyz',q,degrees=True).as_matrix() # single axis or measured X then Y
        local={i:affine(p['local_matrix']).copy() for i,p in r.poses.items()}
        local[k][:3,:3]=R @ np.diag(r.poses[k]['local_scale'])
        world={}
        def resolve(i):
            if i not in world:
                parent=r.bones[i]['parent_id']; world[i]=local[i] if parent is None else resolve(parent) @ local[i]
            return world[i]
        for i in local: resolve(i)
        return world

    def fk_replay_result(self, name):
        op=self.operations[name]; base=op['baseline_snapshot']; k=op['affected_bone_id']; r=self.frame(name)
        w=self.replay_fk(base,k,op['after_input'])
        measured=Rotation.from_quat(r.poses[k]['local_rotation_xyzw'])
        predicted=Rotation.from_euler('xyz',op['after_input'],degrees=True)
        errs={n:float(np.linalg.norm(w[i][:3,3]-r.position(i))) for n,i in self.verified.items()}
        return dict(snapshot=name, baseline=base, local_rotation_error_deg=float((predicted.inv()*measured).magnitude()*180/np.pi),landmark_position_errors=errs,maximum_node_position_error=float(max(np.linalg.norm(t[:3,3]-r.position(i)) for i,t in w.items())),unit=UNIT)

    def ik_feedback(self, name):
        op=self.operations[name]; r=self.frame(name); base=self.frame(op['baseline_snapshot']); ctl='ik:135:6'; k=self.verified['right_wrist']
        t=np.asarray(r.controllers[ctl]['target_world_position']); t0=np.asarray(base.controllers[ctl]['target_world_position']); p=r.position(k); p0=base.position(k)
        return dict(snapshot=name, target_delta=self.vector(t-t0).tolist(), wrist_delta=self.vector(p-p0).tolist(), target=self.vector(t).tolist(),wrist=self.vector(p).tolist(),error=self.vector(t-p).tolist(),error_norm=float(np.linalg.norm(t-p)),unit=UNIT)

    def validate(self):
        """Independently recompute numerical evidence from captured frames."""
        base=self.frame('baseline'); repeat=self.frame('baseline_repeat'); final=self.frame('final_restored'); root=self.operations['root_translate_x']['affected_bone_id']
        ids=set(base.bones); cs=set(base.colliders); ctl=set(base.controllers)
        for row in self.manifest['frames']:
            r=self.frame(row['snapshot_id'])
            if set(r.bones)!=ids or set(r.colliders)!=cs or set(r.controllers)!=ctl: raise ValueError('frame coverage changed')
        translation=[]; rotation=[]
        for i,axis in enumerate('xyz'):
            n='root_translate_'+axis; r=self.frame(n); delta=r.position(root)-base.position(root); expected=np.eye(3)[i]*.1
            translation.append(dict(snapshot=n,delta=self.vector(delta).tolist(),error=float(np.linalg.norm(delta-expected))))
            n='root_rotate_'+axis; r=self.frame(n); expect=Rotation.from_rotvec(np.eye(3)[i]*np.deg2rad(15)); actual=Rotation.from_matrix(r.rotation(root)@base.rotation(root).T)
            rotation.append(dict(snapshot=n,error_deg=float((expect.inv()*actual).magnitude()*180/np.pi)))
        fk=[self.fk_replay_result(n) for n in self.operations if n.startswith('fk_right_') and n!='fk_right_arm_enabled']
        ik=[self.ik_feedback('ik_right_wrist_'+a) for a in 'xyz']
        off=self.frame('fk_off_right_elbow_z_pos'); k=self.verified['right_elbow']; off_angle=float(Rotation.from_matrix(base.rotation(k).T@off.rotation(k)).magnitude()*180/np.pi)
        restoration=dict(maximum_landmark_displacement=float(max(np.linalg.norm(final.position(n)-base.position(n)) for n in base.landmarks)),maximum_node_displacement=float(max(np.linalg.norm(final.position(i)-base.position(i)) for i in ids)),controller_inputs_restored=all(final.controllers[i]['parameters']==base.controllers[i]['parameters'] and final.controllers[i]['enabled']==base.controllers[i]['enabled'] for i in ctl),modes_restored=final.frame['kinematic_modes']==base.frame['kinematic_modes'])
        return dict(session=self.data['capture_session'],frames=len(self.frames),nodes=len(ids),colliders=len(cs),controllers=len(ctl),unit=UNIT,metres_per_unit=self.data['metres_per_unit'],basis=self.B.tolist(),basis_det=float(np.linalg.det(self.B)),repeat_maximum_displacement=float(max(np.linalg.norm(repeat.position(i)-base.position(i)) for i in ids)),root_translation=translation,root_rotation=rotation,fk=fk,fk_off_world_rotation_delta_deg=off_angle,ik=ik,restoration=restoration,unresolved=self.data['unresolved'])
