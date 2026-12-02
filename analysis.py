import math
import numpy as np
import trimesh
import engine as E
import library as L

REF_FORCE = 60.0
NU = .3
DENT = 1.6
RANK = {'ok': 0, 'unknown': 1, 'warn': 2, 'fail': 3}
NOTE = ('Estimate. Contact pressure uses Hertz line contact between the outermost edge and a steel opponent, with half the edge height '
        'touching. Bending treats the outermost feature as a cantilever loaded at its tip. Stress concentrations, fatigue and print '
        'layer weakness are not included, so confirm critical parts with FEA or a drop test.')


def _mname(mat):
    s = mat.get('label', mat.get('name', 'custom')).split(' (')[0]
    return s if s[:2].isupper() else s[0].lower() + s[1:]


def _estar(e_gpa):
    return 1 / ((1 - NU ** 2) / (e_gpa * 1e3) + (1 - NU ** 2) / (L.MATERIALS['steel']['E'] * 1e3))


def _rim(pts, s=.3):
    xy = pts[:, :2]
    r = np.hypot(*xy.T)
    u = xy[np.argmax(r)] / r.max()
    for _ in range(4):
        d = xy @ u
        c = xy[d >= d.max() - s].mean(axis=0)
        u = c / np.linalg.norm(c)
    d = xy @ u
    sel = d >= d.max() - s
    w = float(np.ptp(xy[sel] @ np.array([-u[1], u[0]])))
    return max(w * w / (8 * s), .2), max(float(np.ptp(pts[sel, 2])), .3)


def _root(mesh, pts, rmax):
    r = np.hypot(pts[:, 0], pts[:, 1])
    a = ((np.arctan2(pts[:, 1], pts[:, 0]) + math.pi) / (2 * math.pi) * 180).astype(int) % 180
    edges = np.arange(0, rmax + .25, .25)
    k = np.digitize(r, edges) - 1
    full = [i for i in range(len(edges)) if len(np.unique(a[k == i])) >= 144]
    rb = edges[full[-1]] + .25 if full else float(r.min())
    lever = rmax - rb
    if lever < .5:
        return None
    dr = min(.3, lever / 3)
    z0, z1 = mesh.bounds[:, 2]

    def cyl(R):
        c = trimesh.creation.cylinder(R, z1 - z0 + 2, sections=128)
        c.apply_translation([0, 0, (z0 + z1) / 2])
        return c
    shell = trimesh.boolean.difference([cyl(rb + .1 + dr), cyl(rb + .1)], engine='manifold')
    cut = trimesh.boolean.intersection([mesh, shell], engine='manifold')
    rows = []
    for p in cut.split(only_watertight=False):
        h, v = float(np.ptp(p.vertices[:, 2])), abs(float(p.volume))
        if h > 1e-3 and v > 1e-4:
            w = v / (dr * h)
            rows.append((h * w * w / 6, w, h))
    if not rows:
        return None
    z, w, h = min(rows)
    return dict(lever=lever, width=w, height=h, modulus=z)


def _stronger(need, metal):
    c = sorted((k for k, m in L.MATERIALS.items() if m['yield_mpa'] >= need and not m['brittle'] and k != 'dlc_steel'),
               key=lambda k: (L.MATERIALS[k]['metal'] != metal, L.MATERIALS[k]['yield_mpa']))
    return _mname(L.MATERIALS[c[0]]) if c else None


def part_strength(p, R):
    m = p['mesh']
    rmax = float(np.hypot(*m.vertices[:, :2].T).max())
    if p['role'] == 'tip' or rmax < .85 * R:
        return None
    row = dict(name=p['name'], material=p['mat']['name'], yield_mpa=float(p['mat'].get('yield_mpa', 40)), brittle=bool(p['mat'].get('brittle', False)),
               metal=bool(p['mat'].get('metal')), mname=_mname(p['mat']))
    if not m.is_watertight:
        return dict(row, verdict='unknown', msg=f'The {p["name"]} is not a closed solid, so its strength could not be estimated.')
    pts = trimesh.sample.sample_surface(m, 40000, seed=1)[0]
    er, cl = _rim(pts)
    row.update(edge_radius=round(er, 2), contact_length=round(cl / 2, 2), _cc=math.sqrt(_estar(p['mat']['E']) / (math.pi * er * cl / 2)))
    try:
        rt = _root(m, pts, rmax)
    except Exception:
        rt = None
    if rt:
        row.update(lever=round(rt['lever'], 2), root_width=round(rt['width'], 2), root_height=round(rt['height'], 2), _cb=rt['lever'] / rt['modulus'])
    return row


