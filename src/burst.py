import copy, json, math, re
from functools import lru_cache
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / 'catalog' / 'raw'
NOTE = 'Burst system bey. Shape is approximated from the part type; mass is the published weight.'
GENS = ['Burst', 'Dual Layer', 'God', 'Cho-Z', 'GT', 'Superking', 'DB', 'BU', 'Pro Series']
LAYER_R = {'Burst': 23.5, 'Dual Layer': 24.5, 'God': 25.0, 'Cho-Z': 26.0, 'GT': 25.5, 'Superking': 26.5, 'DB': 26.5, 'BU': 26.5, 'Pro Series': 26.0}
CLICKS = {'Burst': 2, 'Dual Layer': 2, 'God': 3, 'Cho-Z': 3, 'GT': 3, 'Superking': 3, 'DB': 4, 'BU': 4, 'Pro Series': 3}
CLICK_DEG = 12.0
TORQUE = 100.0
DEFAULT_G = {'Driver': 6.0, 'Layer': 12.0, 'Disc': 20.0, 'Frame': 1.5, 'Ring': 10.0, 'Chassis': 12.0, 'Weight': 3.0, 'Base': 10.0, 'DB Core': 3.0, 'Blade': 14.0,
             'BU Blade': 14.0, 'QS Blade': 12.0, 'Armor': 4.0, 'Armor Tip': 3.0, 'Gravity Ring': 4.0, 'Evolution Gear': 2.0}
SLOT = {'Layer': 'layer', 'Base': 'layer', 'Disc': 'disc', 'Frame': 'frame', 'Driver': 'driver', 'DiscDriver': 'driver', 'Ring': 'ring', 'Chassis': 'chassis',
        'GTChip': 'chip', 'GatinkoChip': 'chip', 'SuperkingChip': 'chip', 'DriveChip': 'chip', 'StormChip': 'chip', 'StrikeChip': 'chip', 'LayerWeight': 'weight',
        'DBCore': 'chip', 'Blade': 'blade', 'BUBlade': 'blade', 'QSBlade': 'blade', 'Armor': 'armor', 'GravityRing': 'gravity_ring', 'ArmorTip': 'armor_tip'}
KIND = {'layer': ('Layer', 'Base'), 'disc': ('Disc',), 'frame': ('Frame',), 'driver': ('Driver',), 'ring': ('Ring',), 'chassis': ('Chassis',),
        'chip': ('GT Chip', 'Gatinko Chip', 'Superking Chip', 'Drive Chip', 'Storm Chip', 'Strike Chip', 'DB Core'), 'weight': ('Weight',),
        'blade': ('Blade', 'BU Blade', 'QS Blade'), 'armor': ('Armor',), 'gravity_ring': ('Gravity Ring',), 'armor_tip': ('Armor Tip',)}
ORDER = ['driver', 'disc', 'frame', 'armor_tip', 'armor', 'gravity_ring', 'chassis', 'blade', 'layer', 'ring', 'weight', 'chip']
BASE_UNIT = {'driver', 'disc', 'frame', 'armor_tip'}
layer_parts = lambda parts: [k for k in parts if k not in BASE_UNIT and not k.startswith('driver_')]
WORDS = {'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'eight': 8, 'dual': 2, 'twin': 2, 'triple': 3, 'single': 1, 'one': 1}

norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())


@lru_cache(None)
def raw():
    parts = json.loads((RAW / 'burst_parts.json').read_text(encoding='utf-8'))
    beys = json.loads((RAW / 'burst_beys.json').read_text(encoding='utf-8'))
    ix = {}
    for p in parts:
        for n in [p['name']] + re.split(r'<br>|,|;|/', p.get('aka') or ''):
            k = (p['kind'], norm(re.sub(r'\(.*?\)', '', n)))
            if k[1]:
                ix.setdefault(k + (p['maker'],), p)
                ix.setdefault(k + (None,), p)
    return dict(parts=parts, beys=beys, ix=ix)


def find(slot, name, maker=None):
    R = raw()
    base = re.sub(r'\(.*?\)', '', name or '').strip()
    words = base.split()
    tries = [base, re.sub(r'\s+\d+$', '', base), ' '.join(words[1:]), ' '.join(words[:-1]), ' '.join(words[1:-1]), base.replace('Cho-Z ', '')]
    for t in tries:
        n = norm(t)
        if not n:
            continue
        for kind in KIND[slot]:
            for k in ((kind, n, maker), (kind, n, None)):
                if k in R['ix']:
                    return R['ix'][k]
    return None


