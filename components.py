import copy, json, re

import api


def _sk(name, ents, plane='XY'):
    return dict(type='sketch', name=name, plane=plane, entities=ents, constraints=[])


def _poly(pts, prefix='l'):
    return [dict(id=f'{prefix}{i + 1}', type='line', p=[pts[i], pts[(i + 1) % len(pts)]]) for i in range(len(pts))]


STARTERS = {
    'disc': dict(label='Disc', variables=dict(disc_r=12.0, disc_h=4.0), features=[
        _sk('Profile', [dict(id='c1', type='circle', c=[0, 0], r='=disc_r')]),
        dict(type='extrude', name='Body', sketch='Profile', distance='=disc_h')]),
    'wheel': dict(label='Wheel with blades', variables=dict(wheel_r=19.0, wheel_bore=6.0, wheel_h=7.0, blade_len=3.5, blade_w=6.0, blades=3), features=[
        _sk('Section', [dict(id='r1', type='rect', p=[['=wheel_bore', 0], ['=wheel_r', '=wheel_h']])]),
        dict(type='revolve', name='Ring', sketch='Section', angle=360),
        _sk('Blade', [dict(id='r2', type='rect', p=[['=wheel_r - 1', '=-blade_w / 2'], ['=wheel_r + blade_len', '=blade_w / 2']])]),
        dict(type='extrude', name='Blade body', sketch='Blade', distance='=wheel_h', op='join'),
        dict(type='pattern', name='Blades', of='Blade body', n='=blades', angle=360),
        dict(type='fillet', name='Round top', radius=0.5, edges='top')]),
    'tip': dict(label='Tip', variables=dict(tip_r=6.0, tip_h=12.0, tip_point=3.0), features=[
        _sk('Section', _poly([[0, 0], ['=tip_point', 0], ['=tip_r', '=tip_h * .6'], ['=tip_r', '=tip_h'], [0, '=tip_h']])),
        dict(type='revolve', name='Body', sketch='Section', angle=360)]),
    'ring': dict(label='Ring with wings', variables=dict(ring_in=14.0, ring_out=20.0, ring_h=4.0, wing_len=3.0, wing_w=5.0, wings=4), features=[
        _sk('Section', [dict(id='r1', type='rect', p=[['=ring_in', 0], ['=ring_out', '=ring_h']])]),
        dict(type='revolve', name='Ring', sketch='Section', angle=360),
        _sk('Wing', [dict(id='r2', type='rect', p=[['=ring_out - 1', '=-wing_w / 2'], ['=ring_out + wing_len', '=wing_w / 2']])]),
        dict(type='extrude', name='Wing body', sketch='Wing', distance='=ring_h', op='join'),
        dict(type='pattern', name='Wings', of='Wing body', n='=wings', angle=360)]),
    'layer': dict(label='Layer with contacts', variables=dict(layer_r=21.0, layer_bore=7.0, layer_h=8.0, hub_h=3.0, contact_len=3.0, contact_w=8.0, contacts=3), features=[
        _sk('Section', _poly([['=layer_bore', 0], ['=layer_r', 0], ['=layer_r', '=layer_h * .5'], ['=layer_r - 4', '=layer_h'], ['=layer_bore + 3', '=layer_h'],
                              ['=layer_bore + 3', '=layer_h + hub_h'], ['=layer_bore', '=layer_h + hub_h']])),
        dict(type='revolve', name='Body', sketch='Section', angle=360),
        _sk('Contact', [dict(id='r2', type='rect', p=[['=layer_r - 1', '=-contact_w / 2'], ['=layer_r + contact_len', '=contact_w / 2']])]),
        dict(type='extrude', name='Contact body', sketch='Contact', distance='=layer_h * .5', op='join'),
        dict(type='pattern', name='Contacts', of='Contact body', n='=contacts', angle=360)]),
}

REFS = ('sketch', 'of')
NAME_RE = re.compile(r'^[\w .-]{1,60}$')


def _dir():
    d = api.HOME / 'components'
    d.mkdir(parents=True, exist_ok=True)
    return d


def _vars_used(features):
    names = set()
    for s in re.findall(r'"=([^"]*)"', json.dumps(features)):
        names.update(re.findall(r'[A-Za-z_]\w*', s))
    return names


def list_components():
    out = [dict(id='starter:' + k, name=v['label'], kind='starter', features=len(v['features']), variables=v['variables']) for k, v in STARTERS.items()]
    for f in sorted(_dir().glob('*.json')):
        c = json.loads(f.read_text(encoding='utf-8'))
        out.append(dict(id='saved:' + f.stem, name=c['name'], kind='saved', features=len(c['features']), variables=c.get('variables', {})))
    return out


def get_component(cid):
    kind, _, key = str(cid).partition(':')
    if kind == 'starter' and key in STARTERS:
        s = STARTERS[key]
        return dict(name=s['label'], features=copy.deepcopy(s['features']), variables=dict(s['variables']))
    if kind == 'saved':
        f = _dir() / f'{key}.json'
        if f.exists():
            return json.loads(f.read_text(encoding='utf-8'))
    raise KeyError(f'no component "{cid}"')


def save_component(name, features, variables=None):
    name = (name or '').strip()
    if not NAME_RE.match(name):
        raise ValueError('component name: letters, digits, spaces, . _ - and at most 60 characters')
    feats = [copy.deepcopy(f) for f in features if not f.get('suppress')]
    if not feats:
        raise ValueError('no features to save')
    used = _vars_used(feats)
    var = {k: v for k, v in (variables or {}).items() if k in used}
    key = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    (_dir() / f'{key}.json').write_text(json.dumps(dict(name=name, features=feats, variables=var), indent=1), encoding='utf-8')
    return dict(id='saved:' + key, name=name, kind='saved', features=len(feats), variables=var)


def delete_component(cid):
    kind, _, key = str(cid).partition(':')
    f = _dir() / f'{key}.json'
    if kind != 'saved' or not f.exists():
        raise KeyError(f'no saved component "{cid}"')
    f.unlink()
    return dict(deleted=cid)


def insert(cfg, part, cid):
    c = get_component(cid)
    cfg = copy.deepcopy(cfg)
    spec = cfg['parts'].setdefault(part, dict(material='zinc'))
    feats = spec.setdefault('features', [])
    taken = {f.get('name') for f in feats}
    ren = {}
    for f in c['features']:
        n = f.get('name') or f['type']
        new, k = n, 2
        while new in taken:
            new, k = f'{n} {k}', k + 1
        ren[n] = new
        taken.add(new)
    for f in c['features']:
        f['name'] = ren.get(f.get('name') or f['type'])
        for r in REFS:
            if f.get(r) in ren:
                f[r] = ren[f[r]]
        feats.append(f)
    var = cfg.setdefault('variables', {})
    added = {k: v for k, v in c['variables'].items() if k not in var}
    var.update(added)
    return cfg, dict(part=part, inserted=[f['name'] for f in c['features']], variables_added=added)
