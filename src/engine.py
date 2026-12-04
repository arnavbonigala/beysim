import copy, hashlib, json, math, os, tomllib
from pathlib import Path
import numpy as np
import trimesh, mujoco
from scipy.spatial import cKDTree
import library as L
import stadium as S
from stadium import floor_z, heightfield
import launcher as LA
import gimmicks as GM

G = 9.81
CACHE = Path(os.environ.get('BEYSIM_CACHE', Path.home() / '.beysim' / 'cache'))
QUALITY = {'fast': (1e-4, .004), 'normal': (5e-5, .002), 'fine': (2.5e-5, .002)}
COLORS = ['#1F6FEB', '#D7263D', '#12A150', '#C98A00', '#8A3FFC', '#00A3A3']


def read_cfg(folder):
    folder = Path(folder)
    if (folder / 'bey.toml').exists():
        return tomllib.loads((folder / 'bey.toml').read_text(encoding='utf-8'))
    return json.loads((folder / 'bey.json').read_text(encoding='utf-8'))


def material(spec):
    if isinstance(spec, str):
        if spec not in L.MATERIALS:
            raise ValueError(f'unknown material "{spec}". Options: {", ".join(L.MATERIALS)}')
        return dict(L.MATERIALS[spec], name=spec)
    m = dict(density=1.2, friction=.3, E=2.5, metal=False, process='sla', yield_mpa=40, brittle=False, label='Custom')
    m.update(spec)
    return dict(m, name=m.get('name', 'custom'))


def light(mesh, faces=20000):
    if len(mesh.faces) <= faces:
        return mesh
    try:
        return mesh.simplify_quadric_decimation(face_count=faces)
    except Exception:
        return mesh


_FUNCS = dict(sqrt=math.sqrt, sin=lambda d: math.sin(math.radians(d)), cos=lambda d: math.cos(math.radians(d)), tan=lambda d: math.tan(math.radians(d)),
              pi=math.pi, min=min, max=max, abs=abs, round=round)


def safe_eval(expr, names):
    import ast, operator as op
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Mod: op.mod, ast.Pow: op.pow, ast.FloorDiv: op.floordiv}
    funcs = {k: v for k, v in _FUNCS.items() if callable(v)}

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id in names:
                return float(names[n.id])
            if n.id == 'pi':
                return math.pi
            raise ValueError(f'"{expr}" uses an unknown variable "{n.id}"')
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 16 or abs(a) > 1e6):
                raise ValueError(f'"{expr}": powers are limited to exponents up to 16')
            return ops[type(n.op)](a, b)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in funcs and not n.keywords:
            return float(funcs[n.func.id](*[ev(x) for x in n.args]))
        if isinstance(n, ast.Call):
            raise ValueError(f'"{expr}": only {", ".join(funcs)} are allowed as functions')
        raise ValueError(f'"{expr}" uses something other than arithmetic, variables and functions')
    try:
        out = ev(ast.parse(str(expr), mode='eval'))
    except ValueError:
        raise
    except (SyntaxError, ZeroDivisionError, TypeError, OverflowError, RecursionError) as e:
        raise ValueError(f'"{expr}" could not be worked out: {e.__class__.__name__.replace("Error", "").lower() or "error"} ({e})')
    if not math.isfinite(out):
        raise ValueError(f'"{expr}" is not a finite number')
    return out


def resolve_vars(cfg):
    raw = cfg.get('variables') or {}
    names = {}
    for k, v in raw.items():
        names[k] = safe_eval(v[1:], names) if isinstance(v, str) and v.startswith('=') else float(v)

    def walk(x):
        if isinstance(x, str) and x.startswith('='):
            return float(safe_eval(x[1:], names))
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x
    for key in ('parts', 'modes', 'moves', 'spinout_rpm', 'drag'):
        if key in cfg:
            cfg[key] = walk(cfg[key])
    return names


def mass_table(b):
    s = stats(b)
    rows = []
    for p in b['parts']:
        m = p['mesh']
        I = m.moment_inertia * p['rho']
        ev = np.linalg.eigvalsh(I) if p['m'] > 0 else np.zeros(3)
        rows.append(dict(name=p['name'], mass=round(p['m'], 4), volume=round(abs(m.volume), 2), density=round(p['rho'] * 1000, 4),
                         com=np.round(p['c'], 3).tolist(), inertia=np.round(I, 2).tolist(), principal=np.round(ev, 2).tolist(),
                         area=round(m.area, 1), bounds=np.round(m.bounds, 3).tolist(), faces=len(m.faces), watertight=bool(m.is_watertight)))
    ev, evec = np.linalg.eigh(s['I'])
    return dict(parts=rows, total=dict(mass=round(s['M'], 4), com=np.round(s['C'], 4).tolist(), inertia=np.round(s['I'], 2).tolist(),
                                       principal=np.round(ev, 2).tolist(), axes=np.round(evec.T, 5).tolist(),
                                       gyration=[round(math.sqrt(max(e, 0) / s['M']), 3) for e in ev],
                                       wcrit_rpm=round(s['wcrit'] * 60 / 2 / math.pi), wobble_rpm=round(s['wout'] * 60 / 2 / math.pi),
                                       radius=round(s['R'], 3), height=round(s['H'], 3)))


def collision_scene(b, env=None):
    env = env or dict(floor_E=2.3, grip=1.0, **calibration())
    scene = trimesh.Scene()
    for p in b['parts']:
        if p['role'] == 'tip':
            tc = tip_contact(p, stats(b)['M'] / 1e3 * G, env['floor_E'], env['grip'], env['flat_scale'], env['point_scale'])
            sph = trimesh.creation.icosphere(2, tc['size'])
            sph.apply_translation([tc['xy'][0], tc['xy'][1], tc['zb'] + tc['size']])
            scene.add_geometry(sph, node_name=p['name'] + '__contact', geom_name=p['name'] + '__contact')
            continue
        hs = hulls(p['mesh'])
        mesh = trimesh.util.concatenate([trimesh.convex.convex_hull(h) for h in hs])
        scene.add_geometry(mesh, node_name=p['name'], geom_name=p['name'] + '__hulls')
    return scene


