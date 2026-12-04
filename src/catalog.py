import json, math, re
from functools import lru_cache
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / 'catalog' / 'raw'
NOTE = 'Shape is approximated from the part type; mass is the published weight.'


@lru_cache(None)
def raw():
    d = {k: json.loads((RAW / f'{k}.json').read_text(encoding='utf-8')) for k in ('tips', 'tracks', 'wheels', 'clear_wheels', 'beys', 'face_bolts')}
    norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower().replace('²', '2'))
    d['tip_ix'] = {norm(t['code']): t for t in d['tips']}
    d['track_ix'] = {norm(t['code']): t for t in d['tracks']}
    wix = {}
    for w in d['wheels']:
        key = norm(w['name']) + ('hasbro' if w.get('release') == 'Hasbro' else '')
        wix.setdefault(key, w)
        for alias in re.split(r';', w.get('aka') or ''):
            a = re.sub(r'\(.*?\)', '', alias).strip()
            if a and not a.endswith(' I'):
                wix.setdefault(norm(a) + ('hasbro' if w.get('release') == 'Hasbro' else ''), w)
    d['wheel_ix'] = wix
    d['ring_ix'] = {norm(c['name']): c for c in d['clear_wheels']}
    d['norm'] = norm
    return d


TIP_SHAPE = {'sharp': 'sharp', 'ball': 'ball', 'wide_ball': 'wide_ball', 'semi_flat': 'semi_flat', 'flat': 'flat', 'wide_flat': 'wide_flat',
             'hole_flat': 'flat', 'spike': 'ball', 'other': 'semi_flat'}