def count(text, default):
    m = re.search(r'\b(two|three|four|five|six|eight|dual|twin|triple|single|one|\d)[- ](?:winged|wings?|blades?|bladed|contact points?|protrusions?|prongs?|claws?|spikes?|wing)', text)
    if m:
        v = m.group(1)
        return int(v) if v.isdigit() else WORDS[v]
    return default


SHAPES = (('wide ball', 'wide_ball'), ('large ball', 'wide_ball'), ('wide flat', 'wide_flat'), ('large flat', 'wide_flat'), ('semi-flat', 'semi_flat'),
          ('semi flat', 'semi_flat'), ('needle', 'sharp'), ('sharp', 'sharp'), ('spike', 'sharp'), ('cone', 'sharp'), ('ball', 'ball'), ('orb', 'ball'), ('flat', 'flat'))


def prof(pts):
    return ' '.join(f'{x:g},{y:g}' for x, y in pts)


def main_text(p):
    d = (p or {}).get('desc') or ''
    ss = [x for x in re.split(r'(?<=[.!?])\s+', d) if x]
    lead = next((x for x in ss[:4] if re.search(r'\bfeatures?\b', x)), None) or next((x for x in ss[:4] if re.search(r'\b(is an?|consists|has)\b', x)), ss[0] if ss else '')
    lead = re.sub(r'^(like|unlike|similar to|akin to|as with|compared to)\b[^,]*,\s*', '', lead, flags=re.I)
    lead = re.split(r',? (akin to|similar to|like its|unlike|compared to|based on)\b', lead)[0]
    return lead.lower(), d.lower()


def traits(slot, p, name):
    lead, d = main_text(p)
    t = {}
    if slot == 'driver':
        t['tip'] = next((v for k, v in SHAPES if k in lead), None) or next((v for k, v in SHAPES if k in d), 'semi_flat')
        t['rubber'] = 'rubber' in lead
        t['metal'] = norm(name).startswith('metal') or bool(re.search(r'metal (tip|ball|sharp|flat|shaft)', lead))
        t['tip_free'] = bool(re.search(r'free[- ](rotating|spinning)(,? [a-z()-]+){0,4} (tip|cone)\b|tip (that )?(spins|rotates) freely', lead))
        t['ring_free'] = bool(re.search(r'free[- ](rotating|spinning) (ring|wheel)', d))
        t['bearing'] = 'bearing' in lead
        t['height'] = 2.0 if re.search(r'\b(taller|higher) than|\btall height|sits (high|taller)', d) else -2.0 if re.search(r'\b(lower|shorter) than (the )?standard|\blow height|sits (low|lower)', d) else 0.0
        t['spring_tip'] = 'spring-loaded' in d
        t['dash'] = name.rstrip().endswith("'") or 'stronger spring' in d
        t['modes'] = bool(re.search(r'\bmodes?\b', d) and re.search(r'switch|manually|altered|changed', d))
    if slot in ('layer', 'ring', 'blade', 'chip'):
        t['teeth'] = 'tall' if re.search(r'(tall|long|high|large) teeth', d) else 'short' if re.search(r'(short|low|small|weak|worn) teeth', d) else None
        t['burst_res'] = 'high' if re.search(r'(high|strong|great|excellent|good) burst resistance', d) else 'low' if re.search(r'(low|weak|poor|bad) burst resistance', d) else None
        t['centrifugal'] = bool(re.search(r'centrifugal', d) and re.search(r'extend|outward|retract', d))
        t['metal'] = 'metal' in lead
        t['rubber'] = 'rubber' in lead
        t['contacts'] = count(lead, None) or count(d, None)
    return {k: v for k, v in t.items() if v not in (None, False)}


