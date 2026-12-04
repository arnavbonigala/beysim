import copy, hashlib, io, itertools, json, math, os, re, shutil, statistics, threading, time, uuid, zipfile
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import numpy as np
import engine as E
import library as L
import designs
import analysis as A
import stadium as S
import launcher as LA
import session as _session

HERE = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get('BEYSIM_HOME', Path.home() / 'beysim'))
BEYS = HOME / 'beys'
_pool = None
_lock = threading.Lock()
JOBS = {}


def _seed_workspace():
    if BEYS.exists():
        return
    BEYS.mkdir(parents=True)
    for d in (HERE / 'examples').iterdir():
        if (d / 'bey.toml').exists():
            shutil.copytree(d, BEYS / d.name)
    for pid, cfg in L.PRESETS.items():
        E.save_cfg(BEYS / pid, cfg)


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')[:48] or 'bey'


def folder(bid):
    _seed_workspace()
    p = Path(str(bid)).expanduser()
    if p.is_absolute() or os.sep in str(bid) or '/' in str(bid):
        if p.is_dir() and ((p / 'bey.toml').exists() or (p / 'bey.json').exists()):
            return p.resolve()
        raise KeyError(f'no bey at {p}')
    f = (BEYS / bid).resolve()
    if f.parent != BEYS.resolve() or not f.is_dir():
        raise KeyError(f'no bey "{bid}"')
    return f


def library():
    return dict(templates={k: dict(label=v['label'], slot=v['slot'], material=v['material'], role=v.get('role'), params=v['params'])
                           for k, v in L.TEMPLATES.items()},
                materials=L.MATERIALS, processes=L.PROCESSES, rulesets=L.RULESETS, stadiums=L.STADIUMS,
                presets={k: v['name'] for k, v in L.PRESETS.items()}, tip_shapes=L.TIP_SHAPES, quality=list(E.QUALITY),
                colors=E.COLORS)


def list_beys():
    _seed_workspace()
    out = []
    for d in sorted(BEYS.iterdir()):
        if not d.is_dir() or not ((d / 'bey.toml').exists() or (d / 'bey.json').exists()):
            continue
        try:
            cfg = E.read_cfg(d)
            out.append(dict(id=d.name, folder=str(d) + os.sep, name=cfg.get('name', d.name), spin=cfg.get('spin', 'right'), parts=len(cfg.get('parts', {})), system=cfg.get('system', 'metal'),
                            source=cfg.get('source', {}).get('site'), rules=cfg.get('rules', 'open') if isinstance(cfg.get('rules', 'open'), str) else 'custom'))
        except Exception as e:
            out.append(dict(id=d.name, name=d.name, error=str(e)))
    return out


def get_bey(bid, details=True):
    f = folder(bid)
    cfg = E.read_cfg(f)
    out = dict(id=bid, cfg=cfg, files=sorted(p.name for p in f.iterdir() if p.suffix.lower() in designs.MESH_EXT))
    if details:
        try:
            b = E.load_bey(f)
            s = E.stats(b)
            out['parts'] = [dict(name=p['name'], mass=round(p['m'], 3), material=p['mat']['name'], role=p['role'],
                                 watertight=bool(p['mesh'].is_watertight), faces=len(p['mesh'].faces),
                                 bounds=np.round(p['mesh'].bounds, 3).tolist()) for p in b['parts']]
            out['summary'] = dict(mass=round(s['M'], 2), diameter=round(2 * s['R'], 2), height=round(s['H'], 2),
                                  com=np.round(s['C'], 3).tolist(), wobble_rpm=round(s['wout'] * 60 / 2 / math.pi))
        except Exception as e:
            out['error'] = str(e)
    return out


def properties(bid, cfg=None):
    f = folder(bid)
    b = E.load_bey(cfg, f) if cfg else E.load_bey(f)
    return E.mass_table(b)


def part_profile(bid, part, cfg=None):
    b = E.load_bey(copy.deepcopy(cfg), folder(bid)) if cfg else E.load_bey(folder(bid))
    for p in b['parts']:
        if p['name'] == part:
            m = p['mesh'].copy()
            m.apply_translation([0, 0, -m.bounds[0][2]])
            return dict(points=E.part_profile(m), base=round(p['z_pre'], 4))
    raise KeyError(f'no part "{part}"')


def profile_features(bid, part, cfg=None):
    cfg = cfg or E.read_cfg(folder(bid))
    spec = cfg['parts'][part]
    if spec.get('profile'):
        prof = spec['profile']
    elif spec.get('template') in ('revolve', 'tip_profile'):
        prof = (spec.get('params') or {}).get('profile') or next(p['default'] for p in L.TEMPLATES[spec['template']]['params'] if p['name'] == 'profile')
    else:
        prof = None
    pts = [[float(v) for v in q.split(',')] for q in prof.split()] if prof else [list(q) for q in part_profile(bid, part, cfg)['points']]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    if pts[0][0] > 0 or pts[-1][0] > 0:
        pts = ([[0.0, pts[0][1]]] if pts[0][0] > 0 else []) + pts + ([[0.0, pts[-1][1]]] if pts[-1][0] > 0 else [])
    n = len(pts)
    ents = [dict(id=f'l{i + 1}', type='line', p=[[round(pts[i][0], 4), round(pts[i][1], 4)], [round(pts[(i + 1) % n][0], 4), round(pts[(i + 1) % n][1], 4)]]) for i in range(n)]
    cons = [dict(type='coincident', a=f'l{i + 1}.p1', b=f'l{(i + 1) % n + 1}.p0') for i in range(n)]
    return [dict(type='sketch', name='Profile', plane='XY', entities=ents, constraints=cons), dict(type='revolve', name='Body', sketch='Profile', angle=360)]


def reshape_as_features(bid, part, cfg=None, save=True):
    f = folder(bid)
    cfg = copy.deepcopy(cfg) if cfg else E.read_cfg(f)
    if cfg['parts'][part].get('features'):
        raise ValueError(f'{part} is already built from features. Edit its sketches in the Feature Tree.')
    b = E.load_bey(copy.deepcopy(cfg), f)
    feats = profile_features(bid, part, cfg)
    spec = cfg['parts'][part]
    me = next(p for p in b['parts'] if p['name'] == part)
    if not cfg.get('stack'):
        seq = sorted([p for p in b['parts'] if p['tdef'].get('slot') is not None and 'offset' not in p['spec'] and 'attach' not in p['spec']], key=lambda p: p['tdef']['slot'])
        if me in seq:
            cfg['stack'] = [p['name'] for p in seq]
    if me['role'] == 'tip':
        spec['role'] = 'tip'
    for k in ('template', 'params', 'profile', 'profile_base', 'file', 'up', 'scale', 'features', 'rollback'):
        spec.pop(k, None)
    spec['features'] = feats
    E.load_bey(copy.deepcopy(cfg), f)
    if not save:
        return dict(cfg=cfg)
    _snapshot(f)
    E.save_cfg(f, cfg)
    return get_bey(bid)


def collision_glb(bid):
    return E.collision_scene(E.load_bey(folder(bid))).export(file_type='glb')


def save_bey(bid, cfg):
    f = folder(bid)
    E.load_bey(cfg, f)
    _snapshot(f)
    _session.journal(bid, cfg)
    E.save_cfg(f, cfg)
    return get_bey(bid)


def _new_id(name):
    _seed_workspace()
    base = slug(name)
    bid, k = base, 2
    while (BEYS / bid).exists():
        bid = f'{base}-{k}'; k += 1
    return bid


def create_bey(name, preset=None, copy_from=None):
    bid = _new_id(name)
    if copy_from:
        shutil.copytree(folder(copy_from), BEYS / bid, ignore=shutil.ignore_patterns('.versions'))
        cfg = E.read_cfg(BEYS / bid)
        cfg['name'] = name
    elif preset:
        cfg = copy.deepcopy(L.PRESETS[preset]); cfg['name'] = name
    else:
        cfg = dict(name=name, spin='right', rules='open', parts={
            'tip': dict(template='tip', params=dict(shape='sharp'), material='pom'),
            'wheel': dict(template='wheel', params=dict(style='smooth'), material='steel')})
    E.save_cfg(BEYS / bid, cfg)
    return get_bey(bid)