def load_bey(src, folder=None):
    if isinstance(src, (str, Path)):
        folder = Path(src)
        cfg = read_cfg(folder)
    else:
        cfg, folder = copy.deepcopy(src), Path(folder or '.')
    resolve_vars(cfg)
    mode = cfg.pop('mode', None)
    raw = copy.deepcopy(cfg) if cfg.get('triggers') else None
    if mode:
        if mode not in cfg.get('modes', {}):
            raise ValueError(f'{cfg.get("name")} has no mode "{mode}". Modes: {", ".join(cfg.get("modes", {})) or "none"}')
        for pn, spec in cfg['modes'][mode].items():
            if spec is None:
                cfg['parts'].pop(pn, None)
            else:
                merged = dict(cfg['parts'].get(pn, {}), **spec)
                if isinstance(spec.get('params'), dict):
                    merged['params'] = dict(cfg['parts'].get(pn, {}).get('params', {}), **spec['params'])
                cfg['parts'][pn] = {k: v for k, v in merged.items() if v is not None and v is not False}
    if not cfg.get('parts'):
        raise ValueError(f'{cfg.get("name", folder.name)} has no parts')
    up = {'z': np.eye(4), 'y': trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]),
          'x': trimesh.transformations.rotation_matrix(-math.pi / 2, [0, 1, 0])}[cfg.get('up', 'z')]
    parts, files = [], []
    for name, p in cfg['parts'].items():
        if p.get('hidden'):
            continue
        if p.get('profile'):
            m = L.revolve(p['profile'])
            m.apply_translation([0, 0, p.get('profile_base', 0)])
            tdef = L.TEMPLATES.get(p.get('template'), {})
        elif 'file' in p:
            f = folder / p['file']
            if not f.exists():
                raise FileNotFoundError(f'part "{name}": file {f} not found')
            m = trimesh.load(f, force='mesh')
            m.apply_transform(up)
            files.append(m)
            tdef = {}
        elif 'template' in p:
            m = L.make(p['template'], p.get('params'))
            tdef = L.TEMPLATES[p['template']]
        elif p.get('features'):
            m, tdef = trimesh.Trimesh(), {}
        else:
            raise ValueError(f'part "{name}" needs a file, a template or features')
        mat = material(p.get('material', tdef.get('material', 'steel')))
        parts.append(dict(name=name, mesh=m, spec=p, mat=mat, tdef=tdef))
    if files:
        R = max(np.hypot(*m.vertices[:, :2].T).max() for m in files)
        scale = {'mm': 1, 'cm': 10, 'm': 1000, 'in': 25.4}[cfg['units']] if 'units' in cfg else (1000 if R < .1 else 10 if R < 5 else 1)
        for m in files:
            m.apply_scale(scale)
    if any(p['spec'].get('features') for p in parts):
        import cad
        raw = {p['name']: p['mesh'].copy() for p in parts}
        for p in parts:
            if p['spec'].get('features'):
                p['mesh'] = cad.build_part(p['spec'], folder, p['mesh'], raw, p['name'])
    for p in parts:
        if 'rotate' in p['spec'] and not p['spec'].get('profile'):
            rx, ry, rz = (math.radians(a) for a in p['spec']['rotate'])
            p['mesh'].apply_transform(trimesh.transformations.euler_matrix(rx, ry, rz))
        if p['spec'].get('center'):
            c = p['mesh'].center_mass if p['mesh'].is_watertight else p['mesh'].bounds.mean(axis=0)
            p['mesh'].apply_translation([-c[0], -c[1], 0])
        if p['spec'].get('worn'):
            import wear
            p['mesh'] = wear.cut(p['mesh'], p['spec']['worn'])
        p['z_pre'] = float(p['mesh'].bounds[0][2])
    order = cfg.get('stack')
    if order:
        missing = [n for n in order if n not in {p['name'] for p in parts}]
        if missing and not all(cfg['parts'].get(n, {}).get('hidden') for n in missing):
            raise ValueError(f'stack lists unknown parts: {", ".join(missing)}')
        seq = [p for n in order for p in parts if p['name'] == n]
    else:
        seq = sorted([p for p in parts if p['tdef'].get('slot') is not None and 'offset' not in p['spec'] and 'attach' not in p['spec']], key=lambda p: p['tdef']['slot'])
    z = 0.0
    for p in seq:
        p['mesh'].apply_translation([0, 0, z - p['mesh'].bounds[0][2] - p['spec'].get('nest', 0)])
        z = p['mesh'].bounds[1][2]
    names = {p['name']: p for p in parts}
    for p in parts:
        host = p['spec'].get('attach')
        if host:
            if host not in names:
                raise ValueError(f'part "{p["name"]}" attaches to unknown part "{host}"')
            p['mesh'].apply_translation([0, 0, names[host]['mesh'].bounds[0][2] - p['mesh'].bounds[0][2]])
        if 'offset' in p['spec']:
            p['mesh'].apply_translation(p['spec']['offset'])
        if 'shift' in p['spec']:
            p['mesh'].apply_translation(p['spec']['shift'])
    zmin = min(p['mesh'].bounds[0][2] for p in parts)
    for p in parts:
        p['mesh'].apply_translation([0, 0, -zmin])
        s, mat = p['spec'], p['mat']
        vol = abs(p['mesh'].volume) if p['mesh'].is_watertight else 0.0
        p['rho'] = (s['mass'] / vol if s.get('mass') and vol else mat['density'] / 1000)
        p['mu'] = s.get('friction', mat['friction'])
        p['process'] = s.get('process', mat['process'])
        p['role'] = s.get('role', p['tdef'].get('role'))
        for k in ('joint', 'channel', 'action', 'impulse', 'impulse_axis', 'torsion', 'contact_r', 'trigger'):
            if k in s:
                p[k] = s[k]
        if 'joint' in p:
            p['joint'] = GM.joint(p['joint'])
    if not any(p['role'] == 'tip' for p in parts):
        min(parts, key=lambda p: p['mesh'].bounds[0][2])['role'] = 'tip'
    return dict(name=cfg.get('name', folder.name), cfg=cfg, parts=parts, folder=str(folder), mode=mode, cfg_raw=raw)


def props(parts):
    M, S = 0.0, np.zeros(3)
    for p in parts:
        p['m'] = p['mesh'].volume * p['rho']
        p['c'] = p['mesh'].center_mass
        M += p['m']; S += p['m'] * p['c']
    C = S / M
    I = np.zeros((3, 3))
    for p in parts:
        d = p['c'] - C
        I += p['mesh'].moment_inertia * p['rho'] + p['m'] * (d @ d * np.eye(3) - np.outer(d, d))
    return M, C, I


