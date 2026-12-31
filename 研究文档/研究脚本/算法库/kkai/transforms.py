"""Right-handed rigid transforms: column vectors, metres, radians."""
import numpy as np


def transform(rotation=None, translation=None):
    T = np.eye(4)
    if rotation is not None:
        T[:3, :3] = rotation
    if translation is not None:
        T[:3, 3] = translation
    return T


def inverse(T):
    T = np.asarray(T, dtype=float)
    R, p = T[:3, :3], T[:3, 3]
    return transform(R.T, -R.T @ p)


def point(T, p):
    return T[:3, :3] @ np.asarray(p) + T[:3, 3]


def direction(T, v):
    return T[:3, :3] @ np.asarray(v)