def driver_parts(p, name, m):
    t = traits('driver', p, name)
    shape = t.get('tip', 'semi_flat')
    spec = dict(template='tip', params=dict(shape=shape, height=13.0 + t.get('height', 0.0), body_r=7.5), material='rubber' if t.get('rubber') else 'steel' if t.get('metal') else 'pom')
    if shape in ('flat', 'wide_flat'):
        spec['params']['flat_r'] = 3.5 if shape == 'flat' else 5.0
    if t.get('bearing'):
        spec['joint'] = dict(type='bearing')
    elif t.get('tip_free'):
        spec['joint'] = dict(type='free_spin')
    parts, notes = dict(driver=spec), []
    if t.get('ring_free'):
        spec['mass'] = round(m * .7, 3)
        parts['driver_ring'] = dict(template='disc', params=dict(r_in=3.4, r_out=7.0, height=1.5), material='abs', mass=round(m * .3, 3), attach='driver', offset=[0, 0, 1.2],
                                    joint=dict(type='free_spin'))
        notes.append(f'{name}: free-spinning ring around the tip.')
    if t.get('modes'):
        notes.append(f'{name}: manual modes on the real part. Modes the wiki describes physically are in the bey\'s Modes list; the default is the first.')
    return parts, t, notes


def part_parts(slot, p, name, gen, spin_count):
    m = (p or {}).get('weight_g') or DEFAULT_G.get((p or {}).get('kind'), DEFAULT_G.get(KIND[slot][0], 3.0))
    R = LAYER_R[gen]
    t, notes, extra = traits(slot, p, name), [], {}
    if slot == 'driver':
        parts, t, notes = driver_parts(p, name, m)
        s = parts.pop('driver')
        extra = parts
        m = s.get('mass', m)
        top = s['params']['height'] - 2.0
        extra['driver_top'] = dict(template='revolve', params=dict(profile=prof([(4, 0), (10.5, 0), (10.5, 1.5), (9.5, 2.2), (4, 2.2)])), material=s['material'] if s['material'] != 'rubber' else 'pom',
                                   mass=round(m * .2, 3), attach='driver', offset=[0, 0, top])
        m = round(m * .8, 3)
    elif slot == 'disc':
        r = 15.0 if m < 12 else 17.0 if m < 20 else 18.5
        s = dict(template='revolve', params=dict(profile=prof([(4, 0), (r - 1, 0), (r, 1), (r, 3.5), (r - 1.5, 4.5), (7, 4.8), (4, 4.5)])), material='zinc')
    elif slot in ('frame', 'gravity_ring'):
        s = dict(template='ring', params=dict(r_in=15.0, r_out=20.5, height=2.0, wings=count(main_text(p)[0], 0), wing_len=2.0, wing_w=5.0), material='abs', offset=[0, 0, 1.0])
    elif slot == 'armor_tip':
        s = dict(template='disc', params=dict(r_in=6.0, r_out=12.0, height=2.0), material='abs')
    elif slot in ('layer', 'ring', 'blade'):
        h = 7.0 if slot == 'layer' else 5.0
        ro = R - 4.0
        mat = 'zinc' if slot == 'blade' or t.get('metal') and slot != 'layer' else 'rubber' if t.get('rubber') else 'abs'
        hub = [(11, h), (9, h + 2.0), (5, h + 2.0)] if slot == 'layer' else [(5, h)]
        s = dict(template='revolve', params=dict(profile=prof([(5, 0), (ro - 2, 0), (ro, 1.5), (ro, h - 2.5), (ro - 3, h)] + hub)), material=mat)
        n = t.get('contacts') or spin_count
        att = (p or {}).get('type') == 'attack' or spin_count == 3
        extra[f'{slot}_contacts'] = dict(template='blades', params=dict(count=n, r=ro - 1.5, length=4.5, width=8.0 if att else 10.0, height=h - 2.0,
                                                                         shape='wedge' if att else 'round' if spin_count == 4 else 'box'),
                                         material=mat, mass=round(m * .25, 3), attach=slot, offset=[0, 0, 1.0])
        m = round(m * .75, 3)
        if t.get('centrifugal'):
            m0 = m
            m = round(m0 * .8, 3)
            for k in range(2):
                a = math.pi * k
                extra[f'{slot}_arm_{k + 1}'] = dict(template='blades', params=dict(count=1, r=R - 7.0, length=4.0, width=5.0, height=3.0, shape='round', phase=math.degrees(a)),
                                                    material='abs', mass=round(m0 * .1, 3), attach=slot, offset=[0, 0, 2.0],
                                                    joint=dict(type='slide', axis=[round(math.cos(a), 4), round(math.sin(a), 4), 0], throw=2.0), action='toggle', trigger=dict(while_above_rpm=3000))
            notes.append(f'{name}: parts extend outward while spin is above 3000 rpm and retract below it.')
    elif slot == 'chassis':
        s = dict(template='disc', params=dict(r_in=6.0, r_out=R - 6.0, height=4.0), material='zinc' if m > 10 else 'abs')
    elif slot == 'armor':
        s = dict(template='disc', params=dict(r_in=6.0, r_out=17.0, height=3.0), material='zinc' if m > 6 else 'abs')
    elif slot == 'weight':
        s = dict(template='disc', params=dict(r_in=8.0, r_out=14.0, height=1.5), material='zinc', offset=[0, 0, 1.0])
    else:
        s = dict(template='disc', params=dict(r_in=0.0, r_out=9.0, height=4.0), material='abs')
    s['mass'] = round(float(m), 3)
    return {slot: s, **extra}, t, notes


