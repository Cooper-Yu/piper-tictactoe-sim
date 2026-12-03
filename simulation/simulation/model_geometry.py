"""Original geometric construction from prior self-authored holder and reference dimensions."""
import struct
from pathlib import Path
import numpy as np


def taper_stl(section, output):
    rings = [np.array([[-a, -b, z], [a, -b, z], [a, b, z], [-a, b, z]])
             for z, a, b in [(section['z0'], section['a0'], section['b0']),
                              (section['z1'], section['a1'], section['b1'])]]
    triangles = []
    for i in range(4):
        k = (i+1) % 4
        triangles += [[rings[0][i], rings[0][k], rings[1][k]],
                      [rings[0][i], rings[1][k], rings[1][i]]]
    triangles += [[rings[0][0], rings[0][2], rings[0][1]],
                  [rings[0][0], rings[0][3], rings[0][2]],
                  [rings[1][0], rings[1][1], rings[1][2]],
                  [rings[1][0], rings[1][2], rings[1][3]]]
    with Path(output).open('wb') as stream:
        stream.write(b'Independent procedural holder/pen geometry'.ljust(80, b' '))
        stream.write(struct.pack('<I', len(triangles)))
        for triangle in triangles:
            a, b, c = np.array(triangle)
            normal = np.cross(b-a, c-a)
            normal /= np.linalg.norm(normal)
            stream.write(struct.pack('<12fH', *normal, *a, *b, *c, 0))
