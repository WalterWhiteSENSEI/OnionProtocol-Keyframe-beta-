"""Position IK from EXP-004/005; not a whole-body constrained solver."""
from dataclasses import dataclass
import numpy as np
from .rotations import axis_rotation


def solve_elbow(shoulder, wrist, l1, l2, pole, tol=1e-12):
    shoulder, wrist, pole = (np.asarray(v, dtype=float) for v in (shoulder,wrist,pole))
    if l1 <= 0 or l2 <= 0:
        raise ValueError('positive link lengths required')
    delta = wrist - shoulder
    d = np.linalg.norm(delta)
    if d > l1+l2+tol:
        return 'outside', None
    if d < abs(l1-l2)-tol:
        return 'inside', None
    if d <= tol:
        return 'sphere', None
    axis = delta/d
    x = (l1*l1-l2*l2+d*d)/(2*d)
    center = shoulder+x*axis
    if abs(d-l1-l2) <= tol:
        return 'extended', center
    if abs(d-abs(l1-l2)) <= tol:
        return 'folded', center
    radius = np.sqrt(max(0.,l1*l1-x*x))
    norm = np.linalg.norm(pole)
    if norm == 0:
        return 'pole_undefined', None
    pole = pole/norm
    bend = pole-(pole@axis)*axis
    n = np.linalg.norm(bend)
    if n <= tol:
        return 'pole_undefined', None
    return 'circle', center+radius*bend/n


def reconstruct_rotations(shoulder, elbow, wrist):
    """Noncollinear +Y rest links, shoulder spherical, elbow local +X."""
    a = np.asarray(elbow)-shoulder
    b = np.asarray(wrist)-elbow
    a, b = a/np.linalg.norm(a), b/np.linalg.norm(b)
    cross = np.cross(a,b)
    norm = np.linalg.norm(cross)
    if norm <= 1e-12:
        raise ValueError('bend plane undefined')
    x = cross/norm
    R = np.column_stack((x,a,np.cross(x,a)))
    flex = np.arctan2(norm,a@b)
    return R, axis_rotation([1,0,0],flex), float(flex)


def nullspace_projector(J, rcond=1e-10):
    return np.eye(J.shape[1])-np.linalg.pinv(J,rcond=rcond)@J


@dataclass
class IKResult:
    q: np.ndarray
    status: str
    errors: np.ndarray
    configurations: np.ndarray


def solve_position(task, jacobian, q0, target, method='dls', tol=1e-6,
                   max_iter=500, damping=.05, max_step=.25):
    if method not in ('transpose','pinv','dls') or damping <= 0 or max_step <= 0:
        raise ValueError('invalid method, damping or step')
    q = np.array(q0, dtype=float, copy=True)
    target = np.asarray(target, dtype=float).ravel()
    errors, qs = [], []
    status = 'iteration_limit'
    for k in range(max_iter+1):
        e = target-task(q)
        error = np.linalg.norm(e)
        qs.append(q.copy()); errors.append(error)
        if error <= tol:
            status = 'converged'; break
        if k == max_iter:
            break
        J = jacobian(q)
        if method == 'transpose':
            g = J.T@e; v = J@g
            delta = g*(e@v)/(v@v) if np.linalg.norm(v)>1e-14 else np.zeros_like(q)
        elif method == 'pinv':
            delta = np.linalg.pinv(J,rcond=1e-10)@e
        else:
            delta = J.T@np.linalg.solve(J@J.T+damping*damping*np.eye(len(e)),e)
        size = np.linalg.norm(delta)
        if size < 1e-12:
            status = 'stationary'; break
        q += delta*min(1.,max_step/size)
    return IKResult(q,status,np.asarray(errors),np.asarray(qs))
