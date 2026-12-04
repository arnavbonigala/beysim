import copy, math, statistics
import numpy as np
from scipy.stats import qmc, spearmanr
import engine as E
import api

GOALS = ('stamina', 'win_rate', 'weighted')
LIMIT_FIELDS = ('mass', 'diameter', 'height', 'wobble_rpm')


def parse_knob(k):
    if isinstance(k, str):
        path, rng = k.split('=', 1)
        v = [float(x) for x in rng.split(':')]
        k = dict(path=path, min=v[0], max=v[1], **({'step': v[2]} if len(v) > 2 else {}))
    k = dict(k, min=float(k['min']), max=float(k['max']))
    if k['max'] <= k['min']:
        raise ValueError(f'knob {k["path"]}: max must be above min')
    return k


def locate(cfg, path):
    keys = path.split('.')
    d = cfg
    for k in keys[:-1]:
        try:
            d = d[int(k)] if isinstance(d, list) else d[k]
        except (KeyError, IndexError, ValueError, TypeError):
            raise KeyError(f'knob path "{path}" not found: no "{k}"')
        if not isinstance(d, (dict, list)):
            raise KeyError(f'knob path "{path}" not found: "{k}" is not a table')
    last = int(keys[-1]) if isinstance(d, list) else keys[-1]
    return d, last


def get_value(cfg, path):
    d, k = locate(cfg, path)
    try:
        return d[k]
    except (KeyError, IndexError):
        return None


def set_value(cfg, path, v):
    d, k = locate(cfg, path)
    d[k] = v


def snap(k, u):
    v = k['min'] + float(np.clip(u, 0, 1)) * (k['max'] - k['min'])
    if k.get('step'):
        v = k['min'] + round((v - k['min']) / k['step']) * k['step']
        v = min(v, k['max'])
    if k.get('integer'):
        return int(round(v))
    return round(v, 6)


def unit(k, v):
    return (v - k['min']) / (k['max'] - k['min'])


def violations(c, limits):
    out = [r['msg'] for r in c['rules'] if not r.get('advice') and not r['ok']]
    for key, lim in (limits or {}).items():
        side, field = key.split('_', 1)
        if field not in LIMIT_FIELDS or side not in ('max', 'min'):
            raise ValueError(f'unknown limit "{key}". Use max_ or min_ with {", ".join(LIMIT_FIELDS)}')
        val = c[field]
        if (side == 'max' and val > lim) or (side == 'min' and val < lim):
            out.append(f'{field} {val} is {"above" if side == "max" else "below"} the {lim} limit')
    return out


def projected(r, wobble_rpm):
    t, f = r['time'], r['final_rpm'][0]
    rpm = r['series']['rpm'][0]
    if r['finish'] != 'time' or f <= wobble_rpm or not rpm or rpm[0] <= f:
        return t
    return t + (f - wobble_rpm) * t / (rpm[0] - f)


