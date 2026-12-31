import numpy as np
from scipy.spatial.transform import Rotation


TOL = 1e-12


def rotation_error(a, b):
    return (a.inv() * b).magnitude()


def main():
    elbow = np.array([0.30, 0.10, 0.42])
    wrist = np.array([0.30, 0.35, 0.42])
    axis = (wrist - elbow) / np.linalg.norm(wrist - elbow)
    normal = np.array([0.0, 0.0, 1.0])
    expected = np.array([[0, 0, 1], [1, 0, 0], [0, 0, -1]])

    print('A. Fixed wrist, variable orientation')
    for angle, target in zip([0, 90, 180], expected):
        r = Rotation.from_rotvec(np.deg2rad(angle) * axis)
        palm = r.apply(normal)
        axis_error = np.linalg.norm(r.apply(axis) - axis)
        normal_error = np.linalg.norm(palm - target)
        print(f'{angle:3d} deg: normal={np.round(palm, 6)}, '
              f'axis error={axis_error:.2e}, normal error={normal_error:.2e}')
        assert max(axis_error, normal_error) < TOL

    print('\nB. Rotation order')
    rx = Rotation.from_euler('x', 90, degrees=True)
    rz = Rotation.from_euler('z', 90, degrees=True)
    v = np.array([0.0, 1.0, 0.0])
    a, b = rz * rx, rx * rz
    print('X then Z:', np.round(a.apply(v), 6))
    print('Z then X:', np.round(b.apply(v), 6))
    print(f'Orientation difference: {np.rad2deg(rotation_error(a, b)):.6f} deg')
    assert np.allclose(a.apply(v), [0, 0, 1], atol=TOL, rtol=0)
    assert np.allclose(b.apply(v), [-1, 0, 0], atol=TOL, rtol=0)

    print('\nC. Equivalent representations')
    r = Rotation.from_euler('xyz', [30, 45, 60], degrees=True)
    q = r.as_quat()
    candidates = {
        'matrix': Rotation.from_matrix(r.as_matrix()),
        'quaternion': Rotation.from_quat(q),
        'negative quaternion': Rotation.from_quat(-q),
        'rotation vector': Rotation.from_rotvec(r.as_rotvec()),
        'Euler angles': Rotation.from_euler('xyz', r.as_euler('xyz')),
    }
    for name, candidate in candidates.items():
        error = rotation_error(r, candidate)
        print(f'{name:20s}: {error:.2e} rad')
        assert error < TOL
    print('\nEXP-002: PASS')


if __name__ == '__main__':
    main()