def part_spec(slot, p, name, gen, spin_count):
    return part_parts(slot, p, name, gen, spin_count)[0][slot]


def default_contacts(t):
    return {'attack': 3, 'defense': 4, 'stamina': 2, 'balance': 2}.get(t or '', 3)


def bey_id(b):
    return re.sub(r'[^a-z0-9]+', '-', ('burst ' + b['name']).lower()).strip('-')


def list_beys(q=''):
    q = (q or '').lower()
    return [dict(id=bey_id(b), name=b['name'], code=b.get('code'), series=b.get('series'), generation=b['generation'], maker=b['maker'], type=b.get('type'), spin=b.get('spin'),
                 aka=b.get('aka'), parts=b['parts'], system='burst')
            for b in raw()['beys'] if not q or q in json.dumps(b).lower()]


def burst_lock(gen, parts_found, layer_names):
    drv = parts_found.get('driver')
    lay = parts_found.get('layer') or parts_found.get('ring') or parts_found.get('blade')
    torque = TORQUE
    dt = traits('driver', drv, (drv or {}).get('name', '')) if drv else {}
    lt = traits('layer', lay, (lay or {}).get('name', '')) if lay else {}
    ct = traits('chip', parts_found.get('chip'), '') if parts_found.get('chip') else {}
    if dt.get('dash'):
        torque *= 1.6
    for t in (lt, ct):
        torque *= {'high': 1.3, 'low': .7}.get(t.get('burst_res'), 1.0) * {'tall': 1.25, 'short': .75}.get(t.get('teeth'), 1.0)
    return dict(clicks=CLICKS[gen], click_deg=CLICK_DEG, torque=round(torque, 1), layer=layer_names)


def bey_cfg(name):
    R = raw()
    n = (name or '').lower()
    b = next((x for x in R['beys'] if bey_id(x) == n), None) or next((x for x in R['beys'] if x['name'].lower() == n or (x.get('aka') or '').lower() == n), None)
    if not b:
        raise KeyError(f'no Burst catalog bey "{name}"')
    gen, maker = b['generation'], b['maker']
    nc = default_contacts(b.get('type'))
    parts, found, notes, missing, modes, triggers = {}, {}, [NOTE], [], {}, []
    for key, val in b['parts'].items():
        slot = SLOT.get(key)
        if not slot or slot in parts:
            continue
        p = find(slot, val, maker)
        if not p:
            missing.append(f'{key} {val}')
        found[slot] = p
        ps, _, nn = part_parts(slot, p, val, gen, nc)
        parts.update(ps)
        parts[slot]['label'] = val
        notes += nn
        modes.update(part_modes(slot, p, ps))
        triggers += part_triggers(slot, p)
    if 'driver' not in parts:
        parts['driver'] = part_spec('driver', None, '', gen, nc)
    if 'layer' not in parts and not {'ring', 'blade'} & set(parts):
        parts['layer'] = part_spec('layer', None, '', gen, nc)
    for k in ('frame', 'weight', 'gravity_ring'):
        if k in parts:
            parts[k]['attach'] = 'disc' if k in ('frame', 'gravity_ring') and 'disc' in parts else ('layer' if 'layer' in parts else 'driver')
    if missing:
        notes.append('Not in the catalog, default shape and weight used: ' + ', '.join(missing))
    order = [p for p in ORDER if p in parts and 'attach' not in parts[p]]
    layer = layer_parts(parts)
    spin = b.get('spin') or (found.get('layer') or {}).get('spin') or 'right'
    cfg = dict(name=b['name'], system='burst', generation=gen, spin='left' if spin == 'left' else 'right', rules='burst',
               launch=dict(style={'attack': 'attack', 'defense': 'defense'}.get(b.get('type'), 'stamina')), stack=order, parts=parts,
               burst=burst_lock(gen, found, layer),
               source={k: v for k, v in dict(site='Beyblade wiki', url=b.get('source'), title=b['name'], code=b.get('code'), series=b.get('series')).items() if v},
               notes=notes)
    if modes:
        cfg['modes'] = modes
    if triggers:
        cfg['triggers'] = triggers
    if spin == 'dual':
        cfg['notes'].append('Dual spin: launch it either way with the spin setting.')
    return cfg


