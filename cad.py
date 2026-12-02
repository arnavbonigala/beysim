import contextvars, copy, math, time
from pathlib import Path
import numpy as np
import trimesh
import manifold3d as M
from scipy.optimize import least_squares

TOL = 0.01
BIG = 1e4
PREVIEW = contextvars.ContextVar('cad_preview', default=None)
NP = dict(point=2, line=4, circle=3, arc=5, rect=4, polygon=4)
FRAMES = {'XY': ((1, 0, 0), (0, 1, 0), (0, 0, 1)), 'XZ': ((1, 0, 0), (0, 0, 1), (0, -1, 0)), 'YZ': ((0, 1, 0), (0, 0, 1), (1, 0, 0))}
CONSTRAINTS = ('coincident', 'horizontal', 'vertical', 'parallel', 'perpendicular', 'tangent', 'equal', 'distance', 'radius', 'diameter',
               'angle', 'fix', 'concentric', 'point_on', 'symmetric')
FEATURES = ('sketch', 'extrude', 'revolve', 'cut', 'hole', 'fillet', 'chamfer', 'shell', 'pattern', 'mirror', 'boolean')


def seg(r, tol=TOL):
    r = abs(r)
    return 12 if r <= tol else int(min(512, max(12, math.ceil(math.pi / math.acos(max(-1, 1 - tol / r))))))


def _pack(ents):
    x, idx = [], {}
    for e in ents:
        t = e.get('type')
        if t not in NP:
            raise ValueError(f'unknown sketch entity type "{t}". Options: {", ".join(NP)}')
        if e.get('id') in idx or e.get('id') in (None, 'origin', 'x_axis', 'y_axis'):
            raise ValueError(f'sketch entity ids must be unique names, got "{e.get("id")}"')
        idx[e['id']] = (e, len(x))
        if t == 'point':
            x += list(e['p'])
        elif t in ('line', 'rect'):
            x += [*e['p'][0], *e['p'][1]]
        elif t == 'circle':
            x += [*e['c'], e['r']]
        elif t == 'arc':
            x += [*e['c'], e['r'], *(math.radians(a) for a in e['a'])]
        else:
            x += [*e['c'], e['r'], math.radians(e.get('rot', 0))]
    return np.array(x, float), idx


def _unpack(ents, x, idx):
    r = lambda v: round(float(v), 6)
    for e in ents:
        i = idx[e['id']][1]
        v = [r(a) for a in x[i:i + NP[e['type']]]]
        t = e['type']
        if t == 'point':
            e['p'] = v
        elif t in ('line', 'rect'):
            e['p'] = [v[:2], v[2:]]
        elif t == 'circle':
            e['c'], e['r'] = v[:2], v[2]
        elif t == 'arc':
            e['c'], e['r'], e['a'] = v[:2], v[2], [r(math.degrees(a)) for a in x[i + 3:i + 5]]
        else:
            e['c'], e['r'], e['rot'] = v[:2], v[2], r(math.degrees(x[i + 3]))


def _ref(ref, idx):
    if ref in ('origin', 'x_axis', 'y_axis'):
        return None, ref, ''
    eid, _, k = str(ref).partition('.')
    if eid not in idx:
        raise ValueError(f'constraint refers to unknown sketch entity "{eid}"')
    return idx[eid][0], idx[eid][1], k


def _kind(ref, idx):
    e, _, k = _ref(ref, idx)
    if e is None:
        return 'point' if ref == 'origin' else 'line'
    t = e['type']
    if (t == 'line' and not k) or (t in ('rect', 'polygon') and k.startswith('e')):
        return 'line'
    if t in ('circle', 'arc', 'polygon') and not k:
        return 'circle'
    if t == 'rect' and not k:
        raise ValueError(f'"{ref}" is a rectangle: name a corner {ref}.p0 to .p3 or an edge {ref}.e0 to .e3')
    return 'point'


def _corner(v, k):
    return np.array([(v[0], v[1]), (v[2], v[1]), (v[2], v[3]), (v[0], v[3])][k % 4])


def _poly_v(e, v, k):
    a = v[3] + 2 * math.pi * k / int(e['n'])
    return v[:2] + v[2] * np.array([math.cos(a), math.sin(a)])


def _pt(ref, x, idx):
    e, i, k = _ref(ref, idx)
    if e is None:
        return np.zeros(2)
    t, v = e['type'], x[i:i + NP[e['type']]]
    if t == 'point':
        return v[:2]
    if t == 'line':
        return v[2:4] if k == 'p1' else v[:2]
    if k in ('c', 'center') or (t in ('circle', 'polygon') and not k):
        return v[:2]
    if t == 'arc':
        a = v[4] if k == 'end' else v[3]
        return v[:2] + v[2] * np.array([math.cos(a), math.sin(a)])
    if t == 'rect':
        return _corner(v, int(k[1:] or 0))
    return _poly_v(e, v, int(k[1:] or 0))