def rate(row, F):
    if row.get('verdict') == 'unknown':
        return {k: v for k, v in row.items() if not k.startswith('_')}
    Y, br, n, mat = row['yield_mpa'], row['brittle'], row['name'], row['mname']
    n = n + ("'" if n.endswith('s') else "'s")
    pc = row['_cc'] * math.sqrt(F)
    sb = row['_cb'] * F if '_cb' in row else None
    sfc, sfb = DENT * Y / pc, (Y / sb if sb else math.inf)
    bend = sfb < sfc
    sf = min(sfc, sfb)
    lo, hi = (1.5, 3.0) if br else (1.0, 1.5)
    verdict = 'fail' if sf < lo else 'warn' if sf < hi else 'ok'
    if bend:
        who = f"{row['name']} roots" if 'blade' in row['name'] else f'{n} blade roots'
        what = f'The {who} see about {sb:.0f} MPa at a {F:.0f} N hit; {mat} yields at {Y:.0f} MPa'
    else:
        what = f"The {n} hitting edge sees about {pc:.0f} MPa of contact pressure at a {F:.0f} N hit; {mat} starts to dent at about {DENT * Y:.0f} MPa"
    if verdict == 'ok':
        msg = f'{what}, a safety factor of {sf:.1f}. It should hold up.'
    else:
        if verdict == 'warn':
            cons = f'so the margin is thin (safety factor {sf:.1f}) and ' + ('chips can start over many battles' if br else 'it will wear and dent over many battles')
        else:
            cons = 'so expect chips and cracks' if br else 'so expect the blades to bend' if bend else 'so expect dents and burrs on the edge'
        better = _stronger(Y * hi / sf, row['metal'])
        fix = (f'Thicken the blade root (now about {row["root_width"]:.1f} mm wide and {row["root_height"]:.1f} mm tall)' if bend
               else 'Round off or widen the hitting edge')
        msg = f'{what}, {cons}. {fix}' + (f' or use {better}.' if better and better != mat else '.')
    out = {k: v for k, v in row.items() if not k.startswith('_') and k != 'mname'}
    return dict(out, contact_mpa=round(pc, 1), dent_mpa=round(DENT * Y, 1), bending_mpa=None if sb is None else round(sb, 1), sf_contact=round(sfc, 2),
                sf_bending=None if sb is None else round(sfb, 2), safety_factor=round(sf, 2), governs='bending' if bend else 'contact',
                verdict=verdict, msg=msg)


def _worst(parts):
    return max((p['verdict'] for p in parts), key=RANK.get, default='ok')


def durability(b, force=None, source='reference', peaks=None):
    R = E.stats(b)['R']
    rows = [r for r in (part_strength(p, R) for p in b['parts']) if r]
    F = float(force or REF_FORCE)
    parts = [rate(r, F) for r in rows]
    out = dict(force=F, force_source=source, verdict=_worst(parts), parts=parts, note=NOTE)
    if not parts:
        out['msg'] = 'No part reaches the outer edge, so nothing was rated.'
    else:
        bad = [p for p in parts if p['verdict'] in ('fail', 'warn')]
        out['msg'] = ' '.join(p['msg'] for p in bad) or f'Every outer part holds a {F:.0f} N hit.'
    if peaks:
        out['battles'] = []
        for k, pk in peaks:
            if not pk:
                out['battles'].append(dict(k=k, peak=0, verdict='ok', safety_factor=None, worst_part=None))
                continue
            rr = [rate(r, pk) for r in rows if r.get('verdict') != 'unknown']
            w = min(rr, key=lambda x: x['safety_factor'], default=None)
            out['battles'].append(dict(k=k, peak=round(pk, 1), verdict=_worst(rr), safety_factor=w and w['safety_factor'], worst_part=w and w['name']))
    return out


