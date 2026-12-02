import io, json, math, zipfile
import numpy as np
import trimesh
import engine as E
import library as L

PROCESSES = {
    'binder_jet': dict(label='Metal binder jetting, sintered', xy=.18, z=.20, support=None, sinter=True, stock=.4,
                       source='Binder-jet 316L / 17-4PH sinter to about 16-20% linear shrink, larger along the build (Z) axis from green-density anisotropy and gravity '
                              '(Mostafaei et al., Prog. Mater. Sci. 119, 2021). Calibrate with a test coupon on your printer and furnace.'),
    'bound_fdm': dict(label='Bound metal FDM: BASF Ultrafuse 316L', xy=1 - 1 / 1.2, z=1 - 1 / 1.26, support=50, sinter=True, stock=.4,
                      source='BASF Forward AM Ultrafuse 316L user guidelines: oversize about 120% in X/Y and 126% in Z for catalytic debind and sinter.'),
    'metal_x': dict(label='Bound metal FDM: Markforged Metal X 17-4PH', xy=.165, z=.175, support=50, sinter=True, stock=.4,
                    source='Markforged Metal X parts shrink about 16-20% in sintering; Eiger scales them automatically. Values here are approximate.'),
    'mim': dict(label='Metal injection molding (MIM-like feedstock)', xy=.165, z=.165, support=None, sinter=True, stock=.2,
                source='MIM feedstock at about 60% powder loading shrinks 14-20% linear, close to isotropic (German, Powder Injection Molding).'),
    'lpbf': dict(label='Metal laser powder bed (SLM / DMLS)', xy=0.0, z=0.0, support=45, sinter=False, stock=.3,
                 source='LPBF has no sinter shrink; residual stress causes warping that supports and a stress-relief anneal before plate removal control.'),
    'sla': dict(label='Resin SLA', xy=.006, z=.004, support=55, sinter=False, stock=.15,
                source='Resin post-cure shrink is under 1% linear; slicers apply small X/Y and Z factors per resin. Values here are approximate.'),
    'fdm': dict(label='FDM (PLA / PETG)', xy=.004, z=.002, support=45, sinter=False, stock=.2,
                source='PLA and PETG shrink about 0.2-0.5% on cooling, less across layers. Values here are approximate.'),
    'sls': dict(label='Nylon SLS', xy=.03, z=.035, support=None, sinter=False, stock=.2,
                source='SLS PA12 shrinks about 3-3.5% linear; printers apply per-axis scale factors. Values here are approximate.'),
}
MATERIAL_PROCESS = {'lpbf': 'lpbf', 'binder_jet': 'binder_jet', 'sla': 'sla', 'fdm': 'fdm', 'sls': 'sls'}
H7 = [(3, .010), (6, .012), (10, .015), (18, .018), (30, .021), (1e9, .025)]


def proc(name):
    if name not in PROCESSES:
        raise ValueError(f'unknown process "{name}". Options: {", ".join(PROCESSES)}')
    return dict(PROCESSES[name], name=name)


def compensate(mesh, process):
    P = proc(process)
    m = mesh.copy()
    m.apply_scale([1 / (1 - P['xy']), 1 / (1 - P['xy']), 1 / (1 - P['z'])])
    return m


def _fib(n):
    i = np.arange(n) + .5
    phi, th = np.arccos(1 - 2 * i / n), math.pi * (1 + 5 ** .5) * i
    return np.c_[np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)]


def rotation(down):
    d = np.asarray(down, float)
    return trimesh.geometry.align_vectors(d / np.linalg.norm(d), [0, 0, -1])


def critical(mesh, role):
    v, n, c = mesh.vertices, mesh.face_normals, mesh.triangles_center
    if role == 'tip':
        return c[:, 2] < v[:, 2].min() + .6
    r = np.hypot(c[:, 0], c[:, 1])
    return (r > .92 * np.hypot(v[:, 0], v[:, 1]).max()) & (np.abs(n[:, 2]) < .7)


