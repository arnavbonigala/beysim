import copy, statistics

sig = lambda v: float(f'{v:.4g}')
import numpy as np
import trimesh
import engine as E

DEFAULT = dict(wear_k=1e-6, hardness_mpa=100.0, grip_loss=0.0, wear_source='generic polymer estimate')


def cut(mesh, h):
    lo, hi = mesh.bounds
    h = min(float(h), (hi[2] - lo[2]) * .9)
    if h <= 1e-6:
        return mesh
    box = trimesh.creation.box(bounds=[[lo[0] - 1, lo[1] - 1, lo[2] + h], [hi[0] + 1, hi[1] + 1, hi[2] + 1]])
    return trimesh.boolean.intersection([mesh, box], engine='manifold')


def depth_for(mesh, vol):
    v0 = abs(mesh.volume)
    if vol <= 0:
        return 0.0
    lo, hi = 0.0, (mesh.bounds[1][2] - mesh.bounds[0][2]) * .9
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if v0 - abs(cut(mesh, mid).volume) < vol else (lo, mid)
    return float(lo + hi) / 2


def coeffs(p):
    return {k: p['mat'].get(k, v) for k, v in DEFAULT.items()}


def volume(p, work_j):
    c = coeffs(p)
    return c['wear_k'] * work_j * 1e3 / c['hardness_mpa']


def worn_cfg(cfg, state):
    cfg = copy.deepcopy(cfg)
    for pn, st in state.items():
        spec = cfg['parts'][pn]
        spec['worn'] = round(float(st['depth']), 5)
        if st.get('friction') is not None:
            spec['friction'] = round(float(st['friction']), 4)
    return cfg


def geometry(b, stadium=None):
    env = E.stadium_env(stadium)
    w = E.stats(b)['M'] / 1e3 * E.G
    out = {}
    for p in b['parts']:
        if p['role'] == 'tip':
            tc = E.tip_contact(p, w, env['floor_E'], 1.0, env['flat_scale'], env['point_scale'])
            out[p['name']] = dict(flat_mm=round(tc['flat'], 4), contact_radius_mm=round(tc['curvature'], 4), height_mm=round(float(np.ptp(p['mesh'].vertices[:, 2])), 4),
                                  friction=round(p['mu'], 4))
    return out


def _work(results, name, tips):
    rows = [(r, r['beys'].index(name)) for r in results if name in r['beys'] and r.get('contact_work')]
    return {t: statistics.mean([r['contact_work'][i].get(t, {}).get('work_J', 0.0) for r, i in rows]) if rows else 0.0 for t in tips}


def series(cfg, folder, p, run, progress=None):
    b0 = E.load_bey(cfg, folder)
    tips = {q['name']: q for q in b0['parts'] if q['role'] == 'tip'}
    N = int(p.get('battles', 20))
    pts = sorted(set(int(round(x)) for x in np.linspace(0, N, int(p.get('checkpoints', 4)) + 1)))
    n, quality, tmax, seed, st = int(p.get('n', 1)), p.get('quality', 'fast'), float(p.get('time', 60)), int(p.get('seed', 0)), p.get('stadium')
    launch = dict(dict(rpm=6500), **(p.get('launch') or {}))
    given = p.get('results')
    vol = {t: 0.0 for t in tips}
    state = {}
    S = dict(battle=[], stamina_s=[], final_rpm=[], wear_mm3={t: [] for t in tips}, height_loss_mm={t: [] for t in tips}, flat_mm={t: [] for t in tips},
             contact_radius_mm={t: [] for t in tips}, friction={t: [] for t in tips}, work_J={t: [] for t in tips})
    if p.get('opponent'):
        S['win_rate'] = []
    for k, nb in enumerate(pts):
        c = worn_cfg(cfg, state)
        b = E.load_bey(c, folder)
        me = dict(cfg=c, folder=str(folder), launch=launch)
        jobs = [dict(beys=[me], stadium=st, time=tmax, quality=quality, seed=seed + j) for j in range(n)]
        if p.get('opponent'):
            jobs += [dict(beys=[me, p['opponent']], stadium=st, time=min(tmax, 30), quality=quality, seed=seed + j) for j in range(n)]
        res = run(jobs)
        solo, duel = res[:n], res[n:]
        S['battle'].append(nb)
        S['stamina_s'].append(round(statistics.mean(r['time'] for r in solo), 2))
        S['final_rpm'].append(round(statistics.mean(r['final_rpm'][0] for r in solo)))
        if duel:
            S['win_rate'].append(round(sum(r['winner'] == 0 for r in duel) / len(duel), 3))
        W = _work(given, b0['name'], tips) if given else _work(duel or solo, b['name'], tips)
        geo = geometry(b, st)
        for t in tips:
            S['wear_mm3'][t].append(sig(vol[t]))
            S['height_loss_mm'][t].append(sig(state.get(t, {}).get('depth', 0.0)))
            for key in ('flat_mm', 'contact_radius_mm', 'friction'):
                S[key][t].append(geo[t][key])
            S['work_J'][t].append(sig(W[t]))
        if progress:
            progress(k + 1, len(pts))
        if k + 1 < len(pts):
            for t, q in tips.items():
                vol[t] += volume(q, W[t]) * (pts[k + 1] - nb)
                d = depth_for(q['mesh'], vol[t])
                cf = coeffs(q)
                state[t] = dict(depth=d, friction=q['mu'] * max(.6, 1 - cf['grip_loss'] * d) if cf['grip_loss'] else None)
    final = {t: dict(wear_mm3=S['wear_mm3'][t][-1], height_loss_mm=S['height_loss_mm'][t][-1], flat_mm=S['flat_mm'][t][-1],
                     contact_radius_mm=S['contact_radius_mm'][t][-1], friction=S['friction'][t][-1]) for t in tips}
    s0, s1 = S['stamina_s'][0], S['stamina_s'][-1]
    effect = dict(stamina_new_s=s0, stamina_worn_s=s1, stamina_change_pct=round(100 * (s1 - s0) / s0, 1) if s0 else 0.0,
                  final_rpm_new=S['final_rpm'][0], final_rpm_worn=S['final_rpm'][-1])
    if 'win_rate' in S:
        effect.update(win_rate_new=S['win_rate'][0], win_rate_worn=S['win_rate'][-1])
    return dict(bey=b0['name'], battles=N, series=S, final=final, effect=effect,
                parts={t: dict(material=q['mat']['name'], **coeffs(q)) for t, q in tips.items()},
                worn_parts={t: {k: v for k, v in dict(worn=round(s['depth'], 5), friction=None if s['friction'] is None else round(s['friction'], 4)).items() if v is not None}
                            for t, s in state.items()},
                basis='given battle results' if given else 'battles against the opponent' if p.get('opponent') else 'one stamina spin per battle')