def tip_parts(code):
    R = raw()
    t = R['tip_ix'].get(R['norm'](code))
    if not t:
        return dict(tip=dict(template='tip', params=dict(shape='semi_flat'), material='abs', mass=.7)), {}, [f'Tip "{code}" is not in the catalog; using a semi-flat tip.']
    shape = TIP_SHAPE.get(t['shape'], 'semi_flat')
    params = dict(shape=shape)
    if t['shape'] == 'spike':
        params['contact_r'] = 1.6
    if t.get('contact_diameter_mm') and shape in ('flat', 'wide_flat'):
        params['flat_r'] = round(t['contact_diameter_mm'] / 2, 2)
        params['body_r'] = max(3.5, params['flat_r'] + .6)
    mat = {'rubber': 'rubber', 'metal': 'steel', 'pom': 'pom'}.get(t['material'], 'abs')
    if t['gimmick'] == 'rubber':
        mat = 'rubber'
    if t['gimmick'] == 'metal':
        mat = 'steel'
    m = t.get('weight_g') or .7
    tip = dict(template='tip', params=params, material=mat, mass=m)
    parts, modes, notes = dict(tip=tip), {}, []
    g, code_n = t['gimmick'], R['norm'](t['code'])
    if code_n in ('bd', 'es'):
        tip['joint'] = dict(type='bearing' if code_n == 'bd' else 'free_spin')
    if code_n in ('ewd', 'eds'):
        tip.update(params=dict(shape='wide_ball' if code_n == 'ewd' else 'ball', height=6), mass=round(m * .7, 3))
        parts['tip_point'] = dict(template='tip', params=dict(shape='sharp', height=3, body_r=1.2, cone_h=1.5), material='steel' if code_n == 'ewd' else 'pom', mass=round(m * .3, 3),
                                  role='tip', attach='tip', offset=[0, 0, -.8], joint=dict(type='bearing' if code_n == 'ewd' else 'free_spin'))
        notes.append(f'{t["code"]}: the sharp center point spins freely inside the fixed outer body.')
    if code_n == 'as':
        tip['mass'] = round(m * .6, 3)
        parts['tip_ring'] = dict(template='disc', params=dict(r_in=2.6, r_out=5.5, height=1.5), material='abs', mass=round(m * .4, 3), attach='tip', offset=[0, 0, .9],
                                 joint=dict(type='free_spin'))
        notes.append('Around Sharp: a free-spinning ring around the fixed sharp touches the floor when the bey tilts.')
    if g == 'dual_tip':
        tip['mass'] = round(m * .6, 3)
        parts['tip_rim'] = dict(template='disc', params=dict(r_in=3.2, r_out=6.0, height=1.2), material=mat, mass=round(m * .4, 3), attach='tip', offset=[0, 0, 1.6])
    if code_n == 'q':
        tip['params'] = dict(shape='wide_flat')
        tip['offset'] = [1.2, 0, 0]
        notes.append('Quake is modeled as a wide flat set 1.2 mm off center so it hops.')
    if code_n == 'fd':
        tip.update(params=dict(shape='flat', flat_r=2.8), material='rubber', mass=round(m * .6, 3))
        parts['tip_sf'] = dict(template='tip', params=dict(shape='semi_flat', height=4, body_r=2.4), material='abs', mass=round(m * .4, 3), role='tip',
                               attach='tip', offset=[0, 0, .6], joint=dict(type='slide', axis=[0, 0, 1], throw=-1.2), action='toggle', trigger=dict(while_above_rpm=3500))
        notes.append('Final Drive: the semi-flat tip is pushed out while spin is above 3500 rpm, then the rubber flat takes over.')
    if code_n == 'fs':
        tip.update(params=dict(shape='flat', flat_r=3.0), mass=round(m * .6, 3))
        parts['tip_spike'] = dict(template='tip', params=dict(shape='sharp', height=4, body_r=2.0), material='abs', mass=round(m * .4, 3), role='tip',
                                  attach='tip', offset=[0, 0, .8], joint=dict(type='slide', axis=[0, 0, 1], throw=-1.4), action='toggle', trigger=dict(below_rpm=3500))
        notes.append('Final Survive: runs on the hole flat, then the spike drops out once spin falls below 3500 rpm.')
    if code_n == 'xd':
        tip.update(params=dict(shape='flat', flat_r=2.95), mass=round(m * .6, 3))
        parts['tip_spike'] = dict(template='tip', params=dict(shape='sharp', height=4, body_r=2.0), material='abs', mass=round(m * .4, 3), role='tip',
                                  attach='tip', offset=[0, 0, .8], joint=dict(type='slide', axis=[0, 0, 1], throw=-1.4), action='toggle', trigger=dict(on_hit=60, cooldown=1.0))
        notes.append('X Drive: switches between extreme flat and spike when a hard hit clicks the Diablo frame (modeled as a trigger on hits over 60 N).')
    if code_n == 'dd':
        modes.update({'tip flat': dict(tip=dict(params=dict(shape='flat'))), 'tip wide ball': dict(tip=dict(params=dict(shape='wide_ball'))), 'tip sharp': dict(tip=dict(params=dict(shape='sharp')))})
    if code_n == 'hfs':
        tip['params'] = dict(shape='flat', flat_r=2.5)
        modes.update({'tip hole flat': dict(tip=dict(params=dict(shape='flat', flat_r=2.5))), 'tip spike': dict(tip=dict(params=dict(shape='sharp')))})
    if g in ('height_change', 'shock_absorb', 'other') and code_n not in ('q',):
        notes.append(f'{t["code"]}: {t["gimmick_detail"]}')
    return parts, modes, notes


