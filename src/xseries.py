import json, math, re
from functools import lru_cache
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / 'catalog' / 'raw'
NOTE = 'Beyblade X bey. Shape is approximated from the part type; mass is the published weight.'
LINES = ['Basic Line', 'Unique Line', 'Custom Line', 'X-Over Project']
BLADE_R = 23.0
GEAR_R = 6.5
CLICKS, CLICK_DEG, TORQUE = 3, 12.0, 140.0
SLOT = {'BladeX': 'blade', 'RatchetBlade': 'blade', 'MetalBlade': 'metal_blade', 'OverBlade': 'over_blade', 'MainBlade': 'main_blade', 'AssistBlade': 'assist_blade',
        'LockChip': 'lock_chip', 'Ratchet': 'ratchet', 'Bit': 'bit'}
KIND = {'blade': ('Blade',), 'metal_blade': ('Metal Blade',), 'over_blade': ('Over Blade',), 'main_blade': ('Main Blade',), 'assist_blade': ('Assist Blade',),
        'lock_chip': ('Lock Chip',), 'ratchet': ('Ratchet',), 'bit': ('Bit',)}
ORDER = ['bit', 'ratchet', 'assist_blade', 'over_blade', 'metal_blade', 'main_blade', 'blade', 'lock_chip']
BASE_UNIT = {'bit', 'ratchet'}
DEFAULT_G = {'Blade': 33.0, 'Metal Blade': 30.0, 'Over Blade': 4.0, 'Main Blade': 30.0, 'Assist Blade': 5.0, 'Lock Chip': 1.7, 'Ratchet': 6.5, 'Bit': 2.2}
WORDS = {'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'dual': 2, 'twin': 2, 'single': 1, 'one': 1}
BITS = (('wide ball', 'wide_ball'), ('gear ball', 'ball'), ('low flat', 'flat'), ('gear flat', 'flat'), ('wide flat', 'wide_flat'), ('free flat', 'flat'), ('flat', 'flat'),
        ('accel', 'flat'), ('rush', 'flat'), ('hexa', 'wide_flat'), ('unite', 'semi_flat'), ('level', 'semi_flat'), ('glide', 'semi_flat'), ('orb', 'ball'),
        ('ball', 'ball'), ('needle', 'sharp'), ('spike', 'sharp'), ('point', 'semi_flat'), ('taper', 'semi_flat'), ('cyclone', 'flat'), ('disk ball', 'wide_ball'),
        ('elevate', 'semi_flat'), ('jolt', 'sharp'), ('quake', 'flat'), ('dot', 'flat'), ('kick', 'flat'), ('vortex', 'flat'))

norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
layer_parts = lambda parts: [k for k in parts if k not in BASE_UNIT and not k.startswith(('bit_', 'ratchet_'))]


@lru_cache(None)
def raw():
    parts = json.loads((RAW / 'x_parts.json').read_text(encoding='utf-8'))
    beys = json.loads((RAW / 'x_beys.json').read_text(encoding='utf-8'))
    ix = {}
    for p in parts:
        for n in [p['name']] + re.split(r'<br>|,|;|/', p.get('aka') or ''):
            k = norm(re.sub(r'\(.*?\)|japanese:.*', '', n, flags=re.I))
            if k:
                ix.setdefault((p['kind'], k, p['maker']), p)
                ix.setdefault((p['kind'], k, None), p)
    return dict(parts=parts, beys=beys, ix=ix)


def find(slot, name, maker=None):
    R = raw()
    base = re.sub(r'\(.*?\)', '', name or '').strip()
    for t in (base, base.split()[0] if base.split() else '', base.replace(' ', '')):
        n = norm(t)
        for kind in KIND[slot]:
            for k in ((kind, n, maker), (kind, n, None)):
                if n and k in R['ix']:
                    return R['ix'][k]
    return None


def lead(p):
    d = (p or {}).get('desc') or ''
    if 'will be placed here' in d:
        return ''
    ss = [x for x in re.split(r'(?<=[.!?])\s+', d) if x]
    s = next((x for x in ss[:4] if re.search(r'\bfeatures?\b|\bis an?\b', x)), ss[0] if ss else '')
    return re.sub(r'^(like|unlike|similar to|akin to|as with|compared to)\b[^,]*,\s*', '', s, flags=re.I).lower()


def count(text, default):
    m = re.search(r'\b(two|three|four|five|six|seven|eight|dual|twin|single|one|\d)[- ](?:sided|winged|wings?|blades?|bladed|contact points?|protrusions?|prongs?|claws?|spikes?|points?)', text)
    if m:
        v = m.group(1)
        return int(v) if v.isdigit() else WORDS[v]
    return default


def blade_traits(p, default, seen=()):
    L = lead(p)
    if not L or 'identical to' in L:
        d = ((p or {}).get('desc') or '').lower()
        m = re.search(r'identical to (?:those of |that of )?([a-z0-9\' .-]+?)(?:\s*\(|,|\.|\s+and\b)', d)
        src = m and find('blade', m.group(1).strip())
        if src and src is not p and src['name'] not in seen:
            return dict(blade_traits(src, default, seen + ((p or {}).get('name'),)), like=src['name'])
        return dict(contacts=default)
    t = dict(contacts=count(L, default))
    if re.search(r'upward|upper|slant', L):
        t['upper'] = True
    if re.search(r'round shape|circular', L):
        t['round'] = True
    return t


def ratchet_code(name):
    m = re.match(r'\s*(\d+)-(\d+)', name or '')
    return (int(m.group(1)), int(m.group(2)) / 10) if m else (3, 6.0)


def bit_traits(p, name):
    L, n = lead(p), (name or '').lower()
    shape = next((v for k, v in BITS if k in L), None) or next((v for k, v in BITS if k in n), 'semi_flat')
    t = dict(tip=shape)
    if 'rubber' in L or n in ('rush', 'jolt', 'quake'):
        t['rubber'] = True
    if re.search(r'free[- ](spinning|rotating)', L) or n.startswith('free'):
        t['tip_free'] = True
    if n.startswith('low') or 'lower' in L:
        t['height'] = -1.5
    if n.startswith('high') or 'taller' in L:
        t['height'] = 1.5
    return t


def part_parts(slot, p, name, spin_count):
    m = (p or {}).get('weight_g') or DEFAULT_G.get((p or {}).get('kind'), DEFAULT_G.get(KIND[slot][0], 3.0))
    L, extra, notes, t = lead(p), {}, [], {}
    if slot == 'bit':
        t = bit_traits(p, name)
        shape = t['tip']
        s = dict(template='tip', params=dict(shape=shape, height=9.0 + t.get('height', 0.0), body_r=5.0), material='rubber' if t.get('rubber') else 'pom')
        if shape in ('flat', 'wide_flat'):
            s['params']['flat_r'] = 3.0 if shape == 'flat' else 4.5
        if t.get('tip_free'):
            s['joint'] = dict(type='free_spin')
        extra['bit_gear'] = dict(template='ring', params=dict(r_in=4.0, r_out=GEAR_R, height=1.6, wings=12, wing_len=.6, wing_w=1.2), material='pom', mass=round(m * .25, 3),
                                 attach='bit', offset=[0, 0, 2.5])
        m = round(m * .75, 3)
    elif slot == 'ratchet':
        n, h = ratchet_code(name)
        s = dict(template='ring', params=dict(r_in=4.5, r_out=14.0, height=h, wings=n, wing_len=3.0, wing_w=5.0), material='abs')
        t = dict(protrusions=n, height_mm=h)
    elif slot in ('blade', 'main_blade', 'metal_blade'):
        t = blade_traits(p, spin_count)
        ro = BLADE_R - 3.0
        s = dict(template='revolve', params=dict(profile=' '.join(f'{x:g},{y:g}' for x, y in [(6, 0), (ro - 2, 0), (ro, 1.5), (ro, 5.5), (ro - 3, 8), (10, 8.5), (8, 10), (6, 10)])), material='zinc')
        shape = 'round' if t.get('round') else 'wedge' if (p or {}).get('type') == 'attack' or t.get('upper') else 'box'
        extra[f'{slot}_contacts'] = dict(template='blades', params=dict(count=t['contacts'], r=ro - 1.5, length=4.0, width=8.0, height=5.0, shape=shape, slope=25.0 if t.get('upper') else 0.0),
                                         material='zinc', mass=round(m * .25, 3), attach=slot, offset=[0, 0, 1.0])
        m = round(m * .75, 3)
    elif slot in ('assist_blade', 'over_blade'):
        s = dict(template='ring', params=dict(r_in=12.0, r_out=BLADE_R - 1.0, height=3.0, wings=count(L, 0), wing_len=2.0, wing_w=6.0), material='abs')
    else:
        s = dict(template='disc', params=dict(r_in=0.0, r_out=7.5, height=3.0), material='abs')
    s['mass'] = round(float(m), 3)
    return {slot: s, **extra}, t, notes


TRANS = dict(when='xdash', value=0)


def part_modes(slot, p, parts):
    import burst
    name = (p or {}).get('name') or ''
    if slot == 'bit' and name.startswith('Trans ') and parts.get('bit', {}).get('template') == 'tip':
        h = parts['bit']['params']['height']
        return burst._default_first({'bit high': {'bit': dict(params=dict(height=h + .5))}, 'bit low': {'bit': dict(params=dict(height=h - .5))}}, parts)
    tip = slot if slot == 'bit' and parts.get(slot, {}).get('template') == 'tip' else None
    con = f'{slot}_contacts' if f'{slot}_contacts' in parts else None
    return burst._default_first(burst._read_modes_raw(slot, (p or {}).get('desc') or '', tip, con, parts), parts)


def part_triggers(slot, p):
    if slot == 'bit' and ((p or {}).get('name') or '').startswith('Trans '):
        return [dict(TRANS, mode='bit low', **{'from': 'default'}, once=False), dict(TRANS, mode='bit high', **{'from': 'bit low'}, once=False),
                dict(TRANS, mode='bit low', **{'from': 'bit high'}, once=False)]
    return []


def default_contacts(t):
    return {'attack': 3, 'defense': 6, 'stamina': 2, 'balance': 4}.get(t or '', 3)


def bey_id(b):
    return re.sub(r'[^a-z0-9]+', '-', ('x ' + b['name']).lower()).strip('-')


def list_beys(q=''):
    q = (q or '').lower()
    return [dict(id=bey_id(b), name=b['name'], code=b.get('code'), series=b.get('series'), generation=b['line'], maker=b['maker'], type=b.get('type'), spin=b.get('spin'),
                 aka=b.get('aka'), parts=b['parts'], system='x')
            for b in raw()['beys'] if not q or q in json.dumps(b).lower()]


def bey_cfg(name):
    R = raw()
    n = (name or '').lower()
    b = next((x for x in R['beys'] if bey_id(x) == n), None) or next((x for x in R['beys'] if x['name'].lower() == n or (x.get('aka') or '').lower() == n), None)
    if not b:
        raise KeyError(f'no Beyblade X catalog bey "{name}"')
    nc = default_contacts(b.get('type'))
    parts, notes, missing, modes, triggers = {}, [NOTE], [], {}, []
    for key, val in b['parts'].items():
        slot = SLOT.get(key)
        if not slot or slot in parts:
            continue
        p = find(slot, val, b['maker'])
        if not p:
            missing.append(f'{key} {val}')
        ps, _, nn = part_parts(slot, p, val, nc)
        modes.update(part_modes(slot, p, ps))
        triggers += part_triggers(slot, p)
        parts.update(ps)
        parts[slot]['label'] = val
        notes += nn
    if not {'blade', 'main_blade', 'metal_blade'} & set(parts):
        nm = re.split(r'\s+(?=[A-Z]?\d+-\d+)', b['name'])[0]
        p = find('blade', nm, b['maker'])
        ps, _, _ = part_parts('blade', p, nm, nc)
        parts.update(ps)
        parts['blade']['label'] = p['name'] if p else nm
        if not p:
            missing.append(f'Blade {nm}')
    if 'bit' not in parts:
        parts.update(part_parts('bit', None, '', nc)[0])
    if 'ratchet' not in parts and 'RatchetBlade' not in b['parts']:
        parts.update(part_parts('ratchet', None, '3-60', nc)[0])
    if missing:
        notes.append('Not in the catalog, default shape and weight used: ' + ', '.join(missing))
    if 'RatchetBlade' in b['parts']:
        notes.append('Unique Line blade with an integrated ratchet: the ratchet mass is part of the blade.')
    order = [p for p in ORDER if p in parts and 'attach' not in parts[p]]
    spin = b.get('spin') or 'right'
    cfg = dict(name=b['name'], system='x', generation=b['line'], spin='left' if spin == 'left' else 'right', rules='x',
                launch=dict(style={'attack': 'attack', 'defense': 'defense'}.get(b.get('type'), 'stamina')), stack=order, parts=parts,
                burst=dict(clicks=CLICKS, click_deg=CLICK_DEG, torque=TORQUE, layer=layer_parts(parts)), xdash=dict(gear_r=GEAR_R, grip=.6, eff=.4),
                source={k: v for k, v in dict(site='Beyblade wiki', url=b.get('source'), title=b['name'], code=b.get('code'), series=b.get('series')).items() if v},
                notes=notes)
    if modes:
        cfg['modes'] = modes
    if triggers:
        cfg['triggers'] = triggers
    return cfg


def parts_catalog():
    out = []
    for p in raw()['parts']:
        slot = next((s for s, ks in KIND.items() if p['kind'] in ks), None)
        if not slot:
            continue
        ps, tr, nn = part_parts(slot, p, p['name'], default_contacts(p.get('type')))
        ps[slot]['label'] = p['name']
        out.append(dict(kind=slot, system='x', generation=p['line'], maker=p['maker'], name=p['name'] + (' (Hasbro)' if p['maker'] == 'Hasbro' else ''),
                        weight=p.get('weight_g'), type=p.get('type'), spin=p.get('spin'), source=p.get('source'), parts=ps,
                        gimmick=', '.join(f'{k} {v}' if not isinstance(v, bool) else k for k, v in tr.items()) or 'none', traits=tr, notes=nn, modes=part_modes(slot, p, ps), triggers=part_triggers(slot, p)))
    return out


CURRENT = {}
BANK = dict(speed=1.0, aim=75)
WALL_K, WALL_C = 2000.0, 15.0


def banked(b):
    import engine as E
    cfg = b.get('cfg') or E.read_cfg(b['folder'])
    la = b.get('launch') or {}
    return cfg.get('system') == 'x' and (cfg.get('launch') or {}).get('style') == 'attack' and la.get('style') in (None, 'attack') and 'speed' not in la


def simulate(job):
    import burst, engine as E
    CURRENT.clear()
    CURRENT.update(E.stadium_env(job.get('stadium')))
    job = dict(job, beys=[dict(b, launch=dict(BANK, **(b.get('launch') or {}))) if banked(b) else b for b in job['beys']])
    return relabel(burst.simulate(job), CURRENT)


class Dash:
    def __init__(self, M, info, stadium):
        self.M, self.info = M, info
        rail = (stadium or {}).get('rail')
        self.rail = rail
        self.on, self.h = {}, 0.0
        if not rail:
            return
        for i, I in enumerate(info):
            x = I['b']['cfg'].get('xdash')
            self.on[i] = dict(dash=bool(x), r=float((x or {}).get('gear_r', GEAR_R)) / 1e3, grip=float((x or {}).get('grip', .6)), eff=float((x or {}).get('eff', .4)),
                              last=None, n=0, t=0.0, peak=0.0)

    def pre(self, D, h):
        self.h = h
        if not self.on:
            return
        import numpy as np
        R = self.rail['r'] / 1e3
        gaps = self.rail.get('gaps') or []
        for i, st in self.on.items():
            I = self.info[i]
            b = I['bid']
            if st['last'] is not None:
                D.xfrc_applied[b, :3] -= st['last']
                st['last'] = None
            if not I['alive']:
                continue
            p = D.xpos[b]
            r = math.hypot(p[0], p[1])
            pen = r + st['r'] - R
            ang = math.degrees(math.atan2(p[1], p[0])) % 360
            if pen < -1.5e-3 or r > R + .02 or any(abs((ang - g[0] + 180) % 360 - 180) < g[1] / 2 for g in gaps):
                continue
            rh = np.array([p[0] / r, p[1] / r, 0.0])
            th = np.array([-rh[1], rh[0], 0.0])
            v = D.qvel[I['v']:I['v'] + 3]
            m = I['s']['M'] / 1e3
            vr = float(v @ rh)
            f = -(WALL_K * max(pen, 0.0) + WALL_C * max(vr, 0.0)) * rh
            if st['dash']:
                wz = float((D.xmat[b].reshape(3, 3) @ D.qvel[I['v'] + 3:I['v'] + 6])[2])
                slip = -wz * st['r'] * st['eff'] - float(v @ th)
                F = max(-1.0, min(1.0, slip / .5)) * st['grip'] * m * 9.81 * 10.0
                f = f + F * th
                D.xfrc_applied[b, 3:] += np.array([0.0, 0.0, F * st['r']])
                st['t'] += h
                st['n'] += 1
                st['peak'] = max(st['peak'], float(np.hypot(v[0], v[1])))
            D.xfrc_applied[b, :3] += f
            st['last'] = f

    def started(self, gap=.1):
        out = set()
        for i, st in self.on.items():
            if st['last'] is not None and st['dash']:
                if st.get('off', gap) >= gap:
                    out.add(i)
                st['off'] = 0.0
            else:
                st['off'] = st.get('off', gap) + self.h
        return out

    def result(self):
        return [dict(bey=i, rail_s=round(st['t'], 3), peak_speed=round(st['peak'], 3)) for i, st in self.on.items() if st['dash']]


def exit_zone(stadium, x, y):
    zones = (stadium or {}).get('zones') or []
    ang = math.degrees(math.atan2(y, x)) % 360
    for z in zones:
        if abs((ang - z['angle'] + 180) % 360 - 180) <= z['width'] / 2:
            return z['kind']
    return 'over'


def relabel(out, stadium):
    zones = (stadium or {}).get('zones')
    if not zones:
        return out
    ser = out.get('series') or {}
    for e in out.get('eliminations') or []:
        if e['how'] != 'ring-out' or not ser.get('t'):
            continue
        k = min(range(len(ser['t'])), key=lambda j: abs(ser['t'][j] - e['t']))
        e['how'] = 'xtreme' if exit_zone(stadium, ser['x'][e['bey']][k], ser['y'][e['bey']][k]) == 'xtreme' else 'ring-out'
    el = out.get('eliminations') or []
    if out.get('winner') is not None and el and el[-1]['how'] == 'xtreme':
        out['finish'] = 'xtreme'
    return out
