"""Tree FK and position Jacobian with explicit sequential rotation axes."""
from dataclasses import dataclass
import numpy as np
from .rotations import axis_rotation
from .transforms import inverse, transform


@dataclass
class FKState:
    local: np.ndarray
    world: np.ndarray
    origins: np.ndarray
    axes: np.ndarray

    @property
    def positions(self):
        return self.world[:, :3, 3]


def forward(model, q, root=None):
    q = np.asarray(q, dtype=float)
    if q.shape != (model.ndof,):
        raise ValueError('q shape does not match model DOFs')
    local = np.array([b.rest for b in model.bones])
    world = np.empty_like(local)
    origins = np.empty((model.ndof, 3))
    axes = np.empty_like(origins)
    root = np.eye(4) if root is None else np.asarray(root, dtype=float)
    j = 0
    for i, bone in enumerate(model.bones):
        if i == 0:
            local[i] = world[i] = root
            continue
        T = world[bone.parent] @ local[i]
        while j < model.ndof and model.dofs[j][0] == i:
            axis = model.dofs[j][1]
            origins[j] = T[:3,3]
            axes[j] = T[:3,:3] @ axis
            T = T @ transform(axis_rotation(axis, q[j]))
            j += 1
        world[i] = T
        local[i] = inverse(world[bone.parent]) @ T
    return FKState(local, world, origins, axes)


def position_task(model, q, names, root=None):
    return forward(model, q, root).positions[[model.index[n] for n in names]].ravel()


def position_jacobian(model, state, names):
    J = np.zeros((3*len(names), model.ndof))
    for row, name in enumerate(names):
        i = model.index[name]
        for j, (bone, _) in enumerate(model.dofs):
            if bone in model.ancestors[i]:
                J[3*row:3*row+3,j] = np.cross(state.axes[j], state.positions[i]-state.origins[j])
    return J


def finite_difference(task, q, h=1e-6):
    q = np.asarray(q, dtype=float)
    return np.column_stack([(task(q+h*b)-task(q-h*b))/(2*h) for b in np.eye(len(q))])