def deployed_radius(p):
    R = np.hypot(*p['mesh'].vertices[:, :2].T).max()
    j = p.get('joint')
    if j and j.get('throw'):
        ax = np.array(j['axis'], float) / np.linalg.norm(j['axis'])
        for f in np.linspace(0, 1, 11):
            if j['type'] == 'slide':
                v = p['mesh'].vertices + ax * j['throw'] * f
            else:
                T = trimesh.transformations.rotation_matrix(math.radians(j['throw'] * f), ax, j.get('pivot', [0, 0, 0]))
                v = trimesh.transform_points(p['mesh'].vertices, T)
            R = max(R, np.hypot(*v[:, :2].T).max())
    return R


def stats(b):
    if 'stats' in b:
        return b['stats']
    M, C, I = props(b['parts'])
    R = max(deployed_radius(p) for p in b['parts'])
    Iz, Ip = I[2, 2], (I[0, 0] + I[1, 1]) / 2
    wc = 2 * math.sqrt(max(M / 1e3 * G * C[2] / 1e3 * Ip * 1e-9, 0)) / (Iz * 1e-9)
    ev, evec = np.linalg.eigh(I)
    ax = evec[:, np.argmax(np.abs(evec[2]))]
    out = dict(M=M, C=C, I=I, R=R, Iz=Iz, Ip=Ip, wcrit=wc, tilt=math.degrees(math.acos(min(1, abs(ax[2])))),
               H=max(p['mesh'].bounds[1][2] for p in b['parts']))
    so = b['cfg'].get('spinout_rpm')
    out['wout'] = so * 2 * math.pi / 60 if so else 1.5 * wc
    b['stats'] = out
    return out


def wall(mesh, n=3000):
    pts, fi = trimesh.sample.sample_surface(mesh, n, seed=0)
    nrm = mesh.face_normals[fi]
    o = pts - nrm * 1e-4
    loc, ri, _ = mesh.ray.intersects_location(o, -nrm, multiple_hits=False)
    if not len(ri):
        return float('nan'), float('nan')
    d = np.linalg.norm(loc - o[ri], axis=1)
    e = mesh.vertices[mesh.face_adjacency_edges[mesh.face_adjacency_angles > math.radians(20)]]
    if len(e):
        k = np.minimum(np.maximum(np.ceil(np.linalg.norm(e[:, 1] - e[:, 0], axis=1) / .2).astype(int), 1), 200)
        ep = np.concatenate([a + (b - a) * np.linspace(0, 1, n + 1)[:, None] for (a, b), n in zip(e, k)])
        far = cKDTree(ep).query(pts[ri])[0] > .6
        if far.any():
            d = d[far]
    return float(d.min()), float(np.percentile(d, 1))


def dfm(p):
    m, out = p['mesh'], []
    proc = L.PROCESSES.get(p['process'], L.PROCESSES['lpbf'])
    if not m.is_watertight:
        return [dict(level='error', msg='Mesh is not watertight, so volume and mass are unknown. Re-export the part as a closed solid.')]
    if proc['min_wall']:
        wmin, w1 = wall(m)
        lvl = 'error' if w1 < proc['min_wall'] else 'warn' if w1 < proc['good_wall'] else 'ok'
        out.append(dict(level=lvl, msg=f'Thinnest wall {w1:.2f} mm away from edges. {proc["label"]} needs {proc["min_wall"]} mm, aim for {proc["good_wall"]} mm.'))
    if proc['overhang'] and proc['overhang'] < 90:
        sup = {}
        for side, s in (('as modeled', 1), ('flipped', -1)):
            nz, cz = m.face_normals[:, 2] * s, m.triangles_center[:, 2] * s
            sup[side] = float(m.area_faces[(nz < -math.cos(math.radians(proc['overhang']))) & (cz > cz.min() + .05)].sum())
        best = min(sup, key=sup.get)
        out.append(dict(level='warn' if sup[best] > 1 else 'ok', msg=f'Print it {best}: {sup[best]:.0f} mm² of overhang needs support.', orient=best))
    voids = sum(c.volume < 0 for c in m.split(only_watertight=False))
    if voids:
        out.append(dict(level='error' if proc['powder'] else 'warn', msg=f'{voids} sealed internal void(s). ' + ('Powder gets trapped: add a drain hole.' if proc['powder'] else 'Check this is intended.')))
    return out


def rules_for(b, rules=None):
    r = rules or b['cfg'].get('rules', 'open')
    return dict(L.RULESETS[r]) if isinstance(r, str) else dict(L.RULESETS['open'], **r)


def check(b, rules=None, dfm_on=True):
    s = stats(b)
    R = rules_for(b, rules)
    off = math.hypot(*s['C'][:2])
    res = []
    if R.get('max_mass'):
        res.append(dict(ok=s['M'] <= R['max_mass'] + .05, msg=f'Mass {s["M"]:.1f} g (limit {R["max_mass"]:g} g)'))
    if R.get('min_mass'):
        res.append(dict(ok=s['M'] >= R['min_mass'] - .05, msg=f'Mass {s["M"]:.1f} g (minimum {R["min_mass"]:g} g)'))
    if R.get('max_diameter'):
        res.append(dict(ok=2 * s['R'] <= R['max_diameter'] + .05, msg=f'Diameter {2 * s["R"]:.2f} mm with moving parts at full travel (limit {R["max_diameter"]:g} mm)'))
    if R.get('max_height'):
        res.append(dict(ok=s['H'] <= R['max_height'] + .05, msg=f'Height {s["H"]:.1f} mm (limit {R["max_height"]:g} mm)'))
    res.append(dict(ok=off < .05, advice=True, msg=f'Center of mass is {off * 1000:.0f} µm off the spin axis ({off * s["M"]:.2f} g·mm imbalance). Keep it under 50 µm.'))
    res.append(dict(ok=s['tilt'] < .5, advice=True, msg=f'Principal axis tilted {s["tilt"]:.2f}° from the spin axis. Keep it under 0.5°.'))
    chans = [p['channel'] for p in b['parts'] if 'channel' in p]
    if chans:
        res.append(dict(ok=all(1 <= c <= 16 for c in chans), msg=f'Channels used: {", ".join(map(str, sorted(set(chans))))} (1 to 16)'))
    parts = []
    for p in b['parts']:
        d = dfm(p) if dfm_on else []
        parts.append(dict(name=p['name'], material=p['mat']['name'], mass=round(p['m'], 3), process=p['process'],
                          process_label=L.PROCESSES.get(p['process'], {}).get('label', p['process']), role=p['role'],
                          source=p['spec'].get('file') or p['spec'].get('template'), mass_set=bool(p['spec'].get('mass')), dfm=d))
    ok = all(r['ok'] for r in res if not r.get('advice')) and not any(x['level'] == 'error' for p in parts for x in p['dfm'])
    return dict(name=b['name'], ok=ok, rules=res, parts=parts, ruleset=R,
                mass=round(s['M'], 2), diameter=round(2 * s['R'], 2), height=round(s['H'], 2), com_height=round(s['C'][2], 2),
                Iz=round(s['Iz'], 1), Iperp=round(s['Ip'], 1), ratio=round(s['Iz'] / s['Ip'], 3),
                wobble_rpm=round(s['wout'] * 60 / 2 / math.pi), imbalance_gmm=round(off * s['M'], 3), axis_tilt=round(s['tilt'], 3))