def _ln(ref, x, idx):
    e, i, k = _ref(ref, idx)
    if e is None:
        return np.zeros(2), np.array([1., 0.] if ref == 'x_axis' else [0., 1.])
    v = x[i:i + NP[e['type']]]
    if e['type'] == 'line':
        return v[:2], v[2:4]
    j = int(k[1:] or 0)
    if e['type'] == 'rect':
        return _corner(v, j), _corner(v, j + 1)
    return _poly_v(e, v, j), _poly_v(e, v, j + 1)


def _cr(ref, x, idx):
    _, i, _ = _ref(ref, idx)
    return x[i:i + 2], x[i + 2]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _pl_dist(p, A, B):
    d = B - A
    return _cross(p - A, d) / (np.linalg.norm(d) + 1e-12)


def _res(c, x, idx, init):
    t, a, b, v = c['type'], c.get('a'), c.get('b'), c.get('value')
    ka, kb = _kind(a, idx), (_kind(b, idx) if b is not None else None)
    P, Ln, Cr = (lambda r: _pt(r, x, idx)), (lambda r: _ln(r, x, idx)), (lambda r: _cr(r, x, idx))
    if t in ('coincident', 'point_on') and 'point' in (ka, kb) and {ka, kb} & {'line', 'circle'}:
        p, o, ko = (a, b, kb) if kb in ('line', 'circle') else (b, a, ka)
        if ko == 'line':
            return [_pl_dist(P(p), *Ln(o))]
        C, r = Cr(o)
        return [np.linalg.norm(P(p) - C) - r]
    if t == 'coincident':
        return list(P(a) - P(b))
    if t in ('horizontal', 'vertical'):
        k = 1 if t == 'horizontal' else 0
        A, B = Ln(a) if ka == 'line' else (P(a), P(b))
        return [B[k] - A[k]]
    if t in ('parallel', 'perpendicular', 'angle'):
        da, db = np.subtract(*Ln(a)[::-1]), np.subtract(*Ln(b)[::-1])
        n = np.linalg.norm(da) * np.linalg.norm(db) + 1e-12
        if t == 'parallel':
            return [_cross(da, db) / n]
        if t == 'perpendicular':
            return [np.dot(da, db) / n]
        return [(math.atan2(_cross(da, db), np.dot(da, db)) - math.radians(v) + math.pi) % (2 * math.pi) - math.pi]
    if t == 'equal':
        if ka == 'line':
            return [np.linalg.norm(np.subtract(*Ln(a))) - np.linalg.norm(np.subtract(*Ln(b)))]
        return [Cr(a)[1] - Cr(b)[1]]
    if t in ('radius', 'diameter'):
        return [Cr(a)[1] * (2 if t == 'diameter' else 1) - v]
    if t == 'concentric':
        ctr = lambda r, k: Cr(r)[0] if k == 'circle' else P(r)
        return list(ctr(a, ka) - ctr(b, kb))
    if t == 'tangent':
        if ka == 'line' or kb == 'line':
            l, o = (a, b) if ka == 'line' else (b, a)
            C, r = Cr(o)
            return [abs(_pl_dist(C, *Ln(l))) - r]
        (C1, r1), (C2, r2) = Cr(a), Cr(b)
        d = np.linalg.norm(C1 - C2)
        return [d - abs(r1 - r2) if init['inner'] else d - (r1 + r2)]
    if t == 'symmetric':
        A, B = Ln(c.get('about') or c.get('line'))
        pa, pb = P(a), P(b)
        d = (B - A) / (np.linalg.norm(B - A) + 1e-12)
        return [_pl_dist((pa + pb) / 2, A, B), np.dot(pb - pa, d)]
    if t == 'fix':
        if init.get('slice'):
            i, n = init['slice']
            return list(x[i:i + n] - init['x0'][i:i + n])
        return list(P(a) - init['at'])
    if t == 'distance':
        if b is None and ka == 'line':
            return [np.linalg.norm(np.subtract(*Ln(a))) - v]
        if 'line' in (ka, kb):
            l, o, ko = (a, b, kb) if ka == 'line' else (b, a, ka)
            p = Ln(o)[0] if ko == 'line' else P(o) if ko == 'point' else Cr(o)[0]
            return [abs(_pl_dist(p, *Ln(l))) - v]
        pa = Cr(a)[0] if ka == 'circle' else P(a)
        pb = Cr(b)[0] if kb == 'circle' else P(b)
        if c.get('axis') in ('x', 'y'):
            k = 'xy'.index(c['axis'])
            return [init['sign'] * (pb[k] - pa[k]) - v]
        return [np.linalg.norm(pb - pa) - v]
    raise ValueError(f'unknown constraint "{t}". Options: {", ".join(CONSTRAINTS)}')


