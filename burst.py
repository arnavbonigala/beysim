import json, math, re
from functools import lru_cache
from pathlib import Path

RAW = Path(__file__).parent / 'catalog' / 'raw'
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


def driver_spec(p, name):
    d = ((p or {}).get('desc') or '').lower()
    n = norm(name)
    shape = 'semi_flat'
    for pat, s in (('wide ball', 'wide_ball'), ('large ball', 'wide_ball'), ('wide flat', 'wide_flat'), ('large flat', 'wide_flat'), ('semi-flat', 'semi_flat'),
                   ('semi flat', 'semi_flat'), ('needle', 'sharp'), ('sharp', 'sharp'), ('spike', 'sharp'), ('ball', 'ball'), ('orb', 'ball'), ('flat', 'flat')):
        if pat in d:
            shape = s
            break
    rubber = 'rubber' in d
    metal = n.startswith('metal') or 'metal tip' in d or 'metal ball' in d
    spec = dict(template='tip', params=dict(shape=shape, height=13.0, body_r=7.5), material='rubber' if rubber else 'steel' if metal else 'pom')
    if shape in ('flat', 'wide_flat'):
        spec['params']['flat_r'] = 3.5 if shape == 'flat' else 5.0
    if 'bearing' in d:
        spec['joint'] = dict(type='bearing')
    elif re.search(r'free[- ]?spin|spins freely|rotates freely|free rotation', d):
        spec['joint'] = dict(type='free_spin')
    return spec


def part_spec(slot, p, name, gen, spin_count):
    m = (p or {}).get('weight_g') or DEFAULT_G.get((p or {}).get('kind'), DEFAULT_G.get(KIND[slot][0], 3.0))
    d = ((p or {}).get('desc') or '').lower()
    R = LAYER_R[gen]
    if slot == 'driver':
        s = driver_spec(p, name)
    elif slot == 'disc':
        r = 15.0 if m < 12 else 17.0 if m < 20 else 18.5
        s = dict(template='disc', params=dict(r_in=4.0, r_out=r, height=4.5), material='zinc')
    elif slot in ('frame', 'gravity_ring'):
        s = dict(template='ring', params=dict(r_in=15.0, r_out=20.5, height=2.0, wings=count(d, 0), wing_len=2.0, wing_w=5.0), material='abs', offset=[0, 0, 1.0])
    elif slot == 'armor_tip':
        s = dict(template='disc', params=dict(r_in=6.0, r_out=12.0, height=2.0), material='abs')
    elif slot in ('layer', 'ring', 'blade'):
        metal = slot == 'blade' or 'metal' in d
        s = dict(template='ring', params=dict(r_in=7.0, r_out=R - 3.0, height=8.0 if slot == 'layer' else 5.0, wings=count(d, spin_count), wing_len=3.0, wing_w=7.0),
                 material='zinc' if metal and slot == 'blade' else 'abs')
        if 'rubber' in d:
            s['material'] = 'rubber'
    elif slot == 'chassis':
        s = dict(template='disc', params=dict(r_in=6.0, r_out=R - 6.0, height=4.0), material='zinc' if m > 10 else 'abs')
    elif slot == 'armor':
        s = dict(template='disc', params=dict(r_in=6.0, r_out=17.0, height=3.0), material='zinc' if m > 6 else 'abs')
    elif slot == 'weight':
        s = dict(template='disc', params=dict(r_in=8.0, r_out=14.0, height=1.5), material='zinc', offset=[0, 0, 1.0])
    else:
        s = dict(template='disc', params=dict(r_in=0.0, r_out=9.0, height=4.0), material='abs')
    s['mass'] = round(float(m), 3)
    return s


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
    dn = (drv or {}).get('name', '')
    if dn.endswith("'") or dn.endswith('′'):
        torque *= 1.6
    ld = ((lay or {}).get('desc') or '').lower()
    if re.search(r'(high|strong|great|excellent|good) burst resistance', ld):
        torque *= 1.3
    if re.search(r'(low|weak|poor|bad) burst resistance', ld):
        torque *= .7
    return dict(clicks=CLICKS[gen], click_deg=CLICK_DEG, torque=round(torque, 1), layer=layer_names)


def bey_cfg(name):
    R = raw()
    n = (name or '').lower()
    b = next((x for x in R['beys'] if bey_id(x) == n), None) or next((x for x in R['beys'] if x['name'].lower() == n or (x.get('aka') or '').lower() == n), None)
    if not b:
        raise KeyError(f'no Burst catalog bey "{name}"')
    gen, maker = b['generation'], b['maker']
    nc = default_contacts(b.get('type'))
    parts, found, notes, missing = {}, {}, [NOTE], []
    for key, val in b['parts'].items():
        slot = SLOT.get(key)
        if not slot or slot in parts:
            continue
        p = find(slot, val, maker)
        if not p:
            missing.append(f'{key} {val}')
        found[slot] = p
        parts[slot] = part_spec(slot, p, val, gen, nc)
        parts[slot]['label'] = val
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
    layer = [p for p in parts if p not in BASE_UNIT]
    spin = b.get('spin') or (found.get('layer') or {}).get('spin') or 'right'
    cfg = dict(name=b['name'], system='burst', generation=gen, spin='left' if spin == 'left' else 'right', rules='burst',
               launch=dict(style={'attack': 'attack', 'defense': 'defense'}.get(b.get('type'), 'stamina')), stack=order, parts=parts,
               burst=burst_lock(gen, found, layer),
               source={k: v for k, v in dict(site='Beyblade wiki', url=b.get('source'), title=b['name'], code=b.get('code'), series=b.get('series')).items() if v},
               notes=notes)
    if spin == 'dual':
        cfg['notes'].append('Dual spin: launch it either way with the spin setting.')
    return cfg


def parts_catalog():
    out = []
    for p in raw()['parts']:
        slot = next((s for s, ks in KIND.items() if p['kind'] in ks), None)
        if not slot:
            continue
        spec = part_spec(slot, p, p['name'], p['generation'], default_contacts(p.get('type')))
        spec['label'] = p['name']
        out.append(dict(kind=slot, system='burst', generation=p['generation'], maker=p['maker'], name=p['name'] + (' (Hasbro)' if p['maker'] == 'Hasbro' else ''),
                        weight=p.get('weight_g'), type=p.get('type'), spin=p.get('spin'), wbo=p.get('wbo'), source=p.get('source'), parts={slot: spec},
                        gimmick=(spec.get('joint') or {}).get('type', 'none'), notes=[], modes={}))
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