MODE_RE = re.compile(r'["\u201c]([A-Z][\w\'-]*(?: [A-Z][\w\'-]*)*?) Mode["\u201d]')
TIP_WORDS = (('hole flat', 'flat'), ('wide flat', 'wide_flat'), ('wide ball', 'wide_ball'), ('semi-flat', 'semi_flat'), ('flat', 'flat'), ('ball', 'ball'),
             ('sharp', 'sharp'), ('spike', 'sharp'), ('needle', 'sharp'), ('point', 'semi_flat'))


def mode_clause(d, m, names=()):
    stop = re.compile(r'\b(?:' + '|'.join(re.escape(n) for n in names if n != m) + r') Mode\b') if len(names) > 1 else None
    parts = []
    x = re.search(rf'(?:In|in) (?:the |its |default )*["\u201c]?{re.escape(m)} Mode["\u201d]?,? ([^.]*)', d)
    if x:
        parts.append(x.group(1))
    i = d.find(f'{m} Mode')
    parts.append(d[i + len(m) + 6:][:220])
    out = []
    for c in parts:
        k = stop.search(c) if stop else None
        out.append(c[:k.start()] if k else c)
    return ' | '.join(out).lower()


def read_modes(slot, d, tip_part, contact_part):
    names = list(dict.fromkeys(m.group(1) for m in MODE_RE.finditer(d or '')))
    if len(names) < 2:
        return {}
    out = {}
    for m in names:
        c, nm = mode_clause(d, m, names), m.lower()
        ov = {}
        if tip_part:
            shape = next((v for k, v in TIP_WORDS if k in c), None)
            if shape:
                ov.setdefault(tip_part, {}).setdefault('params', {})['shape'] = shape
            h = -1.0 if nm == 'low' or re.search(r'\blower\b', c) else 1.0 if nm == 'high' or re.search(r'\bhigher|taller\b', c) else 0.0
            if h:
                ov.setdefault(tip_part, {}).setdefault('params', {})['height_delta'] = h
            if 'rubber' in c:
                ov.setdefault(tip_part, {})['material'] = 'rubber'
        if contact_part:
            prm = {}
            if re.search(r'upward|upper', c) or re.search(r'\bupper\b', nm):
                prm['slope'] = 25.0
            elif re.search(r'downward|down force', c) or nm.startswith('down'):
                prm['slope'] = -25.0
            if re.search(r'round|circular|smooth', c) or nm in ('defense', 'stamina', 'counter'):
                prm['shape'] = 'round'
            elif nm in ('attack', 'smash') or re.search(r'aggressive|sharp', c):
                prm['shape'] = 'wedge'
            n = re.search(r'\b(two|three|four|five|six|seven|eight|ten|twelve|\d+) (?:blades|contact points|wings)', c)
            if n:
                prm['count'] = int(n.group(1)) if n.group(1).isdigit() else dict(two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, ten=10, twelve=12)[n.group(1)]
            if prm:
                ov[contact_part] = dict(params=prm)
        if ov:
            out[f'{slot} {nm}'] = ov
    if len(out) < 2 or len({json.dumps(v, sort_keys=True) for v in out.values()}) < 2:
        return {}
    return out