def _setup(c, x0, idx):
    t = c.get('type')
    if t not in CONSTRAINTS:
        raise ValueError(f'unknown constraint "{t}". Options: {", ".join(CONSTRAINTS)}')
    for k in ('a', 'b', 'about', 'line'):
        if c.get(k) is not None:
            _ref(c[k], idx)
    if c.get('a') is None:
        raise ValueError(f'{t} constraint needs "a"')
    if t in ('distance', 'radius', 'diameter', 'angle') and not isinstance(c.get('value'), (int, float)):
        raise ValueError(f'{t} constraint needs a numeric "value"')
    init = {}
    if t == 'fix':
        k = _kind(c['a'], idx)
        if c.get('at') is not None:
            init['at'] = np.array(c['at'], float)
        elif k == 'point':
            init['at'] = _pt(c['a'], x0, idx).copy()
        else:
            e, i, _ = _ref(c['a'], idx)
            init.update(slice=(i, NP[e['type']]), x0=x0.copy())
    if t == 'tangent' and 'line' not in (_kind(c['a'], idx), _kind(c['b'], idx)):
        (C1, r1), (C2, r2) = _cr(c['a'], x0, idx), _cr(c['b'], x0, idx)
        init['inner'] = np.linalg.norm(C1 - C2) < max(r1, r2)
    if t == 'distance' and c.get('axis') in ('x', 'y') and c.get('b') is not None:
        k = 'xy'.index(c['axis'])
        d = _pt(c['b'], x0, idx)[k] - _pt(c['a'], x0, idx)[k] if 'circle' not in (_kind(c['a'], idx), _kind(c['b'], idx)) else 1
        init['sign'] = -1.0 if d < 0 else 1.0
    return init


def _jac(f, x, h=1e-6):
    f0 = f(x)
    J = np.zeros((len(f0), len(x)))
    for i in range(len(x)):
        d = np.zeros(len(x)); d[i] = h
        J[:, i] = (f(x + d) - f(x - d)) / (2 * h)
    return J


def _rank(J):
    if not J.size:
        return 0
    s = np.linalg.svd(J, compute_uv=False)
    return int((s > 1e-7 * max(1.0, s[0])).sum())


def solve_sketch(sk):
    sk = copy.deepcopy(sk)
    ents = sk.setdefault('entities', [])
    x0, idx = _pack(ents)
    cons = [c for c in sk.get('constraints', []) if not c.get('suppress')]
    inits = [_setup(c, x0, idx) for c in cons]
    f = lambda x: np.array([r for c, i in zip(cons, inits) for r in _res(c, x, idx, i)], float)
    x = x0
    if cons and len(x0):
        x = least_squares(f, x0, method='trf', xtol=1e-13, ftol=1e-13, gtol=1e-13, max_nfev=400 * len(x0)).x
    rows = [len(_res(c, x, idx, i)) for c, i in zip(cons, inits)] if cons else []
    J = _jac(f, x) if cons else np.zeros((0, len(x)))
    rank, redundant, at = 0, [], 0
    for k, n in enumerate(rows):
        r = _rank(J[:at + n])
        if r - rank < n:
            redundant.append(k)
        rank, at = r, at + n
    resid = float(np.abs(f(x)).max()) if cons else 0.0
    _unpack(ents, x, idx)
    dof = len(x) - rank
    status = 'inconsistent' if resid > 1e-6 else 'over' if redundant else 'ok' if dof == 0 else 'under'
    msg = dict(inconsistent='constraints conflict and cannot all hold', over='some constraints repeat others',
               ok='fully constrained', under=f'{dof} degrees of freedom left')[status]
    sk['solve'] = dict(dof=dof, status=status, message=msg, residual=round(resid, 9), redundant=[cons[k].get('id', k) for k in redundant],
                       equations=int(sum(rows)), unknowns=len(x))
    return sk