def score(mesh, R, P, crit):
    n = mesh.face_normals @ R[:3, :3].T
    c = mesh.triangles_center @ R[:3, :3].T
    a = mesh.area_faces
    zs = (mesh.vertices @ R[:3, :3].T)[:, 2]
    z0, h = zs.min(), float(np.ptp(zs))
    plate = (n[:, 2] < -.985) & (c[:, 2] < z0 + .05)
    over = (n[:, 2] < -math.cos(math.radians(P['support']))) & ~plate if P['support'] else np.zeros(len(a), bool)
    sv = float((a[over] * -n[over, 2] * (c[over, 2] - z0)).sum())
    A, V = float(a.sum()), abs(float(mesh.volume)) or 1.0
    ca = float(a[crit].sum()) or 1.0
    bad = float(a[crit & (over | plate)].sum())
    diag = float(np.linalg.norm(np.ptp(mesh.vertices, axis=0)))
    t = dict(overhang_mm2=round(float(a[over].sum()), 1), support_mm3=round(sv, 1), height_mm=round(h, 2), plate_mm2=round(float(a[plate].sum()), 1),
             critical_supported_pct=round(100 * bad / ca, 1))
    w = (0, 0, 1.5, 3, 2) if P['sinter'] and not P['support'] else (2, 1, .5, 1, 2)
    t['score'] = round(w[0] * sv / V + w[1] * t['overhang_mm2'] / A + w[2] * h / diag - w[3] * t['plate_mm2'] / A + w[4] * bad / ca, 4)
    return t


def orient(mesh, process='lpbf', role=None, n=160, top=5):
    P = proc(process)
    m = E.light(mesh, 4000)
    crit = critical(m, role)
    hull = m.convex_hull
    big = np.argsort(-hull.facets_area)[:16] if len(hull.facets) else []
    cands = np.vstack([_fib(n), -hull.facets_normal[big] if len(big) else np.zeros((0, 3)), np.eye(3), -np.eye(3)])
    rows, seen = [], []
    for d in cands:
        R = rotation(d)
        s = score(m, R, P, crit)
        rows.append((s['score'], d, R, s))
    rows.sort(key=lambda r: r[0])
    out = []
    for sc, d, R, s in rows:
        if any(np.dot(d, e) > .995 for e in seen):
            continue
        seen.append(d)
        out.append(dict(s, down=[round(float(x), 4) for x in d], rotation=np.round(R[:3, :3], 6).tolist()))
        if len(out) >= top:
            break
    return out


def place(mesh, R):
    m = mesh.copy()
    T = np.eye(4)
    T[:3, :3] = np.asarray(R, float)[:3, :3]
    m.apply_transform(T)
    m.apply_translation([-m.bounds[:, 0].mean(), -m.bounds[:, 1].mean(), -m.bounds[0][2]])
    return m


def supports(mesh, angle=45, spacing=1.5, col=.8, max_cols=3000):
    if not angle:
        return trimesh.Trimesh(), 0.0
    n = mesh.face_normals
    z0 = mesh.bounds[0][2]
    over = (n[:, 2] < -math.cos(math.radians(angle))) & (mesh.triangles_center[:, 2] > z0 + .05)
    if not over.any():
        return trimesh.Trimesh(), 0.0
    lo, hi = mesh.triangles[over].reshape(-1, 3).min(axis=0), mesh.triangles[over].reshape(-1, 3).max(axis=0)
    s = max(spacing, math.sqrt(max((hi[0] - lo[0]) * (hi[1] - lo[1]), 1e-9) / max_cols))
    gx, gy = np.meshgrid(np.arange(lo[0] + s / 2, hi[0] + 1e-9, s), np.arange(lo[1] + s / 2, hi[1] + 1e-9, s))
    org = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, mesh.bounds[1][2] + 1)]
    loc, ri, ti = mesh.ray.intersects_location(org, np.tile([0, 0, -1.0], (len(org), 1)), multiple_hits=True)
    boxes, vol = [], 0.0
    for r in np.unique(ri):
        k = np.flatnonzero(ri == r)
        k = k[np.argsort(-loc[k, 2])]
        for j, i in enumerate(k):
            if not over[ti[i]]:
                continue
            top_z = loc[i, 2]
            bot = loc[k[j + 1], 2] if j + 1 < len(k) else z0
            L = top_z - bot
            if L < .05:
                continue
            b = trimesh.creation.box([col, col, L])
            b.apply_translation([org[r, 0], org[r, 1], bot + L / 2])
            boxes.append(b)
            vol += s * s * L
    if not boxes:
        return trimesh.Trimesh(), 0.0
    return trimesh.util.concatenate(boxes), vol