def run(p, progress=None):
    bid = p['bey']
    base = E.read_cfg(api.folder(bid))
    knobs = [parse_knob(k) for k in p['knobs']]
    if not knobs:
        raise ValueError('Give at least one knob.')
    goal = p.get('goal', 'stamina')
    if goal not in GOALS:
        raise ValueError(f'goal must be one of {", ".join(GOALS)}')
    opps = p.get('opponents') or ([p['opponent']] if p.get('opponent') else [])
    if goal != 'stamina' and not opps:
        raise ValueError(f'goal "{goal}" needs opponents')
    base_vals = [get_value(base, k['path']) for k in knobs]
    budget = int(p.get('budget', 24))
    n = int(p.get('n', 2))
    tmax = float(p.get('time', 60))
    btime = float(p.get('battle_time', min(tmax, 30)))
    w = float(p.get('weight', .5))
    seed = int(p.get('seed', 0))
    sim = dict(n=n, stadium=p.get('stadium'), quality=p.get('quality', 'fast'), seed=seed)
    use_st = goal != 'win_rate'
    use_bt = goal != 'stamina'
    per = n * (use_st + use_bt * len(opps))
    total = budget * per
    batch = int(p.get('batch') or max(4, min(8, budget // 3)))
    rng = np.random.default_rng(seed)
    rows, seen, history = [], set(), []
    state = dict(done=0, sims=0, proposals=0)

    def make(vals, origin):
        key = tuple(vals)
        if key in seen:
            return None
        seen.add(key)
        cfg = copy.deepcopy(base)
        for k, v in zip(knobs, vals):
            set_value(cfg, k['path'], v)
        row = dict(knobs={k['path']: v for k, v in zip(knobs, vals)}, origin=origin, cfg=cfg)
        try:
            c = E.check(E.load_bey(cfg, api.folder(bid)), p.get('rules'), dfm_on=False)
            row.update(mass=c['mass'], diameter=c['diameter'], height=c['height'], wobble_rpm=c['wobble_rpm'])
            row['reasons'] = violations(c, p.get('limits'))
        except Exception as e:
            row['reasons'] = [f'{type(e).__name__}: {e}']
        row['legal'] = not row['reasons']
        row['score'] = None
        return row

    def evaluate(batch_rows):
        rows.extend(batch_rows)
        go = [r for r in batch_rows if r['legal']]
        jobs, idx = [], []
        for i, r in enumerate(go):
            me = dict(id=bid, cfg=r['cfg'], launch=p.get('launch', {}))
            if use_st:
                for j in api._sim_jobs(dict(sim, beys=[me], time=tmax)):
                    jobs.append(j); idx.append((i, 'st', None))
            if use_bt:
                for oi, o in enumerate(opps):
                    for j in api._sim_jobs(dict(sim, beys=[me, o], time=btime)):
                        jobs.append(j); idx.append((i, 'bt', oi))
        if not jobs:
            return
        res = api._run(jobs, progress, total, state['done'])
        state['done'] += len(jobs)
        acc = [dict(st=[], proj=[], bt=[[] for _ in opps]) for _ in go]
        for (i, kind, oi), r in zip(idx, res):
            if kind == 'st':
                acc[i]['st'].append(r['time'])
                acc[i]['proj'].append(projected(r, go[i]['wobble_rpm']))
            else:
                acc[i]['bt'][oi].append(1 if r['winner'] == 0 else .5 if r['winner'] is None else 0)
        for r, a in zip(go, acc):
            st = a['proj']
            wr = [statistics.mean(x) for x in zip(*a['bt'])] if use_bt else []
            per_run = st if goal == 'stamina' else wr if goal == 'win_rate' else [w * s / tmax + (1 - w) * b for s, b in zip(a['st'], wr)]
            r['score'] = round(statistics.mean(per_run), 4)
            r['std'] = round(statistics.stdev(per_run), 4) if len(per_run) > 1 else 0.0
            if st:
                r['stamina_time'] = round(statistics.mean(a['st']), 2)
                r['projected_time'] = round(statistics.mean(st), 2)
            if wr:
                r['win_rate'] = round(statistics.mean(wr), 3)
                r['win_rate_by_opponent'] = [round(statistics.mean(x), 3) for x in a['bt']]
            state['sims'] += 1
            best = max(x['score'] for x in rows if x['score'] is not None)
            history.append(dict(eval=state['sims'], score=r['score'], best=best))

    def propose(us, origin):
        out = []
        for u in us:
            state['proposals'] += 1
            r = make([snap(k, x) for k, x in zip(knobs, u)], origin)
            if r:
                out.append(r)
        return out

    first = []
    if all(isinstance(v, (int, float)) and k['min'] <= v <= k['max'] for k, v in zip(knobs, base_vals)):
        first += propose([[unit(k, v) for k, v in zip(knobs, base_vals)]], 'baseline')
    n0 = max(2, min(budget, max(batch, 2 * len(knobs) + 2))) - len(first)
    first += propose(qmc.LatinHypercube(d=len(knobs), seed=seed).random(max(n0, 1)), 'initial')
    pending = first
    sigma, best_seen = .25, None
    while state['proposals'] < budget * 10:
        legal = [r for r in pending if r['legal']]
        room = budget - state['sims']
        if len(legal) > room:
            drop = legal[room:]
            pending = [r for r in pending if all(r is not x for x in drop)]
            for r in drop:
                seen.discard(tuple(r['knobs'].values()))
        evaluate(pending)
        if state['sims'] >= budget:
            break
        scored = sorted((r for r in rows if r['score'] is not None), key=lambda r: -r['score'])
        if scored:
            top = scored[0]
            if best_seen is not None and top['score'] <= best_seen:
                sigma = max(sigma * .6, .02)
            best_seen = top['score']
            elite = scored[:max(2, len(scored) // 4)]
            center = np.array([unit(k, top['knobs'][k['path']]) for k in knobs])
            spread = np.std([[unit(k, r['knobs'][k['path']]) for k in knobs] for r in elite], axis=0)
            scale = np.clip(np.maximum(spread, sigma), .02, .5)
            us = np.clip(center + rng.normal(size=(batch, len(knobs))) * scale, 0, 1)
            pending = propose(us, 'refine')
        else:
            pending = propose(rng.random((batch, len(knobs))), 'explore')
    rows.sort(key=lambda r: (r['score'] is None, -(r['score'] or 0)))
    for i, r in enumerate(rows):
        r['rank'] = i + 1
    scored = [r for r in rows if r['score'] is not None]
    sens = {}
    for k in knobs:
        xs = [r['knobs'][k['path']] for r in scored]
        ys = [r['score'] for r in scored]
        rho = spearmanr(xs, ys)[0] if len(scored) >= 3 and len(set(xs)) > 1 and len(set(ys)) > 1 else None
        sens[k['path']] = None if rho is None or math.isnan(rho) else round(float(rho), 3)
    best = scored[0] if scored else None
    out = dict(kind='optimize', goal=goal, bey=bid, knobs=knobs, rows=rows, history=history, sensitivity=sens,
               best=best and dict(knobs=best['knobs'], score=best['score'], std=best['std'],
                                  stderr=round(best['std'] / math.sqrt(n), 4), cfg=best['cfg']),
               baseline=next((r for r in rows if r['origin'] == 'baseline'), None),
               evaluated=state['sims'], rejected=sum(not r['legal'] for r in rows), sims=state['done'], params=p)
    if best and p.get('save_as'):
        out['saved'] = api.apply_candidate(bid, best['cfg'], p['save_as'])['id']
    return out