WIKI_MODES = {
    'Gatling': (dict(**{'slashing hit': {'_contacts': dict(params=dict(shape='round'))}, 'consecutive hit': {'_contacts': dict(params=dict(shape='wedge'))}}),
                dict(when='impact_above', value=25.0, to='consecutive hit')),
    'Lift': (dict(attack={'': dict(params=dict(wings=3, wing_len=2.5))}, defense={'': dict(params=dict(wings=0))}), None),
    'Turn': (dict(defense={'': dict(params=dict(wings=0))}, attack={'': dict(params=dict(wings=3, wing_len=2.5))}), None),
    'Tempest': (dict(bound={'_contacts': dict(params=dict(length=2.0))}, awakened={'_contacts': dict(params=dict(length=6.0))}), None),
    'Union': (dict(power={'_contacts': dict(params=dict(length=6.5))}, speed={'_contacts': dict(params=dict(length=3.0))}), None),
}


def part_triggers(slot, p):
    w = WIKI_MODES.get((p or {}).get('name'))
    if not w or not w[1]:
        return []
    t = dict(w[1])
    return [dict(when=t['when'], value=t['value'], mode=f"{slot} {t['to']}", once=True)]


def part_modes(slot, p, parts):
    w = WIKI_MODES.get((p or {}).get('name'))
    if w:
        modes = {f'{slot} {m}': {(slot + k if k else slot): copy.deepcopy(v) for k, v in ov.items() if (slot + k if k else slot) in parts} for m, ov in w[0].items()}
        modes = {k: v for k, v in modes.items() if v}
        return _default_first(modes, parts) if len(modes) > 1 else {}
    return _default_first(_read_part_modes(slot, p, parts), parts)


def _default_first(modes, parts):
    if modes:
        for part, ov in next(iter(modes.values())).items():
            for k, v in ov.items():
                if k == 'params':
                    parts[part].setdefault('params', {}).update(v)
                else:
                    parts[part][k] = v
    return modes


def _read_part_modes(slot, p, parts):
    tip = slot if slot in ('driver', 'bit') and parts.get(slot, {}).get('template') == 'tip' else None
    con = f'{slot}_contacts' if f'{slot}_contacts' in parts else None
    return _read_modes_raw(slot, (p or {}).get('desc') or '', tip, con, parts)


def _read_modes_raw(slot, desc, tip, con, parts):
    modes = read_modes(slot, desc, tip, con)
    for mv in modes.values():
        for part, ov in mv.items():
            prm = ov.get('params', {})
            if 'height_delta' in prm:
                prm['height'] = round(parts[part]['params'].get('height', 13.0) + prm.pop('height_delta'), 2)
    return modes


def parts_catalog():
    out = []
    for p in raw()['parts']:
        slot = next((s for s, ks in KIND.items() if p['kind'] in ks), None)
        if not slot:
            continue
        ps, tr, nn = part_parts(slot, p, p['name'], p['generation'], default_contacts(p.get('type')))
        spec = ps[slot]
        spec['label'] = p['name']
        out.append(dict(kind=slot, system='burst', generation=p['generation'], maker=p['maker'], name=p['name'] + (' (Hasbro)' if p['maker'] == 'Hasbro' else ''),
                        weight=p.get('weight_g'), type=p.get('type'), spin=p.get('spin'), wbo=p.get('wbo'), source=p.get('source'), parts=ps,
                        gimmick=', '.join(k.replace('_', ' ') for k, v in tr.items() if v is True) or 'none', traits=tr, notes=nn, modes=part_modes(slot, p, ps), triggers=part_triggers(slot, p)))
    return out