def report_md(c):
    L_ = [f'# {c["name"]}', '', f'Status: {"READY" if c["ok"] else "FIX THE ERRORS BELOW"}', '',
          '| part | material | mass g | process |', '|---|---|---|---|']
    L_ += [f'| {p["name"]} | {p["material"]} | {p["mass"]:.2f}{" (set)" if p["mass_set"] else ""} | {p["process_label"]} |' for p in c['parts']]
    L_ += ['', '## Rules and balance', '']
    L_ += [f'- {"PASS" if r["ok"] else "NOTE" if r.get("advice") else "FAIL"} {r["msg"]}' for r in c['rules']]
    L_ += [f'- Center of mass {c["com_height"]} mm above the tip, Iz {c["Iz"]} g·mm², Iz/I⊥ {c["ratio"]}',
           f'- Wobbles out below about {c["wobble_rpm"]} rpm', '', '## Printability', '']
    for p in c['parts']:
        if p['dfm']:
            L_ += [f'**{p["name"]}**'] + [f'- {d["level"].upper()} {d["msg"]}' for d in p['dfm']] + ['']
    L_ += ['Units: millimetres, Z up, Z = 0 at the lowest tip point.']
    return '\n'.join(L_)


def _ok(p):
    return p is not None and len(p.faces) > 0 and abs(p.volume) > 1e-6


def _wedge(a0, a1, R, z0, z1):
    pts = [(0, 0)] + [(R * math.cos(a), R * math.sin(a)) for a in np.linspace(a0, a1, 4)]
    return trimesh.convex.convex_hull(np.array([(x, y, z) for x, y in pts for z in (z0, z1)]))


def sector_hulls(mesh, n=12, tol=1.2, depth=2):
    R = np.hypot(*mesh.vertices[:, :2].T).max() * 1.5 + 1
    z0, z1 = mesh.bounds[0][2] - 1, mesh.bounds[1][2] + 1
    out = []

    def split(piece):
        zm = piece.bounds.mean(axis=0)[2]
        r = np.hypot(*piece.vertices[:, :2].T)
        cyl = trimesh.creation.cylinder((r.min() + r.max()) / 2, z1 - z0 + 2, sections=64)
        cyl.apply_translation([0, 0, (z0 + z1) / 2])
        opts = [[trimesh.boolean.intersection([piece, trimesh.creation.box(bounds=[[-R, -R, lo], [R, R, hi]])], engine='manifold') for lo, hi in ((z0, zm), (zm, z1))],
                [trimesh.boolean.intersection([piece, cyl], engine='manifold'), trimesh.boolean.difference([piece, cyl], engine='manifold')]]
        opts = [[c for c in o if _ok(c)] for o in opts]
        return min(opts, key=lambda o: sum(c.convex_hull.volume for c in o) if o else 1e18)

    def rec(piece, d):
        if not _ok(piece):
            return
        h = piece.convex_hull
        if d < depth and h.volume > tol * abs(piece.volume):
            for c in split(piece):
                rec(c, d + 1)
        else:
            out.append(np.asarray(h.vertices))
    for k in range(n):
        rec(trimesh.boolean.intersection([mesh, _wedge(2 * math.pi * k / n, 2 * math.pi * (k + 1) / n, R, z0, z1)], engine='manifold'), 0)
    return out


def hulls(mesh):
    key = 's2' + hashlib.sha1(np.ascontiguousarray(mesh.vertices.round(5)).tobytes() + np.ascontiguousarray(mesh.faces).tobytes()).hexdigest()[:20]
    f = CACHE / f'{key}.npz'
    if f.exists():
        return list(np.load(f).values())
    if mesh.is_convex:
        hs = [np.asarray(mesh.convex_hull.vertices)]
    else:
        try:
            hs = sector_hulls(light(mesh)) if mesh.is_watertight else []
        except Exception:
            hs = []
        if not hs:
            hs = [np.asarray(mesh.convex_hull.vertices)]
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(f, *hs)
    return hs


def fmt(a):
    return ' '.join(f'{x:.6g}' for x in np.ravel(a))


def inertial(parts):
    M, C, I = props(parts)
    I = I * 1e-9
    return f'<inertial pos="{fmt(C / 1e3)}" mass="{M / 1e3:.6g}" fullinertia="{fmt([I[0, 0], I[1, 1], I[2, 2], I[0, 1], I[0, 2], I[1, 2]])}"/>'


def tip_contact(p, weight, floor_E, grip, flat_scale=1.0, point_scale=1.0):
    v = p['mesh'].vertices
    zb = v[:, 2].min()
    dz, r = v[:, 2] - zb, np.hypot(v[:, 0], v[:, 1])
    flat = float(r[dz < .02].max())
    near = (dz > .02) & (dz < .8)
    rc = float(np.clip(np.median((r[near] - flat) ** 2 / (2 * dz[near])), .2, 12)) if near.any() else 1.0
    mu = p['mu'] * grip
    if flat >= .3:
        size = max(flat, 1.0)
        tors = 2 / 3 * mu * flat / 1e3 * flat_scale
    else:
        size = rc
        Es = 1 / ((1 - .09) / (p['mat']['E'] * 1e9) + (1 - .09) / (floor_E * 1e9))
        a = (3 * weight * rc / 1e3 / (4 * Es)) ** (1 / 3)
        tors = 3 * math.pi / 16 * mu * a * point_scale
    size = p.get('contact_r', size)
    low = v[dz < max(.02, flat and .02)]
    xy = low[:, :2].mean(axis=0) if len(low) else np.zeros(2)
    if np.hypot(*xy) < .05:
        xy = np.zeros(2)
    return dict(zb=zb, size=size, flat=flat, curvature=rc, mu=mu, torsion=p.get('torsion', tors), xy=xy)


