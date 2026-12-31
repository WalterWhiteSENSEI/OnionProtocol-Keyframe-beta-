"""Independent bound-constrained least squares and static support helpers."""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import ConvexHull


def solve_bounded(task, q0, target, lower, upper, tol=1e-6, jac='2-point'):
    target = np.asarray(target).ravel()
    result = least_squares(lambda q: task(q)-target, q0, bounds=(lower,upper),
                           jac=jac, ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=1000)
    error = float(np.linalg.norm(result.fun))
    return result, error, error <= tol


def center_of_mass(points, masses):
    points, masses = np.asarray(points), np.asarray(masses)
    if np.any(masses < 0) or masses.sum() <= 0:
        raise ValueError('nonnegative masses with positive total required')
    return np.average(points, axis=0, weights=masses)


def support_margin(points_xy, com_xy):
    """Signed minimum supporting-line margin; requires nondegenerate 2D hull.

    Negative outside value is not Euclidean distance to polygon.
    """
    eq = ConvexHull(np.asarray(points_xy)).equations
    return float(np.min(-(eq[:,:2]@np.asarray(com_xy)+eq[:,2])/np.linalg.norm(eq[:,:2],axis=1)))
