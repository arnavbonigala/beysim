import base64, hashlib, io, json, math, re, shutil, time, tomllib, uuid, zipfile
from pathlib import Path, PurePosixPath
import api
import engine as E

FORMAT = 1
VERSION = '1.0'
ALLOWED = {'.toml', '.json', '.stl', '.3mf', '.step', '.stp', '.obj', '.glb', '.gltf', '.ply', '.off', '.png'}
MAX_PACKAGE = 256 * 2 ** 20
MAX_FILE = 150 * 2 ** 20
MAX_TOTAL = 512 * 2 ** 20
MAX_FILES = 256
MAX_THUMB = 2 * 2 ** 20
PNG = b'\x89PNG\r\n\x1a\n'


def _refs(cfg):
    out = set()
    for spec in list(cfg.get('parts', {}).values()) + [s for m in cfg.get('modes', {}).values() for s in m.values()]:
        if isinstance(spec, dict) and isinstance(spec.get('file'), str):
            out.add(spec['file'])
    return sorted(out)


def _safe(name):
    p = PurePosixPath(name)
    if (not name or '\\' in name or name.startswith('/') or re.match(r'^[A-Za-z]:', name) or any(x in ('', '.', '..') for x in p.parts)
            or p.suffix.lower() not in ALLOWED or '\0' in name):
        raise ValueError(f'unsafe or unsupported file in package: {name!r}')
    return name


def _thumb(t):
    if t is None:
        return None
    if isinstance(t, str):
        t = base64.b64decode(t.split(',', 1)[-1])
    if not t.startswith(PNG) or len(t) > MAX_THUMB:
        raise ValueError('thumbnail must be a PNG under 2 MB')
    return t


def pack(bid, thumbnail=None):
    f = api.folder(bid)
    cfg = E.read_cfg(f)
    files = {'bey.toml': (f / 'bey.toml').read_bytes() if (f / 'bey.toml').exists() else E.to_toml(cfg).encode()}
    for rel in _refs(cfg):
        p = (f / _safe(rel)).resolve()
        if f.resolve() not in p.parents or not p.is_file():
            raise ValueError(f'part file {rel} is missing or outside the bey folder')
        files[rel] = p.read_bytes()
    if (t := _thumb(thumbnail)) is not None:
        files['thumbnail.png'] = t
    try:
        s = E.stats(E.load_bey(f))
        summary = dict(mass=round(s['M'], 2), diameter=round(2 * s['R'], 2), height=round(s['H'], 2), wobble_rpm=round(s['wout'] * 30 / math.pi), parts=len(cfg['parts']))
    except Exception as e:
        summary = dict(error=str(e))
    manifest = dict(format=FORMAT, beysim=VERSION, created=time.strftime('%Y-%m-%dT%H:%M:%S%z'), name=cfg.get('name', f.name), id=f.name,
                    summary=summary, files={k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json', json.dumps(manifest, indent=1))
        for k, v in files.items():
            z.writestr(k, v)
    return buf.getvalue()


def is_package(path):
    try:
        with zipfile.ZipFile(path) as z:
            return 'manifest.json' in z.namelist()
    except (zipfile.BadZipFile, OSError):
        return False


def _read(z, info, limit):
    with z.open(info) as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f'{info.filename} is larger than allowed')
    return data


def read(src):
    data = Path(src).read_bytes() if isinstance(src, (str, Path)) else bytes(src)
    if len(data) > MAX_PACKAGE:
        raise ValueError(f'package is larger than {MAX_PACKAGE >> 20} MB')
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError('not a .bey package (not a zip file)')
    with z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_FILES:
            raise ValueError('package has too many files')
        names = [i.filename for i in infos]
        if len(set(names)) != len(names):
            raise ValueError('package has duplicate file names')
        for n in names:
            _safe(n)
        if 'manifest.json' not in names:
            raise ValueError('not a .bey package (no manifest.json)')
        if sum(i.file_size for i in infos) > MAX_TOTAL:
            raise ValueError(f'package unpacks to more than {MAX_TOTAL >> 20} MB')
        try:
            man = json.loads(_read(z, z.getinfo('manifest.json'), 2 ** 20))
        except ValueError as e:
            raise ValueError(f'manifest.json is not valid JSON: {e}')
        if not isinstance(man, dict) or not isinstance(man.get('format'), int) or not isinstance(man.get('files'), dict):
            raise ValueError('manifest.json is missing format or files')
        if man['format'] > FORMAT:
            raise ValueError(f'package format {man["format"]} is newer than this beysim supports ({FORMAT})')
        listed = set(man['files'])
        if listed != set(names) - {'manifest.json'} or 'bey.toml' not in listed:
            raise ValueError('package files do not match the manifest')
        files, total = {}, 0
        for i in infos:
            if i.filename == 'manifest.json':
                continue
            b = _read(z, i, MAX_FILE)
            total += len(b)
            if total > MAX_TOTAL:
                raise ValueError(f'package unpacks to more than {MAX_TOTAL >> 20} MB')
            if hashlib.sha256(b).hexdigest() != man['files'][i.filename]:
                raise ValueError(f'{i.filename} does not match its checksum')
            files[i.filename] = b
    try:
        cfg = tomllib.loads(files['bey.toml'].decode('utf-8'))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ValueError(f'bey.toml is not valid: {e}')
    missing = [r for r in _refs(cfg) if r not in files]
    if missing:
        raise ValueError(f'package is missing part files: {", ".join(missing)}')
    if 'thumbnail.png' in files and not files['thumbnail.png'].startswith(PNG):
        raise ValueError('thumbnail.png is not a PNG')
    return man, cfg, files


def unpack(src, name=None):
    man, cfg, files = read(src)
    tmp = api.HOME / f'_tmp_unpack_{uuid.uuid4().hex[:8]}'
    try:
        for k, v in files.items():
            (tmp / k).parent.mkdir(parents=True, exist_ok=True)
            (tmp / k).write_bytes(v)
        if name:
            cfg['name'] = name
            E.save_cfg(tmp, cfg)
        E.load_bey(tmp)
        bid = api._new_id(cfg.get('name') or man.get('name') or 'bey')
        shutil.move(tmp, api.BEYS / bid)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dict(api.get_bey(bid), manifest=man)


def write(bid, out=None, thumbnail=None):
    out = Path(out) if out else api.HOME / 'packages' / f'{api.folder(bid).name}.bey'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pack(bid, thumbnail))
    return str(out)
