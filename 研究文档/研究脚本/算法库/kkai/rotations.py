"""Use SciPy for rotation representations; quaternions are xyzw."""
import numpy as np
from scipy.spatial.transform import Rotation


def axis_rotation(axis, angle):
    axis = np.asarray(axis, dtype=float)
    norm = np.linalg.norm(axis)
    if norm == 0:
        raise ValueError('rotation axis cannot be zero')
    return Rotation.from_rotvec(axis / norm * angle).as_matrix()


def rotation_angle(a, b):
    """Geodesic angle between two rotation matrices, radians."""
    return float(Rotation.from_matrix(np.asarray(a).T @ b).magnitude())
