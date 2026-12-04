import json, math, os, re
from pathlib import Path
import numpy as np
from scipy.interpolate import PchipInterpolator
import library as L

G = 9.81
SHAPES = ('bowl', 'cone', 'flat', 'profile')
FEATURES = dict(ridge=('r', 'height', 'width'), dimple=('r', 'depth'), bumps=('n', 'r', 'height', 'width'),
                slope_tilt=('deg', 'dir'), grip_zones=('r0', 'r1', 'grip'))


def folder():
    return Path(os.environ.get('BEYSIM_HOME', Path.home() / 'beysim')) / 'stadiums'


def lookup(name):
    if name in L.STADIUMS:
        return dict(L.STADIUMS[name])
    f = folder() / f'{name}.json'
    if re.fullmatch(r'[A-Za-z0-9_-]{1,40}', str(name)) and f.exists():
        return json.loads(f.read_text(encoding='utf-8'))
    raise ValueError(f'unknown stadium "{name}". Known: {", ".join(n for n, _ in names())}')


def names():
    user = sorted(f.stem for f in folder().glob('*.json')) if folder().exists() else []
    return [(n, True) for n in L.STADIUMS] + [(n, False) for n in user if n not in L.STADIUMS]


def items(v):
    return [] if not v else [v] if isinstance(v, dict) else list(v)


def resolve(st=None):
    if isinstance(st, str):
        s = lookup(st)
    else:
        st = st or {}
        s = lookup(st.get('preset', 'classic'))
        s.update({k: v for k, v in st.items() if k != 'preset'})
    if s.get('shape', 'bowl') not in SHAPES:
        raise ValueError(f'stadium shape must be one of {", ".join(SHAPES)}')
    if s.get('shape') == 'profile':
        p = np.asarray(s.get('profile'), float)
        if p.ndim != 2 or p.shape[1] != 2 or len(p) < 2 or p[0, 0] != 0 or np.any(np.diff(p[:, 0]) <= 0):
            raise ValueError('profile must be [[r_mm, z_mm], ...] with r starting at 0 and strictly increasing')
        s['radius'], s['depth'] = float(p[-1, 0]), float(p[-1, 1])
    for k, keys in FEATURES.items():
        for f in items(s.get(k)):
            if not isinstance(f, dict) or any(not isinstance(f.get(x), (int, float)) for x in keys):
                raise ValueError(f'{k} needs numeric {", ".join(keys)}')
    if s['radius'] <= 0 or s['grip'] <= 0 or any(z['grip'] <= 0 for z in items(s.get('grip_zones'))):
        raise ValueError('radius and grip must be positive')
    return s


def win(x, w):
    return np.where(np.abs(x) < w / 2, np.cos(np.pi * x / w) ** 2, 0.0)


def base_z(s, r):
    R, d = s['radius'] / 1e3, s['depth'] / 1e3
    x = np.clip(np.asarray(r, float) / R, 0, 1)
    if s['shape'] == 'profile':
        p = np.asarray(s['profile'], float)
        return PchipInterpolator(p[:, 0], p[:, 1])(x * p[-1, 0]) / 1e3
    if s['shape'] == 'cone':
        c = .08
        return d * (np.sqrt(x ** 2 + c * c) - c) / (math.sqrt(1 + c * c) - c)
    if s['shape'] == 'flat':
        e = .25
        return np.where(x < 1 - e, 0, d * (1 - np.sqrt(np.clip(1 - ((x - 1 + e) / e) ** 2, 0, 1))))
    return d * x ** 2


def floor_z(s, r):
    rm = np.asarray(r, float) * 1e3
    z = base_z(s, r)
    for g in items(s.get('ridge')):
        z = z + g['height'] / 1e3 * win(rm - g['r'], g['width'])
    for d in items(s.get('dimple')):
        z = z - d['depth'] / 1e3 * win(rm, 2 * d['r'])
    return z


