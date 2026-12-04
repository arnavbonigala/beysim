import atexit, json, logging, logging.handlers, os, re, sys, threading, time, traceback
from pathlib import Path

HOME = Path(os.environ.get('BEYSIM_HOME', Path.home() / 'beysim'))
J = HOME / '.journal'
LOCK = J / 'session.lock'
HEARTBEAT = 10
LOG_BYTES = 1_000_000
STATE = dict(started=False, crashed=False, previous=None)
_jlock = threading.Lock()
_log = None

MENUBAR = ('auto', 'mac', 'windows')


def _schema():
    import library as L
    def P(key, section, label, typ, default, desc, **kw):
        return dict(key=key, section=section, label=label, type=typ, default=default, description=desc, **kw)
    return [
        P('units', 'General', 'Display units', 'enum', 'mm', 'Lengths shown in millimeters or inches. Files always store millimeters.', choices=['mm', 'in']),
        P('language', 'General', 'Language', 'enum', 'en', 'Interface language.', choices=['en']),
        P('welcome', 'General', 'Welcome screen at startup', 'bool', True, 'Show the welcome screen when the app opens.'),
        P('telemetry', 'General', 'Telemetry', 'enum', 'none', 'beysim sends no usage data and makes no network calls of its own.', choices=['none']),
        P('theme', 'Appearance', 'Theme', 'enum', 'dark', 'Dark, light, or follow the system setting.', choices=['dark', 'light', 'system']),
        P('menubar', 'Appearance', 'Menu bar style', 'enum', 'auto', 'Mac style, Windows style, or match this computer.', choices=list(MENUBAR)),
        P('viewport.antialias', 'Viewport', 'Antialiasing', 'bool', True, 'Smooth edges in the 3D view. Applies after a reload.'),
        P('viewport.shadows', 'Viewport', 'Shadows', 'bool', True, 'Cast shadows from parts and beys.'),
        P('viewport.pixel_ratio', 'Viewport', 'Pixel ratio cap', 'float', 2.0, 'Highest render resolution multiple on high density screens. Lower is faster.', min=0.5, max=4),
        P('viewport.background', 'Viewport', 'Background', 'enum', 'gradient', 'Backdrop behind the 3D view.', choices=['gradient', 'solid', 'black', 'white']),
        P('viewport.grid', 'Viewport', 'Floor grid', 'bool', True, 'Show the grid under the bey.'),
        P('nav.preset', 'Navigation', 'Mouse navigation', 'enum', 'beysim', 'Orbit, pan and zoom mouse mapping. Pick the CAD tool your hands already know.', choices=['beysim', 'blender', 'fusion', 'solidworks']),
        P('nav.invert_zoom', 'Navigation', 'Invert zoom', 'bool', False, 'Reverse the scroll wheel zoom direction.'),
        P('keymap', 'Keyboard', 'Shortcut overrides', 'keymap', {}, 'Command id to key combo, for example "run-battle": "mod+enter". An empty combo removes the shortcut.'),
        P('sim.quality', 'Simulation', 'Default quality', 'enum', 'normal', 'Physics step for new jobs that do not set one.', choices=['fast', 'normal', 'fine']),
        P('sim.time', 'Simulation', 'Default time limit', 'float', 60.0, 'Seconds per battle for new jobs that do not set one.', min=1, max=1200),
        P('sim.stadium', 'Simulation', 'Default stadium', 'str', 'classic', 'Stadium for new jobs that do not set one: a built-in or saved stadium name.'),
        P('sim.launcher', 'Simulation', 'Default launcher', 'str', 'light_launcher_2', 'Launcher used for launch robustness when none is set.'),
        P('jobs.workers', 'Simulation', 'Worker processes', 'int', 0, 'Parallel simulations. 0 uses every core but one. Applies to the next job.', min=0, max=128),
        P('make.tolerance', 'Manufacturing', 'Print tolerance', 'float', 0.15, 'Fit clearance in mm used for mating parts and fit checks.', min=0, max=2),
        P('make.process', 'Manufacturing', 'Default process', 'enum', 'lpbf', 'Print process for new parts.', choices=list(L.PROCESSES)),
        P('make.material', 'Manufacturing', 'Default material', 'enum', 'steel', 'Material for new parts.', choices=list(L.MATERIALS)),
        P('autosave.interval', 'Files & Recovery', 'Draft autosave interval', 'int', 15, 'Seconds between saves of unsaved drafts (sketches, setups, forms) for crash recovery.', min=2, max=600),
        P('journal.max_mb', 'Files & Recovery', 'Journal size', 'float', 20.0, 'Megabytes of edit history kept for crash recovery before the oldest entries rotate out.', min=1, max=1000),
        P('console.timeout', 'Files & Recovery', 'Console time limit', 'float', 30.0, 'Seconds a console command or script may run before it is stopped.', min=1, max=3600),
        P('console.allow_remote', 'Files & Recovery', 'Allow console on a network address', 'bool', False, 'The console runs Python inside beysim. It only runs when the server listens on this computer, unless this is on.'),
    ]


