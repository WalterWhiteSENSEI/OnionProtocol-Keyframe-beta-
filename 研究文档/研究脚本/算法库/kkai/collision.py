"""Sphere is a degenerate capsule. Distances are for proxy geometry only."""
from dataclasses import dataclass
import numpy as np
from .transforms import point


def closest_point(p,a,b):
    p,a,b = map(lambda v: np.asarray(v,dtype=float),(p,a,b))
    u = b-a; uu = u@u
    return a.copy() if uu == 0 else a+np.clip((p-a)@u/uu,0,1)*u


def segment_distance(a,b,c,d):
    a,b,c,d = map(lambda v: np.asarray(v,dtype=float),(a,b,c,d))
    u,v = b-a,d-c
    st = np.linalg.lstsq(np.column_stack((u,-v)),c-a,rcond=None)[0]
    pairs = [(a,closest_point(a,c,d)),(b,closest_point(b,c,d)),
             (closest_point(c,a,b),c),(closest_point(d,a,b),d)]
    if np.all((st>=0)&(st<=1)):
        pairs.append((a+st[0]*u,c+st[1]*v))
    return float(min(np.linalg.norm(x-y) for x,y in pairs))


@dataclass
class Capsule:
    a: np.ndarray
    b: np.ndarray
    radius: float

    def transformed(self,T):
        return Capsule(point(T,self.a),point(T,self.b),self.radius)


def gap(a,b):
    if min(a.radius,b.radius)<0:
        raise ValueError('negative radius')
    return segment_distance(a.a,a.b,b.a,b.b)-a.radius-b.radius
