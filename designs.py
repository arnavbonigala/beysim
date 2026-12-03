import json, re, tempfile, urllib.request, zipfile
from pathlib import Path, PurePath
import numpy as np
import trimesh

MESH_EXT = ['.stl', '.3mf', '.step', '.stp', '.obj', '.glb', '.gltf', '.ply', '.off']
PRINTABLES_API = 'https://api.printables.com/graphql/'
MEDIA = 'https://media.printables.com/'
MAX_BYTES = 150 * 2 ** 20


def http(url, data=None):
    req = urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(),
                                 headers={'User-Agent': 'beysim', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError(f'{url} is larger than {MAX_BYTES // 2 ** 20} MB')
    return body


def gql(query):
    r = json.loads(http(PRINTABLES_API, {'query': query}))
    if r.get('errors'):
        raise RuntimeError('Printables: ' + '; '.join(e['message'] for e in r['errors']))
    return r['data']


def printables_search(query='beyblade', limit=24, offset=0):
    d = gql(f'query {{ searchPrints2(query: {json.dumps(query)}, limit: {int(limit)}, offset: {int(offset)}) {{ totalCount items {{ '
            f'id name slug image {{ filePath }} user {{ publicUsername }} license {{ name }} downloadCount }} }} }}')['searchPrints2']
    return dict(total=d['totalCount'], items=[dict(
        id=i['id'], name=i['name'], url=f'https://www.printables.com/model/{i["id"]}-{i["slug"]}',
        image=MEDIA + i['image']['filePath'] if i.get('image') else None,
        author=(i.get('user') or {}).get('publicUsername'), license=(i.get('license') or {}).get('name'),
        downloads=i.get('downloadCount')) for i in d['items']])


def printables_model(mid):
    d = gql(f'query {{ print(id: {json.dumps(str(mid))}) {{ id name slug user {{ publicUsername }} license {{ name }} '
            f'stls {{ id name fileSize }} }} }}')['print']
    if not d:
        raise ValueError(f'Printables model {mid} not found')
    files = [dict(id=f['id'], name=f['name'], size=f['fileSize'], ext=Path(f['name']).suffix.lower()) for f in d['stls']]
    for f in files:
        f['importable'] = f['ext'] in MESH_EXT
    best = {}
    for f in files:
        if f['importable']:
            stem = Path(f['name']).stem.lower()
            rank = MESH_EXT.index(f['ext'])
            if stem not in best or rank < MESH_EXT.index(best[stem]['ext']):
                best[stem] = f
    asm = {k: v for k, v in best.items() if re.search(r'as(se)?mb|assembl', k)}
    pick = asm or best
    for f in files:
        f['default'] = any(f is b for b in pick.values())
    return dict(id=d['id'], name=d['name'], author=(d.get('user') or {}).get('publicUsername'),
                license=(d.get('license') or {}).get('name'), url=f'https://www.printables.com/model/{d["id"]}-{d["slug"]}', files=files)


def printables_download(mid, fid, dest):
    d = gql(f'mutation {{ getDownloadLink(id: {json.dumps(str(fid))}, printId: {json.dumps(str(mid))}, fileType: stl, source: model_detail) '
            f'{{ ok errors {{ messages }} output {{ link }} }} }}')['getDownloadLink']
    if not d['ok']:
        raise RuntimeError(f'Printables refused file {fid}: {d["errors"]}')
    link = d['output']['link']
    out = Path(dest) / PurePath(link.split('?')[0]).name
    out.write_bytes(http(link))
    return out


def parse_url(url):
    m = re.search(r'printables\.com/(?:[a-z]{2}/)?model/(\d+)', url)
    if m:
        return 'printables', m.group(1)
    if Path(url.split('?')[0]).suffix.lower() in MESH_EXT + ['.zip']:
        return 'file', url
    for site in ('thingiverse', 'cults3d', 'makerworld', 'thangs', 'grabcad', 'myminifactory', 'cgtrader'):
        if site in url:
            return site, url
    return None, url


def fetch(url, files=None):
    kind, ref = parse_url(url)
    tmp = Path(tempfile.mkdtemp(prefix='beysim_'))
    if kind == 'printables':
        model = printables_model(ref)
        chosen = [f for f in model['files'] if (str(f['id']) in map(str, files) if files else f['default'])]
        if not chosen:
            raise ValueError('That model has no 3D files beysim can read (STL, 3MF, STEP, OBJ, GLB).')
        paths = [printables_download(ref, f['id'], tmp) for f in chosen]
        meta = dict(site='Printables', url=model['url'], title=model['name'], author=model['author'], license=model['license'])
        return paths, meta
    if kind == 'file':
        out = tmp / PurePath(ref.split('?')[0]).name
        out.write_bytes(http(ref))
        return [out], dict(site='link', url=ref, title=out.stem)
    if kind:
        raise ValueError(f'{kind.title()} needs a login to download files. Download the files from that page in your browser, then drag them into beysim.')
    raise ValueError('Paste a Printables model link or a direct link to an STL, 3MF, STEP, OBJ, GLB or ZIP file.')


def expand(paths):
    out = []
    for p in map(Path, paths):
        if p.suffix.lower() == '.zip':
            dest = p.parent / (p.stem + '_unzipped')
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    name = PurePath(info.filename).name
                    if Path(name).suffix.lower() in MESH_EXT and not info.is_dir() and info.file_size < MAX_BYTES:
                        dest.mkdir(exist_ok=True)
                        (dest / name).write_bytes(z.read(info))
                        out.append(dest / name)
        elif p.suffix.lower() in MESH_EXT:
            out.append(p)
    if not out:
        raise ValueError('No 3D files found. beysim reads STL, 3MF, STEP, OBJ, GLB, PLY and ZIPs of those.')
    return out


def meshes_from(path):
    loaded = trimesh.load(path)
    if isinstance(loaded, trimesh.Scene):
        geoms = []
        for node in loaded.graph.nodes_geometry:
            T, gname = loaded.graph[node]
            g = loaded.geometry[gname].copy()
            g.apply_transform(T)
            geoms.append((f'{path.stem}_{node}' if len(loaded.graph.nodes_geometry) > 1 else path.stem, g))
    else:
        geoms = [(path.stem, loaded)]
    out = []
    for name, g in geoms:
        if not isinstance(g, trimesh.Trimesh) or not len(g.faces):
            continue
        pieces = [x for x in g.split(only_watertight=False)] if len(g.faces) < 3000000 else [g]
        total = sum(abs(x.volume) for x in pieces if x.is_watertight) or 1
        big = [x for x in pieces if x.is_watertight and abs(x.volume) > .02 * total]
        if len(big) > 1 and len(big) == len([x for x in pieces if len(x.faces) > 50]):
            out += [(f'{name}_{i + 1}', x) for i, x in enumerate(sorted(big, key=lambda m: -abs(m.volume)))]
        else:
            out.append((name, g))
    return out


def safe_name(s, used):
    s = re.sub(r'[^A-Za-z0-9_-]+', '_', s).strip('_')[:40] or 'part'
    base, k = s, 2
    while s in used:
        s = f'{base}_{k}'; k += 1
    used.add(s)
    return s


def has_look(m):
    v = m.visual
    if v.kind == 'texture':
        return getattr(v.material, 'image', None) is not None or getattr(v.material, 'baseColorTexture', None) is not None
    if v.kind in ('vertex', 'face'):
        c = v.vertex_colors if v.kind == 'vertex' else v.face_colors
        return bool(len(c)) and not (c[:, :3] == 102).all()
    return False


def import_files(paths, dest, name=None, meta=None, material='pla'):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    found = []
    for p in expand(paths):
        found += meshes_from(p)
    if not found:
        raise ValueError('The files had no solid geometry.')
    R = max(np.hypot(*m.vertices[:, :2].T).max() for _, m in found)
    used, parts = set(), {}
    for nm, m in found:
        n = safe_name(nm, used)
        ext = '.glb' if has_look(m) else '.stl'
        m.export(dest / f'{n}{ext}')
        parts[n] = dict(file=f'{n}{ext}', material=material)
    zmins = [m.bounds[0][2] for _, m in found]
    centers = [m.bounds[:, :2].mean(axis=0) for _, m in found]
    on_bed = len(found) > 1 and np.ptp(zmins) < .5 * (1 if R > 5 else .1) and np.ptp(np.array(centers), axis=0).max() > .2 * R
    cfg = dict(name=name or (meta or {}).get('title') or Path(paths[0]).stem, spin='right', rules='open')
    if on_bed or len(found) == 1:
        for p in parts.values():
            p['center'] = True
    if on_bed:
        cfg['stack'] = list(parts)
    cfg['parts'] = parts
    if meta:
        cfg['source'] = {k: v for k, v in meta.items() if v}
    return cfg, dict(laid_out=bool(on_bed), parts=len(parts))
