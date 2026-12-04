import copy, hashlib, json, re, shutil, threading, time
from pathlib import Path

import api
import designs
import engine as E

EVENTS = {}
SEEN = {}
LOCK = threading.RLock()
_thread = None


def _path():
    return api.HOME / 'links.json'


def _links():
    try:
        return json.loads(_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _write(d):
    _path().write_text(json.dumps(d, indent=1), encoding='utf-8')


def _files(d):
    return sorted(f for f in Path(d).iterdir() if f.is_file() and f.suffix.lower() in designs.MESH_EXT and not f.name.startswith('.'))


def _sig(f):
    s = f.stat()
    return s.st_mtime, s.st_size


def status(bid):
    api.folder(bid)
    with LOCK:
        return dict(link=_links().get(bid), events=EVENTS.get(bid, [])[-30:])


def link(bid, directory, mapping=None, n=4):
    api.folder(bid)
    d = Path(str(directory)).expanduser()
    if not d.is_dir():
        raise ValueError(f'{d} is not a folder')
    n = int(n)
    if not 0 <= n <= 64:
        raise ValueError('battles per change must be 0 to 64')
    with LOCK:
        L = _links()
        L[bid] = dict(dir=str(d.resolve()), map={str(k): str(v) for k, v in (mapping or {}).items()}, n=n)
        _write(L)
        for f in _files(d):
            SEEN[(bid, str(f))] = _sig(f)
    _remember(bid)
    return status(bid)


def unlink(bid):
    with LOCK:
        L = _links()
        L.pop(bid, None)
        _write(L)
        for k in [k for k in SEEN if k[0] == bid]:
            SEEN.pop(k)
    return status(bid)


def sync(bid):
    L = _links().get(bid)
    if not L:
        raise ValueError('This bey has no live link.')
    files = _files(L['dir'])
    if not files:
        raise ValueError(f'No 3D files in {L["dir"]}')
    with LOCK:
        for f in files:
            SEEN[(bid, str(f))] = _sig(f)
    _remember(bid)
    return reimport(bid, files)


def _target(f, pn, pieces, cfg, mapping):
    if len(pieces) == 1 and mapping.get(f.name):
        return mapping[f.name]
    if pn in cfg['parts']:
        return pn
    if len(pieces) == 1 and f.stem in cfg['parts']:
        return f.stem
    return None


def reimport(bid, files):
    fo = api.folder(bid)
    L = _links().get(bid) or dict(map={}, n=0)
    ev = dict(seq=0, time=time.strftime('%H:%M:%S'), files=[f.name for f in files], parts=[], added=[])
    with LOCK:
        prev_vid = api._snapshot(fo, 'Before live link')
        prev = E.read_cfg(fo)
        cfg = copy.deepcopy(prev)
        tmp = fo / '_link'
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            for f in files:
                sub, _ = designs.import_files([f], tmp / f.stem)
                pieces = list(sub['parts'].items())
                for pn, pv in pieces:
                    src = tmp / f.stem / pv['file']
                    ext = src.suffix
                    part = _target(f, pn, pieces, cfg, L.get('map', {}))
                    if part is None:
                        part = designs.safe_name(pn, set(cfg['parts']))
                        cfg['parts'][part] = dict(material=pv.get('material', 'pla'))
                        ev['added'].append(part)
                    h = hashlib.sha1(src.read_bytes()).hexdigest()[:8]
                    name = f'{part}-{h}{ext}'
                    if not (fo / name).exists():
                        shutil.copyfile(src, fo / name)
                    spec = cfg['parts'][part]
                    if spec.get('file') != name:
                        for k in ('template', 'params', 'profile', 'profile_base', 'features'):
                            spec.pop(k, None)
                        spec['file'] = name
                        ev['parts'].append(dict(part=part, file=name))
            if not ev['parts']:
                ev['note'] = 'Files unchanged'
                return _push(bid, ev)
            E.load_bey(cfg, fo)
        except Exception as e:
            ev['error'] = f'{type(e).__name__}: {e}'
            return _push(bid, ev)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        E.save_cfg(fo, cfg)
        ev['version'] = api._snapshot(fo, 'Live link: ' + ', '.join(ev['files']))
        ev['previous'] = prev_vid
        prune(fo)
    try:
        c = api.check(bid)
        ev['check'] = dict(ok=bool(c['ok']), mass=round(float(c['mass']), 2), diameter=round(float(c['diameter']), 2), height=round(float(c['height']), 2),
                           failed=[r['msg'] for r in c['rules'] if not r['ok'] and not r.get('advice')])
        i = api.interference(bid)
        ev['fit'] = dict(flagged=i['flagged'], pairs=[dict(a=p['a'], b=p['b'], status=p['status'], overlap_volume=p.get('overlap_volume', 0)) for p in i['pairs'] if p['status'] != 'ok'])
    except Exception as e:
        ev['check_error'] = f'{type(e).__name__}: {e}'
    n = int(L.get('n', 0))
    if n and prev_vid:
        try:
            ev['job'] = api.start_job('revisions', dict(bey=bid, a=prev_vid, b=ev['version'], n=n, time=30, quality='fast'))['id']
        except Exception as e:
            ev['job_error'] = f'{type(e).__name__}: {e}'
    return _push(bid, ev)


def prune(fo):
    used = ''.join(p.read_text(encoding='utf-8') for p in [fo / 'bey.toml', fo / 'bey.json', *(fo / '.versions').glob('*.toml')] if p.exists())
    parts = set(E.read_cfg(fo).get('parts', {}))
    gone = []
    for f in fo.iterdir():
        m = re.fullmatch(r'(.+)-[0-9a-f]{8}\.[A-Za-z0-9]+', f.name)
        if m and m.group(1) in parts and f.suffix.lower() in designs.MESH_EXT and f.name not in used:
            f.unlink()
            gone.append(f.name)
    return gone


def _push(bid, ev):
    with LOCK:
        lst = EVENTS.setdefault(bid, [])
        ev['seq'] = (lst[-1]['seq'] if lst else 0) + 1
        lst.append(ev)
        del lst[:-50]
    return ev


def poll():
    now = time.time()
    for bid, L in list(_links().items()):
        try:
            api.folder(bid)
            files = _files(L['dir'])
        except (KeyError, OSError):
            continue
        changed = []
        with LOCK:
            for f in files:
                try:
                    sig = _sig(f)
                except OSError:
                    continue
                if SEEN.get((bid, str(f))) != sig and now - sig[0] > 1:
                    SEEN[(bid, str(f))] = sig
                    changed.append(f)
        if changed:
            reimport(bid, changed)
            _remember(bid)


def _remember(bid):
    with LOCK:
        L = _links()
        if bid in L:
            L[bid]['seen'] = {Path(k[1]).name: list(v) for k, v in SEEN.items() if k[0] == bid}
            _write(L)


def _loop():
    for bid, L in _links().items():
        try:
            seen = L.get('seen') or {}
            for f in _files(L['dir']):
                SEEN.setdefault((bid, str(f)), tuple(seen[f.name]) if f.name in seen else _sig(f))
        except OSError:
            pass
    while True:
        try:
            poll()
        except Exception:
            pass
        time.sleep(1)


def start():
    global _thread
    with LOCK:
        if _thread is None:
            _thread = threading.Thread(target=_loop, daemon=True, name='livelink')
            _thread.start()
