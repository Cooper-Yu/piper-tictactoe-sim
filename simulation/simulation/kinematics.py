"""Independent numerical FK/IK from the MIT upstream Piper URDF; metres/radians."""
import math
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
URDF = ROOT / 'vendor/piper_ros/src/piper_description/urdf/piper_no_gripper_description.urdf'


def rotation(axis, angle):
    axis = np.asarray(axis, dtype=float)
    axis /= np.linalg.norm(axis)
    x, y, z = axis
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle)*skew + (1-math.cos(angle))*(skew @ skew)


def transform(xyz, rpy):
    result = np.eye(4)
    result[:3, :3] = (rotation([0, 0, 1], rpy[2]) @ rotation([0, 1, 0], rpy[1])
                      @ rotation([1, 0, 0], rpy[0]))
    result[:3, 3] = xyz
    return result


class Arm:
    def __init__(self):
        root = ET.parse(URDF).getroot()
        self.origins, self.axes, self.limits = [], [], []
        for number in range(1, 7):
            joint = root.find(f"joint[@name='joint{number}']")
            origin, limit = joint.find('origin'), joint.find('limit')
            self.origins.append(transform(*[list(map(float, origin.get(key, '0 0 0').split()))
                                           for key in ('xyz', 'rpy')]))
            self.axes.append(list(map(float, joint.find('axis').get('xyz').split())))
            self.limits.append([float(limit.get('lower')), float(limit.get('upper'))])
        self.limits = np.array(self.limits)
        overrides = json.loads((ROOT/'config/scene.json').read_text()).get('robot', {}).get('joint_upper_limits', {})
        for number in range(1, 7):
            if f'joint{number}' in overrides:
                upper = overrides[f'joint{number}']
                if not self.limits[number-1, 0] < upper <= self.limits[number-1, 1]:
                    raise ValueError('Joint limit overrides may only tighten the public model')
                self.limits[number-1, 1] = upper

    def fk(self, joints):
        result = np.eye(4)
        for origin, axis, angle in zip(self.origins, self.axes, joints):
            turn = np.eye(4)
            turn[:3, :3] = rotation(axis, angle)
            result = result @ origin @ turn
        return result

    def ik(self, xyz, seed=None):
        """Solve a downward tool pose; do not use simulated truth in application calibration."""
        desired = np.diag([-1., 1., -1.])
        xyz = np.asarray(xyz)

        def error(q):
            pose = self.fk(q)
            return np.r_[xyz-pose[:3, 3], .15*(desired-pose[:3, :3]).flatten()]

        seeds = [np.array(seed)] if seed is not None else []
        seeds += [np.array([0., .8, -.8, 0., .8, 0.]),
                  np.array([0., 1.3, -1., 0., 1.2, 0.])]
        rng = np.random.default_rng(20261201)
        seeds += list(rng.uniform(self.limits[:, 0], self.limits[:, 1], size=(16, 6)))
        for q in seeds:
            for _ in range(250):
                e = error(q)
                pose = self.fk(q)
                if np.linalg.norm(e[:3]) < 2e-5 and np.linalg.norm(pose[:3, :3]-desired) < .002:
                    return q
                jacobian = np.column_stack([(error(q+np.eye(6)[j]*1e-5)-e)/1e-5
                                            for j in range(6)])
                delta = -np.linalg.solve(jacobian.T @ jacobian+np.eye(6)*1e-5, jacobian.T @ e)
                q = np.clip(q+np.clip(delta, -.12, .12), self.limits[:, 0]+.001,
                            self.limits[:, 1]-.001)
        raise RuntimeError(f'No downward IK for {xyz.tolist()}')