def geoms(tag, b, parts, assets, env):
    g = ''
    for p in parts:
        n = f'{tag}_{p["name"]}'
        if p['role'] == 'tip':
            tc = tip_contact(p, stats(b)['M'] / 1e3 * G, env['floor_E'], env['grip'], env['flat_scale'], env['point_scale'])
            p['contact'] = tc
            g += (f'<geom name="{n}_t" type="sphere" size="{tc["size"] / 1e3:.6g}" pos="{tc["xy"][0] / 1e3:.6g} {tc["xy"][1] / 1e3:.6g} {(tc["zb"] + tc["size"]) / 1e3:.6g}" '
                  f'friction="{tc["mu"]:.4g} {tc["torsion"]:.4g} 0" condim="6" rgba="0 0 0 0"/>')
            continue
        st = stats(b)
        for i, h in enumerate(hulls(p['mesh'])):
            assets.append(f'<mesh name="{n}_{i}" vertex="{fmt(h / 1e3)}"/>')
            low = h[:, 2].min() < .4 * st['H']
            outer = np.hypot(h[:, 0], h[:, 1]).max() > .75 * st['R']
            ct = 3 if (low or outer) else 2
            g += f'<geom name="{n}_{i}" type="mesh" mesh="{n}_{i}" contype="{ct}" conaffinity="{ct}" friction="{p["mu"]:.4g} 1e-4 0"/>'
    return g


def _range(j):
    if not j.get('range'):
        return ''
    lo, hi = j['range']
    if j['type'] == 'slide':
        lo, hi = lo / 1e3, hi / 1e3
    return f' limited="true" range="{lo:.6g} {hi:.6g}"'


def bey_xml(tag, b, assets, eqs, env):
    rigid = [p for p in b['parts'] if 'joint' not in p or p.get('action') == 'toggle']
    alt = b['alt'] = GM.alt_parts(b)
    kids = ''
    for p in b['parts']:
        j = p.get('joint')
        if not j or p.get('action') == 'toggle':
            continue
        ax = np.array(j['axis'], float); ax /= np.linalg.norm(ax)
        jn = f'{tag}_{p["name"]}'
        kids += (f'<body name="{jn}"><joint name="{jn}" type="{j["type"]}" axis="{fmt(ax)}" pos="{fmt(np.array(j.get("pivot", [0, 0, 0])) / 1e3)}" '
                 f'damping="{j.get("damping", 1e-6)}" stiffness="{j.get("stiffness", 0)}" armature="{j.get("armature", 0)}" frictionloss="{j.get("frictionloss", 0)}"{_range(j)}/>'
                 f'{inertial([p])}{geoms(tag, b, [p], assets, env)}{GM.alt_xml(tag, b, alt, p["name"], assets, env, geoms)}</body>')
        if p.get('action') == 'lock':
            eqs.append(f'<joint name="{jn}" joint1="{jn}" polycoef="0 0 0 0 0" active="false"/>')
    return f'<body name="{tag}"><freejoint name="{tag}"/>{inertial(rigid)}{geoms(tag, b, rigid, assets, env)}{GM.alt_xml(tag, b, alt, None, assets, env, geoms)}{kids}</body>'


CAL_DEFAULT = dict(flat_scale=.35, point_scale=1.0)


def calibration():
    f = Path(os.environ.get('BEYSIM_HOME', Path.home() / 'beysim')) / 'calibration.json'
    out = dict(CAL_DEFAULT)
    if f.exists():
        try:
            out.update({k: float(v) for k, v in json.loads(f.read_text(encoding='utf-8')).items() if k in CAL_DEFAULT})
        except (ValueError, TypeError):
            pass
    return out


def stadium_env(st=None):
    s = S.resolve(st)
    s.setdefault('floor_E', 2.3)
    for k, v in calibration().items():
        s.setdefault(k, v)
    return s


def build(beys, st, quality='normal'):
    s = stadium_env(st)
    dt, sr = QUALITY[quality]
    elev, Lh, top, z0 = heightfield(s)
    env = dict(floor_E=s['floor_E'], grip=s['grip'], flat_scale=s['flat_scale'], point_scale=s['point_scale'])
    assets, eqs, bodies = [], [], ''
    for i, b in enumerate(beys):
        bodies += bey_xml(f'B{i}', b, assets, eqs, env)
    xml = (f'<mujoco><compiler balanceinertia="true"/><option timestep="{dt}" integrator="implicit" cone="elliptic" gravity="{fmt(S.gravity(s))}"/>'
           f'<default><geom solref="{sr} {s.get("dampratio", 1)}"/><equality solref="{sr} 1"/></default><asset><hfield name="bowl" nrow="{elev.shape[0]}" ncol="{elev.shape[1]}" '
           f'size="{Lh} {Lh} {top} 0.01" elevation="{fmt(elev.round(5))}"/>{"".join(assets)}</asset>'
           f'<worldbody><light pos="0 0 1"/><geom name="floor" type="hfield" hfield="bowl" pos="0 0 {z0:.6g}" contype="1" conaffinity="1" friction="0.01 1e-6 0" condim="6" rgba=".55 .6 .66 1"/>'
           f'{bodies}</worldbody><equality>{"".join(eqs)}</equality></mujoco>')
    return mujoco.MjModel.from_xml_string(xml), xml, s


def tau_air(R, drag, w):
    w = abs(w); Re = max(w * R * R / 1.5e-5, 1)
    return .5 * 1.2 * w * w * R ** 5 * 3.87 / math.sqrt(Re) * drag


def parse_moves(spec):
    if not spec:
        return []
    if isinstance(spec, str):
        spec = [x.split('@') for x in spec.replace(' ', '').split(',') if x]
    return [(float(t), str(n)) for n, t in ((x[0], x[1]) if not isinstance(x, dict) else (x['move'], x['t']) for x in spec)]


def move_events(b, spec):
    ev = []
    for t0, name in parse_moves(spec):
        if name.startswith('ch') and name[2:].isdigit():
            ev.append((t0, int(name[2:])))
            continue
        moves = b['cfg'].get('moves', {})
        if name not in moves:
            raise ValueError(f'{b["name"]} has no move "{name}". Moves: {", ".join(moves) or "none"}')
        ev += [(t0 + dt, int(ch)) for dt, ch in moves[name]]
    return sorted(ev)


def qmul(a, b):
    o = np.zeros(4); mujoco.mju_mulQuat(o, a, b); return o


def qrot(q, v):
    o = np.zeros(3); mujoco.mju_rotVecQuat(o, np.asarray(v, float), q); return o