def _loops(sk, tol):
    loops, chains = [], []
    for e in sk['entities']:
        if e.get('construction'):
            continue
        t = e['type']
        if t == 'circle':
            n = seg(e['r'], tol)
            a = np.linspace(0, 2 * math.pi, n, endpoint=False)
            loops.append(np.c_[e['c'][0] + e['r'] * np.cos(a), e['c'][1] + e['r'] * np.sin(a)])
        elif t == 'rect':
            (x0, y0), (x1, y1) = e['p']
            loops.append(np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float))
        elif t == 'polygon':
            a = math.radians(e.get('rot', 0)) + 2 * math.pi * np.arange(int(e['n'])) / int(e['n'])
            loops.append(np.c_[e['c'][0] + e['r'] * np.cos(a), e['c'][1] + e['r'] * np.sin(a)])
        elif t == 'line':
            chains.append(np.array(e['p'], float))
        elif t == 'arc':
            a0, a1 = (math.radians(v) for v in e['a'])
            a1 = a1 + 2 * math.pi if a1 <= a0 else a1
            a = np.linspace(a0, a1, max(2, int(seg(e['r'], tol) * (a1 - a0) / (2 * math.pi)) + 1))
            chains.append(np.c_[e['c'][0] + e['r'] * np.cos(a), e['c'][1] + e['r'] * np.sin(a)])
    eps = 1e-4
    while chains:
        cur = chains.pop(0)
        while np.linalg.norm(cur[-1] - cur[0]) > eps:
            for i, c in enumerate(chains):
                if np.linalg.norm(c[0] - cur[-1]) < eps:
                    cur = np.vstack([cur, c[1:]]); break
                if np.linalg.norm(c[-1] - cur[-1]) < eps:
                    cur = np.vstack([cur, c[::-1][1:]]); break
            else:
                raise ValueError(f'sketch "{sk.get("name", "")}" has an open outline ending at ({cur[-1][0]:.3f}, {cur[-1][1]:.3f}). Close it or mark lines as construction')
            chains.pop(i)
        loops.append(cur[:-1])
    return loops


def profile(sk, tol=TOL):
    loops = _loops(sk, tol)
    if not loops:
        raise ValueError(f'sketch "{sk.get("name", "")}" has no closed outline')
    return M.CrossSection([np.ascontiguousarray(l, float) for l in loops], M.FillRule.EvenOdd)


def to_manifold(m):
    if m is None or not len(m.faces):
        return M.Manifold()
    m = m.copy()
    if not m.is_watertight:
        m.merge_vertices()
    out = M.Manifold(M.Mesh(vert_properties=np.ascontiguousarray(m.vertices, np.float32), tri_verts=np.ascontiguousarray(m.faces, np.uint32)))
    if out.status() != M.Error.NoError:
        raise ValueError('mesh is not a closed solid, so it cannot take part in a boolean. Repair it (watertight, no self intersections) first')
    return out


def to_trimesh(man):
    g = man.simplify(1e-5).to_mesh()
    return trimesh.Trimesh(np.asarray(g.vert_properties)[:, :3].astype(float), np.asarray(g.tri_verts), process=False)


def _xform(man, sk):
    u, v, n = (np.array(a, float) for a in FRAMES[sk['_plane']])
    return man.transform(np.c_[u, v, n, n * sk['_offset']])


def _bb(man):
    return np.array(man.bounding_box(), float).reshape(2, 3)


def _op(body, tool, op):
    if body.is_empty():
        return tool if op in ('join', 'union', 'new') else body
    return {'join': body + tool, 'union': body + tool, 'new': body + tool, 'cut': body - tool, 'intersect': body ^ tool}[op]


def _mask(edges, body):
    (x0, y0, z0), (x1, y1, z1) = _bb(body)
    R = math.hypot(max(abs(x0), abs(x1)), max(abs(y0), abs(y1))) + 1
    box = M.Manifold.cube([2 * R, 2 * R, z1 - z0 + 2]).translate([-R, -R, z0 - 1])
    if isinstance(edges, dict):
        if edges.get('z'):
            a, b = edges['z']
            box = box ^ M.Manifold.cube([2 * R, 2 * R, b - a]).translate([-R, -R, a])
        if edges.get('r'):
            a, b = edges['r']
            ann = M.Manifold.cylinder(z1 - z0 + 2, b, b, seg(b)) - M.Manifold.cylinder(z1 - z0 + 2, max(a, 1e-3), max(a, 1e-3), seg(max(a, 1e-3)))
            box = box ^ ann.translate([0, 0, z0 - 1])
        return box
    return box


