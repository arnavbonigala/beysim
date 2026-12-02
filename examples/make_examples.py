from pathlib import Path
import numpy as np, trimesh

def rev(profile, n=96):
    p = np.array(profile + [profile[0]], float)
    return trimesh.creation.revolve(p, sections=n)

def cyl(r, z0, z1):
    m = trimesh.creation.cylinder(r, z1 - z0); m.apply_translation([0, 0, (z0 + z1) / 2]); return m

def save(d, parts):
    d.mkdir(parents=True, exist_ok=True)
    for n, m in parts.items():
        assert m.is_watertight, n
        m.export(d / f'{n}.stl')

here = Path(__file__).parent
tip = trimesh.creation.icosphere(4, 1.2); tip.apply_translation([0, 0, 1.2])
save(here / 'azrael', {
    'tip': tip,
    'lower': rev([(3, 2.4), (5.5, 2.4), (16, 7.2), (16, 13.6), (7, 13.6), (7, 17.4), (3, 17.4)]),
    'rim': rev([(16, 7.2), (20, 8.9), (22, 9.7), (22, 12.8), (16, 12.8)]),
    'dome': rev([(16, 12.8), (22, 12.8), (22, 13.6), (13, 20.5), (7.2, 20.5), (7.2, 13.6), (16, 13.6)]),
    'armor': rev([(22, 9.9), (22.5, 9.9), (22.5, 12.6), (22, 12.6)]),
    'face': cyl(9, 22.5, 24),
})
blades = []
for k in range(3):
    b = trimesh.creation.box([4, 5, 7]); b.apply_translation([20, 0, 9.5])
    b.apply_transform(trimesh.transformations.rotation_matrix(2 * np.pi * k / 3, [0, 0, 1])); blades.append(b)
save(here / 'striker', {
    'tip': cyl(2.5, 0, 2.2),
    'hub': rev([(3, 2.2), (8, 2.2), (12, 6), (12, 14), (3, 14)]),
    'wheel': rev([(12, 6), (18, 6), (18, 13), (12, 13)]),
    'blades': trimesh.util.concatenate(blades),
    'face': cyl(9, 22.5, 24),
})
