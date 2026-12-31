import numpy as np
from scipy.spatial.transform import Rotation


TOL = 1e-12
NAMES = (
    'pelvis', 'chest', 'right_shoulder', 'right_elbow', 'right_wrist',
    'left_shoulder', 'left_elbow', 'left_wrist',
)
PARENTS = (-1, 0, 1, 2, 3, 1, 5, 6)
OFFSETS = np.array([
    [0.0, 0.0, 0.0],
    [0.0, 0.0, 0.45],
    [0.18, 0.0, 0.0],
    [0.0, 0.25, 0.0],
    [0.0, 0.25, 0.0],
    [-0.18, 0.0, 0.0],
    [0.0, 0.25, 0.0],
    [0.0, 0.25, 0.0],
])


def forward_kinematics(angles):
    local = np.repeat(np.eye(4)[None, :, :], len(NAMES), axis=0)
    local[:, :3, 3] = OFFSETS
    for name, (axis, angle) in angles.items():
        i = NAMES.index(name)
        local[i, :3, :3] = Rotation.from_euler(
            axis, angle, degrees=True
        ).as_matrix()

    world = np.empty_like(local)
    for i, parent in enumerate(PARENTS):
        world[i] = local[i] if parent == -1 else world[parent] @ local[i]
    return local, world


def fmt(v):
    return np.array2string(np.round(v, 6) + 0.0, precision=6)


def main():
    shoulder = {'right_shoulder': ('z', -90)}
    elbow = {**shoulder, 'right_elbow': ('x', 90)}
    wrist = {**elbow, 'right_wrist': ('y', 90)}
    cases = [
        ('A. Rest', {}, [[0.18, 0.25, 0.45], [0.18, 0.50, 0.45]], [0, 0, 1]),
        ('B. Shoulder', shoulder, [[0.43, 0.0, 0.45], [0.68, 0.0, 0.45]], [0, 0, 1]),
        ('C. Elbow', elbow, [[0.43, 0.0, 0.45], [0.43, 0.0, 0.70]], [-1, 0, 0]),
        ('D. Wrist', wrist, [[0.43, 0.0, 0.45], [0.43, 0.0, 0.70]], [0, -1, 0]),
    ]
    rest_local, rest_world = forward_kinematics({})
    previous_local, previous_world = rest_local, rest_world
    expected_lengths = np.linalg.norm(OFFSETS[1:], axis=1)
    for k, (label, angles, expected_positions, expected_normal) in enumerate(cases):
        local, world = forward_kinematics(angles)
        positions = world[:, :3, 3]
        normal = world[4, :3, 2]
        position_error = np.max(np.linalg.norm(
            positions[3:5] - expected_positions, axis=1
        ))
        normal_error = np.linalg.norm(normal - expected_normal)
        lengths = np.linalg.norm(positions[1:] - positions[list(PARENTS[1:])], axis=1)
        length_error = np.max(np.abs(lengths - expected_lengths))
        local_error = max(np.max(np.abs(
            np.linalg.inv(world[parent]) @ world[i] - local[i]
        )) for i, parent in enumerate(PARENTS) if parent != -1)
        left_error = np.max(np.abs(world[5:] - rest_world[5:]))
        if k:
            changed = k + 1  # shoulder=2, elbow=3, wrist=4
            others = np.arange(len(NAMES)) != changed
            assert np.allclose(local[others], previous_local[others], atol=TOL, rtol=0)
            assert np.allclose(world[:changed], previous_world[:changed], atol=TOL, rtol=0)
            assert np.allclose(positions[changed], previous_world[changed, :3, 3], atol=TOL, rtol=0)
        previous_local, previous_world = local, world

        print(label)
        print(f'  elbow={fmt(positions[3])}, wrist={fmt(positions[4])}')
        print(f'  palm normal={fmt(normal)}')
        print(f'  position error={position_error:.2e} m, normal error={normal_error:.2e}')
        print(f'  link length error={length_error:.2e} m')
        print(f'  local recovery max component error={local_error:.2e}')
        print(f'  left branch max component error={left_error:.2e}')
        assert max(position_error, normal_error, length_error, local_error, left_error) < TOL

    print('\nEXP-003: PASS')


if __name__ == '__main__':
    main()
