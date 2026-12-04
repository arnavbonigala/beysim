import copy, hashlib, itertools, json, math, random, re
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
import catalog as CAT
import burst as BU
import xseries as XS
import engine as E
import library as L
import api

RB = 'WBO Metal Fight Rulebook, docs.google.com/document/d/18nVKBjw8dXsS_bZHwWW_4Q8wAF049DhqPt-DeHb_yr8'
WIKI_STD = 'beyblade.fandom.com/wiki/WBO_Metal_Fight_Format_Ban_List'
WIKI_LTD = 'beyblade.fandom.com/wiki/WBO_Metal_Fight_Limited_Format_Ban_List'
WIKI_4D = 'beyblade.fandom.com/wiki/WBO_Metal_Fight_4D_Format_Ban_List'
ASOF = '2026-12-01'
KINDS = ('wheel', 'ring', 'track', 'tip', 'face') + tuple(k for k in BU.KIND if k != 'ring') + tuple(k for k in XS.KIND if k not in BU.KIND)
SYS = {'burst': BU, 'x': XS}
SYSNAME = {'metal': 'Metal Saga', 'burst': 'Burst', 'x': 'Beyblade X'}
FINISHES = ('over', 'spin', 'separation', 'burst', 'xtreme')
WBO_FORMATS = ('standard', 'gt', 'limited', 'classic')
BATTLES = ('3on3', '1on1', 'p3c1', 'counter')
DUPES = ('parts', 'wheels_bottoms', 'none')
SERIES = ('Metal Fusion', 'Metal Masters', 'Metal Fury')
SYSTEMS = ('Metal System', 'Hybrid Wheel System', '4D System')
RELEASES = ('takara', 'hasbro')
ENGINE_FINISH = {'ring-out': 'over', 'spin-out': 'spin', 'toppled': 'spin', 'burst': 'burst', 'xtreme': 'xtreme'}
TIERS = 'SABCD'


def ban(kind, name, reason, source=RB, verified=True, as_of=ASOF, **kw):
    return dict(kind=kind, name=name, reason=reason, source=source, as_of=as_of, verified=verified, **kw)


LIGHT = [ban('wheel', n, 'Light Wheel, banned in every WBO Metal Fight format.') for n in ('Clay', 'Heat', 'Mad', 'Wind')]
DOME = [ban('track', n, 'Dome Spin Track (needs the Destroyer Dome stadium), banned in every WBO Metal Fight format.') for n in ('V61', 'G58', 'D62', 'U61')]
MS = ban('tip', 'MS', 'Metal Sharp (catalog name Metal Spike), banned in all formats since 2022-11-29 for damaging stadiums.', source=f'{RB}; {WIKI_STD}')
RDF = ban('tip', 'RDF', 'Rubber Defense Flat: opposite-spin defense that stops KO attack. Banned in Standard since 2026-03-21; organizers may unban it with the RDF Unban optional rule.', source=f'{RB}; {WIKI_STD}')
WBO_BASE = dict(source=RB, as_of=ASOF, verified=True, points=dict(over=1, spin=1, separation=1), match=dict(to=3, sets=1), battle='3on3', deck_size=3,
                duplicates='parts', stadium='bb10', releases=list(RELEASES), allow_custom=False, time=30,
                launcher=dict(spin_match=True, note='Launchers must match the bey spin direction. Rotations per launch: Light Launcher 4 to 4.5, Light Launcher 2 5.5, BeyLauncher 7 to 7.5.'),
                notes=['Points: Over (knock out) 1, Spin finish 1, Separation 1. A draw is replayed.',
                       'Match types: 3-point (first stage default), 5-point (final stage default), best of three 3-point sets.',
                       '3on3: each blader orders 3 beys in secret and plays them in that order; after the 3rd bey both may reorder in secret.',
                       'Deck: 3 beys and no part used twice, except Faces.',
                       'Recommended stadium: Beystadium Attack Type (BB-10).',
                       'Battles in beysim that reach the time limit count as a spin finish for the bey with more spin left, the closest match to a real battle played to the end.'])

BURST_SRC = 'WBO Beyblade Burst rules, worldbeyblade.org; part legality per format from the Beyblade wiki part pages (BurstStandard, BurstGT, BurstLimited, BurstClassic)'
BURST_BASE = dict(source=BURST_SRC, as_of=ASOF, verified=False, system='burst', points=dict(over=1, spin=1, separation=1, burst=2), match=dict(to=3, sets=1), battle='3on3', deck_size=3,
                  duplicates='parts', stadium='burst_standard', releases=list(RELEASES), allow_custom=False, time=30,
                  launcher=dict(spin_match=True, note='Launchers must match the bey spin direction.'),
                  notes=['Points: Burst finish 2, Over finish 1, Spin finish 1.', 'Deck: 3 beys and no part used twice.',
                         'Part legality comes from each part page on the Beyblade wiki for this format. Check the current WBO rules before a real event.'])

X_SRC = 'WBO Beyblade X rules, worldbeyblade.org; Takara Tomy B4 scoring; stadium from beyblade.fandom.com/wiki/Xtreme_Stadium'
X_BASE = dict(source=X_SRC, as_of=ASOF, verified=False, system='x', points=dict(over=2, spin=1, separation=0, burst=2, xtreme=3), match=dict(to=4, sets=1), battle='3on3', deck_size=3,
              duplicates='parts', stadium='xtreme', releases=list(RELEASES), allow_custom=False, time=30,
              launcher=dict(spin_match=True, note='Launchers must match the bey spin direction.'),
              notes=['Points: Xtreme finish 3, Over finish 2, Burst finish 2, Spin finish 1. First to 4 points.', 'Deck: 3 beys and no part used twice.',
                     'Check the current WBO rules before a real event.'])

