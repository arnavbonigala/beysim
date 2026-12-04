import math, os, subprocess, sys, tempfile
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla
import trimesh
from scipy.spatial import cKDTree
import engine as E
import analysis as A

QUALITY = {'fast': (8, 3.0, 1000, 6000), 'normal': (12, 2.5, 2000, 12000), 'fine': (20, 2.0, 6000, 40000)}
NU = .3
PATCH = 1.5
NOTE = ('Linear-elastic FEA on quadratic tetrahedra. The part is clamped where it seats on the shaft or the next part, '
        'the hit is spread over a 1.5 mm patch, and spin adds a centrifugal body force. Local contact pressure inside the hit patch '
        'is reported apart from the structural stress; the Hertz estimate in the durability check covers it better. '
        'Print porosity, layer weakness and residual stress are not modeled, so treat safety factors as estimates.')
FATIGUE = {
    'tungsten': (900, 300, 1e6, 'ASTM B777 class 1 W-Ni-Fe/Cu: UTS about 860-900 MPa; rotating-beam fatigue near 300 MPa (approximate, supplier datasheets)'),
    'steel': (600, 220, 1e6, 'AM 316L / 17-4PH as-built: UTS about 550-650 MPa (316L); as-built fatigue strength about 200-260 MPa at 1e7 (published AM fatigue reviews, approximate)'),
    'dlc_steel': (600, 220, 1e6, 'Same base metal as steel; the DLC film does not raise bulk fatigue strength'),
    'maraging': (2000, 600, 1e6, 'AM 18Ni-300 aged: UTS about 1900-2100 MPa; as-built fatigue strength about 500-700 MPa (approximate)'),
    'titanium': (1000, 350, 1e7, 'AM Ti-6Al-4V: UTS about 950-1100 MPa; as-built surface fatigue strength about 250-450 MPa at 1e7 (approximate)'),
    'aluminum': (400, 100, 1e7, 'AM AlSi10Mg: UTS about 350-450 MPa; as-built fatigue strength about 90-110 MPa at 1e7 (approximate)'),
    'zinc': (280, 48, 5e8, 'Zamak 3 die-cast: UTS 283 MPa, fatigue strength 47.6 MPa at 5e8 cycles (ASTM B86 alloy data)'),
    'brass': (400, 140, 1e8, 'C36000 free-cutting brass, half hard: UTS about 400 MPa, fatigue strength about 140 MPa at 1e8 (CDA data, approximate)'),
    'ceramic': (800, 500, 1e7, 'Si3N4 flexural strength about 800 MPa; static fatigue limit taken as about 60% of it (approximate)'),
    'pom': (70, 31, 1e7, 'POM homopolymer: tensile strength about 70 MPa, fatigue endurance about 31 MPa at 1e7 (DuPont Delrin design guide)'),
    'abs': (40, 12, 1e7, 'ABS: tensile strength about 40 MPa, fatigue strength about 30% of it at 1e7 (approximate)'),
    'pc': (65, 10, 1e7, 'Polycarbonate: tensile strength about 65 MPa, fatigue strength about 7-10 MPa at 1e7 (approximate)'),
    'nylon': (48, 15, 1e7, 'SLS PA12: tensile strength about 48 MPa, fatigue strength about 15 MPa at 1e7 (approximate)'),
    'pla': (50, 15, 1e7, 'FDM PLA: tensile strength about 50 MPa, fatigue strength about 30% of it at 1e7 (approximate)'),
    'petg': (50, 13, 1e7, 'FDM PETG: tensile strength about 50 MPa, fatigue strength about 25% of it at 1e7 (approximate)'),
    'resin': (45, 10, 1e7, 'SLA standard resin: tensile strength about 45-65 MPa, fatigue strength about 10 MPa at 1e7 (approximate)'),
}
EDGES = np.array([[0, 1], [1, 2], [0, 2], [0, 3], [1, 3], [2, 3]])
QP = np.array([[.5854102, .1381966, .1381966, .1381966], [.1381966, .5854102, .1381966, .1381966],
               [.1381966, .1381966, .5854102, .1381966], [.1381966, .1381966, .1381966, .5854102]])


def fuse(mesh):
    m = mesh.copy()
    m.merge_vertices()
    ps = sorted(m.split(only_watertight=False), key=lambda x: -abs(x.volume))
    if len(ps) < 2:
        return m
    for x in ps[1:]:
        c = x.centroid
        x.apply_translation(-c)
        x.apply_scale(1 + .1 / max(float(np.ptp(x.vertices, axis=0).min()), .1))
        x.apply_translation(c)
    return trimesh.boolean.union(ps, engine='manifold')