def _round(body, d, edges, kind, tol):
    (_, _, z0), (_, _, z1) = _bb(body)
    if edges in ('top', 'bottom', 'top_bottom'):
        if 2 * d >= z1 - z0 + 1e-9 if edges == 'top_bottom' else d >= z1 - z0:
            raise ValueError(f'{kind} size {d} mm is too big for a part {z1 - z0:.3f} mm tall')
        n = max(8, min(48, int(math.ceil(d / tol ** .5 * 2))))
        for side in (['top', 'bottom'] if edges == 'top_bottom' else [edges]):
            zb = z1 - d if side == 'top' else z0 + d
            cs = body.slice(zb - 1e-4 if side == 'top' else zb + 1e-4)
            keep = body - M.Manifold.cube([BIG, BIG, d + 1]).translate([-BIG / 2, -BIG / 2, zb if side == 'top' else z0 - 1])
            layers = []
            for k in range(n):
                s = (k + .5) / n * d
                off = d - math.sqrt(max(d * d - s * s, 0)) if kind == 'fillet' else s
                lay = cs.offset(-off, M.JoinType.Round, circular_segments=seg(d, tol)).extrude(d / n + 1e-3)
                layers.append(lay.translate([0, 0, zb + k * d / n - 1e-3]) if side == 'top' else lay.translate([0, 0, zb - (k + 1) * d / n]))
            body = M.Manifold.batch_boolean([keep] + layers, M.OpType.Add)
        return body
    if edges not in ('all', 'concave', 'outer') and not isinstance(edges, dict):
        raise ValueError(f'edges "{edges}" not understood. Use top, bottom, top_bottom, all, concave, outer, {{z = [z0, z1]}} or {{r = [r0, r1]}}')
    k = M.Manifold.sphere(d, max(16, min(32, seg(d, tol)))) if kind == 'fillet' else M.Manifold.hull_points([(d, 0, 0), (-d, 0, 0), (0, d, 0), (0, -d, 0), (0, 0, d), (0, 0, -d)])
    if edges == 'concave':
        return body + (body.minkowski_sum(k).minkowski_difference(k) - body)
    region = _mask(edges, body)
    if edges == 'outer':
        Rm = to_trimesh(body).vertices[:, :2]
        Rm = float(np.hypot(*Rm.T).max())
        region = region ^ (M.Manifold.cylinder(BIG, Rm + 1, Rm + 1, seg(Rm)) - M.Manifold.cylinder(BIG, Rm - 2 * d, Rm - 2 * d, seg(Rm))).translate([0, 0, -BIG / 2])
    opened = body.minkowski_difference(k).minkowski_sum(k)
    return opened if edges == 'all' else (body - region) + (opened ^ region)


def _shell(body, t, open_, tol):
    inner = body.minkowski_difference(M.Manifold.sphere(t, max(16, min(32, seg(t, tol)))))
    if inner.is_empty():
        raise ValueError(f'shell thickness {t} mm leaves nothing inside')
    (_, _, z0), (_, _, z1) = _bb(inner)
    if open_ in ('top', 'bottom'):
        top = open_ == 'top'
        cs = inner.slice(z1 - 1e-3 if top else z0 + 1e-3)
        inner = inner + cs.extrude(BIG).translate([0, 0, z1 - 2e-3 if top else z0 + 2e-3 - BIG])
    elif open_ not in (None, 'none'):
        raise ValueError('shell "open" takes top, bottom or none')
    return body - inner


def _load_file(folder, rel, f):
    p = (Path(folder) / rel).resolve()
    if Path(folder).resolve() not in p.parents or not p.is_file():
        raise ValueError(f'file "{rel}" is not a file inside the bey folder')
    m = trimesh.load(p, force='mesh')
    R = float(np.abs(m.vertices).max()) if len(m.vertices) else 1
    s = {'mm': 1, 'cm': 10, 'm': 1000, 'in': 25.4}[f['units']] if 'units' in f else (1000 if R < .1 else 10 if R < 5 else 1)
    m.apply_scale(s)
    return m


def _place(man, f):
    if f.get('scale'):
        man = man.scale([f['scale']] * 3 if isinstance(f['scale'], (int, float)) else f['scale'])
    if f.get('rotate'):
        man = man.rotate(list(f['rotate']))
    if f.get('shift'):
        man = man.translate(list(f['shift']))
    return man


