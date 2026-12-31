import numpy as np
from scipy.spatial.transform import Rotation


# Internal body frame: x right, y forward, z up. Units: metres.
# Rows hold shoulder, elbow and wrist positions.
body = np.array([
    [0.18, 0.00, 0.45],
    [0.38, 0.12, 0.32],
    [0.30, 0.35, 0.42],
])

relative = body[2] - body[0]
distance = np.linalg.norm(relative)
tolerance = 1e-12


def evaluate(name, rotation, translation):
    # Row storage is the transpose of the column-vector convention.
    world = body @ rotation.T + translation
    recovered = (world - translation) @ rotation
    recovered_relative = recovered[2] - recovered[0]
    world_relative = world[2] - world[0]

    roundtrip_error = np.max(np.linalg.norm(recovered - body, axis=1))
    relative_error = np.linalg.norm(recovered_relative - relative)
    distance_error = abs(np.linalg.norm(world_relative) - distance)

    print(f"{name}:")
    print(f"  body relative: {recovered_relative}")
    print(f"  world relative: {world_relative}")
    print(f"  world vertical difference: {world_relative[2]:+.6f} m")
    print(f"  shoulder-wrist distance: {np.linalg.norm(world_relative):.6f} m")
    print(f"  roundtrip error: {roundtrip_error:.2e} m")
    print(f"  relative error: {relative_error:.2e} m")
    print(f"  distance error: {distance_error:.2e} m")

    assert roundtrip_error < tolerance
    assert relative_error < tolerance
    assert distance_error < tolerance
    return world_relative[2]


def main():
    np.set_printoptions(precision=6, suppress=True)
    identity = np.eye(3)
    translation = np.array([1.0, 2.0, 0.5])
    yaw = Rotation.from_euler("z", 90, degrees=True).as_matrix()
    tilt = Rotation.from_euler("x", 90, degrees=True).as_matrix()

    initial_height = evaluate("Initial", identity, np.zeros(3))
    yaw_height = evaluate("Yaw + translation", yaw, translation)
    tilt_height = evaluate("Tilt + translation", tilt, translation)

    assert abs(initial_height - yaw_height) < tolerance
    assert abs(initial_height - tilt_height) > tolerance
    print("EXP-001: PASS")


if __name__ == "__main__":
    main()