TETGEN = """
import sys, signal
if sys.platform != 'win32':
    import ctypes
    c = ctypes.CDLL(None)
    c.signal.restype = ctypes.c_void_p
    c.signal.argtypes = [ctypes.c_int, ctypes.c_void_p]
    for s in (signal.SIGSEGV, signal.SIGBUS, signal.SIGILL, signal.SIGFPE, signal.SIGABRT):
        c.signal(s, ctypes.cast(c._exit, ctypes.c_void_p))
import numpy as np, tetgen
d = np.load(sys.argv[1])
n, t = tetgen.TetGen(d['v'], d['f']).tetrahedralize(order=1, minratio=float(d['r']), fixedvolume=True, maxvolume=float(d['m']), quiet=True)[:2]
np.savez(sys.argv[2], n=n, t=t)
"""


def _tetgen(m, ratio, maxvol):
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, 'in.npz'), os.path.join(d, 'out.npz')
        np.savez(a, v=np.asarray(m.vertices, float), f=np.asarray(m.faces, np.int32), r=ratio, m=maxvol)
        p = subprocess.run([sys.executable, '-c', TETGEN, a, b], capture_output=True, text=True, timeout=120, cwd=d)
        if p.returncode or not os.path.exists(b):
            raise RuntimeError((p.stderr.strip().splitlines() or [f'tetgen stopped with code {p.returncode}'])[-1])
        with np.load(b) as r:
            return r['n'].copy(), r['t'].copy()