def delete_bey(bid):
    shutil.rmtree(folder(bid))
    return dict(deleted=bid)


def add_file(bid, filename, data):
    f = folder(bid)
    name = Path(filename).name
    if Path(name).suffix.lower() not in designs.MESH_EXT + ['.zip']:
        raise ValueError('Upload an STL, 3MF, STEP, OBJ, GLB, PLY or ZIP file.')
    tmp = f / '_upload'
    tmp.mkdir(exist_ok=True)
    (tmp / name).write_bytes(data)
    try:
        cfg = E.read_cfg(f)
        sub, info = designs.import_files([tmp / name], tmp / 'out', material='steel')
        for pn, pv in sub['parts'].items():
            n = designs.safe_name(pn, set(cfg['parts']) | {Path(x).stem for x in os.listdir(f)})
            ext = Path(pv['file']).suffix
            shutil.move(tmp / 'out' / pv['file'], f / f'{n}{ext}')
            pv['file'] = f'{n}{ext}'
            pv.pop('center', None)
            cfg['parts'][n] = pv
        E.save_cfg(f, cfg)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return get_bey(bid)


def import_paths(paths, name=None, meta=None):
    import share
    if len(paths) == 1 and share.is_package(paths[0]):
        r = share.unpack(paths[0], name)
        return dict(r, import_info=dict(package=True, laid_out=False, parts=len(r['cfg']['parts'])))
    tmp_cfg, info = designs.import_files(paths, HOME / '_tmp_import', name=name, meta=meta)
    bid = _new_id(tmp_cfg['name'])
    shutil.move(HOME / '_tmp_import', BEYS / bid)
    E.save_cfg(BEYS / bid, tmp_cfg)
    return dict(get_bey(bid), import_info=info)


def import_url(url, name=None, files=None):
    paths, meta = designs.fetch(url, files)
    try:
        return import_paths(paths, name, meta)
    finally:
        shutil.rmtree(paths[0].parent, ignore_errors=True)


def search_designs(query='beyblade', limit=24, offset=0):
    return designs.printables_search(query, limit, offset)


def design_files(url):
    kind, ref = designs.parse_url(url)
    if kind != 'printables':
        raise ValueError('File lists are available for Printables models.')
    return designs.printables_model(ref)


def part_mesh(bid, part, faces=60000):
    b = E.load_bey(folder(bid))
    for p in b['parts']:
        if p['name'] == part:
            buf = io.BytesIO()
            E.light(p['mesh'], faces).export(buf, file_type='stl')
            return buf.getvalue()
    raise KeyError(f'no part "{part}"')


SOLVE_MEASURES = {'mass': 'g', 'diameter': 'mm', 'height': 'mm', 'com_height': 'mm', 'Iz': 'g·mm²', 'Iperp': 'g·mm²', 'ratio': '', 'wobble_rpm': 'rpm'}


def solve_variable(bid, var, measure, target, lo=None, hi=None, cfg=None, iters=40, tol=None):
    if measure not in SOLVE_MEASURES:
        raise ValueError(f'measure must be one of {", ".join(SOLVE_MEASURES)}')
    f = folder(bid)
    base = copy.deepcopy(cfg or E.read_cfg(f))
    v0 = (base.get('variables') or {}).get(var)
    if v0 is None:
        raise KeyError(f'no variable "{var}"')
    try:
        v0 = float(v0)
    except (TypeError, ValueError):
        raise ValueError(f'"{var}" is an expression; Solve needs a number')
    lo = float(lo) if lo is not None else (v0 * .5 if v0 else -10.0)
    hi = float(hi) if hi is not None else (v0 * 1.5 if v0 else 10.0)
    if lo > hi:
        lo, hi = hi, lo
    target = float(target)
    samples = []

    def at(x):
        c = copy.deepcopy(base)
        c['variables'][var] = round(x, 6)
        try:
            y = float(E.check(E.load_bey(c, f), None, dfm_on=False)[measure])
        except Exception as e:
            samples.append(dict(value=round(x, 6), error=f'{type(e).__name__}: {e}'))
            return None
        samples.append(dict(value=round(x, 6), measure=round(y, 4)))
        return y - target

    grid = [lo + (hi - lo) * k / 8 for k in range(9)]
    vals = [(x, at(x)) for x in grid]
    ok = [(x, y) for x, y in vals if y is not None]
    br = next(((a, ya, b, yb) for (a, ya), (b, yb) in zip(ok, ok[1:]) if ya == 0 or ya * yb < 0), None)
    if not br:
        x, y = min(ok, key=lambda t: abs(t[1])) if ok else (v0, None)
        return dict(var=var, measure=measure, unit=SOLVE_MEASURES[measure], target=target, value=x, achieved=None if y is None else round(y + target, 4),
                    bracketed=False, lo=lo, hi=hi, samples=sorted(samples, key=lambda d: d['value']))
    a, ya, b, yb = br
    tol = float(tol) if tol is not None else abs(hi - lo) * 1e-6
    for _ in range(iters):
        if ya == 0 or abs(b - a) <= tol:
            break
        m = (a + b) / 2
        ym = at(m)
        if ym is None:
            break
        if ya * ym <= 0:
            b, yb = m, ym
        else:
            a, ya = m, ym
    x, y = (a, ya) if abs(ya) <= abs(yb) else (b, yb)
    return dict(var=var, measure=measure, unit=SOLVE_MEASURES[measure], target=target, value=round(x, 6), achieved=round(y + target, 4), bracketed=True,
                lo=lo, hi=hi, samples=sorted(samples, key=lambda d: d['value']))


def check(bid=None, cfg=None, rules=None):
    b = E.load_bey(cfg, folder(bid)) if cfg else E.load_bey(folder(bid))
    c = E.check(b, rules)
    c['report'] = E.report_md(c)
    c['durability'] = A.durability(b)
    c['report'] += '\n\n## Durability\n\n' + '\n'.join(f'- {p["verdict"].upper()} {p["msg"]}' for p in c['durability']['parts']) + f'\n\n{A.NOTE}'
    R = c['ruleset']
    lim = [('Mass', 'g', c['mass'], R.get('max_mass'), 'max'), ('Mass', 'g', c['mass'], R.get('min_mass'), 'min'),
           ('Diameter', 'mm', c['diameter'], R.get('max_diameter'), 'max'), ('Height', 'mm', c['height'], R.get('max_height'), 'max')]
    c['limits'] = [dict(label=n, unit=u, value=float(v), limit=float(l), kind=k, ok=bool(v <= l + .05 if k == 'max' else v >= l - .05)) for n, u, v, l, k in lim if l]
    for p in c['parts']:
        p['dfm_data'] = _dfm_data(p['dfm'], p['process'])
    return c


def _dfm_data(items, process):
    proc = L.PROCESSES.get(process, L.PROCESSES['lpbf'])
    out = dict(watertight=True, wall_mm=None, min_wall_mm=proc.get('min_wall') or None, good_wall_mm=proc.get('good_wall') or None,
               support_mm2=None, orient=None, voids=0)
    for x in items:
        m = x['msg']
        if m.startswith('Mesh is not watertight'):
            out['watertight'] = False
        if w := re.match(r'Thinnest wall ([\d.]+) mm', m):
            out['wall_mm'] = float(w[1])
        if w := re.search(r'([\d.]+) mm² of overhang', m):
            out['support_mm2'], out['orient'] = float(w[1]), x.get('orient')
        if w := re.match(r'(\d+) sealed internal void', m):
            out['voids'] = int(w[1])
    return out