def track_parts(code):
    R = raw()
    t = R['track_ix'].get(R['norm'](code))
    if not t:
        return dict(track=dict(template='track', params=dict(height=10.5), material='abs', mass=1.2)), {}, [f'Track "{code}" is not in the catalog; using 105.']
    h, m, g = t['height_mm'], t.get('weight_g') or 1.5, t['gimmick']
    wing_r = (t.get('wing_diameter_mm') or 0) / 2 or (16.0 if t.get('has_wing') else 0)
    track = dict(template='track', params=dict(height=h), material='abs', mass=m)
    parts, modes, notes = dict(track=track), {}, []
    code_n = R['norm'](t['code'])
    wz = max(1.0, h - 6.0)
    if g == 'fixed_wings' or (t.get('has_wing') and g in ('none', 'other')):
        track['params'].update(wing_r=wing_r or 16, wing_h=1.5, wing_z=wz)
    if g in ('free_spin_wings', 'rubber'):
        track['mass'] = round(m * .6, 3)
        wing = dict(template='ring', params=dict(r_in=4.3, r_out=wing_r * .7 or 11, height=1.6, wings=t.get('wing_count') or 3, wing_len=max(2, wing_r * .3), wing_w=5),
                    material='rubber' if g == 'rubber' else 'abs', mass=round(m * .4, 3), attach='track', offset=[0, 0, wz])
        if g == 'free_spin_wings' and code_n != 'c145':
            wing['joint'] = dict(type='free_spin')
        parts['track_wings'] = wing
        if code_n == 'c145':
            parts.pop('track_wings')
            for k in range(3):
                a = 2 * math.pi * k / 3
                parts[f'claw_{k + 1}'] = dict(template='blades', params=dict(count=1, r=5.0, length=6.0, width=3.5, height=1.6, shape='wedge', phase=math.degrees(a)),
                                              material='abs', mass=round(m * .4 / 3, 3), attach='track', offset=[0, 0, wz],
                                              joint=dict(type='slide', axis=[round(math.cos(a), 4), round(math.sin(a), 4), 0], throw=4.0), action='toggle', trigger=dict(while_above_rpm=1500))
            notes.append('Claw 145: three claws swing out while spinning and fold back as spin drops.')
    if g == 'height_change_manual':
        heights = [12.0, 14.5] if code_n == 'ch120' else [17.0, 19.5, 22.0]
        modes.update({f'track {x:g} mm': dict(track=dict(params=dict(height=x))) for x in heights})
        track['params']['height'] = heights[0]
    if g == 'free_spin_track':
        track['joint'] = dict(type='free_spin')
    if g == 'metal':
        track['mass'] = round(m * .5, 3)
        for k in range(2):
            a = math.pi * k
            parts[f'ball_{k + 1}'] = dict(template='blades', params=dict(count=1, r=3.0, length=2.5, width=2.5, height=2.5, shape='round', phase=math.degrees(a)),
                                          material='steel', mass=round(m * .25, 3), attach='track', offset=[0, 0, wz],
                                          joint=dict(type='slide', axis=[round(math.cos(a), 4), round(math.sin(a), 4), 0], throw=3.0), action='toggle', trigger=dict(while_above_rpm=1000))
        notes.append('Gravity Ball 145: two metal balls slide outward while spinning.')
    if code_n == 'e230':
        track['mass'] = round(m * .6, 3)
        parts['track_disk'] = dict(template='disc', params=dict(r_in=4.3, r_out=14, height=1.5), material='abs', mass=round(m * .4, 3), attach='track', offset=[0, 0, 8],
                                   joint=dict(type='slide', axis=[0, 0, 1], range=[-6, 10], damping=1e-3))
    if code_n == 'sp230':
        track['params'].update(wing_r=14, wing_h=1.5, wing_z=2.0)
    if code_n in ('sa165', 'bd145', 'm145', 'uw145', 'sw145'):
        modes.update({f'track attack': {}, f'track defense': {}}) if code_n in ('uw145', 'sw145', 'sa165') else None
    if code_n == 'm145':
        modes.update({'tip position 1': dict(tip=dict(offset=[0.8, 0, 0])), 'tip position 2': dict(tip=dict(offset=[1.6, 0, 0]))})
    if g == 'other' or (g not in ('none', 'fixed_wings') and not notes):
        notes.append(f'{t["code"]}: {t["gimmick_detail"]}')
    if code_n in ('d62', 'g58', 'u61', 'v61'):
        notes.append('Destroyer Dome tracks need the dome stadium, which beysim does not model; they run as plain tracks.')
    return parts, modes, notes