def _apply(f, name, body, st):
    t, tol = f['type'], st['tol']
    if t == 'sketch':
        sk = solve_sketch(f)
        if sk['solve']['status'] == 'inconsistent':
            raise ValueError(f'sketch constraints conflict (residual {sk["solve"]["residual"]}). Remove or change one')
        plane = str(f.get('plane', 'XY')).upper()
        if plane not in FRAMES:
            raise ValueError(f'plane "{plane}" not supported. Options: XY, XZ, YZ')
        sk.update(_plane=plane, _offset=float(f.get('offset', 0)))
        st['sketches'][name] = sk
        st['info'] = sk['solve']
        return body
    if t in ('extrude', 'revolve', 'cut'):
        if f.get('sketch') not in st['sketches']:
            raise ValueError(f'{t} needs "sketch" naming an earlier sketch feature. Known: {", ".join(st["sketches"]) or "none"}')
        sk = st['sketches'][f['sketch']]
        cs = profile(sk, tol)
        op = f.get('op', 'cut' if t == 'cut' else 'join')
        if t == 'revolve' or f.get('mode') == 'revolve':
            ang = float(f.get('angle', 360))
            tool = cs.revolve(seg(max(abs(cs.bounds()[0]), abs(cs.bounds()[2])), tol), ang)
            if f.get('start'):
                tool = tool.rotate([0, 0, f['start']])
        else:
            d = BIG if f.get('through') else float(f.get('distance', 10))
            if d <= 0:
                raise ValueError('extrude distance must be positive. Use reverse = true to go the other way')
            taper = float(f.get('taper', 0))
            if taper:
                x0, y0, x1, y1 = cs.bounds()
                c = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
                sc = [1 - 2 * d * math.tan(math.radians(taper)) / w for w in (x1 - x0, y1 - y0)]
                if min(sc) <= 0:
                    raise ValueError(f'taper {taper} deg over {d} mm closes the profile to nothing')
                tool = cs.translate(list(-c)).extrude(d, scale_top=sc).translate([*c, 0])
            else:
                tool = cs.extrude(d)
            if f.get('symmetric') or f.get('through'):
                tool = tool.translate([0, 0, -d / 2])
            elif f.get('reverse'):
                tool = tool.mirror([0, 0, 1])
            elif op == 'cut' and not body.is_empty() and 'reverse' not in f:
                back = _xform(tool.mirror([0, 0, 1]), sk)
                if (body ^ back).volume() > (body ^ _xform(tool, sk)).volume():
                    tool = tool.mirror([0, 0, 1])
            tool = _xform(tool, sk)
        st['tools'][name] = (tool, op)
        return _op(body, tool, op)
    if t == 'hole':
        pts = f.get('at') or [e['c'] for e in st['sketches'].get(f.get('sketch'), {}).get('entities', []) if e['type'] == 'circle'] or \
            [e['p'] for e in st['sketches'].get(f.get('sketch'), {}).get('entities', []) if e['type'] == 'point']
        if not pts or body.is_empty():
            raise ValueError('hole needs a body and "at" = [[x, y], ...] or a sketch with points or circles')
        r = float(f['d']) / 2
        (_, _, z0), (_, _, z1) = _bb(body)
        depth = z1 - z0 + 2 if f.get('through', 'depth' not in f) else float(f['depth'])
        down = f.get('from', 'top') == 'top'
        cyl = M.Manifold.cylinder(depth + 1, r, r, seg(r, tol))
        tool = M.Manifold.batch_boolean([cyl.translate([p[0], p[1], z1 - depth if down else z0 - 1]) for p in pts], M.OpType.Add)
        st['tools'][name] = (tool, 'cut')
        return body - tool
    if body.is_empty():
        raise ValueError(f'{t} needs a solid from earlier features')
    if t in ('fillet', 'chamfer'):
        d = float(f.get('radius', f.get('distance', 0)))
        if d <= 0:
            raise ValueError(f'{t} needs a positive {"radius" if t == "fillet" else "distance"}')
        return _round(body, d, f.get('edges', 'top'), t, tol)
    if t == 'shell':
        return _shell(body, float(f['thickness']), f.get('open', 'top'), tol)
    if t in ('pattern', 'mirror'):
        src = f.get('of') or (list(st['tools'])[-1] if st['tools'] else 'body')
        if src != 'body' and src not in st['tools']:
            raise ValueError(f'{t} "of" must name an earlier extrude, revolve, cut, hole or boolean, or "body". Known: {", ".join(st["tools"]) or "none"}')
        tool, op = (body, 'join') if src == 'body' else st['tools'][src]
        if t == 'mirror':
            nrm = {'YZ': [1, 0, 0], 'XZ': [0, 1, 0], 'XY': [0, 0, 1]}[str(f.get('plane', 'YZ')).upper()]
            copies = [tool.mirror(nrm)]
        else:
            n, ang = int(f.get('n', 3)), float(f.get('angle', 360))
            if n < 2:
                raise ValueError('pattern needs n of 2 or more')
            step = ang / n if abs(ang - 360) < 1e-9 else ang / (n - 1)
            copies = [tool.rotate([0, 0, step * k]) for k in range(1, n)]
        acc = M.Manifold.batch_boolean(copies, M.OpType.Add)
        st['tools'][name] = (acc, op)
        return _op(body, acc, op)
    if t == 'boolean':
        if f.get('part'):
            if f['part'] not in st['others']:
                raise ValueError(f'boolean part "{f["part"]}" not found. Parts: {", ".join(st["others"])}')
            tool = to_manifold(st['others'][f['part']])
        elif f.get('file'):
            tool = to_manifold(_load_file(st['folder'], f['file'], f))
        else:
            raise ValueError('boolean needs "part" (another part of this bey) or "file" (STL, STEP, 3MF, OBJ in the bey folder)')
        op = {'union': 'join', 'join': 'join', 'cut': 'cut', 'subtract': 'cut', 'intersect': 'intersect'}.get(f.get('op', 'cut'))
        if not op:
            raise ValueError('boolean op takes union, cut or intersect')
        tool = _place(tool, f)
        st['tools'][name] = (tool, op)
        return _op(body, tool, op)
    raise ValueError(f'unknown feature type "{t}". Options: {", ".join(FEATURES)}')


