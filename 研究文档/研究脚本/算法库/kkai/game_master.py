"""Master capture: measured affine states, offline replay and integrity checks (no live writes)."""
import hashlib
import json
from pathlib import Path
from collections import Counter
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares
from .game_raw import read_json
from .game_control import B, unity_euler
from .paths import capture_path


def jsonl(path):
    return [json.loads(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines() if s.strip()]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class MasterCapture:
    def __init__(self, root=None):
        self.root = capture_path("master", root)
        self.manifest = read_json(self.root, 'manifest.json')
        if self.manifest['schema']!='kkai.master_capture.v1': raise ValueError('wrong schema')
        self.session=self.manifest['session']; self.directory=self.root/'sessions'/self.session
        m=read_json(self.directory,'manifest.json')
        if m['capture_session']!=self.session: raise ValueError('session mismatch')
        self.refs={x['snapshot_id']:x['file'] for x in m['frames']}
        if len(self.refs)!=len(m['frames']): raise ValueError('duplicate frames')
        sk=read_json(self.directory,m['skeleton_file']); self.bones=sk['bones']; self.ids=[x['id'] for x in self.bones]; self.index={k:i for i,k in enumerate(self.ids)}
        self.parents=np.array([-1 if x['parent_id'] is None else self.index[x['parent_id']] for x in self.bones]); self.order=[]
        remaining=set(range(len(self.ids)))
        while remaining:
            ready=sorted(i for i in remaining if self.parents[i] not in remaining)
            if not ready: raise ValueError('cyclic tree')
            self.order+=ready; remaining.difference_update(ready)
        self.landmarks={k:self.index[v['bone_id']] for k,v in sk['semantic_landmarks'].items() if v['bone_id'] is not None}
        self.registry={x['id']:x for x in read_json(self.directory,'controller_mapping.json')['controllers']}
        self.collider_ids={x['id'] for x in read_json(self.directory,m['colliders_file'])['colliders']}
        self.operations=read_json(self.directory,'operations.json')['operations']; self.samples=jsonl(self.root/'dataset/samples.jsonl'); self.pairs=jsonl(self.root/'dataset/pose_pairs.jsonl')
        self.fk_indices=sorted({self.index[x['bone_id']] for k,x in self.registry.items() if k.startswith('fk:') and x['bone_id'] is not None})
        self.verified=set(read_json(self.directory,'calibration.json')['verified_fk_control_paths'])

    def verify_hashes(self):
        for x in self.manifest['files']:
            p=self.root/x['path']
            if p.stat().st_size!=x['bytes'] or sha(p)!=x['sha256']: raise ValueError('integrity error '+x['path'])
        return len(self.manifest['files'])

    def frame(self, name):
        f=read_json(self.directory,self.refs[name]); rows={x['id']:x for x in f['bones']}
        if f['snapshot_id']!=name or f['character_id']!=self.manifest['anonymous_character'] or set(rows)!=set(self.ids): raise ValueError('frame identity/coverage')
        if {x['id'] for x in f['controllers']}!=set(self.registry) or {x['id'] for x in f['colliders']}!=self.collider_ids: raise ValueError('controller/collider coverage')
        rows=[rows[k] for k in self.ids]; local=np.array([x['local_matrix'] for x in rows]); world=np.array([x['world_matrix'] for x in rows]); quat=np.array([x['world_rotation_xyzw'] for x in rows]); scale=np.array([x['local_scale'] for x in rows]); localq=np.array([x['local_rotation_xyzw'] for x in rows]); pos=np.array([x['world_position'] for x in rows]); expected=local.copy(); mask=self.parents>=0; expected[mask]=world[self.parents[mask]]@local[mask]
        if not np.allclose(world,expected,atol=5e-4,rtol=5e-4) or not np.allclose(world[:,:3,3],pos,atol=5e-4,rtol=5e-4): raise ValueError('affine composition')
        if not np.isfinite(quat).all() or not np.isfinite(localq).all() or np.max(np.abs(np.linalg.norm(np.vstack((quat,localq)),axis=1)-1))>.002: raise ValueError('quaternion')
        return dict(name=name,frame_index=f['frame_index'],local=local,world=world,quat=quat,localq=localq,scale=scale,root=f['root_guide'],modes=f['kinematic_modes'],controls={c['id']:c for c in f['controllers']},composition_error=float(np.max(np.abs(world-expected))))

    def replay(self,frame,edits):
        local=frame['local'].copy(); m=frame['modes']
        if not (m['studio_enable_fk'] and m['fk_component_enabled'] and not m['studio_enable_ik'] and not m['final_ik_component_enabled']): raise ValueError('FK-only gate closed')
        for cid,q in edits.items():
            c=frame['controls'][cid]; bone=c['bone_id']; q=np.asarray(q,float)
            if not (cid.startswith('fk:') and bone in self.verified and c['enabled'] and c['guide_object_active_self'] and c['parameters']['rotation_control_enabled']): raise ValueError('unverified or disabled FK controller')
            if q.shape!=(3,) or not np.isfinite(q).all(): raise ValueError('invalid rotation')
            i=self.index[bone]; local[i,:3,:3]=unity_euler(q).as_matrix()@np.diag(frame['scale'][i])
        world=np.empty_like(local)
        for i in self.order: world[i]=local[i] if self.parents[i]<0 else world[self.parents[i]]@local[i]
        return world

    def compare_fk(self,op):
        if not op['target_success']: return dict(id=op['operation_id'],status='observed_failure',reason=op['reason'])
        before=self.frame(op['before_snapshot']); after=self.frame(op['result_snapshot']); edits={}
        for c in op['commands']:
            if c['status']!='written': raise ValueError('unexpected command status')
            old=before['controls'][c['controller_id']]
            if old['bone_id']!=c['stable_path'] or not np.allclose(old['parameters']['rot'],c['expected_before'],atol=1e-5,rtol=0): raise ValueError('stale command')
            edits[c['controller_id']]=c['requested_raw_value']
        try: pred=self.replay(before,edits)
        except ValueError as e: return dict(id=op['operation_id'],status='unsupported_gate',reason=str(e))
        d=np.linalg.norm(pred[:,:3,3]-after['world'][:,:3,3],axis=1); angle=[]
        for cid,q in edits.items():
            i=self.index[before['controls'][cid]['bone_id']]; angle.append(float(np.degrees((unity_euler(q).inv()*Rotation.from_quat(after['localq'][i])).magnitude())))
        return dict(id=op['operation_id'],status='replayed',max_landmark_u=float(max(d[list(self.landmarks.values())])),max_all_u=float(max(d)),max_rotation_deg=max(angle,default=0.))

    def compact(self,f):
        # Root-guide rotation-only frame, not pelvis anatomy; world basis is phase-two calibrated B.
        root=f['root']['target']; R=B@Rotation.from_quat(root['world_rotation_xyzw']).as_matrix()@B.T
        bones={n:{'position_u':(B@f['world'][i,:3,3]).tolist(),'rotation_xyzw':Rotation.from_matrix(B@Rotation.from_quat(f['quat'][i]).as_matrix()@B.T).as_quat().tolist()} for n,i in self.landmarks.items()}
        # Same rounding convention as collection; local-state duplicate groups cannot cross splits.
        rounded=np.round(f['local'][self.fk_indices],5); rounded[rounded==0]=0; localkey=hashlib.sha256(rounded.astype('<f8').tobytes()).hexdigest()
        return dict(bones=bones,root_rotation_matrix=R.tolist(),root_position_u=(B@np.array(root['world_position'])).tolist(),local_key=localkey,frame_index=f['frame_index'])

    def offline_candidate(self):
        # A deliberately new solve against a recorded same-session positive-control target.
        before=self.frame('p0_fk_positive_chain_before'); after=self.frame('p0_fk_positive_chain')
        names=['right_shoulder','right_elbow']; ids=[self.ids[self.landmarks[n]] for n in names]
        cids=[next(k for k,c in before['controls'].items() if k.startswith('fk:') and c['bone_id']==b) for b in ids]
        wrist=self.landmarks['right_wrist']; goal=after['world'][wrist,:3,3]; initial=np.array([before['controls'][k]['parameters']['rot'] for k in cids]).ravel()
        def edits(q): return dict(zip(cids,q.reshape(-1,3)))
        def residual(q): return self.replay(before,edits(q))[wrist,:3,3]-goal
        fit=least_squares(residual,initial,bounds=(initial-30,initial+30),gtol=1e-12,ftol=1e-12,xtol=1e-12)
        return dict(schema='kkai.offline_control_plan.v1',session=self.session,snapshot=before['name'],frame_index=before['frame_index'],snapshot_sha256=sha(self.directory/self.refs[before['name']]),executable=False,goal_raw_unity_u=goal.tolist(),predicted_residual_u=float(np.linalg.norm(fit.fun)),trial_envelope_delta_deg=30,commands=[dict(controller_id=k,bone_id=before['controls'][k]['bone_id'],field='ChangeAmount.rot',expected_before=before['controls'][k]['parameters']['rot'],value=v.tolist()) for k,v in edits(fit.x).items()])

    def audit(self):
        hashes=self.verify_hashes(); errors=[]; compact={}; byframe={s['final_snapshot']:s for s in self.samples}; known=set(self.refs)
        for op in self.operations:
            if op['capture_session']!=self.session or any(op.get(k) is not None and op[k] not in known for k in ('before_snapshot','result_snapshot','restore_snapshot')): raise ValueError('operation references')
        for name in self.refs:
            f=self.frame(name); errors.append(f['composition_error'])
            if name in byframe:
                s=byframe[name]
                if s['capture_session']!=self.session or s['status']!='observed': raise ValueError('unexpected sample status')
                compact[s['sample_id']]=self.compact(f)
        ops={x['operation_id']:x for x in self.operations}; sample_by_id={x['sample_id']:x for x in self.samples}
        for s in self.samples:
            if ops[s['operation_id']]['result_snapshot']!=s['final_snapshot']: raise ValueError('sample operation mismatch')
        for p in self.pairs:
            if p['capture_session']!=self.session or any(sample_by_id[p[k]]['pose_family_id']!=p['pose_family_id'] for k in ('before_sample_id','after_sample_id')): raise ValueError('pair references')
        fk=[self.compare_fk(x) for x in self.operations if x['priority']=='P0' and x['mode']=='FK']; ik=[x for x in self.operations if x['priority']=='P0' and x['mode']=='IK']
        result=dict(hashes=hashes,frames=len(errors),max_affine_component_error=max(errors),nodes=len(self.ids),controllers=len(self.registry),colliders=len(self.collider_ids),verified_fk_paths=len(self.verified),samples=len(compact),pairs=len(self.pairs),fk=fk,ik={k:sum(bool(x[k]) for x in ik) for k in ('input_success','target_success','effector_success','restore_success')},ik_trials=len(ik),candidate=self.offline_candidate())
        return result,compact
