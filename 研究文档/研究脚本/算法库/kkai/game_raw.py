"""Read captured Koikatu frames without pretending affine Unity data are rigid SI poses."""
from pathlib import Path
import json
from collections import Counter
import numpy as np
from scipy.spatial.transform import Rotation
from .transforms import transform, point, inverse
from .collision import Capsule, gap
from .anatomy import flexion_angle
from .snapshot import Snapshot, Collider
from .paths import capture_path

UNIT = 'Unity world unit'
DBC = 'DynamicBoneCollider, Assembly-CSharp'


def read_json(root, relative):
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if root not in path.parents:
        raise ValueError('capture path outside directory')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def index(rows):
    result = {row['id']: row for row in rows}
    if len(result) != len(rows):
        raise ValueError('duplicate capture IDs')
    return result


def affine(value):
    T = np.asarray(value, dtype=float)
    if T.shape != (4, 4) or not np.isfinite(T).all() or not np.allclose(T[3], [0,0,0,1], atol=1e-6, rtol=0):
        raise ValueError('invalid affine matrix')
    return T


class RawCapture:
    def __init__(self, directory=None, snapshot_id='initial'):
        root = capture_path("raw", directory)
        self.manifest = read_json(root, 'manifest.json')
        if self.manifest['schema'] != 'kkai.game.raw.v1':
            raise ValueError('unsupported capture schema')
        self.skeleton = read_json(root, self.manifest['skeleton_file'])
        self.collider_data = read_json(root, self.manifest['colliders_file'])
        entry, = [f for f in self.manifest['frames'] if f['snapshot_id'] == snapshot_id]
        self.frame = read_json(root, entry['file'])
        if len({x['character_id'] for x in (self.manifest,self.skeleton,self.collider_data,self.frame)}) != 1 or self.frame['snapshot_id'] != snapshot_id:
            raise ValueError('capture identity mismatch')
        self.bones = index(self.skeleton['bones'])
        self.poses = index(self.frame['bones'])
        self.colliders = index(self.collider_data['colliders'])
        self.collider_poses = index(self.frame['colliders'])
        self.controllers = index(self.frame['controllers'] or [])
        self.landmarks = self.skeleton['semantic_landmarks']
        if self.bones.keys() != self.poses.keys() or self.colliders.keys() != self.collider_poses.keys():
            raise ValueError('capture coverage mismatch')
        for k, b in self.bones.items():
            p = b['parent_id']; T = affine(self.poses[k]['world_matrix']); L = affine(self.poses[k]['local_matrix'])
            expected = L if p is None else affine(self.poses[p]['world_matrix']) @ L
            if not np.allclose(T, expected, atol=5e-4, rtol=5e-4):
                raise ValueError(f'parent composition mismatch: {k}')
            if not np.allclose(T[:3,3], self.poses[k]['world_position'], atol=5e-4, rtol=5e-4):
                raise ValueError(f'world position mismatch: {k}')
            q = np.asarray(self.poses[k]['world_rotation_xyzw'],float)
            if q.shape != (4,) or not np.isfinite(q).all() or abs(np.linalg.norm(q)-1) > .002:
                raise ValueError(f'invalid world quaternion: {k}')
        for k in self.bones:
            seen=set(); p=k
            while p is not None:
                if p in seen or p not in self.bones: raise ValueError('invalid tree')
                seen.add(p); p=self.bones[p]['parent_id']
        for c in self.colliders.values():
            if c['bone_id'] is not None and c['bone_id'] not in self.bones: raise ValueError('invalid collider binding')
        for l in self.landmarks.values():
            if l['bone_id'] is not None and l['bone_id'] not in self.bones: raise ValueError('invalid landmark')

    def bone_id(self, name):
        return self.landmarks[name]['bone_id'] if name in self.landmarks else name

    def position(self, name):
        return np.asarray(self.poses[self.bone_id(name)]['world_position'],float)

    def rotation(self, name):
        return Rotation.from_quat(self.poses[self.bone_id(name)]['world_rotation_xyzw']).as_matrix()

    def relative(self, subject, reference):
        d = self.position(subject)-self.position(reference)
        return dict(subject=subject, reference=reference, frame='raw_unity_world', unit=UNIT,
                    delta=d.tolist(), distance=float(np.linalg.norm(d)), semantic_status='tentative' if any(n in self.landmarks for n in (subject,reference)) else 'raw_id', labels=None)

    def geometric_flexion(self, a,b,c):
        return dict(joints=[a,b,c], value=flexion_angle(*(self.position(n) for n in (a,b,c))), unit='rad', kind='unsigned_geometric_angle', semantic_status='tentative')

    def dynamic_capsule(self, key):
        """Exact geometric input to the captured version's Collide method, not a contact event."""
        c, p = self.colliders[key], self.collider_poses[key]
        if c['component_type'] != DBC:
            raise ValueError('native Unity collider scaling not verified')
        T = affine(p['world_matrix'])
        center = np.asarray(p['center_local_raw'],float)
        radius, height = float(p['radius_raw']), float(p['height_raw'])
        if radius < 0 or not np.isfinite([radius,height]).all(): raise ValueError('invalid DynamicBone fields')
        half = max(0.,(height-radius)/2)
        delta = np.zeros(3)
        if half:
            axis = p['direction_raw']['value']
            if axis not in (0,1,2): raise ValueError('unknown DynamicBone axis')
            delta[axis] = half
        return Capsule(point(T,center-delta),point(T,center+delta),radius*abs(float(p['lossy_scale'][2])))

    def proxy_gap(self,a,b):
        return dict(a=a,b=b,unit=UNIT,value=gap(self.dynamic_capsule(a),self.dynamic_capsule(b)),kind='geometric_proxy_gap_only', actual_collision_event=None)

    def summary(self):
        return dict(snapshot_id=self.frame['snapshot_id'], frame_index=self.frame['frame_index'], bones=len(self.bones),
                    skinning_bones=sum('SkinnedMeshRenderer.bones' in b['source'] for b in self.bones.values()),
                    collider_types=dict(Counter(c['component_type'] for c in self.colliders.values())),
                    controllers=dict(Counter(c['id'].split(':')[0] for c in self.controllers.values())),
                    rest_unknown=sum(b['rest_local_matrix'] is None for b in self.bones.values()),
                    coordinate_system=self.manifest['coordinate_system'],
                    landmark_status={k:v['status'] for k,v in self.landmarks.items()},
                    kinematic_modes=self.frame['kinematic_modes'])

    def to_rigid_snapshot(self, basis, metres_per_unit, *, calibration_evidence, verified_landmarks=()):
        """Read-only pose projection, NOT affine FK or a calibrated game actuator.
        Caller supplies measured basis (raw vector -> internal vector), positive scale and evidence.
        Local axes are also relabelled by basis, hence rotation uses B R B^T.
        No anatomical axes or collision pairs are invented. Collider points are baked for this frame.
        """
        B = np.asarray(basis,float); s = float(metres_per_unit)
        if B.shape != (3,3) or not np.allclose(B@B.T,np.eye(3),atol=1e-8,rtol=0) or not np.isfinite(s) or s<=0 or not isinstance(calibration_evidence,str) or not calibration_evidence.strip():
            raise ValueError('explicit orthogonal basis, positive unit scale and calibration evidence required')
        if any(np.linalg.det(affine(p['world_matrix'])[:3,:3]) <= 0 for p in self.poses.values()):
            raise ValueError('mirrored or singular affine transforms require additional calibration')
        world = {k:transform(B@self.rotation(k)@B.T,s*B@self.position(k)) for k in self.bones}
        parents = {k:v['parent_id'] for k,v in self.bones.items()}
        cs = {}
        for k,c in self.colliders.items():
            p = self.collider_poses[k]; bone = c['bone_id']
            if c['component_type'] != DBC or bone is None or not p['enabled'] or not p['active'] or p['bound_raw']['value'] != 0: continue
            cap = self.dynamic_capsule(k)
            if cap.radius <= 0: continue
            a,b = (point(inverse(world[bone]),s*B@v) for v in (cap.a,cap.b))
            cs[k] = Collider(k,bone,'sphere' if np.linalg.norm(a-b)<1e-12 else 'capsule',a,b,s*cap.radius,True,'Dynamic Bone proxy; baked current frame only')
        return Snapshot(self.frame['snapshot_id'],self.frame['character_id'], 'game_readonly_projection: '+calibration_evidence,parents,world,
                        {n:self.bone_id(n) for n in verified_landmarks},{},cs,())
