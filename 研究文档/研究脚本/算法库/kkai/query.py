"""Internal deterministic queries, not LLM-facing product API."""
import numpy as np
from .semantics import axis_label, gap_label
from .anatomy import flexion_angle
from .collision import gap
from .rotations import rotation_angle


class Query:
    def __init__(self,snapshot,position_tol=.02,contact_tol=.005):
        self.s=snapshot; self.position_tol=position_tol; self.contact_tol=contact_tol

    def fact(self,attribute,subject,reference,frame,value,unit,**extra):
        return dict(snapshot_id=self.s.id,attribute=attribute,subject=subject,reference=reference,frame=frame,value=value,unit=unit,**extra)

    def relative(self,subject,reference,frame='pelvis'):
        v=self.s.transform(subject,frame)[:3,3]-self.s.transform(reference,frame)[:3,3]
        labels=[axis_label(x,p,n,self.position_tol) for x,(p,n) in zip(v,[('right','left'),('front','behind'),('above','below')])]
        return self.fact('relative_position',subject,reference,frame,v.tolist(),'m',labels=labels,threshold=self.position_tol,axis_labels_are_frame_relative=True)

    def distance(self,a,b):
        d=np.linalg.norm(self.s.transform(a)[:3,3]-self.s.transform(b)[:3,3])
        return self.fact('distance',a,b,'world',float(d),'m')

    def flexion(self,a,b,c):
        theta=flexion_angle(*(self.s.transform(n)[:3,3] for n in (a,b,c)))
        return self.fact('unsigned_geometric_flexion',b,[a,c],'world',theta,'rad')

    def orientation(self,bone,vector,frame='pelvis'):
        k=self.s.bone(bone)
        if k not in self.s.anatomical:
            raise ValueError('anatomical mapping unavailable')
        v=np.asarray(vector,dtype=float)
        if v.shape!=(3,) or not np.isfinite(v).all() or np.linalg.norm(v)==0:
            raise ValueError('invalid anatomical direction')
        w=self.s.transform(bone,frame)[:3,:3]@self.s.anatomical[k]@(v/np.linalg.norm(v))
        return self.fact('anatomical_direction',bone,None,frame,w.tolist(),'unit_vector',direction_anatomical=(v/np.linalg.norm(v)).tolist())

    def collision(self,a,b):
        g=gap(self.s.capsule(a),self.s.capsule(b))
        return self.fact('proxy_gap',a,b,'world',g,'m',label=gap_label(g,self.contact_tol),threshold=self.contact_tol,configured_pair=any(set(pair)=={a,b} for pair in self.s.collision_pairs))

    def collisions(self):
        return [self.collision(a,b) for a,b in self.s.collision_pairs if self.s.colliders[a].enabled and self.s.colliders[b].enabled]

    def compare(self,other,bone,frame='pelvis'):
        if self.s.character_id!=other.character_id:
            raise ValueError('pose comparison requires same character')
        A=self.s.transform(bone,frame); B=other.transform(bone,frame)
        return dict(from_snapshot=self.s.id,to_snapshot=other.id,bone=bone,frame=frame,delta_m=(B[:3,3]-A[:3,3]).tolist(),rotation_rad=rotation_angle(A[:3,:3],B[:3,:3]))