BUILTIN = {
    'wbo': dict(WBO_BASE, id='wbo', label='WBO Metal Fight (Standard)', banned_parts=LIGHT + DOME + [MS, RDF]),
    'wbo-limited': dict(WBO_BASE, id='wbo-limited', label='WBO Metal Fight Limited',
                        banned_parts=[ban('wheel', n, '4D/Hyperblades wheel banned in Limited for weight and power.') for n in
                                      ('Beat', 'Big Bang', 'Blitz', 'Death', 'Diablo', 'Duo', 'Fang', 'Flash', 'Fusion', 'Kreis', 'L-Drago Destructor', 'L-Drago Guardian', 'Omega', 'Phantom', 'Scythe', 'Variares', 'Wing')]
                        + [ban('track', n, 'Wide disk track banned in Limited: heavy and keeps low attackers out.') for n in ('BD145', 'SA165', 'E230')] + DOME + [MS, RDF]
                        + [ban('wheel', n, 'Metal wheel banned in Limited for weight and metagame dominance.') for n in ('Basalt', 'Gravity', 'Hell', 'Libra', 'Scythe (Hasbro)')] + LIGHT
                        + [ban('ring', n, 'Perseus (Destroyer) ring rebanned 2026-03-21. The WBO wiki lists it; the rulebook text does not, so confirm with your organizer.', source=WIKI_LTD, verified=False)
                           for n in ('Destroyer', 'Destroyer Attack', 'Destroyer Stamina')],
                        notes=WBO_BASE['notes'] + ['Hasbro hybrid retools of 4D wheels are separate parts and stay legal, except Scythe (Hasbro).',
                                                   'The Hyperblades L-Drago Destructor frame (lighter Metal Fury mold) stays legal; beysim models the 4D frame.']),
    'wbo-4d': dict(WBO_BASE, id='wbo-4d', label='WBO Metal Fight 4D',
                   banned_parts=[ban('wheel', 'Duo', 'Takara Tomy Duo: dominant defense and stamina.', source=f'{RB}; {WIKI_4D}'),
                                 ban('track', 'E230', 'High defense and stamina against same-spin opponents.', source=f'{RB}; {WIKI_4D}')] + LIGHT + DOME + [MS, RDF],
                   banned_combos=[dict(parts=[dict(kind='wheel', name='Diablo'), dict(kind='track', name='BD145')], reason='Diablo cannot be combined with BD145 in 4D format (heavy combined weight).',
                                       source=f'{RB}; {WIKI_4D}', as_of=ASOF, verified=True)]),
    'wbo-2pt-ko': dict(WBO_BASE, id='wbo-2pt-ko', label='WBO Standard + 2 Point Knock Out', points=dict(over=2, spin=1, separation=1), banned_parts=LIGHT + DOME + [MS, RDF],
                       notes=WBO_BASE['notes'] + ['Optional rule "2 Point Knock Out [WBBA OFFICIAL]": a knock out is worth 2 points.']),
    'no-4d': dict(WBO_BASE, id='no-4d', label='No 4D (beysim house format)', source='beysim house format', verified=True, allowed_systems=['Metal System', 'Hybrid Wheel System'],
                  banned_parts=LIGHT + DOME + [MS, RDF], notes=['WBO Standard rules with every 4D System bey and 4D wheel left out.']),
    'takara-only': dict(WBO_BASE, id='takara-only', label='Takara Tomy only (beysim house format)', source='beysim house format', verified=True, releases=['takara'],
                        banned_parts=LIGHT + DOME + [MS, RDF], notes=['WBO Standard rules with Hasbro releases and Hasbro-only parts left out.']),
    'hasbro-only': dict(WBO_BASE, id='hasbro-only', label='Hasbro only (beysim house format)', source='beysim house format', verified=True, releases=['hasbro'], stadium='rip_grind',
                        banned_parts=LIGHT + DOME + [MS, RDF], notes=['WBO Standard rules played only with Hasbro releases on a Hasbro stadium.']),
    'wbo-burst': dict(BURST_BASE, id='wbo-burst', label='WBO Burst Standard', wbo_format='standard'),
    'wbo-burst-gt': dict(BURST_BASE, id='wbo-burst-gt', label='WBO Burst GT', wbo_format='gt'),
    'wbo-burst-limited': dict(BURST_BASE, id='wbo-burst-limited', label='WBO Burst Limited', wbo_format='limited'),
    'wbo-burst-classic': dict(BURST_BASE, id='wbo-burst-classic', label='WBO Burst Classic', wbo_format='classic'),
    'burst-takara-only': dict(BURST_BASE, id='burst-takara-only', label='Burst Takara Tomy only (beysim house format)', source='beysim house format; part legality as WBO Burst Standard',
                              wbo_format='standard', releases=['takara'], notes=BURST_BASE['notes'] + ['WBO Burst Standard rules with Hasbro releases left out.']),
    'burst-hasbro-only': dict(BURST_BASE, id='burst-hasbro-only', label='Burst Hasbro only (beysim house format)', source='beysim house format; part legality as WBO Burst Standard',
                              wbo_format='standard', releases=['hasbro'], notes=BURST_BASE['notes'] + ['WBO Burst Standard rules played only with Hasbro releases.']),
    'wbo-x': dict(X_BASE, id='wbo-x', label='WBO Beyblade X'),
    'open': dict(WBO_BASE, id='open', label='beysim Open: any design', source='beysim house format', verified=True, allow_custom=True, banned_parts=[], duplicates='none', stadium='bb10',
                 notes=['Any stock or custom bey, no bans, no duplicate rule. 3on3, first to 3 points.']),
}


def _home():
    return Path(api.HOME)


def _str(v):
    return isinstance(v, str) and v.strip() != ''


def _int(lo, hi):
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _strs(allowed=None):
    return lambda v: isinstance(v, list) and all(_str(x) and (allowed is None or x in allowed) for x in v)


BAN_KEYS = {'kind', 'name', 'reason', 'source', 'as_of', 'verified', 'note'}


def _ban_ok(b):
    return isinstance(b, dict) and set(b) <= BAN_KEYS and b.get('kind') in KINDS and _str(b.get('name'))


FIELDS = {
    'id': lambda v: isinstance(v, str) and re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,39}', v) is not None,
    'label': _str, 'source': lambda v: isinstance(v, str), 'as_of': lambda v: isinstance(v, str), 'verified': lambda v: isinstance(v, bool), 'notes': _strs(),
    'points': lambda v: isinstance(v, dict) and set(v) <= set(FINISHES) and all(_int(0, 5)(x) for x in v.values()) and any(v.values()),
    'match': lambda v: isinstance(v, dict) and set(v) <= {'to', 'sets'} and _int(1, 15)(v.get('to', 3)) and _int(1, 5)(v.get('sets', 1)),
    'battle': lambda v: v in BATTLES, 'deck_size': _int(1, 5), 'duplicates': lambda v: v in DUPES,
    'banned_parts': lambda v: isinstance(v, list) and all(_ban_ok(b) for b in v),
    'banned_beys': _strs(),
    'banned_combos': lambda v: isinstance(v, list) and all(isinstance(c, dict) and set(c) <= {'parts', 'reason', 'source', 'as_of', 'verified'} and isinstance(c.get('parts'), list)
                                                          and len(c['parts']) >= 2 and all(_ban_ok(b) for b in c['parts']) for c in v),
    'allowed_series': _strs(SERIES), 'allowed_systems': _strs(SYSTEMS), 'releases': _strs(RELEASES),
    'allow_custom': lambda v: isinstance(v, bool),
    'class': lambda v: v in L.RULESETS or (isinstance(v, dict) and set(v) <= {'max_diameter', 'max_mass', 'max_height', 'min_mass'} and all(isinstance(x, (int, float)) and x > 0 for x in v.values())),
    'stadium': lambda v: _str(v) or isinstance(v, dict),
    'launcher': lambda v: isinstance(v, dict) and set(v) <= {'spin_match', 'allowed', 'note'} and isinstance(v.get('spin_match', True), bool) and _strs()(v.get('allowed', [])),
    'time': lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 5 <= v <= 600,
    'system': lambda v: v in SYSNAME, 'wbo_format': lambda v: v in WBO_FORMATS,
}
REQUIRED = ('id', 'label', 'points', 'match', 'battle', 'deck_size', 'duplicates')


def validate(spec):
    if not isinstance(spec, dict):
        raise ValueError('a ruleset must be a JSON object')
    errs = [f'unknown field "{k}"' for k in spec if k not in FIELDS]
    errs += [f'missing field "{k}"' for k in REQUIRED if k not in spec]
    errs += [f'bad value for "{k}": {json.dumps(v)[:80]}' for k, v in spec.items() if k in FIELDS and not FIELDS[k](v)]
    if spec.get('battle') == '1on1' and spec.get('deck_size', 1) != 1:
        errs.append('battle "1on1" needs deck_size 1')
    if errs:
        raise ValueError('Invalid ruleset: ' + '; '.join(errs))
    out = dict(source='custom', as_of='', verified=False, notes=[], banned_parts=[], banned_beys=[], banned_combos=[], releases=list(RELEASES), allow_custom=False, time=30, stadium='bb10', launcher={})
    out.update(copy.deepcopy(spec))
    out['points'] = {f: out['points'].get(f, 0) for f in FINISHES}
    out['match'] = dict(to=out['match'].get('to', 3), sets=out['match'].get('sets', 1))
    return out


def _rdir():
    return _home() / 'rulesets'