def _after(s, masses):
    M, C, I = s['M'], s['C'], s['I']
    Mn = M + sum(m for m, _ in masses)
    Cn = (M * C + sum(m * np.asarray(p, float) for m, p in masses)) / Mn
    d = C - Cn
    In = I + M * (d @ d * np.eye(3) - np.outer(d, d))
    for m, p in masses:
        e = np.asarray(p, float) - Cn
        In = In + m * (e @ e * np.eye(3) - np.outer(e, e))
    ev, evec = np.linalg.eigh(In)
    ax = evec[:, np.argmax(np.abs(evec[2]))]
    return dict(imbalance_gmm=round(float(math.hypot(*Cn[:2]) * Mn), 4), axis_tilt=round(math.degrees(math.acos(min(1, abs(ax[2])))), 4))


def _solve(s, zs):
    c = s['M'] * complex(*s['C'][:2])
    if len(zs) == 1:
        return [-c]
    cp = -complex(s['I'][0, 2], s['I'][1, 2])
    z1, z2 = zs[0] - s['C'][2], zs[1] - s['C'][2]
    u2 = (-cp + c * z1) / (z2 - z1)
    return [-c - u2, u2]


def _spot(mesh, ang, rmax, side):
    for f in (.8, .7, .9, .6, .5, .4):
        r = f * rmax
        x, y = r * math.cos(ang), r * math.sin(ang)
        loc, _, _ = mesh.ray.intersects_location([[x, y, mesh.bounds[1][2] + 1]], [[0, 0, -1]], multiple_hits=True)
        z = np.unique(np.round(loc[:, 2], 4)) if len(loc) else []
        if len(z) >= 2:
            return (r, z[-1], z[-1] - z[-2]) if side == 'top' else (r, z[0], z[1] - z[0])
    return None


def _cw(m):
    v = m / (L.MATERIALS['tungsten']['density'] / 1000)
    for d in (2, 3, 4, 5, 6, 8, 10):
        h = v / (math.pi * d * d / 4)
        if h <= 2:
            return d, h
    return d, h


def _hole(m, rho, thick):
    v = m / rho
    for d in (2, 3, 4, 5, 6, 8):
        depth = v / (math.pi * d * d / 4)
        if depth <= .8 * thick:
            return d, depth
    return None


def _plan(s, host, kind, sides):
    mesh = host['mesh']
    rmax = float(np.hypot(*mesh.vertices[:, :2].T).max())
    zs = [mesh.bounds[1][2] if sd == 'top' else mesh.bounds[0][2] for sd in sides]
    for _ in range(3):
        items, masses = [], []
        for u, sd in zip(_solve(s, zs), sides):
            ang = math.atan2(u.imag, u.real) + (math.pi if kind == 'drill' else 0)
            sp = _spot(mesh, ang, rmax, sd)
            if sp is None:
                return None
            r, zf, thick = sp
            m = abs(u) / r
            sg = 1 if sd == 'top' else -1
            if kind == 'add':
                dia, h = _cw(m)
                z = zf + sg * h / 2
                it = dict(mass_g=m, r=r, angle=math.degrees(ang) % 360, z=z, side=sd, dia=dia, height=h)
            else:
                hl = _hole(m, host['rho'], thick)
                if hl is None:
                    return None
                z = zf - sg * hl[1] / 2
                it = dict(mass_g=m, r=r, angle=math.degrees(ang) % 360, z=z, side=sd, dia=hl[0], depth=hl[1])
            items.append(it)
            masses.append((m if kind == 'add' else -m, [r * math.cos(ang), r * math.sin(ang), z]))
        zs = [it['z'] for it in items]
    items = [{k: round(float(v), 4 if k == 'mass_g' else 2) if isinstance(v, (float, np.floating)) else v for k, v in it.items()} for it in items]
    n = host['name']
    if kind == 'add':
        txt = ' and '.join(f'{it["mass_g"]:.3f} g at r = {it["r"]:.1f} mm, angle {it["angle"]:.0f}° on the {it["side"]} of the {n}' for it in items)
        msg = f'Add {txt}.'
    else:
        msg = '. Then d'.join(f'rill a {it["dia"]:.1f} mm hole {it["depth"]:.2f} mm deep into the {it["side"]} of the {n} at r = {it["r"]:.1f} mm, angle {it["angle"]:.0f}° '
                             f'(removes {it["mass_g"]:.3f} g)' for it in items)
        msg = 'D' + msg + '.'
    return dict(kind=kind, planes=len(sides), host=n, items=items, residual=_after(s, masses), msg=msg)