def build_part(spec, folder='.', base=None, others=None, name=None):
    pv = PREVIEW.get()
    lenient = pv is not None and pv.get('part') == name
    feats = list(spec.get('features') or [])
    rb = spec.get('rollback')
    if rb is not None:
        feats = feats[:int(rb)]
    st = dict(tol=float(spec.get('tolerance', TOL)), sketches={}, tools={}, others=others or {}, folder=folder)
    body = to_manifold(base) if base is not None and len(base.faces) else M.Manifold()
    report = []
    for i, f in enumerate(feats):
        fname = f.get('name') or f'{f.get("type", "feature")}{i + 1}'
        row = dict(index=i, name=fname, type=f.get('type'))
        if f.get('suppress'):
            report.append(dict(row, suppressed=True)); continue
        t0 = time.perf_counter()
        st['info'] = None
        try:
            body = _apply(f, fname, body, st)
            if body.status() != M.Error.NoError:
                raise ValueError(f'kernel error {body.status()}')
        except Exception as e:
            if not lenient:
                raise ValueError(f'part "{name}" feature {i + 1} "{fname}" ({f.get("type")}): {e}') from e
            report.append(dict(row, ok=False, error=str(e)))
            break
        report.append(dict(row, ok=True, volume=round(body.volume(), 3), ms=round(1000 * (time.perf_counter() - t0), 1), **({'sketch': st['info']} if st['info'] else {})))
    if lenient:
        pv['report'] = report
    if body.is_empty():
        if lenient:
            return trimesh.creation.box([1e-3] * 3)
        raise ValueError(f'part "{name}" features produce no solid')
    return to_trimesh(body)


def _facet_loops(m):
    done = np.zeros(len(m.faces), bool)
    groups = []
    for g in m.facets:
        done[g] = True; groups.append(g)
    groups += [[i] for i in np.flatnonzero(~done)]
    for g in groups:
        F = m.faces[g]
        e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        es = {tuple(x) for x in e}
        nxt = {}
        for a, b in e:
            if (b, a) not in es:
                nxt.setdefault(a, []).append(b)
        loops = []
        while nxt:
            s = next(iter(nxt)); loop = [s]; cur = s
            while True:
                n = nxt[cur].pop()
                if not nxt[cur]:
                    del nxt[cur]
                if n == s:
                    break
                loop.append(n); cur = n
            loops.append(loop)
        nrm = m.face_normals[g[0]]
        area = lambda l: np.dot(np.cross(m.vertices[l], np.roll(m.vertices[l], -1, 0)).sum(0), nrm)
        loops.sort(key=area, reverse=True)
        yield loops, nrm