def height(s, x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    z = floor_z(s, np.hypot(x, y))
    for b in items(s.get('bumps')):
        for k in range(int(b['n'])):
            a = 2 * math.pi * k / b['n'] + math.radians(b.get('phase', 0))
            z = z + b['height'] / 1e3 * win(np.hypot(x * 1e3 - b['r'] * math.cos(a), y * 1e3 - b['r'] * math.sin(a)), b['width'])
    return z


def surface(s, X, Y):
    R, top = s['radius'] / 1e3, (s['depth'] + s['wall']) / 1e3
    r = np.hypot(X, Y)
    z = np.where(r < R, np.minimum(height(s, X, Y), top), top)
    pl = pocket_list(s)
    if pl:
        ang = np.degrees(np.arctan2(Y, X)) % 360
        for c, w in pl:
            dang = np.abs((ang - c + 180) % 360 - 180)
            z = np.where((r >= R) & (dang < w / 2), s['depth'] / 1e3, z)
    return z


def pocket_list(s):
    if s.get('pocket_at'):
        return [(float(c), float(w)) for c, w in s['pocket_at']]
    return [(360 * k / s['pockets'], float(s['pocket_width'])) for k in range(int(s.get('pockets') or 0))]


def fine(s):
    return any(s.get(k) for k in ('ridge', 'dimple', 'bumps')) or s['shape'] == 'profile'


def heightfield(s, N=None):
    N = N or (241 if fine(s) else 121)
    Lh = s['radius'] / 1e3 * 1.12
    x = np.linspace(-Lh, Lh, N)
    z = surface(s, *np.meshgrid(x, x))
    top, z0 = (s['depth'] + s['wall']) / 1e3, min(float(z.min()), 0.0)
    return (z - z0) / (top - z0), Lh, top - z0, z0


def gravity(s):
    t = s.get('slope_tilt') or {}
    a, d = math.radians(t.get('deg', 0)), math.radians(t.get('dir', 0))
    return [G * math.sin(a) * math.cos(d), G * math.sin(a) * math.sin(d), -G * math.cos(a)]


def grip_at(s, r):
    rm = r * 1e3
    return next((z['grip'] for z in items(s.get('grip_zones')) if z['r0'] <= rm < z['r1']), s['grip'])


def apply_grip(M, D, info, s):
    for I in info:
        if 'tips' not in I:
            I['tips'] = [(g, M.geom_friction[g, :2].copy()) for g in range(M.ngeom)
                         if M.body_rootid[M.geom_bodyid[g]] == I['bid'] and (M.geom(g).name or '').endswith('_t')]
        k = grip_at(s, math.hypot(*D.qpos[I['q']:I['q'] + 2])) / s['grip']
        for g, f in I['tips']:
            M.geom_friction[g, :2] = f * k


def features(s):
    out = [dict(type=k, **f) for k in ('ridge', 'dimple', 'bumps', 'grip_zones') for f in items(s.get(k))]
    pl = pocket_list(s)
    if pl:
        out.append(dict(type='pockets', n=len(pl), width=max(w for _, w in pl), widths=[w for _, w in pl], centers=[c for c, _ in pl]))
    if s.get('slope_tilt'):
        out.append(dict(type='slope_tilt', **s['slope_tilt']))
    if s.get('rail'):
        out.append(dict(type='rail', r=s['rail']['r'], gaps=s['rail'].get('gaps') or []))
    return out


def profile(s, grid=64, samples=121):
    R = s['radius']
    r = np.linspace(0, R, samples)
    Lh = R * 1.12
    x = np.linspace(-Lh, Lh, grid) / 1e3
    z = surface(s, *np.meshgrid(x, x)) * 1e3
    return dict(spec=s, radius=R, depth=s['depth'], wall=s['wall'], top=s['depth'] + s['wall'],
                section=np.round(np.c_[r, floor_z(s, r / 1e3) * 1e3], 3).tolist(),
                grid=dict(n=grid, extent=round(Lh, 3), z=np.round(z, 3).tolist()),
                features=features(s), gravity=[round(g, 5) for g in gravity(s)])


def save(name, spec):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', str(name)) or name in L.STADIUMS:
        raise ValueError('stadium name must be 1-40 letters, digits, - or _, and not a built-in preset name')
    s = resolve(spec)
    given = spec if isinstance(spec, dict) else {}
    s['label'] = given.get('label', name)
    s['source'] = given.get('source', 'user')
    heightfield(s, 16)
    folder().mkdir(parents=True, exist_ok=True)
    (folder() / f'{name}.json').write_text(json.dumps(s, indent=1), encoding='utf-8')
    return dict(name=name, spec=s)


def listing():
    return [dict(name=n, builtin=b, label=(s := lookup(n)).get('label', n), source=s.get('source', 'user' if not b else ''), spec=s) for n, b in names()]