_SCHEMA = None


def schema():
    global _SCHEMA
    if _SCHEMA is None:
        _SCHEMA = _schema()
    return _SCHEMA


KEY_RE = re.compile(r'^((mod|ctrl|alt|shift)\+)*([a-z0-9]|f\d{1,2}|enter|escape|backspace|delete|tab|space|arrow(up|down|left|right)|home|end|pageup|pagedown|[-=\[\];\',./`\\])$')


def _check(c, v):
    t, k = c['type'], c['key']
    if t == 'bool':
        if not isinstance(v, bool):
            raise ValueError(f'{k} must be true or false')
    elif t in ('int', 'float'):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or (t == 'int' and v != int(v)):
            raise ValueError(f'{k} must be a {"whole number" if t == "int" else "number"}')
        v = int(v) if t == 'int' else float(v)
        if not c['min'] <= v <= c['max']:
            raise ValueError(f'{k} must be between {c["min"]} and {c["max"]}')
    elif t == 'enum':
        if v not in c['choices']:
            raise ValueError(f'{k} must be one of {", ".join(c["choices"])}')
    elif t == 'str':
        if not isinstance(v, str) or not v.strip() or len(v) > 200:
            raise ValueError(f'{k} must be a non-empty name')
    elif t == 'keymap':
        if not isinstance(v, dict):
            raise ValueError('keymap must map command ids to key combos')
        for cid, combo in v.items():
            if not re.fullmatch(r'[\w:.-]{1,80}', str(cid)) or not isinstance(combo, str) or (combo and not KEY_RE.match(combo.lower())):
                raise ValueError(f'bad shortcut {cid!r}: {combo!r}. Use a combo like "mod+shift+k"')
        v = {cid: combo.lower() for cid, combo in v.items()}
    return v


def _pfile():
    return HOME / 'prefs.json'