def rulesets():
    saved = [json.loads(f.read_text(encoding='utf-8')) for f in sorted(_rdir().glob('*.json'))] if _rdir().exists() else []
    return [dict(id=r['id'], label=r['label'], builtin=r['id'] in BUILTIN, source=r.get('source'), as_of=r.get('as_of'), verified=r.get('verified'),
                 battle=r['battle'], match=r['match'], points=r['points'], deck_size=r['deck_size'], duplicates=r['duplicates'],
                 banned=len(r.get('banned_parts', [])) + len(r.get('banned_beys', [])) + len(r.get('banned_combos', [])), stadium=r.get('stadium'))
            for r in list(BUILTIN.values()) + saved]


def get_ruleset(r=None, **over):
    if isinstance(r, dict):
        R = validate(r)
    else:
        rid = r or 'wbo'
        f = _rdir() / f'{rid}.json'
        if rid in BUILTIN:
            R = validate(BUILTIN[rid])
        elif re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,39}', rid) and f.exists():
            R = validate(json.loads(f.read_text(encoding='utf-8')))
        else:
            raise KeyError(f'no ruleset "{rid}". Options: {", ".join(x["id"] for x in rulesets())}')
    if over.get('battle'):
        R['battle'] = over['battle']
        if R['battle'] == '1on1':
            R['deck_size'] = 1
    for k in ('to', 'sets'):
        if over.get(k):
            R['match'][k] = int(over[k])
    return validate(R)


def save_ruleset(spec):
    R = validate(spec)
    if R['id'] in BUILTIN:
        raise ValueError(f'"{R["id"]}" is a built-in ruleset; pick another id')
    _rdir().mkdir(parents=True, exist_ok=True)
    (_rdir() / f'{R["id"]}.json').write_text(json.dumps(R, indent=1), encoding='utf-8')
    return R


def delete_ruleset(rid):
    f = _rdir() / f'{rid}.json'
    if rid in BUILTIN or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,39}', rid) or not f.exists():
        raise KeyError(f'no saved ruleset "{rid}"')
    f.unlink()
    return dict(deleted=rid)


def _norm(s):
    return CAT.raw()['norm'](s)


def part_key(kind, name):
    R = CAT.raw()
    if kind == 'wheel':
        w = CAT.find_wheel(name)
        if w:
            return _norm(w['name']) + ('hasbro' if w.get('release') == 'Hasbro' else ''), w
        return _norm(name), None
    ix = dict(track=R['track_ix'], tip=R['tip_ix'], ring=R['ring_ix']).get(kind, {})
    rec = ix.get(_norm(name))
    return _norm(rec.get('code') or rec.get('name') if rec else name), rec


def _part(kind, name):
    key, rec = part_key(kind, name)
    sysname = (rec or {}).get('system') if kind == 'wheel' else None
    return dict(kind=kind, name=name, key=key, system=sysname, release='hasbro' if (rec or {}).get('release') == 'Hasbro' or sysname == 'hasbro_hybrid' else None,
                series=(rec or {}).get('series'))


def _record_parts(b):
    parts = {}
    for kind, field in (('wheel', 'wheel'), ('ring', 'clear_wheel'), ('track', 'track'), ('tip', 'tip'), ('face', 'face')):
        if b.get(field):
            parts[kind] = _part(kind, b[field])
    if parts.get('wheel') and b.get('system') == 'Metal System' and not parts['wheel']['system']:
        parts['wheel']['system'] = 'metal'
    return parts


def _derive(parts):
    s = (parts.get('wheel') or {}).get('system')
    system = {'4d': '4D System', 'metal': 'Metal System'}.get(s, 'Hybrid Wheel System' if s else None)
    release = 'hasbro' if any(p.get('release') == 'hasbro' for p in parts.values()) else 'takara'
    return system, release


_SIG = None


def _sig(parts):
    return json.dumps(parts, sort_keys=True, default=str)


def _sig_index():
    global _SIG
    if _SIG is None:
        _SIG = {}
        for p in CAT.parts_catalog():
            _SIG.setdefault(p['kind'], {}).setdefault(_sig(p['parts']), p['name'])
    return _SIG


def _design_parts(cfg):
    src = cfg.get('source') or {}
    for b in CAT.raw()['beys']:
        if b['name'] == src.get('title') and (b.get('code') or None) == src.get('code'):
            if CAT.bey_cfg(CAT.bey_id(b))['parts'] == cfg.get('parts'):
                return b, _record_parts(b), []
            break
    parts, custom = {}, []
    idx = _sig_index()
    for kind, pre in api.KIND_PREFIX.items():
        mine = {k: v for k, v in cfg.get('parts', {}).items() if k.startswith(pre)}
        if not mine:
            continue
        name = idx.get(kind, {}).get(_sig(mine))
        if name:
            parts[kind] = _part(kind, name.split(' (')[0] if kind == 'tip' else name)
        else:
            h = hashlib.sha1(_sig(mine).encode()).hexdigest()[:8]
            parts[kind] = dict(kind=kind, name=f'custom {kind}', key=f'custom-{kind}-{h}', system=None, release=None, series=None, custom=True)
            custom.append(kind)
    other = [k for k in cfg.get('parts', {}) if not any(k.startswith(p) for pre in api.KIND_PREFIX.values() for p in pre) and k != 'face']
    if other:
        custom.append('other')
    return None, parts, custom


