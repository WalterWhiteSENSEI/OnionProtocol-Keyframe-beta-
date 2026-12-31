"""Offline model of Timeline 1.5.6 full Guide rotation with linear key curves.
No Unity access, registration, playback or live-execution authority.
"""
import numpy as np
from scipy.spatial.transform import Rotation, Slerp


def guide_rotation(xyz):
    return Rotation.from_euler('zxy', np.asarray(xyz)[..., [2,0,1]], degrees=True)


def nearby_euler(rotation, reference):
    """Local Euler chart nearest a reference; not an anatomical limit mapping."""
    a=rotation.as_euler('zxy', degrees=True)[..., [1,2,0]]
    b=a.copy(); b[...,0]=180-a[...,0]; b[...,1:]+=180
    def lift(v): return v+360*np.round((reference-v)/360)
    a,b=lift(a),lift(b)
    return np.where((np.sum((a-reference)**2,axis=-1)<=np.sum((b-reference)**2,axis=-1))[...,None],a,b)


class NativeGuideMotion:
    """Slerp each whole XYZ controller, not individual Euler components."""
    def __init__(self,rig,times,parameters):
        self.rig=rig;self.times=np.asarray(times,float);self.q=np.asarray(parameters,float)
        if self.times.ndim!=1 or len(self.times)<2 or self.q.shape!=(len(self.times),len(rig.channels)) or not np.isfinite(self.times).all() or not np.isfinite(self.q).all() or np.any(np.diff(self.times)<=0): raise ValueError('invalid key arrays')
        if len(rig.channels)!=3*len(rig.controls): raise ValueError('whole XYZ Guide controls required')
        if np.any(self.q<rig.lower-1e-10) or np.any(self.q>rig.upper+1e-10): raise ValueError('key outside trial envelope')
        self.changed=np.flatnonzero(np.any(self.q.reshape(len(self.times),-1,3)!=rig.initial.reshape(-1,3),axis=(0,2)))
        self.slerps={i:Slerp(self.times,guide_rotation(self.q[:,3*i:3*i+3])) for i in self.changed}
    def sample(self,t):
        t=float(t)
        if not self.times[0]<=t<=self.times[-1]: raise ValueError('outside native track time')
        key=np.flatnonzero(self.times==t)
        if len(key): return self.q[key[0]].copy()
        q=self.rig.initial.copy()
        for i,s in self.slerps.items():
            ix=slice(3*i,3*i+3); ref=np.array([np.interp(t,self.times,self.q[:,j]) for j in range(3*i,3*i+3)])
            q[ix]=nearby_euler(s(t),ref)
        return q
    def plan(self):
        meta=self.rig.metadata(); tracks=[]
        for i in self.changed:
            c=meta['controls'][i]; xyz=self.q[:,3*i:3*i+3]; quat=guide_rotation(xyz).as_quat()
            # sign continuity for interchange only, not an additional rotation
            for j in range(1,len(quat)):
                if np.dot(quat[j-1],quat[j])<0: quat[j]*=-1
            tracks.append(dict(controller_id=c['id'],bone_id=c['bone_id'],expected_before_xyz_deg=c['expected_before'],owner_hint='Timeline',model_hint='guideObjectRot',keys=[dict(time_s=float(t),raw_xyz_deg=x.tolist(),rotation_xyzw=r.tolist(),outgoing_curve='linear') for t,x,r in zip(self.times,xyz,quat)]))
        return dict(schema='kkai.timeline_native_candidate.v1',rig=meta,executable=False,scope='offline detached-delegate interpolation model only; fresh session and registered-track preflight required',tracks=tracks)
