import itertools, json, math, re, time, uuid

import numpy as np
import api
import engine as E
import stadium as S

FINISHES = ('ring-out', 'burst', 'spin', 'xtreme')
SPACE = dict(tip_scale=(1.0, .1, 10.0), grip=(None, .3, 3.0), damping=(None, .1, 2.0))


def _path():
    return api.HOME / 'matches.json'


def list_matches():
    try:
        return json.loads(_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []


def _write(ms):
    _path().write_text(json.dumps(ms, indent=1), encoding='utf-8')


def _count(v, what):
    try:
        k = int(v or 0)
    except (TypeError, ValueError):
        raise ValueError(f'{what} must be a whole number')
    if k < 0 or k > 999:
        raise ValueError(f'{what} must be 0 to 999')
    return k


def log_match(m):
    a, b = str(m.get('a') or ''), str(m.get('b') or '')
    for x in (a, b):
        api.folder(x)
        E.read_cfg(api.folder(x))
    st = str(m.get('stadium') or 'classic')
    S.resolve(dict(preset=st))
    wins = {side: {f: _count((m.get('wins') or {}).get(side, {}).get(f), f'{side.upper()} {f} wins') for f in FINISHES} for side in ('a', 'b')}
    for side in ('a', 'b'):
        extra = set((m.get('wins') or {}).get(side, {})) - set(FINISHES)
        if extra:
            raise ValueError(f'unknown finish {", ".join(sorted(extra))}. Use {", ".join(FINISHES)}')
    draws = _count(m.get('draws'), 'draws')
    if not sum(wins['a'].values()) + sum(wins['b'].values()) + draws:
        raise ValueError('Enter at least one round.')
    rpm = {k: float(m[k]) for k in ('rpm_a', 'rpm_b') if m.get(k) not in (None, '')}
    date = str(m.get('date') or time.strftime('%Y-%m-%d'))
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        raise ValueError('date must be YYYY-MM-DD')
    e = dict(id=uuid.uuid4().hex[:10], date=date, a=a, b=b, stadium=st, wins=wins, draws=draws, note=str(m.get('note') or '')[:200], **rpm)
    ms = list_matches()
    ms.append(e)
    _write(ms)
    return e


def delete_match(mid):
    ms = list_matches()
    keep = [m for m in ms if m['id'] != mid]
    if len(keep) == len(ms):
        raise KeyError(f'no match "{mid}"')
    _write(keep)
    return dict(deleted=mid)


def _groups(ids=None):
    out = {}
    for m in list_matches():
        if ids and m['id'] not in ids:
            continue
        a, b, wa, wb = m['a'], m['b'], m['wins']['a'], m['wins']['b']
        ra, rb = m.get('rpm_a'), m.get('rpm_b')
        if a > b:
            a, b, wa, wb, ra, rb = b, a, wb, wa, rb, ra
        g = out.setdefault((a, b, m['stadium']), dict(a=a, b=b, stadium=m['stadium'], wa={f: 0 for f in FINISHES}, wb={f: 0 for f in FINISHES}, draws=0, matches=0, rpm_a=[], rpm_b=[]))
        for f in FINISHES:
            g['wa'][f] += wa[f]
            g['wb'][f] += wb[f]
        g['draws'] += m['draws']
        g['matches'] += 1
        g['rpm_a'] += [ra] if ra else []
        g['rpm_b'] += [rb] if rb else []
    if not out:
        raise ValueError('Log at least one real match first.')
    return list(out.values())


def _fin(f):
    return f if f in ('ring-out', 'burst', 'xtreme') else 'spin'


def _wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def _jobs(groups, p, st_over):
    jobs, idx = [], []
    for gi, g in enumerate(groups):
        beys = [dict(id=g['a']), dict(id=g['b'])]
        for side, key in ((0, 'rpm_a'), (1, 'rpm_b')):
            if g[key]:
                beys[side]['rpm'] = sum(g[key]) / len(g[key])
        q = dict(beys=beys, n=int(p.get('n', 8)), time=float(p.get('time', 60)), quality=p.get('quality', 'fast'),
                 stadium=dict(preset=g['stadium'], **st_over), seed=int(p.get('seed', 0)))
        for j in api._sim_jobs(q):
            jobs.append(j)
            idx.append(gi)
    return jobs, idx


def _score(groups, res, idx):
    rows, nll, games = [], 0.0, 0
    for gi, g in enumerate(groups):
        rr = [r for r, i in zip(res, idx) if i == gi]
        sa = {f: 0 for f in FINISHES}
        sb = {f: 0 for f in FINISHES}
        sd = 0
        for r in rr:
            if r['winner'] is None:
                sd += 1
            else:
                (sa if r['winner'] == 0 else sb)[_fin(r['finish'])] += 1
        n_sim = len(rr)
        wa, wb, d = sum(g['wa'].values()), sum(g['wb'].values()), g['draws']
        N = wa + wb + d
        p_sim = (sum(sa.values()) + .5 * sd + .5) / (n_sim + 1)
        nll -= (wa + d / 2) * math.log(p_sim) + (wb + d / 2) * math.log(1 - p_sim)
        dec = sum(sa.values()) + sum(sb.values())
        for f in FINISHES:
            q = (sa[f] + sb[f] + .5) / (dec + 2)
            nll -= (g['wa'][f] + g['wb'][f]) * math.log(q)
        games += N
        real = (wa + d / 2) / N
        ci = _wilson(wa + d / 2, N)
        sim = (sum(sa.values()) + .5 * sd) / n_sim
        names = [E.read_cfg(api.folder(x)).get('name', x) for x in (g['a'], g['b'])]
        rows.append(dict(a=g['a'], b=g['b'], a_name=names[0], b_name=names[1], stadium=g['stadium'], matches=g['matches'], rounds=N,
                         real_win_rate=round(real, 3), interval=ci, sim_win_rate=round(sim, 3), difference=round(sim - real, 3),
                         inside=bool(ci[0] <= sim <= ci[1]), sim_battles=n_sim,
                         real_finishes={f: g['wa'][f] + g['wb'][f] for f in FINISHES} | dict(draw=d),
                         sim_finishes={f: sa[f] + sb[f] for f in FINISHES} | dict(draw=sd)))
    return rows, nll / max(games, 1)


def compare(p, progress=None):
    groups = _groups(p.get('ids'))
    jobs, idx = _jobs(groups, p, {})
    res = api._run(jobs, progress)
    rows, loss = _score(groups, res, idx)
    return dict(kind='match_compare', rows=rows, loss=round(loss, 4), inside=sum(r['inside'] for r in rows), matchups=len(rows), calibration=E.calibration(), params=p)


def fit(p, progress=None):
    groups = _groups(p.get('ids'))
    keys = [k if k != 'restitution' else 'damping' for k in (p.get('fit') or ['tip_scale'])]
    bad = [k for k in keys if k not in SPACE]
    if bad:
        raise ValueError(f'cannot fit {", ".join(bad)}. Options: tip_scale, grip, restitution')
    stadiums = sorted({g['stadium'] for g in groups})
    if ('grip' in keys or 'damping' in keys) and len(stadiums) > 1:
        raise ValueError(f'Stadium grip and bounciness are per stadium. Pick matches from one stadium; these use {", ".join(stadiums)}.')
    cal = E.calibration()
    sres = S.resolve(dict(preset=stadiums[0]))
    start = dict(tip_scale=1.0, grip=float(sres.get('grip', 1.0)), damping=float(sres.get('dampratio', 1.0)))
    start = {k: start[k] for k in keys}
    lo = np.log([SPACE[k][1] for k in keys])
    hi = np.log([SPACE[k][2] for k in keys])
    budget = int(p.get('budget', 12))
    cache = {}
    total = 0

    def over(v):
        o = {}
        if 'tip_scale' in v:
            o.update(flat_scale=cal['flat_scale'] * v['tip_scale'], point_scale=cal['point_scale'] * v['tip_scale'])
        if 'grip' in v:
            o['grip'] = v['grip']
        if 'damping' in v:
            o['dampratio'] = v['damping']
        return o

    def evaluate(v):
        key = tuple(round(v[k], 4) for k in keys)
        if key not in cache:
            jobs, idx = _jobs(groups, p, over(v))
            cache[key] = _score(groups, api._run(jobs), idx)
            if progress:
                progress(len(cache), total)
        return cache[key]

    per = max(3, int(round(budget ** (1 / len(keys)))))
    axes = [sorted({float(x) for x in np.round(np.exp(np.linspace(max(lo[i], math.log(start[k]) - 1.2), min(hi[i], math.log(start[k]) + 1.2), per)), 4)} | {round(start[k], 4)}) for i, k in enumerate(keys)]
    total = int(np.prod([len(x) for x in axes]))
    before = evaluate(start)
    for combo in itertools.product(*axes):
        evaluate(dict(zip(keys, combo)))
    best = min(cache, key=lambda q: cache[q][1])
    vb = dict(zip(keys, best))
    after = cache[best]
    apply = dict(calibration={}, stadium={}, label=f'Calibrated from real matches ({stadiums[0]})')
    if 'tip_scale' in vb:
        apply['calibration'] = dict(flat_scale=round(cal['flat_scale'] * vb['tip_scale'], 4), point_scale=round(cal['point_scale'] * vb['tip_scale'], 4))
    if 'grip' in vb:
        apply['stadium']['grip'] = round(vb['grip'], 3)
    if 'damping' in vb:
        apply['stadium']['dampratio'] = round(vb['damping'], 3)
    return dict(kind='match_fit', fitted={k: round(v, 4) for k, v in vb.items()}, start=start, loss_before=round(before[1], 4), loss_after=round(after[1], 4),
                rows_before=before[0], rows_after=after[0], apply=apply, stadium=stadiums[0], save_as=re.sub(r'[^A-Za-z0-9_-]', '_', stadiums[0])[:31] + '-matches',
                evaluations=len(cache), table=sorted([dict(zip(keys, q), loss=round(v[1], 4)) for q, v in cache.items()], key=lambda r: r['loss']), params=p)
