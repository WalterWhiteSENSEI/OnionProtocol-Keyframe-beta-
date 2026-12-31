"""Phase-three measured Koikatu control model, offline only. No live writes."""
from itertools import permutations
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares
from .game_raw import RawCapture, read_json, affine, UNIT
from .paths import capture_path

B = np.eye(3)[[0,2,1]]  # established in phase two; not inferred from phase-three null field


def vec(v):
    v = np.asarray(v, float)
    if v.shape != (3,) or not np.isfinite(v).all():
        raise ValueError('finite three-vector required')
    return v


def unity_euler(degrees):
    return Rotation.from_euler('zxy', vec(degrees)[[2,0,1]], degrees=True)


def angle_error(a,b):
    return float(np.degrees((a.inv()*b).magnitude()))


def norm(v):
    return float(np.linalg.norm(v))


class GameControl:
    def __init__(self, directory=None):
        self.root = capture_path("control", directory)
        self.manifest = read_json(self.root,'manifest.json')
        self.data = read_json(self.root,'calibration.json')
        mapping = read_json(self.root,'controller_mapping.json')
        self.session = self.manifest['capture_session']
        if (self.data['capture_session'] != self.session or mapping['capture_session'] != self.session
                or self.data['measured_fk_fixed_axis_order'] != 'ZXY'):
            raise ValueError('unsupported calibration session or FK order')
        self.mapping = {(e['mode'],e['semantic']):e for e in mapping['entries']}
        self.by_guide = {(e['mode'],e['controller_guide_key']):e for e in mapping['entries']}
        self.frames = {}
        self.landmarks = self.data['anatomical_axes']['landmark_bone_ids']
        self.operations = self.data['operations']
        sample = self.data['anatomical_axes']['samples'][0]
        self.body_offset = np.asarray(sample['axes_pelvis_rotation_frame_right_up_forward']).T

    def frame(self,name):
        if name not in self.frames:
            self.frames[name] = RawCapture(self.root,name)
        return self.frames[name]

    def entry(self,mode,semantic):
        e = self.mapping[mode,semantic]
        if e['status'] != 'verified': raise ValueError('controller not response-verified')
        return e

    def gate(self,name,e):
        r = self.frame(name); c = r.controllers[e['controller_id']]; m = r.frame['kinematic_modes']
        if c['bone_id'] != e['actual_bone_id'] or not c['guide_object_active_self']: return False
        if e['mode']=='FK':
            return bool(m['studio_enable_fk'] and m['fk_component_enabled'] and not m['final_ik_component_enabled'] and c['enabled'] and c['parameters']['rotation_control_enabled'])
        return bool(m['studio_enable_ik'] and m['ik_component_enabled'] and m['final_ik_component_enabled'] and not m['studio_enable_fk'] and c['parameters']['position_control_enabled'])

    def _local_world(self,name,edits):
        r=self.frame(name)
        local={k:affine(v['local_matrix']).copy() for k,v in r.poses.items()}
        for bone,q in edits.items():
            local[bone][:3,:3] = unity_euler(q).as_matrix() @ np.diag(r.poses[bone]['local_scale'])
        world={}
        def resolve(k):
            if k not in world:
                parent=r.bones[k]['parent_id']; world[k]=local[k] if parent is None else resolve(parent)@local[k]
            return world[k]
        for k in local: resolve(k)
        return world

    def fk_replay(self,name,edits):
        changes={}
        for semantic,q in edits.items():
            e=self.entry('FK',semantic)
            if not self.gate(name,e): raise ValueError('FK gate not satisfied: '+semantic)
            changes[e['actual_bone_id']]=vec(q)
        return self._local_world(name,changes)

    def fk_plan(self,name,edits):
        """Offline candidate only; stale session/frame IDs must not be reused in a live scene."""
        self.fk_replay(name,edits)
        r=self.frame(name)
        commands=[]
        for s,q in edits.items():
            e=self.entry('FK',s); c=r.controllers[e['controller_id']]
            commands.append(dict(semantic=s,controller_id=c['id'],bone_id=e['actual_bone_id'],field='ChangeAmount.rot',expected_before=c['parameters']['rot'],value=vec(q).tolist(),unit='raw absolute degrees ZXY'))
        return dict(schema='kkai.offline_control_plan.v1',session=self.session,snapshot=name,frame_index=r.frame['frame_index'],executable=False,commands=commands)

    def body_frame(self,name):
        """Calibrated rotation-only pelvis-carried body frame (not per-joint anatomy)."""
        r=self.frame(name); p=self.landmarks['pelvis']; raw=r.rotation(p)@self.body_offset
        return B@raw@B.T, B@r.position(p)

    def relative(self,name,subject,reference,frame='body'):
        r=self.frame(name); d=B@(r.position(self.landmarks[subject])-r.position(self.landmarks[reference]))
        if frame=='body': d=self.body_frame(name)[0].T@d
        elif frame!='world': raise ValueError('unknown frame')
        return dict(subject=subject,reference=reference,frame=frame,value=d.tolist(),unit=UNIT,distance=norm(d),scope='pelvis-carried calibrated body frame; landmark correspondences from capture')

    def ik_input(self,guide,desired_kkai):
        if not guide['position_enabled'] or not guide['has_change_amount']:
            raise ValueError('position control unavailable')
        if guide['nonconnect'] and guide['explicit_parent'] is not None:
            raise ValueError('explicit-parent nonconnect branch not live-tested')
        parent=guide['target_parent']; T=np.eye(4) if parent is None else affine(parent['world_matrix'])
        return np.linalg.solve(T[:3,:3], B.T@vec(desired_kkai)-T[:3,3])

    def ik_plan_from_observation(self,operation,desired_kkai):
        """Use operation's actual pre-write guide, not an earlier baseline pose."""
        if operation['kind']!='IK': raise ValueError('expected IK observation')
        e=self.by_guide['IK',operation['target_id']]
        if e['status']!='verified' or not self.gate(operation['baseline_snapshot'],e): raise ValueError('IK gate not satisfied')
        g=operation['before_guide']; raw=self.ik_input(g,desired_kkai)
        return dict(schema='kkai.offline_control_plan.v1',session=self.session,observation=operation['result_snapshot'],executable=False,commands=[dict(semantic=e['semantic'],controller_id=e['controller_id'],bone_id=e['actual_bone_id'],field='ChangeAmount.pos',expected_before=g['position_raw'],value=raw.tolist(),desired_world_kkai=vec(desired_kkai).tolist(),unit=UNIT)])

    def solve_wrist_fk(self,name,side,target,span_degrees=30):
        """Research candidate: bounded numerical search near current raw inputs, not anatomical bounds."""
        names=[side+'_shoulder',side+'_elbow']; r=self.frame(name)
        entries=[self.entry('FK',s) for s in names]
        if not all(self.gate(name,e) for e in entries): raise ValueError('FK gate not satisfied')
        q0=np.array([r.controllers[e['controller_id']]['parameters']['rot'] for e in entries]).ravel()
        if not 0 < span_degrees <= 45: raise ValueError('research search span must be in (0,45] degrees')
        wrist=self.landmarks[side+'_wrist']; target=vec(target)
        # Only the ancestors of the queried wrist are needed during optimization.
        chain=[]; k=wrist
        while k is not None:
            chain.append(k); k=r.bones[k]['parent_id']
        chain.reverse(); locals_={k:affine(r.poses[k]['local_matrix']) for k in chain}
        ids=[e['actual_bone_id'] for e in entries]
        def residual(q):
            changes=dict(zip(ids,q.reshape(2,3))); T=np.eye(4)
            for k in chain:
                L=locals_[k]
                if k in changes:
                    L=L.copy(); L[:3,:3]=unity_euler(changes[k]).as_matrix()@np.diag(r.poses[k]['local_scale'])
                T=T@L
            return B@T[:3,3]-target
        sol=least_squares(residual,q0,bounds=(q0-span_degrees,q0+span_degrees),max_nfev=250,gtol=1e-12,ftol=1e-12,xtol=1e-12)
        edits=dict(zip(names,sol.x.reshape(2,3))); error=norm(residual(sol.x))
        return dict(plan=self.fk_plan(name,edits),predicted_position_error=error,position_met=error<=1e-5,optimizer_success=bool(sol.success),nfev=sol.nfev,unit=UNIT,scope='offline local search; no anatomical, collision or live feasibility guarantee')

    def audit(self):
        b=self.frame('baseline'); coverage=(set(b.bones),set(b.colliders),set(b.controllers))
        for e in self.manifest['frames']:
            r=self.frame(e['snapshot_id'])
            if (set(r.bones),set(r.colliders),set(r.controllers))!=coverage: raise ValueError('frame coverage differs')
        fk=[]; ik=[]
        for o in self.operations:
            n=o['result_snapshot']; base=o['baseline_snapshot']; r=self.frame(n)
            if o['kind'].startswith('FK'):
                ids=o['target_ids'] if 'target_ids' in o else [o['target_id']]; qs=o['after'] if 'target_ids' in o else [o['after']]
                edits={self.by_guide['FK',i]['semantic']:q for i,q in zip(ids,qs)}; w=self.fk_replay(base,edits)
                errs={s:norm(w[k][:3,3]-r.position(k)) for s,k in self.landmarks.items()}
                angles={s:angle_error(unity_euler(q),Rotation.from_quat(r.poses[self.entry('FK',s)['actual_bone_id']]['local_rotation_xyzw'])) for s,q in edits.items()}
                fk.append(dict(snapshot=n,baseline=base,edits=edits,rotation_errors_deg=angles,landmark_errors=errs,max_node_error=max(norm(t[:3,3]-r.position(k)) for k,t in w.items())))
            else:
                g=o['before_guide']; desired=np.asarray(g['target']['world_position'])+vec(o['requested_world_offset']); plan=self.ik_plan_from_observation(o,B@desired)
                raw=vec(o['after']); T=affine(o['after_guide']['effective_input_parent']['world_matrix']); pred=T[:3,:3]@raw+T[:3,3]; target=vec(o['after_solver']['world_position']); p=vec(o['after_effector_bone']['world_position']); pre=vec(o['before_effector_bone']['world_position']); pretarget=vec(o['before_solver']['world_position']); restored=vec(o['restored_guide']['target']['world_position'])
                e=self.by_guide['IK',o['target_id']]
                ik.append(dict(snapshot=n,semantic=e['semantic'],input_error=norm(vec(plan['commands'][0]['value'])-raw),target_prediction_error=norm(pred-target),snapshot_effector_error=norm(p-r.position(e['actual_bone_id'])),pre_error=norm(pretarget-pre),effector_error=norm(target-p),restored_guide_error=norm(restored-vec(g['target']['world_position'])),wait_frames=o['wait_frames']))
        # Independent order comparison on observed three-axis controls.
        order={}
        for axes in permutations('xyz'):
            order[''.join(axes)]=max(angle_error(Rotation.from_euler(''.join(axes),[o['after']['xyz'.index(a)] for a in axes],degrees=True),Rotation.from_quat(o['after_target']['local_rotation_xyzw'])) for o in self.operations[:3])
        axes=[]
        for s in self.data['anatomical_axes']['samples']:
            R,p=self.body_frame(s['snapshot']); measured=B@affine(s['body_to_world_rigid'])[:3,:3]@B.T
            axes.append(dict(snapshot=s['snapshot'],angle_error_deg=angle_error(Rotation.from_matrix(R),Rotation.from_matrix(measured)),origin_error=norm(p-B@vec(s['origin_world']))))
        final=self.frame('final_restored'); restoration=dict(controller_inputs_restored=all(b.controllers[k]['parameters']==final.controllers[k]['parameters'] and b.controllers[k]['enabled']==final.controllers[k]['enabled'] for k in b.controllers),modes_restored=b.frame['kinematic_modes']==final.frame['kinematic_modes'],max_landmark_error=max(norm(final.position(k)-b.position(k)) for k in self.landmarks.values()),max_node_error=max(norm(final.position(k)-b.position(k)) for k in b.bones))
        return dict(session=self.session,frames=len(self.frames),nodes=len(coverage[0]),colliders=len(coverage[1]),controllers=len(coverage[2]),verified=sum(e['status']=='verified' for e in self.mapping.values()),tentative=sum(e['status']=='tentative' for e in self.mapping.values()),unit=UNIT,order_errors_deg=order,fk=fk,ik=ik,body_frame=axes,restoration=restoration,unresolved=self.data['unresolved'])