def _overrides():
    try:
        d = json.loads(_pfile().read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def prefs():
    o = _overrides()
    out = {}
    for c in schema():
        try:
            out[c['key']] = _check(c, o[c['key']]) if c['key'] in o else c['default']
        except ValueError:
            out[c['key']] = c['default']
    return out


def pref(key):
    return prefs()[key]


def prefs_schema():
    return dict(sections=list(dict.fromkeys(c['section'] for c in schema())), prefs=schema(), honored=HONORED)


HONORED = {
    'sim.quality': 'battle, stamina, tournament, sweep and robustness jobs started through the app, HTTP, MCP or api.start_job that set no quality',
    'sim.time': 'same jobs, when they set no time',
    'sim.stadium': 'same jobs plus combos and optimize, when they set no stadium',
    'sim.launcher': 'robustness jobs with no launcher or profile',
    'jobs.workers': 'size of the simulation process pool (resized on change)',
    'journal.max_mb': 'journal rotation',
    'console.timeout': 'console commands and scripts',
    'console.allow_remote': 'console refusal on non-loopback addresses',
}


def set_prefs(patch):
    if not isinstance(patch, dict):
        raise ValueError('prefs patch must be an object')
    by = {c['key']: c for c in schema()}
    o = _overrides()
    for k, v in patch.items():
        if k not in by:
            raise ValueError(f'unknown preference "{k}"')
        if v is None or v == by[k]['default']:
            o.pop(k, None)
        else:
            o[k] = _check(by[k], v)
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = _pfile().with_suffix('.tmp')
    tmp.write_text(json.dumps(o, indent=1), encoding='utf-8')
    os.replace(tmp, _pfile())
    if 'jobs.workers' in patch:
        _reset_pool()
    return prefs()


def reset_prefs(section=None):
    keys = [c['key'] for c in schema() if section in (None, c['section'])]
    return set_prefs({k: None for k in keys})


def _reset_pool():
    api = sys.modules.get('api')
    if api and api._pool is not None:
        with api._lock:
            old, api._pool = api._pool, None
        old.shutdown(wait=False)


def workers():
    return pref('jobs.workers') or max(1, (os.cpu_count() or 2) - 1)


def apply_defaults(kind, params):
    p = dict(params)
    pr = prefs()
    tgt = p
    if kind == 'sweep' and isinstance(p.get('base'), dict):
        tgt = p['base'] = dict(p['base'])
    if kind in ('battle', 'stamina', 'tournament', 'robustness', 'sweep'):
        tgt.setdefault('quality', pr['sim.quality'])
        tgt.setdefault('time', pr['sim.time'])
    if kind in ('battle', 'stamina', 'tournament', 'robustness', 'sweep', 'combos', 'optimize'):
        tgt.setdefault('stadium', pr['sim.stadium'])
    if kind == 'robustness' and not p.get('launcher') and not p.get('profile'):
        p['launcher'] = pr['sim.launcher']
    return p


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, default=str), encoding='utf-8')
    os.replace(tmp, path)


def _jfile(k=0):
    return J / (f'journal.{k}.jsonl' if k else 'journal.jsonl')


def journal(bid, cfg=None, discard=False):
    e = dict(t=time.time(), bey=str(bid))
    if discard:
        e['discard'] = True
    else:
        e['cfg'] = cfg
    line = json.dumps(e, default=str) + '\n'
    with _jlock:
        J.mkdir(parents=True, exist_ok=True)
        f = _jfile()
        if f.exists() and f.stat().st_size + len(line) > pref('journal.max_mb') * 1e6 / 2:
            os.replace(f, _jfile(1))
        with open(f, 'a', encoding='utf-8') as fh:
            fh.write(line)
    return e


def journal_entries(bid=None):
    out = []
    for f in (_jfile(1), _jfile()):
        if f.exists():
            for ln in f.read_text(encoding='utf-8').splitlines():
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if bid is None or e.get('bey') == bid:
                    out.append(e)
    return out


def _alive(pid):
    if pid == os.getpid():
        return True
    try:
        if os.name == 'nt':
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(h)
            return code.value == 259
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False
    except Exception:
        return True


def _read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def stale(lock):
    return bool(lock) and not _alive(int(lock.get('pid', 0)))