def export(bid, out=None, orient=True):
    b = E.load_bey(folder(bid))
    out = Path(out) if out else folder(bid) / 'print'
    c, files = E.export_print(b, out, orient)
    return dict(folder=str(out), files=files + ['REPORT.md', 'bey.toml'], ok=c['ok'])


def export_zip(bid, orient=True):
    tmp = HOME / '_tmp_export'
    shutil.rmtree(tmp, ignore_errors=True)
    export(bid, tmp, orient)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in tmp.iterdir():
            z.write(p, p.name)
    shutil.rmtree(tmp, ignore_errors=True)
    return buf.getvalue()


def _safe_hulls(read):
    def hulls(mesh):
        for k in range(4):
            try:
                return read(mesh)
            except (EOFError, ValueError, OSError, zipfile.BadZipFile):
                time.sleep(.2 * (k + 1))
        key = 's2' + hashlib.sha1(np.ascontiguousarray(mesh.vertices.round(5)).tobytes() + np.ascontiguousarray(mesh.faces).tobytes()).hexdigest()[:20]
        (E.CACHE / f'{key}.npz').unlink(missing_ok=True)
        return read(mesh)
    return hulls


E.hulls = _safe_hulls(E.hulls)


def _watch_parent(ppid):
    def watch():
        while os.getppid() == ppid:
            time.sleep(1)
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


def pool():
    global _pool
    with _lock:
        if _pool is None:
            _pool = ProcessPoolExecutor(max_workers=_session.workers(), mp_context=mp.get_context('spawn'), initializer=_watch_parent, initargs=(os.getpid(),))
        return _pool


def _bey_entry(x):
    if isinstance(x, str):
        x = dict(id=x)
    entry = dict(launch=dict(x.get('launch', {})))
    for k in ('rpm', 'style', 'tilt', 'speed', 'aim', 'moves', 'spin', 'angle', 'radius', 'drop', 'launcher', 'profile'):
        if k in x:
            entry['launch'][k] = x[k]
    if x.get('mode') and not x.get('cfg'):
        x = dict(x, cfg=dict(E.read_cfg(folder(x['id'])), mode=x['mode']))
    elif x.get('mode'):
        x = dict(x, cfg=dict(x['cfg'], mode=x['mode']))
    if x.get('cfg'):
        entry['cfg'] = x['cfg']
        entry['folder'] = str(folder(x['id']) if x.get('id') else HOME)
    else:
        entry['folder'] = str(folder(x['id']))
    entry['name'] = x.get('name') or (x['cfg'].get('name', x.get('id')) if x.get('cfg') else E.read_cfg(entry['folder']).get('name'))
    return entry


def _sim_jobs(p, replay_first=0):
    beys = [_bey_entry(x) for x in p['beys']]
    jobs = []
    for k in range(int(p.get('n', 8))):
        jobs.append(dict(beys=beys, stadium=p.get('stadium'), time=float(p.get('time', 60)), quality=p.get('quality', 'normal'),
                         seed=int(p.get('seed', 0)) + k, judge=p.get('judge', 'spin'), replay=k < replay_first, fps=int(p.get('fps', 30))))
    return jobs


def _run(jobs, progress=None, total=None, done0=0):
    if len(jobs) == 1 and progress is None:
        return [XS.simulate(jobs[0])]
    futs = {pool().submit(XS.simulate, j): i for i, j in enumerate(jobs)}
    out = [None] * len(jobs)
    done = done0
    for f in as_completed(futs):
        out[futs[f]] = f.result()
        done += 1
        if progress:
            progress(done, total or len(jobs))
    return out


POINTS = {'ring-out': 1, 'spin-out': 1, 'toppled': 1, 'time (judged on spin)': 1, 'burst': 2, 'xtreme': 3}


def summarize(results, names, points=None):
    pts = dict(POINTS, **(points or {}))
    n = len(names)
    s = [dict(name=names[i], wins=0, points=0, finishes={}, avg_final_rpm=0, eliminated_by={}) for i in range(n)]
    draws, times, hits, peaks = 0, [], [], []
    for r in results:
        times.append(r['time']); hits.append(r['hits'])
        peaks += [x['peak'] for x in r['impacts']]
        if r['winner'] is None:
            draws += 1
        else:
            w = s[r['winner']]
            w['wins'] += 1
            w['points'] += pts.get(r['finish'], 1)
            w['finishes'][r['finish']] = w['finishes'].get(r['finish'], 0) + 1
        for e in r['eliminations']:
            s[e['bey']]['eliminated_by'][e['how']] = s[e['bey']]['eliminated_by'].get(e['how'], 0) + 1
        for i in range(n):
            s[i]['avg_final_rpm'] += r['final_rpm'][i] / len(results)
    for x in s:
        x['avg_final_rpm'] = round(x['avg_final_rpm'])
        x['win_rate'] = round(x['wins'] / len(results), 3)
    return dict(beys=s, draws=draws, battles=len(results), avg_time=round(statistics.mean(times), 2),
                avg_hits=round(statistics.mean(hits), 1), peak_impact=round(max(peaks), 1) if peaks else 0,
                median_impact=round(statistics.median(peaks), 1) if peaks else 0)


def _strip(r):
    return {k: v for k, v in r.items() if k != 'replay'}


def battle(p, progress=None):
    if len(p['beys']) < 2:
        raise ValueError('A battle needs at least 2 beys. Use stamina for a solo spin test.')
    jobs = _sim_jobs(p, replay_first=int(p.get('replays', 8)))
    res = _run(jobs, progress)
    names = [b['name'] for b in jobs[0]['beys']]
    return dict(kind='battle', summary=summarize(res, names, p.get('points')), results=res, params=p)


def stamina(p, progress=None):
    jobs = []
    for b in p['beys']:
        q = dict(p, beys=[b])
        jobs += _sim_jobs(q, replay_first=1 if p.get('replays', 1) else 0)
    res = _run(jobs, progress)
    n = int(p.get('n', 4))
    rows = []
    for i, b in enumerate(p['beys']):
        rr = res[i * n:(i + 1) * n]
        spin = [r['time'] for r in rr]
        rows.append(dict(name=rr[0]['beys'][0], avg_time=round(statistics.mean(spin), 2), min_time=min(spin), max_time=max(spin),
                         finishes={f: sum(r['finish'] == f for r in rr) for f in set(r['finish'] for r in rr)},
                         avg_drift=round(statistics.mean(statistics.mean(math.hypot(x, y) for x, y in zip(r['series']['x'][0], r['series']['y'][0])) for r in rr), 1),
                         series=dict(t=rr[0]['series']['t'], rpm=rr[0]['series']['rpm'][0])))
    return dict(kind='stamina', rows=rows, results=res, params=p)