def local_pose(j, x):
    ax = np.array(j['axis'], float); ax /= np.linalg.norm(ax)
    if j['type'] == 'slide':
        return ax * x / 1e3, np.array([1., 0, 0, 0])
    piv = np.array(j.get('pivot', [0, 0, 0]), float) / 1e3
    q = np.zeros(4); mujoco.mju_axisAngle2Quat(q, ax, math.radians(x))
    return piv - qrot(q, piv), q


def setup(beys, launches, st, quality, seed):
    M, xml, s = build(beys, st, quality)
    D = mujoco.MjData(M)
    rng = np.random.default_rng(seed)
    R = s['radius'] / 1e3
    n = len(beys)
    base = rng.uniform(0, 2 * math.pi)
    info = []
    for i, (b, la) in enumerate(zip(beys, launches)):
        la = LA.resolve(la, stats(b)['Iz'], seed, i, s['radius'], n, b['cfg'].get('spin', 'right'))
        tag = f'B{i}'
        jid = M.joint(tag).id
        q, v = M.jnt_qposadr[jid], M.jnt_dofadr[jid]
        a = math.radians(la['angle']) if la.get('angle') is not None else base + 2 * math.pi * i / n
        r0 = la.get('radius', .35 * s['radius']) / 1e3 if n > 1 or la.get('radius') is not None else 0.0
        z0 = float(S.height(s, r0 * math.cos(a), r0 * math.sin(a))) + la.get('drop', .5) / 1e3
        tilt = math.radians(la.get('tilt', 0))
        quat = np.zeros(4); mujoco.mju_axisAngle2Quat(quat, np.array([-math.sin(a), math.cos(a), 0]), tilt)
        D.qpos[q:q + 3] = [r0 * math.cos(a), r0 * math.sin(a), z0]
        D.qpos[q + 3:q + 7] = quat
        spin = la.get('spin') or b['cfg'].get('spin', 'right')
        w = la.get('rpm', 6500) * 2 * math.pi / 60 * (1 if spin == 'left' else -1)
        D.qvel[v + 5] = w
        rad = np.array([math.cos(a), math.sin(a), 0]); tan = np.array([-math.sin(a), math.cos(a), 0])
        lc = b['cfg'].get('launch', {})
        style = la.get('style') or (lc if isinstance(lc, str) else lc.get('style', 'stamina'))
        if style == 'random':
            style = rng.choice(['attack', 'stamina', 'defense'])
        if la.get('speed') is not None:
            aim = math.radians(la.get('aim', 135))
            lin = la['speed'] * (math.cos(aim) * rad + math.sin(aim) * tan)
        elif style == 'attack':
            lin = -tan * rng.uniform(.6, 1.2) - rad * rng.uniform(.3, .8)
        elif style == 'defense':
            lin = tan * rng.uniform(0, .05)
        else:
            lin = tan * rng.uniform(0, .2)
        D.qvel[v:v + 3] = lin
        st_ = stats(b)
        I = dict(b=b, s=st_, tag=tag, bid=M.body(tag).id, q=q, v=v, ev=move_events(b, la.get('moves')),
                 drag=b['cfg'].get('drag', 1.6), x={}, geoms={}, alive=True, tdone=set(), tlast={}, tstate={}, rpm0=abs(w) * 60 / 2 / math.pi)
        I['parts'] = []
        I['trig'] = [p for p in b['parts'] if p.get('trigger') and p.get('action')]
        for p in b['parts']:
            j = p.get('joint')
            body = M.body(f'{tag}_{p["name"]}').id if j and p.get('action') != 'toggle' else I['bid']
            I['parts'].append((p, body))
        info.append(I)
    return M, D, xml, s, info


def fire(M, D, I, ch, t, ramps, log, only=None):
    for p in I['b']['parts']:
        if (only is not None and p is not only) or (only is None and p.get('channel') != ch):
            continue
        a = p.get('action')
        jn = f'{I["tag"]}_{p["name"]}'
        if a == 'toggle':
            gs = I['geoms'].setdefault(jn, [(g, M.geom_pos[g].copy(), M.geom_quat[g].copy()) for g in range(M.ngeom) if (M.geom(g).name or '').startswith(jn + '_')])
            x0 = I['x'].get(p['name'], 0.0)
            ramps[jn] = (t, x0, 0.0 if abs(x0) > abs(p['joint']['throw']) / 2 else p['joint']['throw'], p, gs, I)
        elif a == 'lock':
            e = M.equality(jn).id
            if D.eq_active[e]:
                D.eq_active[e] = 0
            else:
                M.eq_data[e, 0] = D.qpos[M.jnt_qposadr[M.joint(jn).id]]
                D.eq_active[e] = 1
        elif a == 'impulse':
            ax = D.xmat[I['bid']].reshape(3, 3) @ np.array(p.get('impulse_axis', [0, 0, 1]), float)
            D.qvel[I['v']:I['v'] + 3] += p['impulse'] * ax / (I['s']['M'] / 1e3)
        log.append(dict(t=round(t, 3), bey=I['b']['name'], channel=ch, part=p['name'], action=a, cause='trigger' if only is not None else 'move'))


def apply_ramp(M, p, gs, x):
    pl, ql = local_pose(p['joint'], x)
    for g, p0, q0 in gs:
        M.geom_pos[g] = pl + qrot(ql, p0)
        M.geom_quat[g] = qmul(ql, q0)