def balance(b):
    s = E.stats(b)
    off = math.hypot(*s['C'][:2])
    out = dict(imbalance_gmm=round(float(off * s['M']), 4), com_offset_um=round(off * 1000, 1), axis_tilt=round(s['tilt'], 4),
               note='Angles are degrees counterclockwise from +X, seen from above. r is mm from the spin axis, z is mm above the tip. '
                    'Predictions treat each weight or hole as a point mass; apply and check again to confirm.')
    hosts = [p for p in b['parts'] if p['role'] != 'tip' and 'joint' not in p and p['mesh'].is_watertight]
    if off * s['M'] < .005 and s['tilt'] < .05:
        return dict(out, suggestions=[], msg='Already balanced: under 0.005 g·mm and 0.05° of tilt.')
    if not hosts:
        return dict(out, suggestions=[], msg='No rigid closed part to put a correction on.')
    host = max(hosts, key=lambda p: (round(float(np.hypot(*p['mesh'].vertices[:, :2].T).max()), 1), p['m']))
    top, bot = host['mesh'].bounds[:, 2][::-1]
    near = 'top' if abs(top - s['C'][2]) <= abs(bot - s['C'][2]) else 'bottom'
    sug = []
    for kind in ('add', 'drill'):
        for sides in ([near], ['top', 'bottom']):
            pl = _plan(s, host, kind, sides)
            if pl:
                sug.append(dict(pl, index=len(sug)))
    best = min(sug, key=lambda x: (x['residual']['imbalance_gmm'] + x['residual']['axis_tilt']), default=None)
    out['msg'] = (f'Center of mass is {off * 1000:.0f} µm off the axis ({off * s["M"]:.3f} g·mm) and the principal axis tilts {s["tilt"]:.2f}°. '
                  + (f'Best fix: {best["msg"]}' if best else 'No correction fits on this bey.'))
    return dict(out, suggestions=sug)


METRICS = [
    ('mass', 'Mass', 'g', 'higher', 'More mass hits harder and resists knock-outs.'),
    ('diameter', 'Diameter', 'mm', 'higher', 'A wider bey reaches the opponent first and stores more spin.'),
    ('height', 'Height', 'mm', None, 'Depends on the matchup: low beys duck hits, tall ones reach over.'),
    ('com_height', 'Center of mass height', 'mm', 'lower', 'A lower center of mass resists toppling.'),
    ('Iz', 'Spin inertia Iz', 'g·mm²', 'higher', 'More spin inertia stores more spin, so it lasts longer and hits with more momentum.'),
    ('Iperp', 'Tilt inertia I⊥', 'g·mm²', None, 'Only meaningful against Iz, see the ratio.'),
    ('ratio', 'Iz / I⊥', '', 'higher', 'A higher ratio is more gyroscopically stable.'),
    ('wobble_rpm', 'Wobble-out speed', 'rpm', 'lower', 'Stays upright down to a slower spin, so it outlasts.'),
    ('imbalance_gmm', 'Imbalance', 'g·mm', 'lower', 'Less imbalance means less vibration and drift.'),
    ('axis_tilt', 'Principal axis tilt', '°', 'lower', 'Less tilt means less wobble at speed.'),
]


def compare(entries):
    rows = []
    for bid, b in entries:
        c = E.check(b, dfm_on=False)
        tp = next((p for p in b['parts'] if p['role'] == 'tip'), None)
        tip = None
        if tp:
            tc = E.tip_contact(tp, c['mass'] / 1e3 * E.G, 2.3, 1.0)
            flat = tc['flat'] >= .3
            tip = dict(part=tp['name'], material=tp['mat']['name'], type='flat' if flat else 'point',
                       size_mm=round(tc['flat'] if flat else tc['curvature'], 2))
        rows.append(dict(id=bid, name=b['name'], **{k: c[k] for k, *_ in METRICS}, tip=tip,
                         materials={p['name']: p['mat']['name'] for p in b['parts']}))
    metrics = []
    for k, label, unit, better, note in METRICS:
        vals = [r[k] for r in rows]
        win = None
        if better and len(set(vals)) > 1:
            win = rows[(np.argmax if better == 'higher' else np.argmin)(vals)]['id']
        metrics.append(dict(key=k, label=label, unit=unit, better=better, winner=win, values={r['id']: r[k] for r in rows}, note=note))
    wins = {r['id']: sum(m['winner'] == r['id'] for m in metrics) for r in rows}
    return dict(beys=rows, metrics=metrics, wins=wins)