SHAPE = {'smash': 'smash', 'upper': 'upper', 'smooth': 'smooth', 'bumps': 'bumps', 'mixed': 'bumps'}


def find_wheel(name):
    R = raw()
    n = R['norm'](name)
    if n.endswith('hasbro'):
        return R['wheel_ix'].get(n) or R['wheel_ix'].get(n[:-6])
    return R['wheel_ix'].get(n)


def wheel_parts(name):
    R = raw()
    w = find_wheel(name)
    notes, modes = [], {}
    if not w:
        ring = R['ring_ix'].get(R['norm'](name))
        if ring and ring.get('assembly_weight_g'):
            return dict(wheel=dict(template='wheel', params=dict(style='bumps', blades=3, blade_len=2.5), material='zinc', mass=round(ring['assembly_weight_g'] - 3.0, 2)),
                        ring=dict(template='ring', params=dict(wings=3), material='pc', mass=3.0)), {}, [f'{name} is a 2008 Metal System wheel: the published weight covers the metal and clear wheel together.'], True
        return dict(wheel=dict(template='wheel', params=dict(style='bumps'), material='zinc', mass=32)), {}, [f'Wheel "{name}" is not in the catalog; using a 32 g balance wheel.'], False
    shape = SHAPE.get(w.get('shape'), 'bumps')
    blades = w.get('blades') or (3 if shape in ('smash', 'upper') else 6 if shape == 'bumps' else 0)
    r_out = (w['diameter_mm'] / 2 - 2.5) if w.get('diameter_mm') else 19.0
    g = w['gimmick']
    parts = {}
    sub = [p for p in w.get('parts', []) if p['part'] != 'whole']
    if w['system'] == '4d' or len(sub) >= 2:
        total = w.get('weight_g') or sum(p['weight_g'] or 0 for p in sub) or 42
        known = {p['part']: p['weight_g'] for p in sub}
        core_m = known.get('metal core') or known.get('pc core') or round(total * .45, 2)
        frame_m = known.get('metal frame') or round(total - core_m - (known.get('pc frame') or 0) - (known.get('rubber frame') or 0), 2)
        parts['wheel_core'] = dict(template='wheel', params=dict(style='smooth', r_in=6, r_out=14.5, height=7, lip=3, web=4), material='pc' if 'pc core' in known else 'zinc', mass=core_m)
        parts['wheel_frame'] = dict(template='wheel', params=dict(style=shape, r_in=14.5, r_out=r_out, height=5, lip=r_out - 14.5, web=5, blades=blades, blade_len=2.5),
                                    material='zinc', mass=frame_m, attach='wheel_core', offset=[0, 0, 1])
        if known.get('pc frame'):
            parts['wheel_pc_frame'] = dict(template='ring', params=dict(r_in=10, r_out=16, height=2), material='pc', mass=known['pc frame'], attach='wheel_core', offset=[0, 0, 5.5])
        if known.get('rubber frame'):
            parts['wheel_rubber'] = dict(template='ring', params=dict(r_in=16, r_out=r_out + 1.5, height=2), material='rubber', mass=known['rubber frame'], attach='wheel_core', offset=[0, 0, 6])
        frame = 'wheel_frame'
    else:
        parts['wheel'] = dict(template='wheel', params=dict(style=shape, r_out=r_out, blades=blades, blade_len=2.5), material='zinc', mass=w.get('weight_g') or 32)
        frame = 'wheel'
    nm = R['norm'](w['name'])
    if g == 'mode_change_manual':
        other = 'smooth' if shape in ('smash', 'upper') else 'smash'
        modes.update({'wheel attack': {frame: dict(params=dict(style=shape if shape in ('smash', 'upper') else 'smash'))}, 'wheel defense': {frame: dict(params=dict(style='smooth' if other == 'smooth' else 'bumps'))}})
    if g in ('free_spin_frame', 'free_spin_part'):
        j = dict(type='hinge', axis=[0, 0, 1], damping=3e-6, range=[-60, 60]) if nm == 'kreis' else dict(type='free_spin')
        frame = 'wheel_pc_frame' if g == 'free_spin_part' and 'wheel_pc_frame' in parts else frame
        parts[frame]['joint'] = j
        if nm == 'kreis':
            parts[frame]['action'] = 'lock'
            modes['wheel attack (locked)'] = {frame: dict(joint=dict(type='hinge', axis=[0, 0, 1]), action=False)}
        else:
            modes['wheel attack (frame locked)'] = {frame: dict(joint=False)}
    if g == 'weight_shift_manual':
        modes.update({'wheel stamina': {frame: dict(offset=[0, 0, 1])}, 'wheel attack (unbalanced)': {frame: dict(offset=[1.2, 0, 1])}})
    if g == 'rubber_contact':
        modes.update({'wheel defense (rubber up)': {}, 'wheel balance (metal up)': {'wheel_rubber': dict(offset=[0, 0, -1])}})
    if nm == 'variares':
        for k in range(3):
            a = 2 * math.pi * k / 3 + math.pi / 3
            parts[f'wheel_spring_{k + 1}'] = dict(template='blades', params=dict(count=1, r=r_out - 1, length=3, width=6, height=3, shape='round', phase=math.degrees(a)),
                                                  material='pc', mass=.4, attach=frame, offset=[0, 0, 1], joint=dict(type='slide', axis=[round(math.cos(a), 4), round(math.sin(a), 4), 0], throw=-2.5),
                                                  action='toggle', trigger=dict(while_above_rpm=4000))
        notes.append('Variares: spring-loaded protrusions pull in at high spin to expose metal, then push back out as spin drops.')
    if nm == 'jade':
        for k in range(4):
            a = math.pi / 2 * k
            parts[f'wheel_ball_{k + 1}'] = dict(template='blades', params=dict(count=1, r=12, length=2.5, width=2.5, height=2.5, shape='round', phase=math.degrees(a)),
                                                material='steel', mass=.5, attach=frame, offset=[0, 0, 1.5], joint=dict(type='slide', axis=[round(math.cos(a), 4), round(math.sin(a), 4), 0], throw=3.0),
                                                action='toggle', trigger=dict(while_above_rpm=3000))
        parts[frame]['mass'] = round(parts[frame]['mass'] - 2.0, 2)
        modes['wheel defense (balls locked)'] = {f'wheel_ball_{k + 1}': dict(action=False, joint=False, trigger=False) for k in range(4)}
        notes.append('Jade: four metal balls fly out at high spin and come back as spin drops.')
    if g in ('other', 'free_spin_part', 'mode_change_manual', 'free_spin_frame', 'weight_shift_manual', 'rubber_contact') and w.get('gimmick_detail'):
        notes.append(f'{w["name"]} wheel: {w["gimmick_detail"]}')
    return parts, modes, notes, False


