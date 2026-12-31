"""Parameterized pose backends. SI research rig and measured affine game rig are distinct."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.spatial.transform import Rotation
from .skeleton import Bone, Skeleton
from .fk import forward
from .transforms import transform
from .collision import Capsule
from .game_master import B, unity_euler, sha
from .game_raw import read_json, DBC


@dataclass
class Pose:
    positions: dict
    rotations: dict
    proxies: dict
    com: np.ndarray | None = None


class ResearchRig:
    unit = 'm'
    scope = 'synthetic rigid research model; illustrative limits and proxy masses, not clinical or game calibration'
    def __init__(self):
        X,Y,Z=np.eye(3); specs=[]; labels=[]; lo=[]; hi=[]; neutral=[]
        def add(n,p,t,axes=(),limits=(),q=None):
            parent=-1 if p is None else next(i for i,b in enumerate(specs) if b.name==p)
            specs.append(Bone(n,parent,transform(translation=t),tuple(axes)))
            for a,(l,h),v in zip(axes,limits,q or [0]*len(axes)):
                labels.append(n+'.'+'xyz'[np.argmax(np.abs(a))]); lo.append(l); hi.append(h); neutral.append(v)
        three=[(-90,90)]*3; trunk=[(-35,35)]*3
        add('pelvis',None,[0,0,0]); add('spine','pelvis',[0,0,.20],(Z,X,Y),trunk)
        add('chest','spine',[0,0,.23],(Z,X,Y),trunk); add('neck','chest',[0,0,.12],(Z,X,Y),trunk)
        add('head','neck',[0,0,.12],(Z,X,Y),three)
        for side,s in [('right',1),('left',-1)]:
            add(side+'_shoulder','chest',[s*.18,0,.02],(Z,X,Y),three)
            add(side+'_elbow',side+'_shoulder',[0,0,-.27],(X,),[(0,140)],[20])
            add(side+'_wrist',side+'_elbow',[0,0,-.25],(Z,X,Y),three)
            add(side+'_hand',side+'_wrist',[0,0,-.08])
            for j,digit in enumerate(('thumb','index','middle','ring','little')):
                parent=side+'_hand'
                for k in range(1,4):
                    n=f'{side}_{digit}{k}'; offset=[s*(j-2)*.017,.015 if j==0 else 0,-.035] if k==1 else [0,0,-.025]
                    add(n,parent,offset,(X,),[(0,90)]); parent=n
                add(parent+'_tip',parent,[0,0,-.02])
            add(side+'_hip','pelvis',[s*.10,0,0],(Z,X,Y),[(-45,45),(-100,100),(-45,45)])
            add(side+'_knee',side+'_hip',[0,0,-.40],(X,),[(-145,0)])
            add(side+'_ankle',side+'_knee',[0,0,-.40],(Z,X,Y),[(-35,35)]*3)
            add(side+'_foot',side+'_ankle',[0,.10,-.05]); add(side+'_heel',side+'_ankle',[0,-.06,-.05])
        self.model=Skeleton(specs)
        self.channels=tuple(['root.tx','root.ty','root.tz','root.rx','root.ry','root.rz']+labels)
        self.units=tuple(['m']*3+['rad']*(3+len(labels)))
        self.initial=np.r_[0,0,.85,0,0,0,np.deg2rad(neutral)]
        self.lower=np.r_[[-3,-3,.1],[-np.pi]*3,np.deg2rad(lo)]; self.upper=np.r_[[3,3,2],[np.pi]*3,np.deg2rad(hi)]
        self.landmarks=tuple(self.model.index); self.index={n:i for i,n in enumerate(self.channels)}
        self.edges=[(specs[b.parent].name,b.name) for b in specs if b.parent>=0]
        self.proxy_specs={'torso':('pelvis','chest',.12),'head':('head','head',.09)}
        for side in ('right','left'):
            for name,a,b,r in [('upperarm','shoulder','elbow',.045),('forearm','elbow','wrist',.035),('hand','hand','hand',.04),('thigh','hip','knee',.065),('shin','knee','ankle',.045)]:
                self.proxy_specs[side+'_'+name]=(side+'_'+a,side+'_'+b,r)
        self.mass_specs=[('pelvis','chest',.50),('head','head',.08)]
        for s in ('right','left'):
            self.mass_specs += [(s+'_'+a,s+'_'+b,m) for a,b,m in [('shoulder','elbow',.03),('elbow','hand',.02),('hip','knee',.10),('knee','ankle',.05),('ankle','foot',.01)]]
    def pose(self,q):
        q=np.asarray(q,float); root=transform(Rotation.from_rotvec(q[3:6]).as_matrix(),q[:3]); s=forward(self.model,q[6:],root)
        p=dict(zip(self.landmarks,s.positions)); r=dict(zip(self.landmarks,s.world[:,:3,:3]))
        cs={k:Capsule(p[a],p[b],rad) for k,(a,b,rad) in self.proxy_specs.items()}
        com=sum((p[a]+p[b])*.5*m for a,b,m in self.mass_specs)/sum(m for _,_,m in self.mass_specs)
        return Pose(p,r,cs,com)
    def parameters(self,q):
        return {n:float(v) for n,v in zip(self.channels,q)}
    def metadata(self): return dict(backend='research_rig',unit=self.unit,scope=self.scope,channels=list(self.channels),channel_units=list(self.units),initial_vector=self.initial.tolist(),lower=self.lower.tolist(),upper=self.upper.tolist(),executable=False)


class GameRig:
    """Only enabled and response-verified FK controls. Affine positions, separately composed rotation quaternions.
    Predicted collider endpoints are affine; radius frozen at the source frame (diagnostic only).
    """
    unit='U'
    scope='captured affine FK only; trial bounds, not anatomical; frozen collider radius; no live actuator'
    def __init__(self,capture,frame='p0_fk_positive_chain_before',span_deg=30):
        if not 0<span_deg<=45: raise ValueError('trial span must be in (0,45] degrees')
        self.capture=capture; self.frame_id=frame; self.frame=capture.frame(frame); f=self.frame
        m=f['modes']
        if not (m['studio_enable_fk'] and m['fk_component_enabled'] and not m['studio_enable_ik'] and not m['final_ik_component_enabled']): raise ValueError('FK-only gate closed')
        self.controls=tuple(k for k,c in f['controls'].items() if k.startswith('fk:') and c['bone_id'] in capture.verified and c['enabled'] and c['guide_object_active_self'] and c['parameters']['rotation_control_enabled'])
        self.nodes=np.array([capture.index[f['controls'][k]['bone_id']] for k in self.controls]); self.channels=tuple(k+'.'+a for k in self.controls for a in 'xyz'); self.units=('deg',)*len(self.channels)
        self.index={k:i for i,k in enumerate(self.channels)}; self.initial=np.array([f['controls'][k]['parameters']['rot'] for k in self.controls],float).ravel(); self.lower=self.initial-span_deg; self.upper=self.initial+span_deg
        self.landmarks=tuple(capture.landmarks); self.edges=[('pelvis','chest'),('chest','head')]+[(a,b) for s in ('left','right') for a,b in [('chest',s+'_shoulder'),(s+'_shoulder',s+'_elbow'),(s+'_elbow',s+'_wrist'),('pelvis',s+'_hip'),(s+'_hip',s+'_knee'),(s+'_knee',s+'_ankle'),(s+'_ankle',s+'_foot')]]
        depths=np.zeros(len(capture.ids),int)
        for i in capture.order:
            if capture.parents[i]>=0: depths[i]=depths[capture.parents[i]]+1
        self.levels=[np.flatnonzero(depths==d) for d in range(max(depths)+1)]
        self.base_rot=Rotation.from_quat(f['localq']).as_matrix()
        # Retain captured matrices exactly for untouched nodes. Only verified controls are overwritten.
        raw=read_json(capture.directory,capture.refs[frame]); rows={x['id']:x for x in raw['colliders']}; self.proxy_specs={}
        for c in read_json(capture.directory,'colliders.json')['colliders']:
            p=rows[c['id']]; bone=c['bone_id']
            if c['component_type']!=DBC or bone not in capture.index or not p['enabled'] or not p['active'] or p['bound_raw']['value']!=0 or not c['collision_filters']['registrations']: continue
            i=capture.index[bone]; T=np.linalg.solve(f['world'][i],np.asarray(p['world_matrix'],float)); center=np.array(p['center_local_raw'],float); d=np.zeros(3); d[p['direction_raw']['value']]=max(0,(p['height_raw']-p['radius_raw'])/2)
            a,b=[T[:3,:3]@x+T[:3,3] for x in (center-d,center+d)]; r=p['radius_raw']*abs(p['lossy_scale'][2]); self.proxy_specs[c['id']]=(i,a,b,r)
    def control_for_landmark(self,name):
        i=self.capture.landmarks[name]; ids=[k for k,j in zip(self.controls,self.nodes) if j==i]
        if len(ids)!=1: raise ValueError("landmark does not have one verified enabled FK controller: "+name)
        return ids[0]
    def arrays(self,q):
        q=np.asarray(q,float); f=self.frame; local=f['local'].copy(); rot=self.base_rot.copy(); raw=q.reshape(-1,3); changed=np.any(raw!=self.initial.reshape(-1,3),axis=1); ids=self.nodes[changed]
        if len(ids):
            R=Rotation.from_euler('zxy',raw[changed][:,[2,0,1]],degrees=True).as_matrix(); local[ids,:3,:3]=R*f['scale'][ids,None,:]; rot[ids]=R
        W=np.empty_like(local); Rw=np.empty_like(rot); parents=self.capture.parents
        for ids in self.levels:
            if parents[ids[0]]<0: W[ids]=local[ids]; Rw[ids]=rot[ids]
            else: W[ids]=W[parents[ids]]@local[ids]; Rw[ids]=Rw[parents[ids]]@rot[ids]
        return W,Rw
    def pose(self,q):
        W,R=self.arrays(q); p={k:B@W[i,:3,3] for k,i in self.capture.landmarks.items()}; r={k:B@R[i]@B.T for k,i in self.capture.landmarks.items()}
        cs={k:Capsule(B@(W[i,:3,:3]@a+W[i,:3,3]),B@(W[i,:3,:3]@b+W[i,:3,3]),rad) for k,(i,a,b,rad) in self.proxy_specs.items()}
        return Pose(p,r,cs)
    def parameters(self,q): return {k:list(map(float,v)) for k,v in zip(self.controls,np.asarray(q).reshape(-1,3))}
    def metadata(self):
        return dict(backend='koikatu_affine_fk',unit=self.unit,scope=self.scope,session=self.capture.session,snapshot=self.frame_id,frame_index=self.frame['frame_index'],snapshot_sha256=sha(self.capture.directory/self.capture.refs[self.frame_id]),channels=list(self.channels),channel_units=list(self.units),initial_vector=self.initial.tolist(),lower=self.lower.tolist(),upper=self.upper.tolist(),controls=[dict(id=k,bone_id=self.frame['controls'][k]['bone_id'],expected_before=self.frame['controls'][k]['parameters']['rot']) for k in self.controls],rotation_order='absolute extrinsic ZXY, raw xyz degrees',executable=False)
