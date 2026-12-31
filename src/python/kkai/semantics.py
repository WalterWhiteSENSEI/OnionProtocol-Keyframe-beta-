"""Deterministic geometry/labels; experimental thresholds, not a final LLM schema."""
import numpy as np
from .transforms import inverse, direction


def relative_position(subject, reference, frame):
    return direction(inverse(frame), np.asarray(subject)-reference)


def anatomical_direction(bone_world, anatomical_rotation, vector, frame):
    return frame[:3,:3].T @ bone_world[:3,:3] @ anatomical_rotation @ vector


def axis_label(value, positive, negative, tol=.02, eps=1e-10):
    return positive if value>tol+eps else negative if value<-tol-eps else 'approximately_aligned'


def gap_label(g, contact_tol=.005, eps=1e-10):
    if g < -eps:
        return 'overlap'
    if g <= eps:
        return 'tangent'
    return 'near_contact' if g<=contact_tol+eps else 'separated'