def step_bytes(solids, name='beysim'):
    L = []

    def e(s):
        L.append(s); return f'#{len(L)}'
    app = e("APPLICATION_CONTEXT('automotive design')")
    e(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{app})")
    pc = e(f"PRODUCT_CONTEXT('',{app},'mechanical')")
    pdc = e(f"PRODUCT_DEFINITION_CONTEXT('part definition',{app},'design')")
    u = e('( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) )')
    ru = e('( NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.) )')
    su = e('( NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT() )')
    unc = e(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-06),{u},'distance_accuracy_value','')")
    ctx = e(f"( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({unc})) GLOBAL_UNIT_ASSIGNED_CONTEXT(({u},{ru},{su})) REPRESENTATION_CONTEXT('','') )")
    D = lambda v: e("DIRECTION('',(%.9f,%.9f,%.9f))" % tuple(v))
    o = e("CARTESIAN_POINT('',(0.,0.,0.))")
    ax = e(f"AXIS2_PLACEMENT_3D('',{o},{D([0, 0, 1])},{D([1, 0, 0])})")
    q = lambda s: "'" + str(s).replace("'", "") + "'"
    breps = []
    for nm, m in solids:
        m = m.copy(); m.merge_vertices()
        P = [e("CARTESIAN_POINT('',(%.6f,%.6f,%.6f))" % tuple(v)) for v in m.vertices]
        faces = []
        for loops, nrm in _facet_loops(m):
            ref = np.cross(nrm, [0, 0, 1] if abs(nrm[2]) < .9 else [1, 0, 0]); ref /= np.linalg.norm(ref)
            pl = e(f"PLANE('',{e(f'AXIS2_PLACEMENT_3D({chr(39) * 2},{P[loops[0][0]]},{D(nrm)},{D(ref)})')})")
            bounds = [e(f"{'FACE_OUTER_BOUND' if k == 0 else 'FACE_BOUND'}('',{e('POLY_LOOP(' + chr(39) * 2 + ',(' + ','.join(P[i] for i in l) + '))')},.T.)") for k, l in enumerate(loops)]
            faces.append(e(f"FACE_SURFACE('',({','.join(bounds)}),{pl},.T.)"))
        shell = e(f"CLOSED_SHELL('',({','.join(faces)}))")
        breps.append((nm, e(f'FACETED_BREP({q(nm)},{shell})')))
    reps = []
    for nm, b in breps:
        prod = e(f'PRODUCT({q(nm)},{q(nm)},{q("")},({pc}))')
        pd = e(f"PRODUCT_DEFINITION('design','',{e(f'PRODUCT_DEFINITION_FORMATION({chr(39) * 2},{chr(39) * 2},{prod})')},{pdc})")
        rep = e(f"FACETED_BREP_SHAPE_REPRESENTATION({q(nm)},({ax},{b}),{ctx})")
        e(f"SHAPE_DEFINITION_REPRESENTATION({e(f'PRODUCT_DEFINITION_SHAPE({chr(39) * 2},{chr(39) * 2},{pd})')},{rep})")
        reps.append((pd, rep))
    if len(reps) > 1:
        prod = e(f'PRODUCT({q(name)},{q(name)},{q("")},({pc}))')
        apd = e(f"PRODUCT_DEFINITION('design','',{e(f'PRODUCT_DEFINITION_FORMATION({chr(39) * 2},{chr(39) * 2},{prod})')},{pdc})")
        arep = e(f"SHAPE_REPRESENTATION({q(name)},({ax}),{ctx})")
        e(f"SHAPE_DEFINITION_REPRESENTATION({e(f'PRODUCT_DEFINITION_SHAPE({chr(39) * 2},{chr(39) * 2},{apd})')},{arep})")
        for k, ((pd, rep), (nm, _)) in enumerate(zip(reps, breps)):
            nau = e(f"NEXT_ASSEMBLY_USAGE_OCCURRENCE('{k + 1}',{q(nm)},'',{apd},{pd},$)")
            rr = e(f"( REPRESENTATION_RELATIONSHIP('','',{rep},{arep}) REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION({e(f'ITEM_DEFINED_TRANSFORMATION({chr(39) * 2},{chr(39) * 2},{ax},{ax})')}) SHAPE_REPRESENTATION_RELATIONSHIP() )")
            e(f"CONTEXT_DEPENDENT_SHAPE_REPRESENTATION({rr},{e(f'PRODUCT_DEFINITION_SHAPE({chr(39) * 2},{chr(39) * 2},{nau})')})")
    head = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('beysim faceted solids'),'2;1');\n"
            f"FILE_NAME({q(name + '.step')},'{time.strftime('%Y-%m-%dT%H:%M:%S')}',(''),(''),'beysim','beysim','');\n"
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n")
    return (head + '\n'.join(f'#{i + 1}={s};' for i, s in enumerate(L)) + '\nENDSEC;\nEND-ISO-10303-21;\n').encode()


def interference(parts, tolerance=.15):
    tol = float(tolerance)
    mans = {}
    for p in parts:
        try:
            mans[p['name']] = to_manifold(p['mesh'])
        except ValueError:
            mans[p['name']] = None
    out = []
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            ma, mb = a['mesh'], b['mesh']
            if (ma.bounds[0] > mb.bounds[1] + 4 * tol + 1).any() or (mb.bounds[0] > ma.bounds[1] + 4 * tol + 1).any():
                continue
            row = dict(a=a['name'], b=b['name'])
            A, B = mans[a['name']], mans[b['name']]
            vol = 0.0
            if A is not None and B is not None:
                X = A ^ B
                vol = X.volume()
                if vol > 1e-4:
                    xm = to_trimesh(X)
                    row.update(status='overlap', overlap_volume=round(vol, 4), clearance=0.0, location=np.round(xm.center_mass, 3).tolist(),
                               bounds=np.round(xm.bounds, 3).tolist())
                    out.append(row); continue
                gap = A.min_gap(B, 4 * tol + 1)
            else:
                gap = None
            pts = ma.sample(3000, seed=0) if hasattr(ma, 'sample') else ma.vertices
            near = (pts > mb.bounds[0] - 4 * tol - 1).all(1) & (pts < mb.bounds[1] + 4 * tol + 1).all(1)
            loc, sampled = None, None
            if near.any():
                q, dist, _ = trimesh.proximity.closest_point(mb, pts[near])
                k = int(np.argmin(dist))
                sampled, loc = float(dist[k]), np.round((pts[near][k] + q[k]) / 2, 3).tolist()
            g = gap if gap is not None else sampled
            if g is None or g >= 4 * tol + 1:
                continue
            row.update(overlap_volume=round(max(vol, 0.0), 4), clearance=round(g, 4), location=loc)
            row['status'] = 'contact' if g < 1e-3 else 'tight' if g < tol else 'ok'
            out.append(row)
    flagged = [r for r in out if r['status'] in ('overlap', 'tight')]
    return dict(tolerance=tol, pairs=out, flagged=len(flagged), ok=not flagged)