def tetmesh(mesh, quality='normal', size=None):
    q, ratio, cap, most = QUALITY.get(quality, QUALITY['normal'])
    h = size or float(np.linalg.norm(np.ptp(mesh.vertices, axis=0))) / q
    m = fuse(mesh)
    if m.volume < 0:
        m.invert()
    tries = [(E.light(m, cap), ratio), (E.light(m, cap // 2), ratio * 2), (m, ratio * 2)] if len(m.faces) > cap else [(m, ratio), (m, ratio * 2)]
    err = None
    for k, (mm, rr) in enumerate(tries):
        try:
            nodes, tets = _tetgen(mm, rr, h ** 3 / 8.5)
        except RuntimeError as e:
            err = e
            continue
        if len(tets) <= most or size or k == len(tries) - 1:
            break
    else:
        raise err
    tets = np.asarray(tets, np.int64)
    a, b, c, d = (nodes[tets[:, i]] for i in range(4))
    neg = np.einsum('ij,ij->i', np.cross(b - a, c - a), d - a) < 0
    tets[neg, 1], tets[neg, 2] = tets[neg, 2], tets[neg, 1].copy()
    return np.asarray(nodes, float), tets


def quadratic(nodes, tets):
    e = np.sort(tets[:, EDGES].reshape(-1, 2), axis=1)
    ue, inv = np.unique(e, axis=0, return_inverse=True)
    mid = (nodes[ue[:, 0]] + nodes[ue[:, 1]]) / 2
    return np.vstack([nodes, mid]), np.hstack([tets, len(nodes) + inv.reshape(-1, 6)])


def _dN(L):
    d = np.zeros((10, 4))
    d[np.arange(4), np.arange(4)] = 4 * L - 1
    for k, (i, j) in enumerate(EDGES):
        d[4 + k, i], d[4 + k, j] = 4 * L[j], 4 * L[i]
    return d


def _gradL(X):
    J = np.stack([X[:, i] - X[:, 3] for i in range(3)], axis=2)
    Ji = np.linalg.inv(J)
    return np.concatenate([Ji, -Ji.sum(axis=1, keepdims=True)], axis=1), np.abs(np.linalg.det(J)) / 6


def _B(G):
    n = len(G)
    B = np.zeros((n, 6, 30))
    gx, gy, gz = G[..., 0], G[..., 1], G[..., 2]
    B[:, 0, 0::3], B[:, 1, 1::3], B[:, 2, 2::3] = gx, gy, gz
    B[:, 3, 1::3], B[:, 3, 2::3] = gz, gy
    B[:, 4, 0::3], B[:, 4, 2::3] = gz, gx
    B[:, 5, 0::3], B[:, 5, 1::3] = gy, gx
    return B


def _D(E_mpa, nu):
    l, mu = E_mpa * nu / ((1 + nu) * (1 - 2 * nu)), E_mpa / (2 * (1 + nu))
    D = np.zeros((6, 6))
    D[:3, :3] = l
    D[np.arange(3), np.arange(3)] += 2 * mu
    D[np.arange(3, 6), np.arange(3, 6)] = mu
    return D


def von_mises(s):
    return np.sqrt(.5 * ((s[..., 0] - s[..., 1]) ** 2 + (s[..., 1] - s[..., 2]) ** 2 + (s[..., 2] - s[..., 0]) ** 2) + 3 * (s[..., 3] ** 2 + s[..., 4] ** 2 + s[..., 5] ** 2))


def boundary(tets):
    f = np.concatenate([tets[:, [0, 2, 1]], tets[:, [0, 1, 3]], tets[:, [1, 2, 3]], tets[:, [0, 3, 2]]])
    k = np.sort(f, axis=1)
    _, idx, cnt = np.unique(k, axis=0, return_index=True, return_counts=True)
    return f[idx[cnt == 1]]


def solve(mesh, E_gpa, nu=NU, density=0.0, rpm=0.0, fix=None, forces=(), quality='normal', size=None):
    n1, t1 = tetmesh(mesh, quality, size)
    X, T = quadratic(n1, t1)
    N, ne = len(X), len(T)
    G, vol = _gradL(n1[t1])
    D = _D(E_gpa * 1e3, nu)
    K = np.zeros((ne, 30, 30))
    fe = np.zeros((ne, 30))
    w2 = (rpm * 2 * math.pi / 60) ** 2 * density * 1e-9
    for L in QP:
        Gq = np.einsum('ak,ekd->ead', _dN(L), G)
        B = _B(Gq)
        K += np.matmul(B.transpose(0, 2, 1), D @ B) * (vol / 4)[:, None, None]
        if w2:
            Nq = np.array([l * (2 * l - 1) for l in L] + [4 * L[i] * L[j] for i, j in EDGES])
            xq = np.einsum('a,ead->ed', Nq, X[T])
            f = np.zeros((ne, 3))
            f[:, :2] = w2 * xq[:, :2]
            fe += (Nq[None, :, None] * f[:, None, :]).reshape(ne, 30) * (vol / 4)[:, None]
    dof = (3 * T[:, :, None] + np.arange(3)).reshape(ne, 30)
    Kg = sp.coo_matrix((K.ravel(), (np.repeat(dof, 30, axis=1).ravel(), np.tile(dof, (1, 30)).ravel())), shape=(3 * N, 3 * N)).tocsr()
    Fc = np.bincount(dof.ravel(), fe.ravel(), 3 * N)
    bf = boundary(t1)
    bq = np.unique(np.concatenate([bf.ravel(), _face_mids(bf, t1, T).ravel()]))
    Fi, patch = np.zeros(3 * N), np.zeros(N, bool)
    for p, vec, rad in forces:
        mids, w, pn = _patch(X, n1, bf, t1, T, np.asarray(p, float), rad)
        Fi += np.bincount((3 * mids[:, None] + np.arange(3)).ravel(), (w[:, None] * np.asarray(vec, float)).ravel(), 3 * N)
        patch[pn] = True
    fixed = _fixed(fix, X, bq, len(n1))
    free = np.ones(3 * N, bool)
    if isinstance(fixed, tuple):
        free[fixed[0]] = False
    else:
        free[(3 * np.flatnonzero(fixed)[:, None] + np.arange(3)).ravel()] = False
    lu = sla.splu(Kg[free][:, free].tocsc(), permc_spec='MMD_AT_PLUS_A', diag_pivot_thresh=0, options=dict(SymmetricMode=True))
    U = {}
    for k, F in (('spin', Fc), ('hit', Fi)):
        u = np.zeros(3 * N)
        if F.any():
            u[free] = lu.solve(F[free])
        U[k] = u.reshape(N, 3)
    S = {k: _stress(U[k], T, G, D, N) for k in U}
    return dict(nodes=X, tets=T, corner=n1, bfaces=bf, bnodes=bq, u=U, stress=S, patch=patch, vol=float(vol.sum()), elements=ne, dofs=int(free.sum()))


def _face_mids(bf, t1, T):
    e = np.sort(t1[:, EDGES].reshape(-1, 2), axis=1)
    m = T[:, 4:].ravel()
    key = e[:, 0] * (t1.max() + 1) + e[:, 1]
    lut = dict(zip(key.tolist(), m.tolist()))
    out = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        ee = np.sort(bf[:, [a, b]], axis=1)
        out.append([lut[k] for k in (ee[:, 0] * (t1.max() + 1) + ee[:, 1]).tolist()])
    return np.array(out).T


def _patch(X, n1, bf, t1, T, p, rad):
    c = n1[bf].mean(axis=1)
    d = np.linalg.norm(c - p, axis=1)
    sel = d <= max(rad, np.sort(d)[min(3, len(d) - 1)])
    f = bf[sel]
    a = np.linalg.norm(np.cross(n1[f[:, 1]] - n1[f[:, 0]], n1[f[:, 2]] - n1[f[:, 0]]), axis=1) / 2
    mids = _face_mids(f, t1, T)
    w = np.repeat(a / a.sum() / 3, 3)
    pn = np.flatnonzero(np.linalg.norm(X - p, axis=1) <= rad * 1.5)
    return mids.ravel(), w, pn


def _fixed(fix, X, bq, n1):
    if callable(fix):
        m = np.zeros(len(X), bool)
        m[bq] = fix(X[bq])
        return m
    if isinstance(fix, str) and fix == 'free':
        z0 = X[bq, 2].min()
        bq = bq[bq < n1]
        bot = bq[X[bq, 2] < z0 + 1e-6]
        P = X[bot]
        pick = [bot[np.argmax(P[:, 0])], bot[np.argmin(P[:, 0])], bot[np.argmax(P[:, 1])]]
        d = [3 * pick[0] + 1, 3 * pick[0] + 2, 3 * pick[1] + 1, 3 * pick[1] + 2, 3 * pick[2], 3 * pick[2] + 2]
        return (np.array(d),)
    m = np.zeros(len(X), bool)
    m[np.asarray(fix)] = True
    return m


def _stress(U, T, G, D, N):
    corners = np.eye(4)
    acc, cnt = np.zeros((N, 6)), np.zeros(N)
    el = np.zeros((len(T), 6))
    ue = U[T].reshape(len(T), 30)
    for i, L in enumerate(corners):
        B = _B(np.einsum('ak,ekd->ead', _dN(L), G))
        s = (D @ np.matmul(B, ue[:, :, None]))[..., 0]
        el += s / 4
        np.add.at(acc, T[:, i], s)
        np.add.at(cnt, T[:, i], 1)
    acc[cnt > 0] /= cnt[cnt > 0, None]
    return dict(node=acc, element=el)


def bore_fix(mesh, others=()):
    r_all = np.hypot(*mesh.vertices[:, :2].T)
    rmax, rin = float(r_all.max()), float(r_all.min())
    tol = max(.3, .05 * rmax)
    trees = [cKDTree(trimesh.sample.sample_surface(o, 20000, seed=0)[0]) for o in others if o is not None]

    def f(P):
        r = np.hypot(P[:, 0], P[:, 1])
        m = r <= rin + tol
        for t in trees:
            m |= t.query(P, distance_upper_bound=.3)[0] < .3
        return m
    return f


def fatigue_row(key, mat, smean, hits, yield_mpa, battles=1):
    uts, se, knee, src = FATIGUE.get(key, (None, None, None, None))
    if uts is None:
        uts = yield_mpa * (1.2 if mat.get('metal') else 1.0)
        se, knee = uts * (.4 if mat.get('metal') else .25), 1e6 if mat.get('metal') else 1e7
        src = 'No fatigue data for this material: fatigue strength assumed at 40% (metal) or 25% (polymer) of tensile strength'
    a_ = (.9 * uts) ** 2 / se
    b_ = -math.log10(.9 * uts / se) / math.log10(knee / 1e3)
    limit = knee <= 1e6
    dmg = 0.0
    for s in hits:
        sa = s / 2
        sm = smean + sa
        if sm >= uts:
            return dict(uts_mpa=uts, fatigue_mpa=se, knee_cycles=knee, source=src, life_battles=0, method='Goodman + Basquin S-N + Miner')
        sar = sa / (1 - sm / uts)
        if limit and sar <= se:
            continue
        n = (sar / a_) ** (1 / b_)
        dmg += 1 / max(n, 1)
    life = None if dmg == 0 or battles / dmg > 1e7 else battles / dmg
    return dict(uts_mpa=uts, fatigue_mpa=se, knee_cycles=knee, basquin_a=round(a_, 1), basquin_b=round(b_, 4), source=src,
                life_battles=None if life is None else round(life, 1), infinite=life is None, method='Goodman + Basquin S-N + Miner')


def part(p, others=(), rpm=6500, hit=None, quality='normal', hits=None, max_faces=6000):
    m, mat = p['mesh'], p['mat']
    Y = float(mat.get('yield_mpa', 40))
    forces, F = [], 0.0
    if hit:
        F = float(hit['force'])
        forces = [(hit['point'], np.asarray(hit['dir'], float) * F, PATCH)]
    r = solve(m, float(mat['E']), NU, float(p.get('rho', mat['density'] / 1000)) * 1e3, rpm, bore_fix(m, others), forces, quality)
    X, bq = r['nodes'], r['bnodes']
    sn = r['stress']['spin']['node'] + r['stress']['hit']['node']
    vm = von_mises(sn)
    corner = np.arange(len(r['corner']))
    struct = corner[~r['patch'][corner]]
    use = struct if len(struct) else corner
    i = use[np.argmax(vm[use])]
    smax = float(vm[i])
    ut = r['u']['spin'] + r['u']['hit']
    disp = np.linalg.norm(ut, axis=1)
    hot = use[np.argsort(-vm[use])]
    spots, seen = [], []
    for j in hot:
        if len(spots) >= 5 or vm[j] < .5 * smax:
            break
        if all(np.linalg.norm(X[j] - s) > 2 for s in seen):
            seen.append(X[j])
            spots.append(dict(pos=[round(float(v), 2) for v in X[j]], vm_mpa=round(float(vm[j]), 1), safety_factor=round(min(Y / max(vm[j], 1e-9), 100), 2)))
    sc = float(von_mises(r['stress']['spin']['node'][i]))
    sh = float(von_mises(r['stress']['hit']['node'][i]))
    fl = None
    if F:
        seq, nb = hits or ([F] * 20, 1)
        fl = fatigue_row(mat.get('name', ''), mat, sc, [sh * f / F for f in seq], Y, nb)
        fl['hits_per_battle'] = round(len(seq) / nb, 1)
    sf = Y / max(smax, 1e-9)
    surf = E.light(m, max_faces)
    bnodes = np.intersect1d(bq, corner)
    _, nn = cKDTree(X[bnodes]).query(surf.vertices)
    idx = bnodes[nn]
    pv = vm[r['patch']] if r['patch'].any() else np.zeros(1)
    lo, hi = (1.5, 3.0) if mat.get('brittle') else (1.0, 1.5)
    return dict(name=p['name'], material=mat.get('name'), yield_mpa=Y, E_gpa=float(mat['E']), rpm=rpm, force=F,
                elements=r['elements'], dofs=r['dofs'], max_mpa=round(smax, 1), spin_mpa=round(sc, 1), hit_mpa=round(sh, 1),
                contact_max_mpa=round(float(pv.max()), 1) if r['patch'].any() else None,
                max_at=[round(float(v), 2) for v in X[i]], max_disp_mm=round(float(disp[corner].max()), 4),
                safety_factor=round(min(sf, 100), 2), verdict='fail' if sf < lo else 'warn' if sf < hi else 'ok', hot_spots=spots, fatigue=fl,
                hit=None if not hit else dict(point=[round(float(v), 2) for v in hit['point']], dir=[round(float(v), 3) for v in hit['dir']], force=round(F, 1)),
                surface=dict(vertices=np.round(surf.vertices, 3).ravel().tolist(), faces=surf.faces.ravel().tolist(),
                             stress=np.round(vm[idx], 2).tolist(), displacement=np.round(disp[idx], 5).tolist(),
                             safety=np.round(np.minimum(Y / np.maximum(vm[idx], 1e-9), 99), 3).tolist()))


def hit_point(m, rho, h, az):
    v = trimesh.sample.sample_surface(m, 20000, seed=0)[0]
    near = np.abs(v[:, 2] - h) < 1.0
    if not near.any():
        return None
    k = np.flatnonzero(near)[np.argmax(np.hypot(v[near, 0], v[near, 1]))]
    if np.hypot(*v[k, :2]) < .85 * rho:
        return None
    return v[k], math.atan2(v[k, 1], v[k, 0]) - az


def battle_hits(b, result):
    n = b['name']
    out = []
    for r in result.get('results', []):
        if n not in r['beys']:
            continue
        i = r['beys'].index(n)
        ser = r.get('series', {})
        ts = np.asarray(ser.get('t') or [0.0])
        row = []
        for x in r['impacts']:
            if i not in (x['a'], x['b']) or 'pos' not in x:
                continue
            t = x.get('t_peak', x['t'])
            k = int(np.argmin(np.abs(ts - t)))
            c = np.array([ser['x'][i][k], ser['y'][i][k], ser['z'][i][k]]) if ser.get('x') else np.zeros(3)
            loc = np.asarray(x['pos'], float) - c
            d = -np.asarray(x['normal'], float) if i == x['a'] else np.asarray(x['normal'], float)
            row.append(dict(force=float(x['peak']), local=loc, dir=d))
        out.append(row)
    return out


def bey(b, part_name=None, rpm=6500, force=None, result=None, quality='normal', hits_per_battle=20):
    parts = b['parts']
    meshes = {p['name']: p['mesh'] for p in parts}
    battles = battle_hits(b, result) if result else []
    flat = [h for row in battles for h in row]
    top = max(flat, key=lambda h: h['force'], default=None)
    R = max(float(np.hypot(*p['mesh'].vertices[:, :2].T).max()) for p in parts)
    if top:
        rho, h, az = float(np.hypot(*top['local'][:2])), float(top['local'][2]), math.atan2(top['local'][1], top['local'][0])
        F, src, dvec = force or top['force'], 'hardest hit in the battles', top['dir']
    else:
        rho, h, az, F, src = R, None, 0.0, float(force or A.REF_FORCE), 'given' if force else 'reference'
        dvec = None
    hitter = None
    if h is not None:
        cand = [(p, hit_point(p['mesh'], rho, h, az)) for p in parts]
        cand = [(p, c) for p, c in cand if c]
        if cand:
            hitter, (pt, rot) = max(cand, key=lambda pc: np.hypot(*pc[1][0][:2]))
            c, s = math.cos(rot), math.sin(rot)
            d = np.array([c * dvec[0] - s * dvec[1], s * dvec[0] + c * dvec[1], dvec[2]])
    if hitter is None:
        hitter = max(parts, key=lambda p: (p['role'] != 'tip', np.hypot(*p['mesh'].vertices[:, :2].T).max()))
        v = trimesh.sample.sample_surface(hitter['mesh'], 20000, seed=0)[0]
        r_ = np.hypot(v[:, 0], v[:, 1])
        out_ = np.flatnonzero(r_ > r_.max() - .3)
        pt = v[out_[np.argmin(np.abs(v[out_, 2] - v[:, 2].mean()))]]
        d = -np.array([pt[0], pt[1], 0]) / max(np.hypot(pt[0], pt[1]), 1e-9)
    hit = dict(point=pt, dir=d / np.linalg.norm(d), force=F)
    seq = None
    if battles:
        rows = [row for row in battles if row]
        if rows:
            seq, nb = [h_['force'] * F / top['force'] for row in rows for h_ in row], len(rows)
    if seq is None:
        seq, nb = [F] * hits_per_battle, 1
    out = []
    for p in parts:
        if part_name and p['name'] != part_name:
            continue
        if not p['mesh'].is_watertight and not p['mesh'].copy().fill_holes():
            out.append(dict(name=p['name'], verdict='unknown', msg='Not a closed solid, so it could not be meshed.'))
            continue
        others = [meshes[q['name']] for q in parts if q is not p]
        try:
            out.append(part(p, others, rpm, hit if p is hitter else None, quality, (seq, nb) if p is hitter else None))
        except Exception as e:
            out.append(dict(name=p['name'], verdict='unknown', msg=f'Meshing or solve failed: {type(e).__name__}: {e}'))
    return merge([dict(bey=b['name'], rpm=rpm, force=round(F, 1), force_source=src, hit_part=hitter['name'], hits_per_battle=round(len(seq) / nb, 1),
                       quality=quality, parts=out)])


def merge(rows):
    out = dict(rows[0], parts=[p for r in rows for p in r['parts']])
    rated = [o for o in out['parts'] if 'safety_factor' in o]
    worst = min(rated, key=lambda o: o['safety_factor'], default=None)
    return dict(out, worst=worst and worst['name'], safety_factor=worst and worst['safety_factor'],
                verdict=max((o['verdict'] for o in out['parts']), key=A.RANK.get, default='ok'), note=NOTE)


def run_part(args):
    entry, kw = args
    return bey(E.load_cached(entry), **kw)