def simulate(job):
    beys = [load_cached(x) for x in job['beys']]
    launches = [x.get('launch', {}) for x in job['beys']]
    M, D, xml, s, info = setup(beys, launches, job.get('stadium'), job.get('quality', 'normal'), job.get('seed', 0))
    tmax = job.get('time', 60.0)
    fps = job.get('fps', 30) if job.get('replay') else 0
    judge = job.get('judge', 'spin')
    dt = M.opt.timestep
    R = s['radius'] / 1e3
    K = 10
    gm = GM.Run(M, D, info, dt * K)
    t, chunk, ramps, log = 0.0, 0, {}, []
    roots = {I['bid']: i for i, I in enumerate(info)}
    inc, hits, impacts = {}, 0, []
    ser = {k: ([] if k == 't' else [[] for _ in info]) for k in ('t', 'rpm', 'tilt', 'x', 'y', 'z', 'speed', 'r', 'energy')}
    rep = dict(fps=fps, frames=[], t=[]) if fps else None
    elim = []
    fN = np.zeros(6)
    nxt_ser, nxt_rep = 0.0, 0.0
    solo = len(info) == 1
    while t < tmax:
        for key, (t0, x0, x1, p, gs, I) in list(ramps.items()):
            k = min(1, (t - t0) / .02)
            I['x'][p['name']] = x = x0 + (x1 - x0) * k
            apply_ramp(M, p, gs, x)
            if k == 1:
                del ramps[key]
        for I in info:
            while I['ev'] and I['ev'][0][0] <= t:
                fire(M, D, I, I['ev'].pop(0)[1], t, ramps, log)
            zax = D.xmat[I['bid']].reshape(3, 3)[:, 2]
            w = D.qvel[I['v'] + 5]
            D.xfrc_applied[I['bid'], 3:] = -math.copysign(tau_air(I['s']['R'] / 1e3, I['drag'], w), w) * zax
        if s.get('grip_zones'):
            S.apply_grip(M, D, info, s)
        gm.pre(D)
        mujoco.mj_step(M, D, nstep=K)
        t += dt * K; chunk += 1
        now, where = {}, {}
        for c in range(D.ncon):
            con = D.contact[c]
            a, bb = M.body_rootid[M.geom_bodyid[con.geom1]], M.body_rootid[M.geom_bodyid[con.geom2]]
            if a != bb and a in roots and bb in roots:
                mujoco.mj_contactForce(M, D, c, fN)
                pair = tuple(sorted((roots[a], roots[bb])))
                now[pair] = now.get(pair, 0) + abs(fN[0])
                if abs(fN[0]) >= where.get(pair, (0,))[0]:
                    nrm = con.frame[:3] if roots[a] == pair[0] else -con.frame[:3]
                    where[pair] = (abs(fN[0]), con.pos.copy(), nrm.copy())
        for pair, f in now.items():
            for i_ in pair:
                I = info[i_]
                for p in I['trig']:
                    tr = p['trigger']
                    if tr.get('on_hit') and f >= tr['on_hit'] and t - I['tlast'].get(p['name'], -9) > tr.get('cooldown', .3):
                        I['tlast'][p['name']] = t
                        fire(M, D, I, None, t, ramps, log, p)
            _, cp, cn = where[pair]
            spot = dict(pos=[round(float(x) * 1e3, 2) for x in cp], normal=[round(float(x), 3) for x in cn])
            if pair not in inc:
                hits += 1
                impacts.append(dict(t=round(t, 3), a=pair[0], b=pair[1], peak=f, **spot))
                inc[pair] = len(impacts) - 1
            elif f > impacts[inc[pair]]['peak']:
                impacts[inc[pair]].update(peak=f, t_peak=round(t, 3), **spot)
        gm.post(D, t, now, inc, impacts)
        for pair in [p for p in inc if p not in now]:
            del inc[pair]
        if t >= nxt_ser:
            nxt_ser += .05
            ser['t'].append(round(t, 3))
            for i, I in enumerate(info):
                zax = D.xmat[I['bid']].reshape(3, 3)[:, 2]
                ser['rpm'][i].append(round(abs(D.qvel[I['v'] + 5]) * 60 / 2 / math.pi))
                ser['tilt'][i].append(round(math.degrees(math.acos(min(1, zax[2]))), 2))
                for k_, idx in (('x', 0), ('y', 1), ('z', 2)):
                    ser[k_][i].append(round(D.qpos[I['q'] + idx] * 1e3, 2))
                v3 = D.qvel[I['v']:I['v'] + 3]
                w3 = D.qvel[I['v'] + 3:I['v'] + 6]
                ser['speed'][i].append(round(float(np.hypot(v3[0], v3[1])), 3))
                ser['r'][i].append(round(math.hypot(*D.qpos[I['q']:I['q'] + 2]) * 1e3, 1))
                Iz, Ip, m = I['s']['Iz'] * 1e-9, I['s']['Ip'] * 1e-9, I['s']['M'] / 1e3
                ser['energy'][i].append(round(.5 * m * float(v3 @ v3) + .5 * (Iz * w3[2] ** 2 + Ip * (w3[0] ** 2 + w3[1] ** 2)), 4))
        if rep is not None and t >= nxt_rep:
            nxt_rep += 1 / fps
            rep['t'].append(round(t, 4))
            fr = []
            for I in info:
                for p, body in I['parts']:
                    pos, quat = D.xpos[body].copy(), D.xquat[body].copy()
                    if p.get('action') == 'toggle':
                        pl, ql = local_pose(p['joint'], I['x'].get(p['name'], 0.0))
                        pos, quat = pos + qrot(quat, pl), qmul(quat, ql)
                    fr.append([round(float(v), 5) for v in (*pos, *quat)])
            rep['frames'].append(fr)
        if chunk % 4:
            continue
        for I in info:
            rpm = abs(D.qvel[I['v'] + 5]) * 60 / 2 / math.pi
            tilt_ = math.degrees(math.acos(min(1, D.xmat[I['bid']][8])))
            for p in I['trig']:
                tr, done_ = p['trigger'], I['tdone']
                if p['name'] in done_:
                    continue
                if tr.get('while_above_rpm') and t > .05:
                    want = rpm > tr['while_above_rpm']
                    if want != I['tstate'].get(p['name'], False):
                        I['tstate'][p['name']] = want
                        fire(M, D, I, None, t, ramps, log, p)
                    continue
                if (tr.get('below_rpm') and rpm < tr['below_rpm']) or (tr.get('above_rpm') and rpm > tr['above_rpm'] and t > .05) or (tr.get('above_tilt') and tilt_ > tr['above_tilt']):
                    done_.add(p['name'])
                    fire(M, D, I, None, t, ramps, log, p)
        for i, I in enumerate(info):
            if not I['alive']:
                continue
            zax = D.xmat[I['bid']].reshape(3, 3)[:, 2]
            tilt = math.degrees(math.acos(min(1, zax[2])))
            r = math.hypot(*D.qpos[I['q']:I['q'] + 2])
            how = ('ring-out' if r > R + .003 or D.qpos[I['q'] + 2] < -.02 else 'toppled' if tilt > 50
                   else 'spin-out' if abs(D.qvel[I['v'] + 5]) < I['s']['wout'] else None)
            if how:
                I['alive'] = False
                elim.append(dict(bey=i, name=I['b']['name'], how=how, t=round(t, 2)))
        alive = [i for i, I in enumerate(info) if I['alive']]
        if (solo and not alive) or (not solo and len(alive) <= 1):
            break
    alive = [i for i, I in enumerate(info) if I['alive']]
    if solo:
        winner, finish = None, elim[0]['how'] if elim else 'time'
    elif len(alive) == 1:
        winner, finish = alive[0], elim[-1]['how']
    elif not alive:
        winner, finish = None, 'draw'
    elif judge == 'spin':
        ratio = {i: abs(D.qvel[info[i]['v'] + 5]) / info[i]['s']['wout'] for i in alive}
        winner, finish = max(ratio, key=ratio.get), 'time (judged on spin)'
    else:
        winner, finish = None, 'time (draw)'
    ratio = {i: abs(D.qvel[info[i]['v'] + 5]) / info[i]['s']['wout'] for i in alive}
    order = sorted(alive, key=lambda i: -ratio[i]) + [e['bey'] for e in reversed(elim)] if winner is not None else []
    extra = gm.result(D, impacts, inc)
    out = dict(beys=[I['b']['name'] for I in info], winner=winner, finish=finish, time=round(t, 2), hits=hits,
               impacts=[dict(x, peak=round(x['peak'], 1)) for x in impacts], eliminations=elim, placing=order,
               moves=log, series=ser, seed=job.get('seed', 0),
               final_rpm=[round(abs(D.qvel[I['v'] + 5]) * 60 / 2 / math.pi) for I in info], **extra)
    if rep is not None:
        rep['parts'] = [[p['name'] for p, _ in I['parts']] for I in info]
        out['replay'] = rep
    return out