def cfg_hash(cfg):
    return hashlib.sha1(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _catalog_entry(b):
    cid = CAT.bey_id(b)
    cfg, parts = CAT.bey_cfg(cid), _record_parts(b)
    system, release = _derive(parts)
    return dict(id=cid, name=b['name'], source='catalog', parts=parts, custom=[], system=b.get('system') or system,
                release='hasbro' if (b.get('code') or '').startswith('B-') else release,
                series=b.get('series'), type=b.get('type'), code=b.get('code'), cfg=cfg, folder=str(_home()), hash=cfg_hash(cfg))


def _combo_entry(c):
    R = CAT.raw()
    wheel = c.get('wheel')
    base = next((b for b in R['beys'] if wheel and _norm(b.get('wheel') or '') == _norm(wheel)), R['beys'][0])
    cfg = CAT.bey_cfg(CAT.bey_id(base))
    for kind in ('wheel', 'ring', 'track', 'tip'):
        if c.get(kind) and not (kind == 'wheel' and base.get('wheel') == wheel):
            cfg = api.swap_cfg(cfg, kind, c[kind])
    parts = dict(_record_parts(base))
    for kind in ('wheel', 'ring', 'track', 'tip', 'face'):
        if c.get(kind):
            parts[kind] = _part(kind, c[kind])
    name = c.get('name') or ' '.join(x for x in (c.get('wheel'), c.get('ring'), (c.get('track') or '') + (c.get('tip') or '')) if x)
    cfg['name'] = name
    system, release = _derive(parts)
    rid = 'combo:' + '/'.join(f'{k}={c[k]}' for k in ('wheel', 'ring', 'track', 'tip') if c.get(k))
    return dict(id=rid, name=name, source='combo', parts=parts, custom=[], system=system, release=release, series=(parts.get('wheel') or {}).get('series'),
                type=None, cfg=cfg, folder=str(_home()), hash=cfg_hash(cfg))


def _sys_combo_entry(c, key):
    M = SYS[key]
    kinds = [k for k in M.ORDER if c.get(k)]
    main = next((k for k in ('layer', 'blade', 'main_blade', 'ring') if c.get(k)), kinds[0] if kinds else None)
    R = M.raw()['beys']
    base = next((b for b in R if main and any(M.SLOT.get(k) == main and M.norm(v) == M.norm(c[main]) for k, v in b['parts'].items())), R[0])
    e = _burst_entry(base, M)
    cfg = e['cfg']
    for k in kinds:
        cfg = api.swap_cfg(cfg, k, c[k])
        e['parts'][k] = _burst_part(k, c[k], None, M)
    name = c.get('name') or ' '.join(c[k] for k in kinds)
    cfg['name'] = name
    rid = f'combo:{key}:' + '/'.join(f'{k}={c[k]}' for k in kinds)
    return dict(e, id=rid, name=name, source='combo', cfg=cfg, hash=cfg_hash(cfg))


def _burst_part(kind, name, maker, M=BU):
    rec = M.find(kind, name, maker)
    return dict(kind=kind, name=name, key=M.norm(rec['name'] if rec else name) + ('hasbro' if rec and rec['maker'] == 'Hasbro' else ''), system=(rec or {}).get('generation') or (rec or {}).get('line'),
                release='hasbro' if maker == 'Hasbro' else 'takara', series=(rec or {}).get('series'), wbo=(rec or {}).get('wbo'))


def _burst_entry(b, M=BU):
    cid = M.bey_id(b)
    cfg = M.bey_cfg(cid)
    parts = {}
    for k, v in b['parts'].items():
        slot = M.SLOT.get(k)
        if slot and slot not in parts:
            parts[slot] = _burst_part(slot, v, b['maker'], M)
    return dict(id=cid, name=b['name'], source='catalog', parts=parts, custom=[], system=cfg['system'], release='hasbro' if b['maker'] == 'Hasbro' else 'takara',
                series=b.get('series'), type=b.get('type'), code=b.get('code'), cfg=cfg, folder=str(_home()), hash=cfg_hash(cfg))


def _burst_design(ref, f, cfg):
    M = SYS[cfg['system']]
    parts, custom = {}, []
    for k, v in cfg.get('parts', {}).items():
        if k not in M.KIND and any(k.startswith(x + '_') for x in M.KIND):
            continue
        if k in M.KIND and v.get('label'):
            parts[k] = _burst_part(k, v['label'], None, M)
        elif k in M.KIND:
            parts[k] = dict(kind=k, name=f'custom {k}', key=f'custom-{k}-{hashlib.sha1(_sig(v).encode()).hexdigest()[:8]}', system=None, release=None, series=None, custom=True)
            custom.append(k)
        else:
            custom.append('other')
    return dict(id=ref, name=cfg.get('name', ref), source='design', parts=parts, custom=sorted(set(custom)), system=cfg['system'], release='takara', series=None, type=None,
                cfg=cfg, folder=str(f), hash=cfg_hash(cfg))


def resolve(ref):
    for key, M in SYS.items():
        if isinstance(ref, str) and ref.startswith(key + '-'):
            b = next((x for x in M.raw()['beys'] if M.bey_id(x) == ref), None)
            if b:
                return _burst_entry(b, M)
    if isinstance(ref, dict):
        given = {k for k, v in ref.items() if v and k not in ('name', 'system', 'id', 'catalog')}
        score = {k: len(given & set(M.KIND)) for k, M in SYS.items()}
        key = ref.get('system') if ref.get('system') in SYS else max(score, key=score.get) if max(score.values()) > len(given & {'wheel', 'ring', 'track', 'tip', 'face'}) else None
        if key:
            return _sys_combo_entry(ref, key)
    if isinstance(ref, dict) and any(ref.get(k) for k in ('wheel', 'ring', 'track', 'tip')):
        return _combo_entry(ref)
    if isinstance(ref, dict):
        ref = ref.get('catalog') or ref.get('id')
    ref = str(ref)
    if ref.startswith('catalog:'):
        ref = ref[8:]
    else:
        try:
            f = api.folder(ref)
            cfg = E.read_cfg(f)
            if cfg.get('system') in SYS:
                return _burst_design(ref, f, cfg)
            rec, parts, custom = _design_parts(cfg)
            system, release = _derive(parts)
            return dict(id=ref, name=cfg.get('name', ref), source='design', parts=parts, custom=custom, system=(rec or {}).get('system') or system,
                        release=release, series=(rec or {}).get('series'), type=(rec or {}).get('type'), cfg=cfg, folder=str(f), hash=cfg_hash(cfg))
        except KeyError:
            pass
    n = ref.lower()
    R = CAT.raw()
    b = next((x for x in R['beys'] if CAT.bey_id(x) == n), None) or next((x for x in R['beys'] if x['name'].lower() == n), None)
    if not b:
        raise KeyError(f'no bey "{ref}" in the workspace or the catalog')
    return _catalog_entry(b)


def _ban_hit(part, b):
    return part['kind'] == b['kind'] and part['key'] == part_key(b['kind'], b['name'])[0]


def bey_violations(e, R):
    v = []
    want = R.get('system', 'metal')
    have = e.get('system') if e.get('system') in SYS else 'metal'
    if have != want and R['id'] != 'open':
        v.append(dict(rule='system', reason=f'{e["name"]} is a {SYSNAME[have]} bey; {R["label"]} is for {SYSNAME[want]} beys.'))
    if R.get('wbo_format'):
        for kind, p in e['parts'].items():
            ok = (p.get('wbo') or {}).get(R['wbo_format'])
            if ok is False:
                v.append(dict(rule='format', kind=kind, part=p['name'], reason=f'{p["name"]} is not legal in {R["label"]}.', source=BURST_SRC, verified=False))
    for kind, p in e['parts'].items():
        for b in R['banned_parts']:
            if _ban_hit(p, b):
                v.append(dict(rule='banned_part', kind=kind, part=p['name'], reason=b.get('reason') or f'{p["name"]} is banned.', source=b.get('source'), verified=b.get('verified', True)))
    for c in R['banned_combos']:
        if all(any(_ban_hit(p, b) for p in e['parts'].values()) for b in c['parts']):
            v.append(dict(rule='banned_combo', part=' + '.join(b['name'] for b in c['parts']), reason=c.get('reason') or 'Banned combination.', source=c.get('source'), verified=c.get('verified', True)))
    if any(_norm(x) in (_norm(e['id']), _norm(e['name'])) for x in R['banned_beys']):
        v.append(dict(rule='banned_bey', reason=f'{e["name"]} is banned in {R["label"]}.'))
    if e['custom'] and not R['allow_custom']:
        v.append(dict(rule='custom', kind=','.join(e['custom']), reason=f'Custom or modified parts ({", ".join(e["custom"])}) are not official Metal Fight products. Use a ruleset with allow_custom.'))
    if R.get('allowed_series') and e.get('series') and e['series'] not in R['allowed_series']:
        v.append(dict(rule='series', reason=f'{e["series"]} is not allowed (allowed: {", ".join(R["allowed_series"])}).'))
    if R.get('allowed_systems') and e.get('system') and e['system'] not in R['allowed_systems']:
        v.append(dict(rule='system', reason=f'{e["system"]} is not allowed (allowed: {", ".join(R["allowed_systems"])}).'))
    if e.get('release') and e['release'] not in R['releases']:
        v.append(dict(rule='release', reason=f'{e["release"].title()} releases are not allowed in {R["label"]}.'))
    if e['custom'] and R['allow_custom'] and R.get('class'):
        c = E.check(E.load_bey(e['cfg'], e['folder']), R['class'], dfm_on=False)
        v += [dict(rule='class', reason=r['msg']) for r in c['rules'] if not r['ok'] and not r.get('advice')]
    return v


def deck_violations(entries, R):
    v = []
    if len(entries) != R['deck_size']:
        v.append(dict(rule='deck_size', reason=f'A deck has {R["deck_size"]} bey{"s" if R["deck_size"] > 1 else ""}; this one has {len(entries)}.'))
    kinds = {'parts': ('wheel', 'ring', 'track', 'tip'), 'wheels_bottoms': ('wheel', 'tip'), 'none': ()}[R['duplicates']]
    if R.get('system') == 'burst':
        kinds = {'parts': tuple(BU.KIND), 'wheels_bottoms': ('layer', 'driver'), 'none': ()}[R['duplicates']]
    if R.get('system') == 'x':
        kinds = {'parts': tuple(XS.KIND), 'wheels_bottoms': ('blade', 'main_blade', 'bit'), 'none': ()}[R['duplicates']]
    seen = {}
    for e in entries:
        for k in kinds:
            p = e['parts'].get(k)
            if p:
                seen.setdefault((k, p['key']), []).append(e)
    for (k, _), es in seen.items():
        if len(es) > 1:
            nm = es[0]['parts'][k]['name']
            v.append(dict(rule='duplicate', kind=k, part=nm, beys=[x['name'] for x in es],
                          reason=f'{k.title()} {nm} appears in {len(es)} beys ({", ".join(x["name"] for x in es)}). A deck cannot repeat a part' + (' except Faces.' if R['duplicates'] == 'parts' else '.')))
    return v


def _brief(R):
    return dict(id=R['id'], label=R['label'], source=R['source'], as_of=R['as_of'], verified=R['verified'])


def legality(deck, ruleset=None):
    R = get_ruleset(ruleset)
    deck = [deck] if isinstance(deck, (str, dict)) else list(deck)
    es = [resolve(x) for x in deck]
    rows = [dict(ref=x if isinstance(x, str) else e['id'], id=e['id'], name=e['name'], source=e['source'], parts={k: p['name'] for k, p in e['parts'].items()},
                 violations=bey_violations(e, R)) for x, e in zip(deck, es)]
    for r in rows:
        r['ok'] = not r['violations']
    dv = deck_violations(es, R)
    return dict(ok=all(r['ok'] for r in rows) and not dv, ruleset=_brief(R), beys=rows, deck_violations=dv,
                count=sum(len(r['violations']) for r in rows) + len(dv))


def engine_version():
    return hashlib.sha1(Path(E.__file__).read_bytes() + json.dumps(E.calibration(), sort_keys=True).encode()).hexdigest()[:12]


def _mass(e):
    return sum(float(p.get('mass') or 0) for p in e['cfg'].get('parts', {}).values())


def _ratings_file(R):
    return _home() / 'meta' / f'ratings-{R["id"]}.json'


def pool_entries(pool, R, designs=False):
    spec = pool
    if isinstance(spec, str) and re.fullmatch(r'top\d+', spec):
        spec = dict(top=int(spec[3:]))
    if isinstance(spec, str) and spec not in ('all', ''):
        spec = [x.strip() for x in spec.split(',') if x.strip()]
    if isinstance(spec, list):
        es = [(e, bey_violations(e, R)) for e in map(resolve, spec)]
        return [e for e, v in es if not v], [dict(id=e['id'], name=e['name'], reasons=[x['reason'] for x in v]) for e, v in es if v]
    spec = spec if isinstance(spec, dict) else {}
    M = SYS.get(R.get('system'))
    es = [_burst_entry(b, M) for b in M.raw()['beys']] if M else [_catalog_entry(b) for b in CAT.raw()['beys']]
    if designs or spec.get('designs'):
        es += [resolve(b['id']) for b in api.list_beys()]
    es += [resolve(x) for x in spec.get('ids', [])]
    tags = [t.lower() for t in spec.get('tags', [])]
    if tags:
        es = [e for e in es if all(t in [str(e.get(k) or '').lower() for k in ('type', 'series', 'system', 'release', 'source')] for t in tags)]
    es = [e for e in es if not bey_violations(e, R)]
    uniq = {}
    for e in es:
        uniq.setdefault(e['id'], e)
    es = list(uniq.values())
    if spec.get('top'):
        f = _ratings_file(R)
        prior = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
        es.sort(key=lambda e: (-prior.get(e['id'], -1e9), -_mass(e)))
        es = es[:int(spec['top'])]
    return es, []


def _circle(n):
    ids = list(range(n)) + ([None] if n % 2 else [])
    m, out = len(ids), []
    for _ in range(m - 1):
        out += [(min(ids[k], ids[m - 1 - k]), max(ids[k], ids[m - 1 - k])) for k in range(m // 2) if ids[k] is not None and ids[m - 1 - k] is not None]
        ids = [ids[0], ids[-1]] + ids[1:-1]
    return out


def _sim_bey(e):
    return dict(cfg=e['cfg'], folder=e['folder'], name=e['name'], launch={})


def _job(ea, eb, stadium, time, quality, seed):
    return dict(beys=[_sim_bey(ea), _sim_bey(eb)], stadium=stadium, time=float(time), quality=quality, seed=int(seed), judge='spin', replay=False, fps=30)


def _battles(jobs, progress=None):
    return api._run(jobs, progress) if jobs else []


def _finish(r):
    return ENGINE_FINISH.get(r['finish'], 'spin')


def _cache_path(ka, kb, settings):
    key = hashlib.sha1(json.dumps([ka, kb, settings], sort_keys=True, default=str).encode()).hexdigest()[:24]
    return _home() / 'meta' / f'{key}.json'


def bradley_terry(W, G, iters=400):
    W, G = np.asarray(W, float), np.asarray(G, float)
    n = len(W)
    p = np.ones(n)
    for _ in range(iters):
        den = (G / (p[:, None] + p[None, :])).sum(1) + 1 / (p + 1)
        p = (W.sum(1) + .5) / den
        p /= math.exp(np.log(p).mean())
    info = (G * p[:, None] * p[None, :] / (p[:, None] + p[None, :]) ** 2).sum(1) + p / (p + 1) ** 2
    return np.log(p), 1 / np.sqrt(info)


def tier_list(values, k=5):
    x = np.asarray(values, float)
    k = max(1, min(k, len(set(np.round(x, 6)))))
    c = np.quantile(x, np.linspace(1, 0, k)) if k > 1 else np.array([x.mean()])
    for _ in range(60):
        lab = np.abs(x[:, None] - c[None, :]).argmin(1)
        c2 = np.array([x[lab == j].mean() if (lab == j).any() else c[j] for j in range(k)])
        if np.allclose(c2, c):
            break
        c = c2
    order = np.argsort(-c)
    rank = {int(j): TIERS[i] for i, j in enumerate(order)}
    return [rank[int(j)] for j in np.abs(x[:, None] - c[None, :]).argmin(1)]


def meta(p, progress=None):
    R = get_ruleset(p.get('ruleset'), **{k: p.get(k) for k in ('battle', 'to', 'sets')})
    es, excluded = pool_entries(p.get('pool'), R, p.get('designs'))
    if len(es) < 2:
        raise ValueError('The meta pool needs at least 2 legal beys.')
    n, budget = max(1, int(p.get('n', 2))), int(p.get('budget', 200))
    time, quality, stadium, seed = float(p.get('time', R['time'])), p.get('quality', 'fast'), p.get('stadium', R['stadium']), int(p.get('seed', 0))
    settings = dict(stadium=stadium, time=time, quality=quality, seed=seed, engine=engine_version())
    pairs = _circle(len(es))
    cache = {}
    for a, b in pairs:
        f = _cache_path(es[a]['hash'], es[b]['hash'], settings)
        cache[a, b] = (f, json.loads(f.read_text(encoding='utf-8'))['games'] if f.exists() else [])
    pairs.sort(key=lambda ab: len(cache[ab][1]) < n)
    chosen, cost = [], 0
    for ab in pairs:
        need = max(0, n - len(cache[ab][1]))
        if cost + need > budget:
            if need:
                continue
        chosen.append(ab)
        cost += need
    jobs, meta_ = [], []
    for a, b in chosen:
        for g in range(len(cache[a, b][1]), n):
            x, y = (es[a], es[b]) if g % 2 == 0 else (es[b], es[a])
            jobs.append(_job(x, y, stadium, time, quality, seed + g))
            meta_.append((a, b, g))
    res = _battles(jobs, progress)
    hits = sum(min(n, len(cache[ab][1])) for ab in chosen)
    for (a, b, g), r in zip(meta_, res):
        w = None if r['winner'] is None else ('a' if (r['winner'] == 0) == (g % 2 == 0) else 'b')
        cache[a, b][1].append(dict(seed=seed + g, winner=w, finish=_finish(r) if w else 'draw', engine_finish=r['finish'], time=r['time']))
    (_home() / 'meta').mkdir(parents=True, exist_ok=True)
    for a, b in chosen:
        f, games = cache[a, b]
        f.write_text(json.dumps(dict(a=es[a]['hash'], b=es[b]['hash'], names=[es[a]['name'], es[b]['name']], settings=settings, games=games)), encoding='utf-8')
    return _summarize(es, {ab: cache[ab][1][:n] for ab in chosen}, R, dict(hits=hits, sims=len(jobs), pairs_sampled=len(chosen), pairs_total=len(pairs)), excluded, p, settings)


def _summarize(es, games, R, cache_info, excluded, p, settings):
    k = len(es)
    W, G = np.zeros((k, k)), np.zeros((k, k))
    F = [[{f: 0 for f in FINISHES} for _ in range(k)] for _ in range(k)]
    draws = np.zeros((k, k))
    for (a, b), gs in games.items():
        for g in gs:
            G[a, b] += 1; G[b, a] += 1
            if g['winner'] is None:
                W[a, b] += .5; W[b, a] += .5; draws[a, b] += 1; draws[b, a] += 1
            else:
                w, l = (a, b) if g['winner'] == 'a' else (b, a)
                W[w, l] += 1
                F[w][l][g['finish']] += 1
    theta, se = bradley_terry(W, G)
    s = 400 / math.log(10)
    elo = 1500 + s * theta
    tiers = tier_list(elo)
    order = list(np.argsort(-elo))
    ratings = [dict(id=es[i]['id'], name=es[i]['name'], elo=round(float(elo[i]), 1), lo=round(float(elo[i] - 1.96 * s * se[i]), 1), hi=round(float(elo[i] + 1.96 * s * se[i]), 1),
                    se=round(float(s * se[i]), 1), games=int(G[i].sum()), win_rate=round(float(W[i].sum() / G[i].sum()), 3) if G[i].sum() else None, tier=tiers[i], rank=r + 1,
                    type=es[i].get('type'), source=es[i]['source']) for r, i in enumerate(order)]
    matrix = [[round(float(W[i, j] / G[i, j]), 3) if G[i, j] else None for j in range(k)] for i in range(k)]
    counters = {es[i]['id']: [dict(id=es[j]['id'], name=es[j]['name'], win_rate=matrix[j][i], games=int(G[i, j]))
                              for j in sorted(range(k), key=lambda j: -(matrix[j][i] or 0)) if matrix[j][i] is not None and matrix[j][i] > .5][:3] for i in range(k)}
    finishes = [dict(id=es[i]['id'], name=es[i]['name'], wins={f: sum(F[i][j][f] for j in range(k)) for f in FINISHES},
                     losses={f: sum(F[j][i][f] for j in range(k)) for f in FINISHES}, draws=int(draws[i].sum())) for i in range(k)]
    pairs = [dict(a=es[a]['id'], b=es[b]['id'], games=len(gs), draws=int(draws[a, b]), wins=dict(a=F[a][b], b=F[b][a])) for (a, b), gs in games.items()]
    f = _ratings_file(R)
    f.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
    f.write_text(json.dumps(dict(old, **{r['id']: r['elo'] for r in ratings})), encoding='utf-8')
    return dict(kind='meta', ruleset=_brief(R), ids=[e['id'] for e in es], names=[e['name'] for e in es], matrix=matrix, games=G.astype(int).tolist(),
                ratings=ratings, tiers=[dict(tier=t, beys=[dict(id=r['id'], name=r['name'], elo=r['elo']) for r in ratings if r['tier'] == t]) for t in TIERS if t in tiers],
                counters=counters, finishes=finishes, pairs=pairs, cache=cache_info, excluded=excluded, settings=settings,
                params={k: v for k, v in p.items() if k != 'progress'})


def outcome_model(m, R):
    ids = m['ids']
    ix = {x: i for i, x in enumerate(ids)}
    elo = {r['id']: r['elo'] for r in m['ratings']}
    pts = R['points']
    wins = {}
    for pr in m['pairs']:
        wins[pr['a'], pr['b']] = pr['wins']['a']
        wins[pr['b'], pr['a']] = pr['wins']['b']
    tot = {x: {f: 0 for f in FINISHES} for x in ids}
    for (a, b), c in wins.items():
        for f in FINISHES:
            tot[a][f] += c.get(f, 0)
    memo = {}

    def split(a, b):
        c = wins.get((a, b), {})
        src = c if sum(c.values()) else tot[a] if sum(tot[a].values()) else dict(spin=1)
        t = sum(src.values())
        return {f: src.get(f, 0) / t for f in FINISHES}

    def O(a, b):
        if (a, b) not in memo:
            ca, cb = sum(wins.get((a, b), {}).values()), sum(wins.get((b, a), {}).values())
            prior = 1 / (1 + 10 ** ((elo.get(b, 1500) - elo.get(a, 1500)) / 400))
            pa = (ca + prior) / (ca + cb + 1)
            sa, sb = split(a, b), split(b, a)
            out = [(pts[f], 0, pa * sa[f]) for f in FINISHES if sa[f] and pts[f]] + [(0, pts[f], (1 - pa) * sb[f]) for f in FINISHES if sb[f] and pts[f]]
            z = sum(x[2] for x in out)
            memo[a, b] = [(x, y, q / z) for x, y, q in out]
        return memo[a, b]
    O.p = lambda a, b: sum(q for x, y, q in O(a, b) if x)
    O.ix = ix
    return O


def seq_prob(sa, sb, to, O):
    Lc = math.lcm(len(sa), len(sb))
    memo = {}

    def v(a, b, k):
        if a >= to:
            return 1.0
        if b >= to:
            return 0.0
        if (a, b, k) not in memo:
            memo[a, b, k] = sum(q * v(a + x, b + y, (k + 1) % Lc) for x, y, q in O(sa[k % len(sa)], sb[k % len(sb)]))
        return memo[a, b, k]
    return v(0, 0, 0)


def counter_model(A, B, to, O):
    memo = {}

    def cv(a, b, i, j):
        if a >= to:
            return 1.0
        if b >= to:
            return 0.0
        k = ('c', a, b, i, j)
        if k not in memo:
            memo[k] = sum(q * after(a + x, b + y, i, j, 'b' if x else 'a') for x, y, q in O(A[i], B[j]))
        return memo[k]

    def options(a, b, loser):
        if loser == 'a':
            y = min(range(len(B)), key=lambda y: max(cv(a, b, x, y) for x in range(len(A))))
            x = max(range(len(A)), key=lambda x: cv(a, b, x, y))
        else:
            x = max(range(len(A)), key=lambda x: min(cv(a, b, x, y) for y in range(len(B))))
            y = min(range(len(B)), key=lambda y: cv(a, b, x, y))
        return x, y

    def after(a, b, i, j, loser):
        if a >= to:
            return 1.0
        if b >= to:
            return 0.0
        k = ('a', a, b, i, j, loser)
        if k not in memo:
            x, y = options(a, b, loser)
            re_, co = cv(a, b, i, j), cv(a, b, x, y)
            memo[k] = max(re_, co) if loser == 'a' else min(re_, co)
        return memo[k]

    def decide(a, b, i, j, loser):
        x, y = options(a, b, loser)
        re_, co = cv(a, b, i, j), cv(a, b, x, y)
        return (x, y) if (co > re_ if loser == 'a' else co < re_) else (i, j)
    return cv, decide


def solve_game(M):
    M = np.asarray(M, float)
    m, n = M.shape
    if m == 1:
        return float(M.min()), [1.0]
    res = linprog(np.r_[np.zeros(m), -1], A_ub=np.c_[-M.T, np.ones(n)], b_ub=np.zeros(n), A_eq=[np.r_[np.ones(m), 0]], b_eq=[1],
                  bounds=[(0, None)] * m + [(None, None)], method='highs')
    x = np.clip(res.x[:m], 0, None)
    return float(res.x[-1]), (x / x.sum()).tolist()


def sets_prob(p, sets):
    return sum(math.comb(sets - 1 + k, k) * p ** sets * (1 - p) ** k for k in range(sets))


def choices(deck, R):
    if R['battle'] == '3on3':
        return [list(o) for o in itertools.permutations(deck)]
    return [[x] for x in deck]


def deck_matrix(A, B, R, O):
    to = R['match']['to']
    if R['battle'] == 'counter':
        cv, _ = counter_model(A, B, to, O)
        return [[cv(0, 0, i, j) for j in range(len(B))] for i in range(len(A))], [[x] for x in A]
    ca, cb = choices(A, R), choices(B, R)
    return [[seq_prob(x, y, to, O) for y in cb] for x in ca], ca


def deck_value(A, B, R, O):
    M, labels = deck_matrix(A, B, R, O)
    v, strat = solve_game(M)
    return sets_prob(min(1.0, max(0.0, v)), R['match']['sets']), labels, strat


def match_prob(A, B, R, O):
    return deck_value(A, B, R, O)[0]


def _meta_from(p, R, progress):
    m = p.get('meta')
    if isinstance(m, str):
        J = api.JOBS.get(m)
        if not J or J.get('state') != 'done':
            raise ValueError(f'meta job "{m}" is not finished')
        return J['result']
    if isinstance(m, dict):
        return m
    return meta(dict({k: v for k, v in p.items() if k in ('pool', 'n', 'budget', 'time', 'quality', 'stadium', 'seed', 'designs', 'battle', 'to', 'sets')}, ruleset=R), progress)


def deck_build(p, progress=None):
    R = get_ruleset(p.get('ruleset'), **{k: p.get(k) for k in ('battle', 'to', 'sets')})
    m = _meta_from(p, R, progress)
    O = outcome_model(m, R)
    ids, names = m['ids'], dict(zip(m['ids'], m['names']))
    elo = {r['id']: r['elo'] for r in m['ratings']}
    include = [resolve(x)['id'] for x in p.get('include', [])]
    missing = [x for x in include if x not in O.ix]
    if missing:
        raise ValueError(f'{", ".join(missing)} must be in the meta pool first (add it to pool, or set designs: true).')
    field = p.get('field') or {x: 10 ** (elo[x] / 400) for x in ids}
    z = sum(field.values())
    field = {x: w / z for x, w in field.items() if x in O.ix}
    score = {x: sum(w * O.p(x, y) for y, w in field.items() if y != x) / max(1e-9, sum(w for y, w in field.items() if y != x)) for x in ids}
    ents = {x: resolve(x) for x in ids}
    cands = list(dict.fromkeys(include + sorted(ids, key=lambda x: -score[x])[:int(p.get('candidates', 10))]))
    size = R['deck_size']
    decks = [list(d) for d in itertools.combinations(cands, size) if all(x in d for x in include[:size]) and not deck_violations([ents[x] for x in d], R)]
    if not decks:
        raise ValueError('No legal deck can be built from the candidates. Raise candidates or widen the pool.')
    allp = sorted((list(d) for d in itertools.combinations(sorted(ids, key=lambda x: -score[x])[:max(size + 3, int(p.get('candidates', 10)))], size)
                   if not deck_violations([ents[x] for x in d], R)), key=lambda d: -sum(score[x] for x in d))
    fd = allp[:int(p.get('field_decks', 6))] or decks[:1]
    rows = []
    done = 0
    for d in decks:
        mats = [deck_matrix(d, f, R, O) for f in fd]
        vs = [sets_prob(min(1.0, max(0.0, solve_game(M)[0])), R['match']['sets']) for M, _ in mats]
        labels, strat = mats[0][1], solve_game(np.mean([M for M, _ in mats], 0))[1]
        exp, worst = sum(vs) / len(vs), min(vs)
        ppg = sum(sum(x * q for x, y, q in O(a, b)) for a in d for f in fd for b in f) / (len(d) * len(fd) * size)
        best = min(range(len(vs)), key=vs.__getitem__)
        rows.append(dict(beys=[dict(id=x, name=names[x], score=round(score[x], 3)) for x in d], expected=round(exp, 4), worst=round(worst, 4), points_per_game=round(ppg, 3),
                         strategy=[dict(choice=[names[x] for x in lab], prob=round(pr, 3)) for lab, pr in zip(labels, strat) if pr > .005],
                         vs=[dict(deck=[names[x] for x in f], p=round(v, 4)) for f, v in zip(fd, vs)], hardest=[names[x] for x in fd[best]], legal=True))
        done += 1
        if progress:
            progress(done, len(decks))
    key = 'worst' if p.get('objective') == 'maximin' else 'expected'
    rows.sort(key=lambda r: (-r[key], -r['expected' if key == 'worst' else 'worst']))
    return dict(kind='deck', ruleset=_brief(R), objective=key, rows=rows[:int(p.get('top', 10))], field=[dict(deck=[names[x] for x in f], ids=f) for f in fd],
                bey_scores=sorted([dict(id=x, name=names[x], score=round(score[x], 3), weight=round(field.get(x, 0), 4)) for x in ids], key=lambda r: -r['score']),
                decks_evaluated=len(decks), meta=dict(ids=ids, names=m['names'], cache=m.get('cache')), params={k: v for k, v in p.items() if k != 'meta'})


def _deck(x):
    return [y.strip() for y in x.split(',') if y.strip()] if isinstance(x, str) else list(x)


def match(p, progress=None):
    R = get_ruleset(p.get('ruleset'), **{k: p.get(k) for k in ('battle', 'to', 'sets')})
    A, B = _deck(p['a']), _deck(p['b'])
    ea, eb = [resolve(x) for x in A], [resolve(x) for x in B]
    la, lb = legality(A, R), legality(B, R)
    if not p.get('force') and not (la['ok'] and lb['ok']):
        bad = [f'{s}: ' + '; '.join([v['reason'] for b in L_['beys'] for v in b['violations']] + [v['reason'] for v in L_['deck_violations']]) for s, L_ in (('Deck A', la), ('Deck B', lb)) if not L_['ok']]
        raise ValueError(' | '.join(bad) + ' (pass force: true to play anyway)')
    time, quality, stadium, seed = float(p.get('time', R['time'])), p.get('quality', 'fast'), p.get('stadium', R['stadium']), int(p.get('seed', 0))
    rng = random.Random(seed)
    O, odds = None, None
    if p.get('meta'):
        m = _meta_from(p, R, None)
        O = outcome_model(m, R)
        if all(e['id'] in O.ix for e in ea + eb):
            odds = round(match_prob([e['id'] for e in ea], [e['id'] for e in eb], R, O), 4)
        else:
            O = None
    to, need, maxb = R['match']['to'], R['match']['sets'], int(p.get('max_battles', 30))
    ia, ib = 0, 0
    if R['battle'] in ('p3c1', 'counter') and O:
        M, _ = deck_matrix([e['id'] for e in ea], [e['id'] for e in eb], R, O) if R['battle'] == 'counter' else deck_matrix([e['id'] for e in ea], [e['id'] for e in eb], dict(R, battle='p3c1'), O)
        sa, sb = solve_game(M)[1], solve_game(-np.asarray(M).T)[1]
        ia, ib = rng.choices(range(len(ea)), sa)[0], rng.choices(range(len(eb)), sb)[0]
    cv_decide = counter_model([e['id'] for e in ea], [e['id'] for e in eb], to, O)[1] if R['battle'] == 'counter' and O else None
    log, sets, score, k, step = [], dict(a=0, b=0), dict(a=0, b=0), 0, 0
    while max(sets.values()) < need and len(log) < maxb:
        if R['battle'] == '3on3':
            ia, ib = step % len(ea), step % len(eb)
        x, y = (ea[ia], eb[ib]) if k % 2 == 0 else (eb[ib], ea[ia])
        r = _battles([_job(x, y, stadium, time, quality, seed + k)], None)[0]
        k += 1
        w = None if r['winner'] is None else ('a' if (r['winner'] == 0) == ((k - 1) % 2 == 0) else 'b')
        fin = _finish(r) if w else 'draw'
        pts = dict(a=R['points'][fin] if w == 'a' else 0, b=R['points'][fin] if w == 'b' else 0)
        score = dict(a=score['a'] + pts['a'], b=score['b'] + pts['b'])
        log.append(dict(battle=len(log) + 1, set=sum(sets.values()) + 1, a=dict(id=ea[ia]['id'], name=ea[ia]['name']), b=dict(id=eb[ib]['id'], name=eb[ib]['name']),
                        winner=w, result=fin, engine_finish=r['finish'], points=pts, score=dict(score), time=r['time'], hits=r.get('hits')))
        if progress:
            progress(len(log), maxb)
        if w is None:
            continue
        step += 1
        if R['battle'] == 'counter':
            loser = 'b' if w == 'a' else 'a'
            if cv_decide:
                ia, ib = cv_decide(score['a'], score['b'], ia, ib, loser)
            elif loser == 'a':
                ia = (ia + 1) % len(ea)
            else:
                ib = (ib + 1) % len(eb)
        if max(score.values()) >= to:
            sets[w] += 1
            log[-1]['set_won'] = w
            score, step = dict(a=0, b=0), 0
    winner = max(sets, key=sets.get) if max(sets.values()) >= need else (max(score, key=score.get) if score['a'] != score['b'] else None)
    return dict(kind='match', ruleset=_brief(R), winner=winner, sets=sets, score=log[-1]['score'] if log else score, battles=len(log), log=log, odds=odds,
                a=[dict(id=e['id'], name=e['name']) for e in ea], b=[dict(id=e['id'], name=e['name']) for e in eb], legality=dict(a=la, b=lb),
                params={k: v for k, v in p.items() if k != 'meta'})


def http(m, p, q, body):
    if p == ['rulesets'] and m == 'GET':
        return rulesets()
    if p == ['rulesets'] and m == 'POST':
        return save_ruleset(body())
    if p == ['rulesets', 'validate'] and m == 'POST':
        return validate(body())
    if len(p) == 2 and p[0] == 'rulesets' and m == 'GET':
        return get_ruleset(p[1])
    if len(p) == 2 and p[0] == 'rulesets' and m == 'DELETE':
        return delete_ruleset(p[1])
    if p == ['legality'] and m == 'POST':
        b = body()
        return legality(b['deck'], b.get('ruleset'))
    raise KeyError(f'no route {m} /api/{"/".join(p)}')


def cli_add(sp):
    r = sp.add_parser('rulesets', help='list competitive rulesets, or show one'); r.add_argument('id', nargs='?')
    lg = sp.add_parser('legal', help='check a deck against a ruleset'); lg.add_argument('deck', nargs='+'); lg.add_argument('--ruleset', default='wbo')
    for name, hlp in (('meta', 'round-robin meta matrix, ratings and tier list'), ('deck', 'best legal deck against the meta')):
        x = sp.add_parser(name, help=hlp)
        x.add_argument('--ruleset', default='wbo'); x.add_argument('--pool', default='top12', help='all, topN, or comma-separated ids')
        x.add_argument('-n', type=int, default=2); x.add_argument('--budget', type=int, default=200); x.add_argument('--time', type=float)
        x.add_argument('--quality', default='fast'); x.add_argument('--designs', action='store_true', help='add workspace designs to the pool'); x.add_argument('--seed', type=int, default=0)
        if name == 'deck':
            x.add_argument('--meta', help='JSON file saved from --json meta'); x.add_argument('--include', action='append', default=[]); x.add_argument('--objective', choices=['expected', 'maximin'], default='expected')
            x.add_argument('--candidates', type=int, default=10)
    mt = sp.add_parser('match', help='simulate a full match between two decks'); mt.add_argument('deck_a', help='comma-separated bey ids'); mt.add_argument('deck_b')
    mt.add_argument('--ruleset', default='wbo'); mt.add_argument('--time', type=float); mt.add_argument('--quality', default='fast'); mt.add_argument('--seed', type=int, default=0)
    mt.add_argument('--force', action='store_true')


def _t_meta(r):
    out = [f'{r["ruleset"]["label"]}: {len(r["ids"])} beys, {r["cache"]["sims"]} new battles, {r["cache"]["hits"]} cached']
    for t in r['tiers']:
        out.append(f'{t["tier"]}  ' + ', '.join(f'{b["name"]} ({b["elo"]:.0f})' for b in t['beys']))
    return '\n'.join(out)


def _t_legal(r):
    out = [f'{r["ruleset"]["label"]}: {"LEGAL" if r["ok"] else "NOT LEGAL"}']
    for b in r['beys']:
        out.append(f'  {"ok " if b["ok"] else "BAD"} {b["name"]}' + ''.join(f'\n      {v["reason"]}' for v in b['violations']))
    out += [f'  BAD {v["reason"]}' for v in r['deck_violations']]
    return '\n'.join(out)


def _t_deck(r):
    return '\n'.join([f'{r["ruleset"]["label"]}, objective {r["objective"]}'] + [f'{i + 1}. {", ".join(b["name"] for b in x["beys"])}: {x["expected"]:.1%} vs field, {x["worst"]:.1%} worst' for i, x in enumerate(r['rows'])])


def _t_match(r):
    return '\n'.join([f'{l["battle"]}. {l["a"]["name"]} vs {l["b"]["name"]}: ' + (f'{"A" if l["winner"] == "a" else "B"} by {l["result"]}' if l['winner'] else 'draw, replay') + f'  {l["score"]["a"]}-{l["score"]["b"]}'
                      for l in r['log']] + [f'Winner: {"deck A" if r["winner"] == "a" else "deck B" if r["winner"] == "b" else "none"} (sets {r["sets"]["a"]}-{r["sets"]["b"]})'])


def cli_run(a, out, progress):
    if a.cmd == 'rulesets':
        return out(a, get_ruleset(a.id) if a.id else rulesets(), (lambda r: json.dumps(r, indent=1)) if a.id else (lambda rs: '\n'.join(f'{r["id"]:14} {r["label"]} ({r["battle"]}, first to {r["match"]["to"]}, {r["banned"]} bans)' for r in rs)))
    if a.cmd == 'legal':
        return out(a, legality(a.deck, a.ruleset), _t_legal)
    if a.cmd == 'match':
        return out(a, match(dict(a=a.deck_a, b=a.deck_b, ruleset=a.ruleset, quality=a.quality, seed=a.seed, force=a.force, **({'time': a.time} if a.time else {})), progress(a)), _t_match)
    p = dict(ruleset=a.ruleset, pool=a.pool, n=a.n, budget=a.budget, quality=a.quality, designs=a.designs, seed=a.seed, **({'time': a.time} if a.time else {}))
    if a.cmd == 'meta':
        return out(a, meta(p, progress(a)), _t_meta)
    if a.meta:
        p['meta'] = json.loads(Path(a.meta).read_text(encoding='utf-8'))
    return out(a, deck_build(dict(p, include=a.include, objective=a.objective, candidates=a.candidates), progress(a)), _t_deck)


CLI = ('rulesets', 'legal', 'meta', 'deck', 'match')
