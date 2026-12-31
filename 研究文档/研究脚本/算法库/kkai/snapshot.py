"""Internal normalized rigid snapshots. Raw game exports are not this format."""
from dataclasses import dataclass, field
import json
from pathlib import Path
import numpy as np
from .transforms import inverse
from .collision import Capsule

SCHEMA = 'kkai.snapshot.v1'
CONVENTION = 'RH_X_right_Y_forward_Z_up_m_rad_column_xyzw'


def rigid(value):
    T = np.array(value, dtype=float, copy=True)
    if T.shape != (4,4) or not np.isfinite(T).all() or not np.allclose(T[3], [0,0,0,1], atol=1e-8, rtol=0) or not np.allclose(T[:3,:3].T@T[:3,:3], np.eye(3), atol=1e-6, rtol=0) or not np.isclose(np.linalg.det(T[:3,:3]), 1, atol=1e-6, rtol=0):
        raise ValueError('expected normalized rigid SE(3) matrix; scale/mirror must be calibrated first')
    return T


def vector(value):
    v = np.array(value, dtype=float, copy=True)
    if v.shape != (3,) or not np.isfinite(v).all():
        raise ValueError('expected finite 3-vector')
    return v


@dataclass
class Collider:
    id: str
    bone_id: str
    shape: str
    a: np.ndarray
    b: np.ndarray
    radius: float
    enabled: bool = True
    role: str = 'unknown'

    def __post_init__(self):
        self.a, self.b = vector(self.a), vector(self.b)
        self.radius = float(self.radius)
        if self.shape not in ('sphere','capsule') or not np.isfinite(self.radius) or self.radius <= 0:
            raise ValueError('invalid normalized collider')
        if self.shape == 'sphere' and not np.allclose(self.a,self.b,atol=1e-9,rtol=0):
            raise ValueError('sphere endpoints must coincide')
        if not isinstance(self.enabled,bool):
            raise ValueError('enabled must be explicit boolean')


@dataclass
class Snapshot:
    id: str
    character_id: str
    source: str
    parents: dict
    world: dict
    landmarks: dict = field(default_factory=dict)  # semantic name -> stable bone ID
    anatomical: dict = field(default_factory=dict)  # bone ID -> anatomical-to-bone rotation
    colliders: dict = field(default_factory=dict)
    collision_pairs: tuple = ()  # explicit pairs only, not inferred from component type

    def __post_init__(self):
        if set(self.parents) != set(self.world) or sum(p is None for p in self.parents.values()) != 1:
            raise ValueError('single rooted tree with matching transform IDs required')
        self.world = {k:rigid(v) for k,v in self.world.items()}
        for k in self.parents:
            seen = set(); p = k
            while p is not None:
                if p in seen or p not in self.parents:
                    raise ValueError('cyclic or missing parent')
                seen.add(p); p = self.parents[p]
        if not set(self.landmarks.values()) <= set(self.world):
            raise ValueError('unknown landmark bone')
        self.anatomical = {k:rigid(np.block([[np.asarray(R,dtype=float),np.zeros((3,1))],[np.zeros((1,3)),np.ones((1,1))]]))[:3,:3] for k,R in self.anatomical.items()}
        if not set(self.anatomical) <= set(self.world):
            raise ValueError('unknown anatomy bone')
        for k,c in self.colliders.items():
            if k != c.id or c.bone_id not in self.world:
                raise ValueError('invalid collider binding')
        for a,b in self.collision_pairs:
            if a == b or a not in self.colliders or b not in self.colliders:
                raise ValueError('invalid collision pair')

    def bone(self, name):
        return self.landmarks.get(name,name)

    def transform(self, name, frame='world'):
        T = self.world[self.bone(name)]
        return T.copy() if frame == 'world' else inverse(self.world[self.bone(frame)])@T

    def local(self, name):
        k = self.bone(name); p = self.parents[k]
        return self.transform(k) if p is None else inverse(self.world[p])@self.world[k]

    def capsule(self, name):
        c = self.colliders[name]
        if not c.enabled:
            raise ValueError('collider disabled')
        return Capsule(c.a,c.b,c.radius).transformed(self.world[c.bone_id])

    def to_dict(self):
        return dict(schema=SCHEMA, convention=CONVENTION, id=self.id,character_id=self.character_id,source=self.source,
                    bones=[dict(id=k,parent=p,world=self.world[k].tolist()) for k,p in self.parents.items()],
                    landmarks=self.landmarks, anatomical={k:v.tolist() for k,v in self.anatomical.items()},
                    colliders=[dict(id=c.id,bone_id=c.bone_id,shape=c.shape,a=c.a.tolist(),b=c.b.tolist(),radius=c.radius,enabled=c.enabled,role=c.role) for c in self.colliders.values()], collision_pairs=[list(p) for p in self.collision_pairs])

    @classmethod
    def from_dict(cls,d):
        if d['schema'] != SCHEMA or d['convention'] != CONVENTION:
            raise ValueError('raw or unknown convention; normalization required')
        bones=d['bones']; cs=d.get('colliders',[])
        if len({b['id'] for b in bones}) != len(bones) or len({c['id'] for c in cs}) != len(cs):
            raise ValueError('duplicate ID')
        return cls(d['id'],d['character_id'],d['source'],{b['id']:b['parent'] for b in bones},{b['id']:b['world'] for b in bones},d.get('landmarks',{}),d.get('anatomical',{}),{c['id']:Collider(**c) for c in cs},tuple(tuple(p) for p in d.get('collision_pairs',[])))

    @classmethod
    def load(cls,path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding='utf-8-sig')))

    def save(self,path):
        Path(path).write_text(json.dumps(self.to_dict(),indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')


def from_fk(model,state,*,id,character_id='synthetic',anatomical=None,colliders=None,collision_pairs=()):
    names=[b.name for b in model.bones]
    return Snapshot(id,character_id,'synthetic_fk',{b.name:None if b.parent==-1 else names[b.parent] for b in model.bones},dict(zip(names,state.world)),{},anatomical or {},colliders or {},collision_pairs)
