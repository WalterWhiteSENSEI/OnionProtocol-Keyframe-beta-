"""Static tree, rigid rest transforms and ordered local revolute axes."""
from dataclasses import dataclass
import numpy as np
from .transforms import transform


@dataclass
class Bone:
    name: str
    parent: int
    rest: np.ndarray
    axes: tuple = ()


class Skeleton:
    def __init__(self, bones):
        self.bones = tuple(bones)
        self.index = {b.name: i for i, b in enumerate(self.bones)}
        if not self.bones or len(self.index) != len(self.bones):
            raise ValueError('nonempty skeleton with unique names required')
        self.dofs = []
        for i, b in enumerate(self.bones):
            if (i == 0 and b.parent != -1) or (i > 0 and not 0 <= b.parent < i):
                raise ValueError('single root and parent-before-child order required')
            if i == 0 and b.axes:
                raise ValueError('root pose is an external input, not a DOF')
            b.rest = np.array(b.rest, dtype=float, copy=True)
            if b.rest.shape != (4, 4):
                raise ValueError('rest transform must be 4x4')
            R = b.rest[:3, :3]
            if not np.allclose(b.rest[3], [0,0,0,1]) or not np.allclose(R.T @ R, np.eye(3)) or not np.isclose(np.linalg.det(R), 1):
                raise ValueError('rest transform must be rigid SE(3)')
            if i == 0 and not np.allclose(b.rest, np.eye(4)):
                raise ValueError('root rest transform must be identity')
            for axis in b.axes:
                a = np.asarray(axis, dtype=float)
                if a.shape != (3,) or not np.isfinite(a).all() or np.linalg.norm(a) == 0:
                    raise ValueError('invalid local rotation axis')
                self.dofs.append((i, a / np.linalg.norm(a)))
        self.dofs = tuple(self.dofs)
        self.ancestors = []
        for i, b in enumerate(self.bones):
            self.ancestors.append({i} if b.parent == -1 else self.ancestors[b.parent] | {i})

    @property
    def ndof(self):
        return len(self.dofs)


def upper_body_model():
    """Synthetic EXP-005 model, not a calibrated Koikatu skeleton."""
    X, _, Z = np.eye(3)
    specs = [
        ('pelvis', -1, [0,0,0], ()), ('chest', 0, [0,0,.45], (Z,)),
        ('right_shoulder', 1, [.18,0,0], (Z,X)),
        ('right_elbow', 2, [0,.25,0], (X,)), ('right_wrist', 3, [0,.25,0], ()),
        ('left_shoulder', 1, [-.18,0,0], (Z,X)),
        ('left_elbow', 5, [0,.25,0], (X,)), ('left_wrist', 6, [0,.25,0], ())]
    return Skeleton(Bone(n,p,transform(translation=t),axes) for n,p,t,axes in specs)