_MEMO = {}


def load_cached(x):
    key = json.dumps([x.get('cfg'), str(x.get('folder'))], sort_keys=True, default=str)
    if key not in _MEMO:
        _MEMO.clear() if len(_MEMO) > 64 else None
        _MEMO[key] = load_bey(x['cfg'], x['folder']) if x.get('cfg') else load_bey(x['folder'])
    b = _MEMO[key]
    for p in b['parts']:
        p.pop('contact', None)
    return copy.copy(b)


def _tv(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, (list, tuple)):
        return '[' + ', '.join(_tv(x) for x in v) + ']'
    if isinstance(v, dict):
        return '{ ' + ', '.join(f'{_tk(k)} = {_tv(x)}' for k, x in v.items() if x is not None) + ' }'
    raise TypeError(type(v))


def _tk(k):
    return k if k.replace('_', '').replace('-', '').isalnum() else json.dumps(k)


def to_toml(cfg):
    out = []
    tables = {k: v for k, v in cfg.items() if isinstance(v, dict)}
    for k, v in cfg.items():
        if k not in tables and v is not None:
            out.append(f'{_tk(k)} = {_tv(v)}')
    for k, v in tables.items():
        if k == 'parts':
            for pn, pv in v.items():
                out += ['', f'[parts.{_tk(pn)}]'] + [f'{_tk(a)} = {_tv(b)}' for a, b in pv.items() if b is not None]
        else:
            out += ['', f'[{_tk(k)}]'] + [f'{_tk(a)} = {_tv(b)}' for a, b in v.items() if b is not None]
    return '\n'.join(out) + '\n'


def save_cfg(folder, cfg):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    txt = to_toml(cfg)
    (folder / 'bey.toml').write_text(txt, encoding='utf-8')
    if (folder / 'bey.json').exists():
        (folder / 'bey.json').unlink()


def export_print(b, out, orient=True):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    c = check(b)
    files = []
    for p, pc in zip(b['parts'], c['parts']):
        m = p['mesh'].copy()
        if orient:
            o = next((d.get('orient') for d in pc['dfm'] if d.get('orient')), 'as modeled')
            if o == 'flipped':
                m.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
            m.apply_translation([0, 0, -m.bounds[0][2]])
        m.export(out / f'{p["name"]}.stl')
        files.append(f'{p["name"]}.stl')
    (out / 'REPORT.md').write_text(report_md(c), encoding='utf-8')
    (out / 'bey.toml').write_text(to_toml(b['cfg']), encoding='utf-8')
    return c, files


def part_profile(mesh, max_points=80):
    segs = trimesh.intersections.mesh_plane(mesh, plane_normal=[0, 1, 0], plane_origin=[0, 0, 0])
    if not len(segs):
        raise ValueError('This part does not cross the spin axis plane, so it has no profile.')
    pts2 = np.round(segs[:, :, [0, 2]], 5)
    adj = {}
    for a, b in pts2:
        ka, kb = tuple(a), tuple(b)
        if ka == kb:
            continue
        adj.setdefault(ka, []).append(kb)
        adj.setdefault(kb, []).append(ka)
    loops, seen = [], set()
    for start in adj:
        if start in seen:
            continue
        loop, cur, prev = [start], start, None
        seen.add(start)
        while True:
            nxt = [n for n in adj[cur] if n != prev and n not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            loop.append(cur)
        if len(loop) > 2:
            loops.append(np.array(loop))

    def clip(loop):
        out = []
        for i in range(len(loop)):
            a, b = loop[i], loop[(i + 1) % len(loop)]
            if a[0] >= -1e-6:
                out.append([max(a[0], 0.0), a[1]])
            if (a[0] >= -1e-6) != (b[0] >= -1e-6):
                t = a[0] / (a[0] - b[0])
                out.append([0.0, a[1] + t * (b[1] - a[1])])
        return np.array(out)

    def area(p):
        return .5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
    cands = [c for c in (clip(l) for l in loops) if len(c) > 2]
    if not cands:
        raise ValueError('Could not trace a profile for this part.')
    try:
        import manifold3d
        cs = manifold3d.CrossSection.batch_boolean([manifold3d.CrossSection([c if area(c) > 0 else c[::-1]]) for c in cands], manifold3d.OpType.Add)
        merged = [np.asarray(q) for q in cs.to_polygons() if len(q) > 2]
        if merged:
            cands = merged
    except Exception:
        pass
    best = max(cands, key=lambda p: abs(area(p)))
    if area(best) < 0:
        best = best[::-1]
    on_axis = np.where(best[:, 0] < 1e-6)[0]
    if len(on_axis):
        i0 = min(on_axis, key=lambda i: best[i, 1])
        best = np.roll(best, -i0, axis=0)
        keep = [best[0]] + [p for p in best[1:] if p[0] > 1e-6]
        top = max((p for p in best if p[0] < 1e-6), key=lambda p: p[1])
        best = np.array(keep + [top])
    if len(best) > max_points:
        idx = np.unique(np.round(np.linspace(0, len(best) - 1, max_points)).astype(int))
        best = best[idx]
    clean = [best[0]]
    for p in best[1:]:
        if np.hypot(*(p - clean[-1])) > 1e-4:
            clean.append(p)
    return [[round(float(r), 3), round(float(z), 3)] for r, z in clean]
