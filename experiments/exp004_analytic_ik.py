"""EXP-004: two-link position IK and FK reconstruction in a right-handed frame."""

import numpy as np
from scipy.spatial.transform import Rotation

TOL = 1e-12


def solve_elbow(shoulder, wrist, l1, l2, pole):
    """Return the geometric status and one elbow point, if specified by pole.

    pole is a direction vector in the same frame as shoulder and wrist.
    The coincident equal-length case has a sphere of solutions; no point is
    selected here. Bone lengths are positive.
    """
    delta = wrist - shoulder
    d = np.linalg.norm(delta)
    if d > l1 + l2 + TOL:
        return 'outside', None
    if d < abs(l1 - l2) - TOL:
        return 'inside', None
    if d <= TOL:
        return 'sphere', None

    axis = delta / d
    x = (l1**2 - l2**2 + d**2) / (2 * d)
    center = shoulder + x * axis
    if abs(d - (l1 + l2)) <= TOL:
        return 'extended', center
    if abs(d - abs(l1 - l2)) <= TOL:
        return 'folded', center

    radius = np.sqrt(max(0.0, l1**2 - x**2))
    bend = pole - np.dot(pole, axis) * axis
    bend_norm = np.linalg.norm(bend)
    if bend_norm <= TOL:
        return 'pole_undefined', None
    return 'circle', center + radius * bend / bend_norm


def reconstruct_fk(shoulder, elbow, wrist, l1, l2):
    """Rest offsets are +Y, shoulder is spherical, elbow bends about local +X.

    Only called on non-collinear configurations.
    """
    a = (elbow - shoulder) / l1
    b = (wrist - elbow) / l2
    cross = np.cross(a, b)
    x = cross / np.linalg.norm(cross)
    z = np.cross(x, a)
    r_shoulder = np.column_stack((x, a, z))
    flexion = np.arctan2(np.linalg.norm(cross), np.dot(a, b))
    r_elbow = Rotation.from_rotvec([flexion, 0, 0]).as_matrix()
    elbow_fk = shoulder + r_shoulder @ np.array([0, l1, 0])
    wrist_fk = elbow_fk + r_shoulder @ r_elbow @ np.array([0, l2, 0])
    return elbow_fk, wrist_fk, flexion


def main():
    np.set_printoptions(precision=6, suppress=True)
    s = np.zeros(3)
    h = np.array([0.4, 0, 0])
    cases = [
        ('A. Pole +Y', s, h, .25, .25, [0, 1, 0], 'circle', [.2, .15, 0]),
        ('B. Pole +Z', s, h, .25, .25, [0, 0, 1], 'circle', [.2, 0, .15]),
        ('C. Pole -Y', s, h, .25, .25, [0, -1, 0], 'circle', [.2, -.15, 0]),
        ('D. Full extension', s, [.5, 0, 0], .25, .25, [0, 1, 0], 'extended', [.25, 0, 0]),
        ('E. Outside reach', s, [.6, 0, 0], .25, .25, [0, 1, 0], 'outside', None),
        ('F. Inside reach', s, [.05, 0, 0], .30, .20, [0, 1, 0], 'inside', None),
        ('G. Full fold', s, [.10, 0, 0], .30, .20, [0, 1, 0], 'folded', [.30, 0, 0]),
        ('H. Coincident endpoints', s, s, .25, .25, [0, 1, 0], 'sphere', None),
        ('I. Parallel pole', s, h, .25, .25, [1, 0, 0], 'pole_undefined', None),
        ('J. Oblique unequal links', [.1, -.2, .3], [.3, .05, .4], .30, .20, [0, 0, 1], 'circle', None),
    ]
    for name, shoulder, wrist, l1, l2, pole, expected_status, expected_elbow in cases:
        shoulder, wrist, pole = map(lambda v: np.asarray(v, dtype=float), (shoulder, wrist, pole))
        status, elbow = solve_elbow(shoulder, wrist, l1, l2, pole)
        print(f'{name}: {status}')
        assert status == expected_status
        if elbow is None:
            continue
        length_error = max(abs(np.linalg.norm(elbow - shoulder) - l1),
                           abs(np.linalg.norm(wrist - elbow) - l2))
        print(f'  elbow={elbow}, length error={length_error:.2e} m')
        assert length_error < TOL
        if expected_elbow is not None:
            elbow_error = np.linalg.norm(elbow - expected_elbow)
            print(f'  expected elbow error={elbow_error:.2e} m')
            assert elbow_error < TOL
        if status == 'circle':
            e_fk, h_fk, flexion = reconstruct_fk(shoulder, elbow, wrist, l1, l2)
            fk_error = max(np.linalg.norm(e_fk - elbow), np.linalg.norm(h_fk - wrist))
            print(f'  flexion={np.degrees(flexion):.6f} deg, FK error={fk_error:.2e} m')
            assert fk_error < TOL
    print('\nEXP-004: PASS')


if __name__ == '__main__':
    main()
