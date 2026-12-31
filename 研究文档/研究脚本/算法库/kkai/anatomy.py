"""Anatomical frame mapping and simplified geometric joint angles."""
import numpy as np


def relative_anatomical_rotation(R_parent, R_child, C_parent, C_child):
    return C_parent.T @ R_parent.T @ R_child @ C_child


def flexion_angle(shoulder, elbow, wrist):
    a = np.asarray(elbow)-shoulder
    b = np.asarray(wrist)-elbow
    if np.linalg.norm(a)*np.linalg.norm(b) == 0:
        raise ValueError('zero-length bone')
    return float(np.arctan2(np.linalg.norm(np.cross(a,b)),a@b))