class Lock:
    def __init__(self, M, info):
        import mujoco
        self.mj, self.M, self.info = mujoco, M, info
        self.state = {}
        for i, I in enumerate(info):
            cfg = I['b']['cfg'].get('burst')
            if not cfg or cfg.get('off'):
                continue
            layer = set(cfg.get('layer') or [])
            tag = I['tag'] + '_'
            geoms = {g for g in range(M.ngeom) if (M.geom(g).name or '').startswith(tag) and M.geom(g).name[len(tag):].rsplit('_', 1)[0].split('~')[0] in layer}
            if not geoms:
                continue
            il = ib = 0.0
            for p in I['b']['parts']:
                m = p['mesh']
                r2 = float((m.vertices[:, :2] ** 2).sum(1).mean()) if len(m.vertices) else 0.0
                iz = p['m'] * r2 * .6 * 1e-9
                if p['name'] in layer:
                    il += iz
                else:
                    ib += iz
            self.state[i] = dict(geoms=geoms, il=max(il, 1e-9), ib=max(ib, 1e-9), tq=float(cfg.get('torque', TORQUE)) * 1e-3,
                                 phi=math.radians(float(cfg.get('click_deg', CLICK_DEG))), n=int(cfg.get('clicks', 3)), th=0.0, w=0.0, clicks=0, peak=0.0, t=None, log=[])

    def step(self, D, t, h, roots):
        if not self.state:
            return
        import numpy as np
        M, mj = self.M, self.mj
        tau = dict.fromkeys(self.state, 0.0)
        f6 = np.zeros(6)
        for c in range(D.ncon):
            con = D.contact[c]
            for g, o, sgn in ((con.geom1, con.geom2, -1.0), (con.geom2, con.geom1, 1.0)):
                ra, rb = M.body_rootid[M.geom_bodyid[g]], M.body_rootid[M.geom_bodyid[o]]
                i = roots.get(ra)
                if i not in self.state or ra == rb or rb not in roots or g not in self.state[i]['geoms']:
                    continue
                j = roots[rb]
                if j in self.state and self.state[j]['t'] is not None:
                    continue
                mj.mj_contactForce(M, D, c, f6)
                F = sgn * (con.frame.reshape(3, 3).T @ f6[:3])
                I = self.info[i]
                zax = D.xmat[I['bid']].reshape(3, 3)[:, 2]
                mz = float(np.cross(con.pos - D.subtree_com[I['bid']], F) @ zax)
                tau[i] += max(0.0, -mz * (1.0 if D.qvel[I['v'] + 5] >= 0 else -1.0))
        for i, st in self.state.items():
            I = self.info[i]
            if not I['alive'] or st['t'] is not None:
                continue
            tq, il, ib = tau[i], st['il'], st['ib']
            if st['w'] > 0 or tq * ib / (il + ib) > st['tq']:
                st['w'] = max(0.0, st['w'] + (tq / il - st['tq'] * (1 / il + 1 / ib)) * h)
                st['th'] += st['w'] * h
            if st['w'] == 0:
                st['th'] = math.floor(st['th'] / st['phi'] + 1e-9) * st['phi']
            st['peak'] = max(st['peak'], st['th'])
        over = [i for i, st in self.state.items() if self.info[i]['alive'] and st['t'] is None and st['th'] >= st['n'] * st['phi'] - 1e-9]
        first = max(over, key=lambda i: self.state[i]['th'] / (self.state[i]['n'] * self.state[i]['phi']), default=None)
        for i in over:
            if i != first:
                st = self.state[i]
                st['th'], st['w'] = (st['n'] - 1) * st['phi'], 0.0
        for i, st in self.state.items():
            I = self.info[i]
            if not I['alive'] or st['t'] is not None:
                continue
            k = int(st['th'] / st['phi'] + 1e-9)
            if k > st['clicks']:
                st['clicks'] = k
                st['log'].append(dict(t=round(t, 3), click=k))
            if st['clicks'] >= st['n']:
                st['t'] = round(t, 3)
                D.qvel[I['v'] + 3:I['v'] + 6] = 0

    def result(self):
        return [dict(bey=i, clicks=st['clicks'], of=st['n'], burst_t=st['t'], peak_deg=round(math.degrees(st['peak']), 2), torque_nmm=round(st['tq'] * 1e3, 1),
                     click_deg=round(math.degrees(st['phi']), 2), clicks_log=st['log']) for i, st in self.state.items()]


def relabel(out):
    for b in out.get('burst') or []:
        if b['burst_t'] is None:
            continue
        for e in out.get('eliminations', []):
            if e['bey'] == b['bey'] and e['t'] >= b['burst_t'] - .011:
                e.update(how='burst', t=b['burst_t'])
                break
    el = out.get('eliminations') or []
    if out.get('winner') is not None and el and el[-1]['how'] == 'burst':
        out['finish'] = 'burst'
    return out


def simulate(job):
    import engine as E
    return relabel(E.simulate(job))