def _h7(d):
    return next(t for lim, t in H7 if d <= lim)


def allowance(mesh, role=None, stock=.3):
    m = mesh.copy()
    v = m.vertices.copy()
    r = np.hypot(v[:, 0], v[:, 1])
    z0, z1 = v[:, 2].min(), v[:, 2].max()
    ops, moved = [], np.zeros(len(v), bool)
    rin = float(r.min())
    if rin > .4:
        sel = r < rin + .05
        v[sel, :2] *= ((r[sel] - stock) / r[sel])[:, None]
        moved |= sel
        d = 2 * rin
        ops.append(dict(op='ream', feature='shaft bore', dia_mm=round(d, 3), stock_mm=stock,
                        tolerance=f'H7: +0.000 / +{_h7(d):.3f} mm', note=f'Drill or bore to {d - .2:.2f} mm first if the sintered bore is undersize by more than 0.2 mm.'))
    fn, fc = m.face_normals, m.triangles_center
    if role == 'tip':
        sel = v[:, 2] < z0 + .3
        v[sel, 2] -= stock
        moved |= sel
        ops.append(dict(op='turn', feature='tip contact', stock_mm=stock, tolerance='profile +/-0.05 mm, Ra 0.4 um', note='Turn on the shaft axis, then polish the contact surface.'))
    for side, sgn, z in (('bottom', -1, z0), ('top', 1, z1)):
        if role == 'tip' and side == 'bottom':
            continue
        f = (fn[:, 2] * sgn > .985) & (np.abs(fc[:, 2] - z) < .05)
        if m.area_faces[f].sum() < 1:
            continue
        sel = np.zeros(len(v), bool)
        sel[np.unique(m.faces[f])] = True
        v[sel, 2] += sgn * stock
        moved |= sel
        ops.append(dict(op='face', feature=f'{side} mating face', area_mm2=round(float(m.area_faces[f].sum()), 1), stock_mm=stock,
                        tolerance='flat within 0.02 mm, parallel to the other face within 0.03 mm'))
    m.vertices = v
    return m, ops


def part_plan(p, process=None, stock=None, n=160):
    pname = process or MATERIAL_PROCESS.get(p['process'])
    if not pname:
        return dict(name=p['name'], printed=False, process=p['process'],
                    msg=f'{p["name"]} is {L.PROCESSES.get(p["process"], {}).get("label", p["process"]).lower()}, so it has no print plan. Pass a process to plan it as a print.')
    P = proc(pname)
    st = P['stock'] if stock is None else float(stock)
    raw, ops = allowance(p['mesh'], p['role'], st)
    best = orient(raw, pname, p['role'], n)
    R = np.array(best[0]['rotation'])
    green = compensate(place(raw, R), pname)
    green.apply_translation([0, 0, -green.bounds[0][2]])
    sup, sv = supports(green, P['support'])
    return dict(name=p['name'], printed=True, process=pname, process_label=P['label'], material=p['mat'].get('name'),
                shrink=dict(xy=round(P['xy'], 4), z=round(P['z'], 4), scale_xy=round(1 / (1 - P['xy']), 5), scale_z=round(1 / (1 - P['z']), 5), source=P['source']),
                stock_mm=st, orientation=best[0], candidates=best, support_mm3=round(sv, 1), supports=P['support'] is not None,
                volume_finished_mm3=round(abs(float(p['mesh'].volume)), 1), volume_printed_mm3=round(abs(float(green.volume)), 1),
                build_mm=[round(float(x), 2) for x in np.ptp(green.vertices, axis=0)], machining=ops,
                _meshes=dict(finished=p['mesh'], stock=raw, green=green, supports=sup))