def start():
    if STATE['started']:
        return STATE
    old = _read(LOCK)
    if old and old.get('pid') != os.getpid() and stale(old):
        STATE['crashed'], STATE['previous'] = True, old
        log('warning', f'previous session (pid {old.get("pid")}) ended without a clean shutdown')
    _beat(first=True)
    STATE['started'] = True
    threading.Thread(target=_beater, daemon=True).start()
    atexit.register(stop)
    sys.excepthook = lambda t, v, tb: (log('error', 'uncaught: ' + ''.join(traceback.format_exception(t, v, tb))), sys.__excepthook__(t, v, tb))
    threading.excepthook = lambda a: log('error', f'uncaught in thread {a.thread.name if a.thread else "?"}: ' + ''.join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
    return STATE


def _beat(first=False):
    cur = _read(LOCK) or {}
    if not first and cur.get('pid') not in (None, os.getpid()):
        return
    _write_json(LOCK, dict(pid=os.getpid(), started=cur.get('started') if not first else time.time(), heartbeat=time.time()))


def _beater():
    while STATE['started']:
        time.sleep(HEARTBEAT)
        try:
            _beat()
        except OSError:
            pass


def stop():
    if not STATE['started']:
        return
    STATE['started'] = False
    cur = _read(LOCK)
    if cur and cur.get('pid') == os.getpid():
        LOCK.unlink(missing_ok=True)


def _ddir():
    return J / 'drafts'


def _dkey(key):
    k = str(key)
    if not re.fullmatch(r'[\w.:-]{1,100}', k):
        raise ValueError('draft keys use letters, digits, ".", ":", "-" and "_"')
    return _ddir() / (k.replace(':', '~') + '.json')


def save_draft(key, data=None):
    p = _dkey(key)
    if data is None:
        p.unlink(missing_ok=True)
        return dict(key=key, cleared=True)
    blob = json.dumps(data, default=str)
    if len(blob) > 5_000_000:
        raise ValueError('draft is larger than 5 MB')
    _write_json(p, dict(key=str(key), t=time.time(), data=data))
    return dict(key=key, t=time.time())


def drafts():
    d = _ddir()
    return [x for x in (_read(p) for p in sorted(d.glob('*.json'))) if x] if d.exists() else []


def _jobdir():
    return J / 'jobs'


def job_started(jid, kind, params):
    p = apply_defaults(kind, params)
    try:
        _write_json(_jobdir() / f'{jid}.json', dict(id=jid, kind=kind, params=p, started=time.time(), pid=os.getpid()))
    except (OSError, TypeError):
        pass
    return p


def job_finished(jrec):
    (_jobdir() / f'{jrec["id"]}.json').unlink(missing_ok=True)
    if jrec.get('error'):
        log('error', f'job {jrec["id"]} ({jrec["kind"]}) failed: {jrec["error"]}')


def interrupted_jobs():
    d = _jobdir()
    if not d.exists():
        return []
    out = []
    for p in sorted(d.glob('*.json')):
        r = _read(p)
        if r and not _alive(int(r.get('pid', 0))):
            out.append(r)
    return out


def rerun_job(jid):
    import api
    if jid in api.JOBS:
        r = dict(kind=api.JOBS[jid]['kind'], params=api.JOBS[jid]['params'])
    else:
        if not re.fullmatch(r'\w{1,40}', str(jid)) or not (_jobdir() / f'{jid}.json').exists():
            raise KeyError(f'no job "{jid}" to rerun')
        r = _read(_jobdir() / f'{jid}.json')
        (_jobdir() / f'{jid}.json').unlink(missing_ok=True)
    return api.start_job(r['kind'], r['params'])


def _file_state(bid):
    import api, engine as E
    f = api.folder(bid)
    p = f / 'bey.toml' if (f / 'bey.toml').exists() else f / 'bey.json'
    return p.stat().st_mtime, E.read_cfg(f)


def recovery():
    items = []
    latest = {}
    for e in journal_entries():
        latest[e['bey']] = e
    for bid, e in latest.items():
        if e.get('discard'):
            continue
        try:
            mtime, cur = _file_state(bid)
        except Exception:
            items.append(dict(id=f'journal:{bid}', kind='journal', bey=bid, time=e['t'], note='the bey folder is gone; recovering recreates its config'))
            continue
        if e['t'] > mtime and e['cfg'] != cur:
            items.append(dict(id=f'journal:{bid}', kind='journal', bey=bid, time=e['t'], name=(e['cfg'] or {}).get('name', bid)))
    for d in drafts():
        items.append(dict(id=f'draft:{d["key"]}', kind='draft', key=d['key'], time=d['t']))
    for r in interrupted_jobs():
        items.append(dict(id=f'job:{r["id"]}', kind='job', job=r['id'], job_kind=r['kind'], time=r['started']))
    crashed = STATE['crashed'] or (not STATE['started'] and stale(_read(LOCK)))
    return dict(crashed=crashed, previous=STATE['previous'] or (_read(LOCK) if crashed else None), items=sorted(items, key=lambda x: -x['time']))


def recover(items=None):
    import api, engine as E
    want = set(items) if items else {x['id'] for x in recovery()['items']}
    out = dict(restored=[], drafts={}, jobs={}, errors={})
    latest = {}
    for e in journal_entries():
        latest[e['bey']] = e
    for it in sorted(want):
        kind, _, ref = it.partition(':')
        try:
            if kind == 'journal':
                e = latest.get(ref)
                if not e or e.get('discard'):
                    raise KeyError(f'no journal entry for {ref}')
                try:
                    api.save_bey(ref, e['cfg'])
                except KeyError:
                    api._seed_workspace()
                    f = api.BEYS / api.slug(ref)
                    E.save_cfg(f, e['cfg'])
                out['restored'].append(ref)
            elif kind == 'draft':
                p = _dkey(ref)
                d = _read(p)
                if not d:
                    raise KeyError(f'no draft {ref}')
                out['drafts'][ref] = d['data']
                p.unlink(missing_ok=True)
            elif kind == 'job':
                out['jobs'][ref] = rerun_job(ref)['id']
            else:
                raise KeyError(f'unknown recovery item {it}')
        except Exception as ex:
            out['errors'][it] = str(ex).strip("'")
    if not recovery()['items']:
        STATE['crashed'] = False
    return out


def discard_recovery(items=None):
    rec = recovery()['items']
    want = set(items) if items else {x['id'] for x in rec}
    for it in want:
        kind, _, ref = it.partition(':')
        if kind == 'journal':
            journal(ref, discard=True)
        elif kind == 'draft':
            _dkey(ref).unlink(missing_ok=True)
        elif kind == 'job' and re.fullmatch(r'\w{1,40}', ref):
            (_jobdir() / f'{ref}.json').unlink(missing_ok=True)
    if not items:
        STATE['crashed'], STATE['previous'] = False, None
        if not STATE['started'] and stale(_read(LOCK)):
            LOCK.unlink(missing_ok=True)
    return dict(discarded=sorted(want))


def _logger():
    global _log
    if _log is None:
        (HOME / 'logs').mkdir(parents=True, exist_ok=True)
        _log = logging.getLogger('beysim')
        _log.propagate = False
        _log.setLevel(logging.INFO)
        h = logging.handlers.RotatingFileHandler(HOME / 'logs' / 'beysim.log', maxBytes=LOG_BYTES, backupCount=3, encoding='utf-8')
        h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        _log.addHandler(h)
    return _log


def log(level, msg):
    try:
        _logger().log(getattr(logging, level.upper(), logging.INFO), str(msg)[:20000])
    except OSError:
        pass


def log_exception(where, exc):
    log('error', f'{where}: ' + ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__)))


def log_client_error(err):
    if not isinstance(err, dict):
        err = dict(message=str(err))
    fields = {k: str(err.get(k, ''))[:4000] for k in ('message', 'source', 'line', 'col', 'stack', 'url', 'agent', 'context') if err.get(k) not in (None, '')}
    log('error', 'client: ' + json.dumps(fields))
    return dict(logged=True)


def logs(n=200):
    n = max(1, min(int(n), 5000))
    d = HOME / 'logs'
    files = sorted(d.glob('beysim.log*'), key=lambda p: (p.name != 'beysim.log', p.name), reverse=True) if d.exists() else []
    lines = []
    for f in files:
        lines += f.read_text(encoding='utf-8', errors='replace').splitlines()
    return dict(folder=str(d), lines=lines[-n:])