def tournament(p, progress=None):
    ids = p['beys']
    pairs = [(a, b) for a, b in itertools.combinations(range(len(ids)), 2)]
    n = int(p.get('n', 4))
    jobs, meta = [], []
    for a, b in pairs:
        for side in range(2):
            q = dict(p, beys=[ids[a], ids[b]] if side == 0 else [ids[b], ids[a]], n=n // 2 or 1, replays=0)
            js = _sim_jobs(q)
            for j in js:
                j['seed'] += side * 1000
            jobs += js
            meta += [(a, b) if side == 0 else (b, a)] * len(js)
    res = _run(jobs, progress)
    names = [_bey_entry(x)['name'] for x in ids]
    k = len(ids)
    W = [[0] * k for _ in range(k)]
    G_ = [[0] * k for _ in range(k)]
    pts = [0] * k
    for (a, b), r in zip(meta, res):
        G_[a][b] += 1; G_[b][a] += 1
        if r['winner'] is not None:
            w, l = (a, b) if r['winner'] == 0 else (b, a)
            W[w][l] += 1
            pts[w] += dict(POINTS, **(p.get('points') or {})).get(r['finish'], 1)
    stand = sorted(range(k), key=lambda i: (-pts[i], -sum(W[i])))
    return dict(kind='tournament', names=names, wins=W, games=G_, points=pts,
                standings=[dict(name=names[i], points=pts[i], wins=sum(W[i]), games=sum(G_[i])) for i in stand],
                results=[_strip(r) for r in res], params=p)


def set_path(d, path, value):
    keys = path.split('.')
    for k in keys[:-1]:
        k = int(k) if k.isdigit() else k
        if isinstance(d, list):
            if isinstance(d[k], str):
                d[k] = dict(id=d[k])
            d = d[k]
        else:
            d = d.setdefault(k, {})
            if isinstance(d, str):
                raise ValueError(f'cannot set {path}')
    last = keys[-1]
    if isinstance(d, list):
        d[int(last)] = value
    else:
        d[last] = value


def sweep(p, progress=None):
    values = p['values']
    total = len(values) * int(p['base'].get('n', 8))
    rows, done = [], 0
    for v in values:
        q = copy.deepcopy(p['base'])
        q['beys'] = [dict(id=x) if isinstance(x, str) else x for x in q['beys']]
        set_path(q, p['path'], v)
        q['replays'] = 0
        jobs = _sim_jobs(q)
        res = _run(jobs, progress, total, done)
        done += len(jobs)
        names = [b['name'] for b in jobs[0]['beys']]
        rows.append(dict(value=v, summary=summarize(res, names, q.get('points')) if len(names) > 1 else
                         dict(avg_time=round(statistics.mean(r['time'] for r in res), 2))))
    return dict(kind='sweep', path=p['path'], rows=rows, params=p)


def combos(p, progress=None):
    base_id = p['bey']
    base = E.read_cfg(folder(base_id))
    alts = p['alternatives']
    keys = list(alts)
    variants = []
    for choice in itertools.product(*[range(len(alts[k])) for k in keys]):
        cfg = copy.deepcopy(base)
        label = []
        for k, ci in zip(keys, choice):
            spec = alts[k][ci]
            if isinstance(spec, dict) and spec.get('catalog'):
                cfg = swap_cfg(cfg, k, spec['catalog'])
                label.append(f'{k}: {spec["catalog"]}')
                continue
            if spec is None:
                cfg['parts'].pop(k, None)
                label.append(f'{k}: none')
            else:
                subs = spec.get('with')
                cfg['parts'][k] = dict(cfg['parts'].get(k, {}), **spec) if not spec.get('replace') else {a: b for a, b in spec.items() if a not in ('replace', 'with')}
                cfg['parts'][k].pop('with', None)
                if subs is not None:
                    for n in [n for n in cfg['parts'] if n.startswith(k + '_')]:
                        del cfg['parts'][n]
                    cfg['parts'].update(copy.deepcopy(subs))
                    if isinstance(cfg.get('burst'), dict):
                        cfg['burst']['layer'] = (SYS.get(cfg.get('system')) or BU).layer_parts(cfg['parts'])
                label.append(f'{k}: {spec.get("label") or _describe(spec)}')
            cfg['parts'].get(k, {}).pop('label', None)
        variants.append((', '.join(label), cfg))
    if len(variants) > int(p.get('max_variants', 64)):
        raise ValueError(f'{len(variants)} combinations is more than max_variants ({p.get("max_variants", 64)}).')
    n = int(p.get('n', 4))
    rows, jobs, idx = [], [], []
    for vi, (label, cfg) in enumerate(variants):
        b = E.load_bey(cfg, folder(base_id))
        c = E.check(b, p.get('rules'), dfm_on=False)
        rows.append(dict(label=label, legal=all(r['ok'] for r in c['rules'] if not r.get('advice')), mass=c['mass'], diameter=c['diameter'],
                         wobble_rpm=c['wobble_rpm'], cfg=cfg))
        me = dict(id=base_id, cfg=cfg, launch=p.get('launch', {}))
        st = dict(beys=[me], n=n, stadium=p.get('stadium'), time=p.get('time', 120), quality=p.get('quality', 'fast'))
        for j in _sim_jobs(st):
            jobs.append(j); idx.append((vi, 'stamina'))
        if p.get('opponent'):
            bt = dict(beys=[me, p['opponent']], n=n, stadium=p.get('stadium'), time=p.get('time', 60), quality=p.get('quality', 'fast'))
            for j in _sim_jobs(bt):
                jobs.append(j); idx.append((vi, 'battle'))
    res = _run(jobs, progress)
    for (vi, kind), r in zip(idx, res):
        row = rows[vi]
        if kind == 'stamina':
            row.setdefault('_st', []).append(r['time'])
        else:
            row.setdefault('_bt', []).append(1 if r['winner'] == 0 else .5 if r['winner'] is None else 0)
    for row in rows:
        row['stamina_time'] = round(statistics.mean(row.pop('_st')), 2)
        if '_bt' in row:
            row['win_rate'] = round(statistics.mean(row.pop('_bt')), 3)
    rows.sort(key=lambda r: (not r['legal'], -r.get('win_rate', 0), -r['stamina_time']))
    return dict(kind='combos', rows=rows, params=p)


def _describe(spec):
    if spec.get('template'):
        prm = spec.get('params', {})
        return spec['template'] + (' ' + ' '.join(f'{k}={v}' for k, v in prm.items()) if prm else '')
    return ' '.join(f'{k}={v}' for k, v in spec.items() if k not in ('params',))


def calibrate(p, progress=None):
    meas = p['measurements']
    if not meas:
        raise ValueError('Add at least one measured spin time.')
    flat_c = p.get('flat_values', [.1, .2, .35, .5, .75, 1.0])
    point_c = p.get('point_values', [.5, 1.0, 2.0, 4.0])
    kinds = []
    for m in meas:
        b = E.load_bey(folder(m['bey']))
        tip = [x for x in b['parts'] if x['role'] == 'tip'][0]
        kinds.append('flat' if E.tip_contact(tip, .4, 2.3, 1.0)['flat'] >= .3 else 'point')
    jobs, meta = [], []
    for key, cands in (('flat_scale', flat_c), ('point_scale', point_c)):
        mine = [i for i, k in enumerate(kinds) if k == key.split('_')[0]]
        for c in cands:
            for i in mine:
                m = meas[i]
                q = dict(beys=[dict(id=m['bey'], rpm=m.get('rpm', 7000), style=m.get('style', 'stamina'))], n=int(p.get('n', 2)),
                         time=float(m['seconds']) * 4 + 30, stadium=dict(p.get('stadium') or {'preset': 'classic'}, **{key: c}), quality=p.get('quality', 'fast'))
                for j in _sim_jobs(q):
                    jobs.append(j); meta.append((key, c, i))
    res = _run(jobs, progress)
    err = {}
    for (key, c, i), r in zip(meta, res):
        err.setdefault((key, c), []).append(math.log(max(r['time'], .1) / float(meas[i]['seconds'])) ** 2)
    out = dict(E.calibration())
    table = []
    for key in ('flat_scale', 'point_scale'):
        rows = {c: statistics.mean(v) for (k, c), v in err.items() if k == key}
        if rows:
            out[key] = min(rows, key=rows.get)
            table += [dict(setting=key, value=c, rms_log_error=round(math.sqrt(e), 3)) for c, e in sorted(rows.items())]
    if p.get('save', True):
        (HOME / 'calibration.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    return dict(kind='calibrate', calibration=out, table=table, kinds=kinds, params=p)


def get_calibration():
    return E.calibration()


def reset_calibration():
    f = HOME / 'calibration.json'
    if f.exists():
        f.unlink()
    return E.calibration()


def previous_version(bid):
    f = folder(bid)
    cur = E.to_toml(E.read_cfg(f))
    for v in versions(bid):
        if E.to_toml(tomllib.loads(_vread(_vpath(f, v['id']))[1])) != cur:
            return v['id']
    raise ValueError('No earlier version differs from the current design.')


def revisions(p, progress=None):
    bid = p['bey']
    f = folder(bid)
    a = p.get('a') or previous_version(bid)
    b = p.get('b') or 'current'
    if a == b:
        raise ValueError('Pick two different versions.')
    name = E.read_cfg(f).get('name', bid)
    beys = []
    for v in (b, a):
        if v == 'current':
            beys.append(dict(id=bid, name=f'{name} (current)'))
        else:
            e = _ventry(_vpath(f, v))
            beys.append(dict(id=bid, cfg=tomllib.loads(_vread(_vpath(f, v))[1]), name=f'{name} ({e["note"] or e["time"]})'))
    q = dict(beys=beys, n=int(p.get('n', 8)), time=float(p.get('time', 60)), quality=p.get('quality', 'fast'), stadium=p.get('stadium'), replays=int(p.get('replays', 0)))
    r = battle(q, progress)
    r.update(kind='revisions', versions=dict(new=b, old=a), params=dict(p, a=a, b=b))
    return r


def match_compare(p, progress=None):
    import matches
    return matches.compare(p, progress)


def match_fit(p, progress=None):
    import matches
    return matches.fit(p, progress)


RUNNERS = dict(battle=battle, stamina=stamina, tournament=tournament, sweep=sweep, combos=combos, calibrate=calibrate, revisions=revisions,
               match_compare=match_compare, match_fit=match_fit)


def start_job(kind, params):
    if kind not in RUNNERS:
        raise ValueError(f'unknown job kind "{kind}". Options: {", ".join(RUNNERS)}')
    jid = uuid.uuid4().hex[:10]
    params = _session.job_started(jid, kind, params)
    J = JOBS[jid] = dict(id=jid, kind=kind, state='running', done=0, total=0, started=time.time(), params=params)

    def prog(d, t):
        J['done'], J['total'] = d, t

    def go():
        try:
            J['result'] = RUNNERS[kind](params, prog)
            J['state'] = 'done'
        except Exception as e:
            J['state'], J['error'] = 'error', f'{type(e).__name__}: {e}'
        J['finished'] = time.time()
        _session.job_finished(J)

    threading.Thread(target=go, daemon=True).start()
    return job(jid)


def job(jid, full=False):
    J = JOBS[jid]
    out = {k: v for k, v in J.items() if k not in ('result',)}
    if J['state'] == 'done':
        r = J['result']
        out['result'] = r if full else {k: ([_strip(x) for x in v] if k == 'results' else v) for k, v in r.items()}
    return out


def replay(jid, k):
    return JOBS[jid]['result']['results'][int(k)].get('replay')


def wait(jid, timeout=None):
    t0 = time.time()
    while JOBS[jid]['state'] == 'running':
        if timeout and time.time() - t0 > timeout:
            break
        time.sleep(.2)
    return job(jid)


import catalog as CAT
import burst as BU
import xseries as XS
SYS = {'burst': BU, 'x': XS}

KIND_PREFIX = {'tip': ('tip',), 'track': ('track', 'claw_', 'ball_'), 'wheel': ('wheel',), 'ring': ('ring',)}
ORDER = ['tip', 'track', 'wheel_core', 'wheel', 'ring', 'face']


def catalog_beys(q='', system=None):
    return ([dict(b, system='metal') for b in CAT.list_beys(q)] if system in (None, '', 'metal') else []) + [b for k, M in SYS.items() if system in (None, '', k) for b in M.list_beys(q)]


def catalog_cfg(id):
    M = next((M for k, M in SYS.items() if str(id).startswith(k + '-')), CAT)
    return M.bey_cfg(id)


def create_from_catalog(id, name=None):
    cfg = catalog_cfg(id)
    if name:
        cfg['name'] = name
    bid = _new_id(cfg['name'])
    E.save_cfg(BEYS / bid, cfg)
    return get_bey(bid)


_PARTS = None


def catalog_parts(kind=None, q=''):
    global _PARTS
    if _PARTS is None:
        _PARTS = [dict(p, system='metal') for p in CAT.parts_catalog()] + BU.parts_catalog() + XS.parts_catalog()
    q = (q or '').lower()
    return [dict(kind=p['kind'], name=p['name'], weight=p['weight'], gimmick=p['gimmick'], notes=p['notes'], modes=list(p['modes']), system=p['system'],
                 **{k: p[k] for k in ('generation', 'maker', 'type', 'spin', 'wbo', 'source') if p.get(k) is not None})
            for p in _PARTS if (not kind or p['kind'] == kind) and (not q or q in p['name'].lower())]


def _catalog_part(kind, name, system=None):
    catalog_parts()
    n = name.lower()
    for p in sorted(_PARTS, key=lambda p: p['system'] != (system or p['system'])):
        if p['kind'] == kind and (p['name'].lower() == n or p['name'].lower().split(' (')[0] == n):
            return p
    pre = sorted({p['name'] for p in _PARTS if p['kind'] == kind and p['system'] == (system or p['system']) and p['name'].lower().startswith(n)})
    if len(pre) == 1:
        return _catalog_part(kind, pre[0], system)
    raise KeyError(f'no stock {kind} "{name}"' + (f'. Did you mean: {", ".join(pre[:8])}' if pre else ''))


def swap_cfg(cfg, kind, name):
    M = SYS.get(cfg.get('system'))
    kinds = M.KIND if M else KIND_PREFIX
    if kind not in kinds:
        raise ValueError(f'kind must be one of {", ".join(kinds)}')
    p = _catalog_part(kind, name, cfg.get('system') if M else 'metal')
    cfg = copy.deepcopy(cfg)
    pre = (kind,) if M else KIND_PREFIX[kind]
    order = M.ORDER if M else ORDER
    gone = [k for k in cfg['parts'] if k.startswith(pre)]
    for k in gone:
        del cfg['parts'][k]
    cfg['parts'].update(copy.deepcopy(p['parts']))
    if cfg.get('modes'):
        cfg['modes'] = {k: v for k, v in cfg['modes'].items() if not k.startswith(kind + ' ') and not any(pn in gone for pn in v)}
    if p['modes']:
        cfg.setdefault('modes', {}).update(copy.deepcopy(p['modes']))
    if cfg.get('triggers'):
        cfg['triggers'] = [t for t in cfg['triggers'] if t.get('mode') in (cfg.get('modes') or {})]
    if p.get('triggers'):
        cfg.setdefault('triggers', []).extend(copy.deepcopy(p['triggers']))
    if not cfg.get('triggers'):
        cfg.pop('triggers', None)
    if cfg.get('stack') is not None:
        st = [x for x in cfg['stack'] if x in cfg['parts']]
        for x in order:
            if x in cfg['parts'] and x not in st and 'attach' not in cfg['parts'][x]:
                after = [i for i, y in enumerate(st) if order.index(y) < order.index(x)] if all(y in order for y in st) else []
                st.insert(after[-1] + 1 if after else 0, x)
        cfg['stack'] = st
    for k, v in cfg['parts'].items():
        if v.get('attach') and v['attach'] not in cfg['parts']:
            v.pop('attach')
    if isinstance(cfg.get('burst'), dict):
        cfg['burst']['layer'] = (M or BU).layer_parts(cfg['parts'])
    cfg.setdefault('notes', [])
    cfg['notes'] = [x for x in cfg['notes'] if isinstance(x, str)] + [f'Swapped in stock {kind} {p["name"]}.'] + p['notes']
    return cfg


def swap_part(bey, kind, name):
    f = folder(bey)
    cfg = swap_cfg(E.read_cfg(f), kind, name)
    E.load_bey(cfg, f)
    _snapshot(f)
    E.save_cfg(f, cfg)
    return get_bey(bey)


def optimize(p, progress=None):
    import optimize as O
    return O.run(p, progress)


def apply_candidate(bey, cfg, name):
    new = create_bey(name, copy_from=bey)
    return save_bey(new['id'], dict(cfg, name=name))


RUNNERS['optimize'] = optimize


def launchers():
    return LA.catalog()


LVARS = ('rpm', 'tilt', 'speed', 'aim')


def _profiled(x, prof):
    e = _bey_entry(x)
    if not (e['launch'].get('profile') or e['launch'].get('launcher')):
        e['launch']['profile'] = prof
    return e


def _pct(v):
    return {f'p{q}': round(float(np.percentile(v, q)), 2) for q in (5, 25, 50, 75, 95)} | dict(mean=round(float(np.mean(v)), 2))


def robustness(p, progress=None):
    prof = dict(p.get('profile') or {})
    for k in ('launcher', 'pull', 'technique', 'consistency', 'grip'):
        if p.get(k) is not None:
            prof[k] = p[k]
    LA.profile_of(dict(profile=prof))
    entries = [_profiled(p['bey'], prof)] + ([_profiled(p['opponent'], dict(p.get('opponent_profile') or prof))] if p.get('opponent') else [])
    beys = [E.load_cached(e) for e in entries]
    R = E.stadium_env(p.get('stadium'))['radius']
    n, seed0, nb = int(p.get('n', 40)), int(p.get('seed', 0)), len(entries)
    jobs, X = [], []
    for k in range(n):
        ls = [LA.resolve(e['launch'], E.stats(b)['Iz'], seed0 + k, i, R, nb, b['cfg'].get('spin', 'right')) for i, (e, b) in enumerate(zip(entries, beys))]
        X.append([ls[0][v] for v in LVARS])
        jobs.append(dict(beys=[dict(e, launch=l) for e, l in zip(entries, ls)], stadium=p.get('stadium'), time=float(p.get('time', 60)),
                         quality=p.get('quality', 'normal'), seed=seed0 + k, judge=p.get('judge', 'spin'), replay=False))
    res = _run(jobs, progress)
    X = np.array(X, float)
    out = dict(kind='robustness', mode='battle' if nb > 1 else 'stamina', bey=entries[0]['name'], profile=LA.profile_of(dict(profile=prof)), n=n)
    if nb > 1:
        y = np.array([.5 if r['winner'] is None else float(r['winner'] == 0) for r in res])
        wins, draws = int((y == 1).sum()), int((y == .5).sum())
        out.update(opponent=entries[1]['name'], wins=wins, draws=draws, losses=n - wins - draws, win_rate=round(float(y.mean()), 3),
                   ci=[round(c, 3) for c in LA.wilson(float(y.sum()), n)],
                   finishes={f: sum(r['finish'] == f and r['winner'] == 0 for r in res) for f in set(r['finish'] for r in res)},
                   final_rpm=_pct([r['final_rpm'][0] for r in res]))
    else:
        y = np.array([r['time'] for r in res], float)
        out.update(spin_time=_pct(y))
    sens = []
    for j, v in enumerate(LVARS):
        x = X[:, j]
        r = float(np.corrcoef(x, y)[0, 1]) if x.std() > 1e-9 and y.std() > 1e-9 else 0.0
        edges = np.unique(np.quantile(x, np.linspace(0, 1, 5)))
        idx = np.clip(np.searchsorted(edges, x, side='right') - 1, 0, max(len(edges) - 2, 0))
        bins = [dict(lo=round(float(edges[b]), 2), hi=round(float(edges[min(b + 1, len(edges) - 1)]), 2), n=int((idx == b).sum()),
                     value=round(float(y[idx == b].mean()), 3)) for b in range(max(len(edges) - 1, 1)) if (idx == b).any()]
        sens.append(dict(variable=v, effect=round(r, 3), bins=bins))
    out['sensitivity'] = sorted(sens, key=lambda s: -abs(s['effect']))
    g = int(p.get('bins', 5))
    re_, te = np.linspace(X[:, 0].min(), X[:, 0].max() + 1e-6, g + 1), np.linspace(X[:, 1].min(), X[:, 1].max() + 1e-6, g + 1)
    ri, ti = np.clip(np.digitize(X[:, 0], re_) - 1, 0, g - 1), np.clip(np.digitize(X[:, 1], te) - 1, 0, g - 1)
    cnt = [[int(((ti == a) & (ri == b)).sum()) for b in range(g)] for a in range(g)]
    val = [[round(float(y[(ti == a) & (ri == b)].mean()), 3) if cnt[a][b] else None for b in range(g)] for a in range(g)]
    thr = .5 if nb > 1 else float(np.median(y))
    out['window'] = dict(x='rpm', y='tilt', rpm_edges=[round(float(e)) for e in re_], tilt_edges=[round(float(e), 2) for e in te],
                         value=val, count=cnt, threshold=round(thr, 3), metric='win_rate' if nb > 1 else 'spin_time',
                         inside=[[v is not None and v > thr for v in row] for row in val])
    out['samples'] = [dict(zip(LVARS, map(float, x)), outcome=float(o)) for x, o in zip(X, y)]
    out['params'] = p
    return out


RUNNERS['robustness'] = robustness


import tomllib

VMAX = 200


def durability(bid, force=None, job=None, k=None):
    b = E.load_bey(folder(bid))
    src, peaks = ('given' if force else 'reference'), None
    if job is not None:
        if not isinstance(job, dict) and 'result' not in JOBS[job]:
            raise ValueError('That job has not finished.')
        res = (job if isinstance(job, dict) else JOBS[job]['result']).get('results', [])
        n = b['name']
        rows = [(i, r) for i, r in enumerate(res) if n in r['beys'] and (k is None or i == int(k))]
        if not rows:
            raise ValueError(f'{n} is not in that job' + ('' if k is None else f' at result {k}'))
        peaks = [(i, max([x['peak'] for x in r['impacts'] if n in (r['beys'][x['a']], r['beys'][x['b']])], default=0)) for i, r in rows]
        top = max(p for _, p in peaks)
        if not force and top > 0:
            force, src = top, 'hardest hit in the battle' if k is not None else 'hardest hit across the battles'
    return A.durability(b, force, src, peaks)


def balance(bid):
    return A.balance(E.load_bey(folder(bid)))


def apply_balance(bid, index=None):
    f = folder(bid)
    cfg = E.read_cfg(f)
    sug = A.balance(E.load_bey(f))
    adds = [s for s in sug['suggestions'] if s['kind'] == 'add']
    if not adds:
        raise ValueError(sug['msg'])
    if index is None:
        s = min(adds, key=lambda x: x['residual']['imbalance_gmm'] + x['residual']['axis_tilt'])
    else:
        if not 0 <= int(index) < len(sug['suggestions']):
            raise ValueError(f'no suggestion {index}; there are {len(sug["suggestions"])}')
        s = sug['suggestions'][int(index)]
        if s['kind'] != 'add':
            raise ValueError('Drill suggestions are shop instructions. Apply a counterweight suggestion (kind "add") instead.')
    names = []
    for it in s['items']:
        k = 1
        while f'balance_{k}' in cfg['parts']:
            k += 1
        names.append(f'balance_{k}')
        cfg['parts'][names[-1]] = dict(template='counterweight', params=dict(r=it['r'], angle=it['angle'], z=it['z'], dia=it['dia'], height=it['height']),
                                       material='tungsten', mass=it['mass_g'], process='bought')
    nb = E.load_bey(cfg, f)
    for n, it in zip(names, s['items']):
        zc = float(next(p for p in nb['parts'] if p['name'] == n)['mesh'].bounds[:, 2].mean())
        cfg['parts'][n]['params']['z'] = round(2 * it['z'] - zc, 4)
    st = E.stats(E.load_bey(cfg, f))
    _snapshot(f, 'before balancing')
    E.save_cfg(f, cfg)
    return dict(applied=s, parts=names, before=dict(imbalance_gmm=sug['imbalance_gmm'], axis_tilt=sug['axis_tilt']),
                after=dict(imbalance_gmm=round(float(math.hypot(*st['C'][:2]) * st['M']), 4), axis_tilt=round(float(st['tilt']), 4)))


def _vread(p):
    head, _, body = p.read_text(encoding='utf-8').partition('\n')
    return (json.loads(head[9:]), body) if head.startswith('# beysim ') else ({}, head + '\n' + body)


def _vpath(f, vid):
    p = f / '.versions' / f'{vid}.toml'
    if not re.fullmatch(r'\d{8}-\d{6}-\d{3}', str(vid)) or not p.exists():
        raise KeyError(f'no version "{vid}"')
    return p


def _snapshot(f, note='', rename=False):
    cur = f / 'bey.toml'
    if not cur.exists() and not (f / 'bey.json').exists():
        return None
    txt = cur.read_text(encoding='utf-8') if cur.exists() else E.to_toml(E.read_cfg(f))
    vd = f / '.versions'
    vd.mkdir(exist_ok=True)
    old = sorted(vd.glob('*.toml'))
    if old:
        meta, body = _vread(old[-1])
        if body == txt:
            if note and (rename or not meta.get('note')):
                old[-1].write_text('# beysim ' + json.dumps(dict(meta, note=note)) + '\n' + body, encoding='utf-8')
            return old[-1].stem
    t = time.time()
    while True:
        vid = time.strftime('%Y%m%d-%H%M%S', time.localtime(t)) + f'-{int(t * 1000) % 1000:03d}'
        if not (vd / f'{vid}.toml').exists():
            break
        t += .001
    try:
        s = E.stats(E.load_bey(f))
        summ = dict(mass=round(s['M'], 2), diameter=round(2 * s['R'], 2))
    except Exception:
        summ = {}
    (vd / f'{vid}.toml').write_text('# beysim ' + json.dumps(dict(time=round(t, 3), note=note, **summ)) + '\n' + txt, encoding='utf-8')
    for p in sorted(vd.glob('*.toml'))[:-VMAX]:
        p.unlink()
    return vid


def _ventry(p):
    m, _ = _vread(p)
    return dict(id=p.stem, time=time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(m.get('time', p.stat().st_mtime))), note=m.get('note', ''),
                summary=dict(mass=m.get('mass'), diameter=m.get('diameter')))


def versions(bid):
    vd = folder(bid) / '.versions'
    return [_ventry(p) for p in sorted(vd.glob('*.toml'), reverse=True)] if vd.exists() else []


def version(bid, vid):
    p = _vpath(folder(bid), vid)
    return dict(_ventry(p), cfg=tomllib.loads(_vread(p)[1]))


def snapshot(bid, note=''):
    f = folder(bid)
    return _ventry(_vpath(f, _snapshot(f, note, True)))


def restore_version(bid, vid):
    f = folder(bid)
    body = _vread(_vpath(f, vid))[1]
    E.load_bey(tomllib.loads(body), f)
    _snapshot(f, f'before restoring {vid}')
    (f / 'bey.toml').write_text(body, encoding='utf-8')
    if (f / 'bey.json').exists():
        (f / 'bey.json').unlink()
    return dict(get_bey(bid), restored=vid)


def _flat(d, pre=''):
    out = {}
    for k, v in d.items():
        p = f'{pre}.{k}' if pre else str(k)
        if isinstance(v, dict) and v:
            out.update(_flat(v, p))
        else:
            out[p] = v
    return out


def _vstats(cfg, f):
    try:
        s = E.stats(E.load_bey(cfg, f))
    except Exception as e:
        return dict(error=str(e))
    return dict(mass=round(s['M'], 3), diameter=round(2 * s['R'], 3), height=round(s['H'], 3),
                wobble_rpm=round(s['wout'] * 60 / 2 / math.pi), Iz=round(s['Iz'], 1))


def diff_versions(bid, a=None, b='current'):
    f = folder(bid)
    if a in (None, ''):
        vs = versions(bid)
        if not vs:
            raise ValueError('No saved versions yet.')
        a = vs[0]['id']
    cfg = {v: E.read_cfg(f) if v == 'current' else tomllib.loads(_vread(_vpath(f, v))[1]) for v in (a, b)}
    fa, fb = _flat(cfg[a]), _flat(cfg[b])
    changes = [dict(path=k, kind='removed', old=fa[k]) if k not in fb else dict(path=k, kind='added', new=fb[k]) if k not in fa
               else dict(path=k, kind='changed', old=fa[k], new=fb[k]) for k in sorted(set(fa) | set(fb)) if fa.get(k, ...) != fb.get(k, ...)]
    sa, sb = _vstats(cfg[a], f), _vstats(cfg[b], f)
    st = {k: dict(a=sa[k], b=sb[k], delta=round(sb[k] - sa[k], 3)) for k in ('mass', 'diameter', 'height', 'wobble_rpm', 'Iz') if k in sa and k in sb}
    return dict(a=a, b=b, changes=changes, stats=st, errors={k: v['error'] for k, v in (('a', sa), ('b', sb)) if 'error' in v})


def compare(ids):
    ids = [x.strip() for x in ids.split(',')] if isinstance(ids, str) else list(ids)
    if len(ids) < 2:
        raise ValueError('Compare needs at least 2 beys.')
    return A.compare([(i, E.load_bey(folder(i))) for i in ids])


def list_stadiums():
    return S.listing()


def save_stadium(name, spec):
    return S.save(name, spec)


def stadium_profile(stadium=None, grid=64, samples=121):
    return S.profile(S.resolve(stadium), int(grid), int(samples))


def report(bid, opts=None):
    import report as R
    return R.build(bid, opts or {})


def report_file(bid, opts=None, out=None):
    import report as R
    return R.write(bid, opts or {}, out)


def pack(bid, thumbnail=None):
    import share
    return share.pack(bid, thumbnail)


def pack_file(bid, out=None, thumbnail=None):
    import share
    return share.write(bid, out, thumbnail)


def unpack(src, name=None):
    import share
    return share.unpack(src, name)


from session import prefs, set_prefs, reset_prefs, prefs_schema, recovery, recover, discard_recovery, save_draft, drafts, rerun_job, logs, log_client_error
from console import console_exec, console_complete, console_reset, list_scripts, get_script, save_script, delete_script, run_script


def wear(bid, p=None, progress=None):
    import wear as W
    p = dict(p or {})
    f = folder(bid)
    if p.get('opponent'):
        p['opponent'] = _bey_entry(p['opponent'])
    if p.get('job'):
        p['results'] = JOBS[p['job']]['result'].get('results', [])
    return dict(W.series(E.read_cfg(f), f, p, _run, progress), id=bid)


def apply_wear(bid, p=None, name=None):
    import wear as W
    p = dict(p or {})
    r = p.pop('result', None) or wear(bid, p)
    if not r['worn_parts']:
        raise ValueError('No measurable wear: run more battles or check that the tip touches the floor.')
    cfg = E.read_cfg(folder(bid))
    nm = name or f'{cfg.get("name", bid)} (worn {r["battles"]})'
    new = create_bey(nm, copy_from=bid)['id']
    cfg = W.worn_cfg(dict(cfg, name=nm), {t: dict(depth=v['worn'], friction=v.get('friction')) for t, v in r['worn_parts'].items()})
    E.save_cfg(BEYS / new, cfg)
    return dict(get_bey(new), wear=dict(battles=r['battles'], final=r['final'], effect=r['effect']))


RUNNERS['wear'] = lambda p, progress=None: wear(p['bey'], p, progress)


def _media_opts(p, keys):
    return {k: p[k] for k in keys if p.get(k) is not None}


def media_rpm(p, progress=None):
    import calibrate_media as CM
    return dict(CM.rpm_from_audio(p['path'], **_media_opts(p, ('contacts', 'rpm_min', 'rpm_max', 'harmonics', 'rpm_hint'))), params=p)


def media_track(p, progress=None):
    import calibrate_media as CM
    return dict(CM.track_video(p['path'], progress=progress, **_media_opts(p, ('circle', 'seeds', 'n_beys', 'max_side', 'background', 'threshold', 'bey_mm', 'r_mm'))), params=p)


def media_fit(p, progress=None):
    import calibrate_media as CM
    p = dict(p)
    if p.get('rpm_job'):
        p['rpm'] = [JOBS[j]['result'] if j else None for j in ([p['rpm_job']] if isinstance(p['rpm_job'], str) else p['rpm_job'])]
    if p.get('track_job'):
        p['track'] = JOBS[p['track_job']]['result']
    return CM.fit(p, progress)


def media_apply(apply, stadium=None, name='calibrated'):
    import calibrate_media as CM
    return CM.apply_fit(apply, stadium, name)


RUNNERS.update(media_rpm=media_rpm, media_track=media_track, media_fit=media_fit)


def cad_solve(sketch, variables=None):
    import cad
    cfg = dict(variables=variables or {}, parts={'s': copy.deepcopy(sketch)})
    E.resolve_vars(cfg)
    return cad.solve_sketch(cfg['parts']['s'])


def cad_build(bid, part, features=None, rollback=None, faces=60000):
    import cad
    f = folder(bid)
    cfg = E.read_cfg(f)
    if part not in cfg.get('parts', {}):
        raise KeyError(f'no part "{part}"')
    spec = cfg['parts'][part]
    if features is not None:
        spec['features'] = features
    if rollback is not None:
        spec['rollback'] = int(rollback)
    pv, mesh, err = dict(part=part), None, None
    tok = cad.PREVIEW.set(pv)
    try:
        mesh = next(p['mesh'] for p in E.load_bey(cfg, f)['parts'] if p['name'] == part)
    except Exception as e:
        err = str(e)
    finally:
        cad.PREVIEW.reset(tok)
    out = dict(part=part, features=pv.get('report', []), error=err)
    if mesh is not None:
        m = E.light(mesh, faces)
        out.update(volume=round(abs(mesh.volume), 3), watertight=bool(mesh.is_watertight), bounds=np.round(mesh.bounds, 4).tolist(),
                   mesh=dict(vertices=np.round(m.vertices, 4).tolist(), faces=m.faces.tolist()))
    return out


def step_data(bid, part=None):
    import cad
    b = E.load_bey(folder(bid))
    ps = [p for p in b['parts'] if part in (None, '', p['name'])]
    if not ps:
        raise KeyError(f'no part "{part}"')
    return cad.step_bytes([(p['name'], p['mesh']) for p in ps], b['name']), ps


def export_step(bid, part=None, out=None):
    data, ps = step_data(bid, part)
    out = Path(out) if out else folder(bid) / 'print' / f'{bid}{"-" + part if part else ""}.step'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return dict(path=str(out), bytes=len(data), parts=[p['name'] for p in ps], open_meshes=[p['name'] for p in ps if not p['mesh'].is_watertight])


def interference(bid, tolerance=.15):
    import cad
    return dict(cad.interference(E.load_bey(folder(bid))['parts'], tolerance), bey=bid)


def _cm():
    import compete
    return compete


def rulesets():
    return _cm().rulesets()


def ruleset(rid=None):
    return _cm().get_ruleset(rid)


def save_ruleset(spec):
    return _cm().save_ruleset(spec)


def delete_ruleset(rid):
    return _cm().delete_ruleset(rid)


def legality(deck, ruleset=None):
    return _cm().legality(deck, ruleset)


def meta(p, progress=None):
    return _cm().meta(p, progress)


def deck_build(p, progress=None):
    return _cm().deck_build(p, progress)


def match(p, progress=None):
    return _cm().match(p, progress)


RUNNERS.update(meta=meta, deck=deck_build, match=match)


import fea as FEA
import manufacture as MF


def _battle_result(job):
    if job is None:
        return None
    if isinstance(job, dict):
        r = job.get('result', job)
    else:
        if JOBS.get(job, {}).get('state') != 'done':
            raise ValueError('That job has not finished.')
        r = JOBS[job]['result']
    keep = ('t', 'x', 'y', 'z')
    return dict(results=[dict(beys=x['beys'], impacts=x['impacts'], series={k: v for k, v in x.get('series', {}).items() if k in keep})
                         for x in r.get('results', [])])


def fea(p, progress=None):
    entry = _bey_entry(p['bey'] if isinstance(p['bey'], dict) else dict(id=p['bey']))
    b = E.load_cached(entry)
    names = [x['name'] for x in b['parts'] if not p.get('part') or x['name'] == p['part']]
    if not names:
        raise KeyError(f'no part "{p["part"]}"')
    kw = dict(rpm=float(p.get('rpm', 6500)), force=float(p['force']) if p.get('force') else None, result=_battle_result(p.get('job')),
              quality=p.get('quality', 'normal'), hits_per_battle=int(p.get('hits_per_battle', 20)))
    jobs = [(entry, dict(kw, part_name=n)) for n in names]
    if progress:
        progress(0, len(jobs))
    if len(jobs) == 1:
        rows = [FEA.run_part(jobs[0])]
    else:
        futs = {pool().submit(FEA.run_part, j): i for i, j in enumerate(jobs)}
        rows = [None] * len(jobs)
        for d, f in enumerate(as_completed(futs), 1):
            rows[futs[f]] = f.result()
            if progress:
                progress(d, len(jobs))
    return dict(FEA.merge(rows), kind='fea', params={k: v for k, v in p.items() if k != 'job' or not isinstance(v, dict)})


RUNNERS['fea'] = fea


def _mparts(bid, part=None):
    b = E.load_bey(folder(bid))
    ps = [x for x in b['parts'] if not part or x['name'] == part]
    if not ps:
        raise KeyError(f'no part "{part}"')
    return b, ps


def orient(bid, part=None, process=None, n=160, top=5):
    b, ps = _mparts(bid, part)
    out = []
    for x in ps:
        pr = process or MF.MATERIAL_PROCESS.get(x['process'], 'lpbf')
        out.append(dict(name=x['name'], process=pr, candidates=MF.orient(x['mesh'], pr, x['role'], int(n), int(top))))
    return dict(bey=b['name'], parts=out)


def manufacture_plan(bid, process=None, stock=None, part=None):
    b, ps = _mparts(bid, part)
    return dict(bey=b['name'], process=process, processes={k: v['label'] for k, v in MF.PROCESSES.items()},
                parts=[MF.clean(MF.part_plan(x, process, stock)) for x in ps])


def _mesh_json(m):
    return dict(vertices=np.round(m.vertices, 3).ravel().tolist(), faces=m.faces.ravel().tolist()) if len(m.faces) else None


def manufacture_preview(bid, part, process=None, candidate=0, stock=None, faces=20000):
    b, ps = _mparts(bid, part)
    x = ps[0]
    pl = MF.part_plan(x, process, stock)
    if not pl.get('printed'):
        return MF.clean(pl)
    M = pl['_meshes']
    green, sup = M['green'], M['supports']
    if int(candidate):
        P = MF.proc(pl['process'])
        R = np.array(pl['candidates'][int(candidate)]['rotation'])
        green = MF.compensate(MF.place(M['stock'], R), pl['process'])
        green.apply_translation([0, 0, -green.bounds[0][2]])
        sup, sv = MF.supports(green, P['support'])
        pl['support_mm3'] = round(sv, 1)
    return dict(MF.clean(pl), candidate=int(candidate), part=_mesh_json(E.light(green, faces)), supports=_mesh_json(sup))


def manufacture_pack(bid, process=None, stock=None, with_fea=True, quality='fast', job=None, out=None):
    b, ps = _mparts(bid)
    plans = [MF.part_plan(x, process, stock) for x in ps]
    res = fea(dict(bey=bid, quality=quality, job=job)) if with_fea else None
    data = MF.pack(b, plans, res)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(data)
        return dict(file=str(out), parts=[x['name'] for x in plans], bytes=len(data))
    return data