def clean(plan):
    return {k: v for k, v in plan.items() if not k.startswith('_')}


def traveler_md(bey, plans, fea=None):
    out = [f'# Traveler: {bey}', '']
    fp = {x['name']: x for x in (fea or {}).get('parts', [])}
    for pl in plans:
        out += [f'## {pl["name"]}', '']
        if not pl.get('printed'):
            out += [pl['msg'], '']
            continue
        o, s = pl['orientation'], pl['shrink']
        out += [f'- Process: {pl["process_label"]}', f'- Material: {pl["material"]}',
              f'- Orientation: down vector {o["down"]}, build height {o["height_mm"]} mm, plate contact {o["plate_mm2"]} mm², overhang {o["overhang_mm2"]} mm²',
              f'- Shrink compensation: X/Y x{s["scale_xy"]} ({s["xy"] * 100:.1f}%), Z x{s["scale_z"]} ({s["z"] * 100:.1f}%). {s["source"]}',
              f'- Supports: {pl["support_mm3"]} mm³' if pl['supports'] else '- Supports: none (self-supporting powder bed or molded)',
              f'- Machining stock: {pl["stock_mm"]} mm on critical features', '']
        if pl['machining']:
            out += ['| Step | Feature | Size | Tolerance |', '|---|---|---|---|']
            for i, op in enumerate(pl['machining'], 1):
                out.append(f'| {i}. {op["op"]} | {op["feature"]} | {"Ø" + str(op["dia_mm"]) + " mm" if "dia_mm" in op else str(op["stock_mm"]) + " mm stock"} | {op["tolerance"]} |')
            out.append('')
        f = fp.get(pl['name'])
        if f and 'safety_factor' in f:
            life = f.get('fatigue') or {}
            out += [f'- FEA: {f["max_mpa"]} MPa peak von Mises at {f["rpm"]:.0f} rpm' + (f' and a {f["force"]:.0f} N hit' if f['force'] else ' (spin only, this part takes no direct hit)') + f', safety factor {f["safety_factor"]} ({f["verdict"]})'
                  + (f', fatigue life {"unlimited" if life.get("infinite") else str(life.get("life_battles")) + " battles"}' if life else ''), '']
    if fea:
        out += ['## FEA notes', '', fea['note'], '']
    return '\n'.join(out)


def pack(b, plans, fea=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for pl in plans:
            n = pl['name']
            if pl.get('printed'):
                M = pl['_meshes']
                z.writestr(f'{n}/{n}_print.stl', M['green'].export(file_type='stl'))
                z.writestr(f'{n}/{n}_finished.stl', M['finished'].export(file_type='stl'))
                sc = trimesh.Scene()
                sc.add_geometry(M['green'], geom_name=n)
                if len(M['supports'].faces):
                    z.writestr(f'{n}/{n}_supports.stl', M['supports'].export(file_type='stl'))
                    sc.add_geometry(M['supports'], geom_name=f'{n}_supports')
                z.writestr(f'{n}/{n}_build.3mf', sc.export(file_type='3mf'))
            f = next((x for x in (fea or {}).get('parts', []) if x['name'] == n), None)
            z.writestr(f'{n}/traveler.json', json.dumps(dict(clean(pl), fea=f and {k: v for k, v in f.items() if k != 'surface'}), indent=1))
            z.writestr(f'{n}/traveler.md', traveler_md(b['name'], [pl], fea and dict(fea, parts=[f] if f else [])))
        z.writestr('TRAVELER.md', traveler_md(b['name'], plans, fea))
    return buf.getvalue()