def ring_part(name):
    R = raw()
    c = R['ring_ix'].get(R['norm'](name))
    if not c or not c.get('weight_g'):
        return dict(template='ring', params=dict(wings=0), material='pc', mass=3.0)
    metal = c['weight_g'] > 10
    return dict(template='ring', params=dict(wings=c.get('wings') or 0), material='steel' if metal else 'pc', mass=c['weight_g'])


FACE_SPECIAL = {'Pegasis 85RF': 5.3, 'Basalt Horogium 130RS': 5.3, 'Burn Cancer 90WD': 4.7, 'Nightmare Rex UW145EWD': 1.2, 'Sol Blaze V145AS': 4.5}


def list_beys(q=''):
    q = (q or '').lower()
    return [dict(id=bey_id(b), name=b['name'], code=b.get('code'), series=b.get('series'), type=b.get('type'), spin=b.get('spin'), aka=b.get('aka'),
                 wheel=b.get('wheel'), track=b.get('track'), tip=b.get('tip'))
            for b in raw()['beys'] if not q or q in json.dumps(b).lower()]


def bey_id(b):
    return re.sub(r'[^a-z0-9]+', '-', (b['name'] + ' ' + (b.get('code') or '')).lower()).strip('-')


def bey_cfg(name):
    R = raw()
    n = name.lower()
    b = next((x for x in R['beys'] if bey_id(x) == n), None) or next((x for x in R['beys'] if x['name'].lower() == n or (x.get('aka') or '').lower() == n), None)
    if not b:
        raise KeyError(f'no catalog bey "{name}"')
    notes = [NOTE]
    tip = b.get('tip') or 'D'
    if tip == 'Prototype Nemesis':
        tip_p, tip_modes, n1 = tip_parts('D')
        n1.append('Prototype Nemesis has a one-piece bottom; modeled as a 145 track on a defense tip.')
        b = dict(b, track='145')
    else:
        tip_p, tip_modes, n1 = tip_parts(tip)
    track_p, track_modes, n2 = track_parts(b['track']) if b.get('track') else ({}, {}, [])
    wheel_p, wheel_modes, n3, has_ring = wheel_parts(b.get('wheel') or '')
    notes += n1 + n2 + n3
    parts = {}
    parts.update(tip_p)
    parts.update(track_p)
    parts.update(wheel_p)
    if b.get('clear_wheel') and not has_ring:
        parts['ring'] = ring_part(b['clear_wheel'])
    parts['face'] = dict(template='face', material='steel' if b['name'] in FACE_SPECIAL and FACE_SPECIAL[b['name']] > 2 else 'abs', mass=FACE_SPECIAL.get(b['name'], 1.0))
    order = [p for p in ('tip', 'track', 'wheel_core', 'wheel', 'ring', 'face') if p in parts]
    spin = b.get('spin') or 'right'
    modes = {**tip_modes, **track_modes, **wheel_modes}
    if spin == 'dual':
        notes.append('Dual spin: launch it either way with the spin setting.')
    cfg = dict(name=b['name'], spin='left' if spin == 'left' else 'right', rules='metal',
               launch=dict(style={'attack': 'attack', 'defense': 'defense'}.get(b.get('type'), 'stamina')),
               stack=order, parts=parts,
               source={k: v for k, v in dict(site='Beyblade wiki', url=b.get('source'), title=b['name'], code=b.get('code'), series=b.get('series')).items() if v},
               notes=notes)
    if modes:
        cfg['modes'] = {k: {pn: {a: v for a, v in spec.items()} for pn, spec in m.items()} for k, m in modes.items() if m}
    return cfg


def parts_catalog():
    R = raw()
    out = []
    for t in R['tips']:
        p, m, n = tip_parts(t['code'])
        out.append(dict(kind='tip', name=f'{t["code"]} ({t["name"]})', weight=t.get('weight_g'), gimmick=t['gimmick'], parts=p, modes=m, notes=n))
    for t in R['tracks']:
        p, m, n = track_parts(t['code'])
        out.append(dict(kind='track', name=t['code'], weight=t.get('weight_g'), gimmick=t['gimmick'], parts=p, modes=m, notes=n))
    for w in R['wheels']:
        p, m, n, _ = wheel_parts(w['name'] + (' (Hasbro)' if w.get('release') == 'Hasbro' else ''))
        out.append(dict(kind='wheel', name=w['name'] + (' (Hasbro)' if w.get('release') == 'Hasbro' else ''), weight=w.get('weight_g'), gimmick=w['gimmick'], parts=p, modes=m, notes=n))
    for c in R['clear_wheels']:
        if c.get('weight_g'):
            out.append(dict(kind='ring', name=c['name'], weight=c['weight_g'], gimmick='none', parts=dict(ring=ring_part(c['name'])), modes={}, notes=[]))
    return out
