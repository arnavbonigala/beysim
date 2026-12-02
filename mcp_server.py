import json, sys, traceback
import api

S = lambda **p: dict(type='object', properties=p, required=[k for k, v in p.items() if v.pop('req', False)])
STR = lambda d, req=False: dict(type='string', description=d, req=req)
NUM = lambda d, req=False: dict(type='number', description=d, req=req)
OBJ = lambda d, req=False: dict(type='object', description=d, req=req)
ARR = lambda d, items=None, req=False: dict(type='array', description=d, items=items or {}, req=req)
BEY_ITEM = dict(description='bey id, or {"id": ..., "rpm": 7000, "style": "attack|stamina|defense|random", "tilt": deg, "speed": m/s, "aim": deg, "moves": "move@seconds,...", "launcher": "string_launcher", "profile": {"launcher": ..., "pull": "weak|normal|strong|N", "technique": "flat|bank|sliding|angled", "consistency": 0..1, "grip": ...}}')

STADIUM_DOC = ('stadium name (built-in: classic, attack, stamina, flat, grippy, bb10, bb46, rip_grind, lightning_force; or a saved one from list_stadiums) or a spec '
               '{"preset": name, "shape": "bowl|cone|flat|profile", "profile": [[r_mm, z_mm], ...], "radius": mm, "depth": mm, "wall": mm, "pockets": n, "pocket_width": deg, "grip": x, '
               '"ridge": {"r", "height", "width"} or list, "dimple": {"r", "depth"}, "bumps": {"n", "r", "height", "width", "phase"} or list, "slope_tilt": {"deg", "dir"}, "grip_zones": [{"r0", "r1", "grip"}]}')

def sim_schema(extra=None):
    p = dict(beys=ARR('beys in the match', BEY_ITEM, req=True), n=NUM('runs (default 8 battle, 4 stamina)'),
             time=NUM('time limit, seconds'), stadium=dict(description=STADIUM_DOC),
             quality=STR('fast, normal or fine'), seed=NUM('random seed'), judge=STR('spin or draw at the time limit'),
             wait=NUM('seconds to wait for the result before returning a job id (default 300)'), detail=dict(type='boolean', description='include per-battle time series'))
    p.update(extra or {})
    return S(**p)


TOOLS = {
    'list_beys': ('List beys in the workspace.', S(), lambda a: api.list_beys()),
    'get_bey': ('Get a bey config (bey.toml as JSON) with part masses and a summary.', S(bey=STR('bey id', True)), lambda a: api.get_bey(a['bey'])),
    'bey_properties': ('Full mass properties: per-part mass, volume, density, center of mass, inertia tensor and principal moments; totals with principal axes and radii of gyration.', S(bey=STR('bey id', True)), lambda a: api.properties(a['bey'])),
    'library': ('Part templates with parameters, materials, print processes, rulesets, stadium presets and preset beys.', S(), lambda a: api.library()),
    'check_bey': ('Check class rules, balance, wobble speed and printability. Returns a report.',
                  S(bey=STR('bey id', True), rules=dict(description='team, metal, open, or {"max_diameter": mm, "max_mass": g, "max_height": mm}')),
                  lambda a: api.check(a['bey'], rules=a.get('rules'))),
    'create_bey': ('Create a bey: blank, from a preset (stock-attack, stock-upper, stock-defense, stock-stamina, stock-balance) or a copy.',
                   S(name=STR('display name', True), preset=STR('preset id'), copy_from=STR('bey id to copy')),
                   lambda a: api.create_bey(a['name'], a.get('preset'), a.get('copy_from'))),
    'save_bey': ('Replace a bey config. Parts take "file" or "template" + "params", "material", optional "mass" (g), "offset" [mm], "rotate" [deg], "center", "role": "tip", "joint", "channel", "action" (toggle, lock, impulse). Top level: name, spin, rules, stack [part order bottom to top], launch {style}, moves {name: [[seconds, channel], ...]}.',
                 S(bey=STR('bey id', True), cfg=OBJ('full config', True)), lambda a: api.save_bey(a['bey'], a['cfg'])),
    'delete_bey': ('Delete a bey and its files.', S(bey=STR('bey id', True)), lambda a: api.delete_bey(a['bey'])),
    'search_designs': ('Search Printables for community beyblade designs.', S(query=STR('search text'), limit=NUM('max results'), offset=NUM('skip results')),
                       lambda a: api.search_designs(a.get('query', 'beyblade'), int(a.get('limit', 20)), int(a.get('offset', 0)))),
    'design_files': ('List the files of a Printables model.', S(url=STR('Printables model URL', True)), lambda a: api.design_files(a['url'])),
    'import_design': ('Import a bey from a Printables link, a direct file link, or local file paths (STL, 3MF, STEP, OBJ, GLB, ZIP).',
                      S(url=STR('link'), paths=ARR('local files', dict(type='string')), name=STR('name'), files=ARR('Printables file ids to import', dict(type='string'))),
                      lambda a: api.import_url(a['url'], a.get('name'), a.get('files')) if a.get('url') else api.import_paths(a['paths'], a.get('name'))),
    'catalog_beys': ('Search the Metal Saga catalog (Metal Fusion, Masters, Fury; 277 stock beys) by name, part or series.', S(query=STR('search text')), lambda a: api.catalog_beys(a.get('query', ''))),
    'create_from_catalog': ('Create a workspace bey from a catalog stock bey (published part weights, approximated shapes, modeled gimmicks).', S(id=STR('catalog id or name', True), name=STR('new name')),
                            lambda a: api.create_from_catalog(a['id'], a.get('name'))),
    'catalog_parts': ('List stock parts: tips, tracks, wheels or rings, with weights and gimmicks.', S(kind=STR('tip, track, wheel or ring'), query=STR('search text')), lambda a: api.catalog_parts(a.get('kind'), a.get('query', ''))),
    'swap_part': ('Swap a stock tip, track, wheel or ring into any bey.', S(bey=STR('bey id', True), kind=STR('tip, track, wheel or ring', True), name=STR('stock part name, e.g. RF, C145, Storm, Pegasus', True)),
                  lambda a: api.swap_part(a['bey'], a['kind'], a['name'])),
    'export_bey': ('Write print-ready STLs, REPORT.md and bey.toml.', S(bey=STR('bey id', True), out=STR('output folder')), lambda a: api.export(a['bey'], a.get('out'))),
    'run_battle': ('Battle 2 to 6 beys in a stadium. Returns wins, finishes, hits and impact forces.', sim_schema(), None),
    'run_stamina': ('Solo spin test for each bey. Returns spin time and drift.', sim_schema(), None),
    'run_tournament': ('Round robin between beys. Returns standings and a win matrix.', sim_schema(), None),
    'run_sweep': ('Vary one setting across values, e.g. path "beys.0.rpm" values [5000, 7000, 9000], or "stadium.grip".',
                  S(base=OBJ('battle params as in run_battle', True), path=STR('setting path', True), values=ARR('values', req=True), wait=NUM('seconds to wait')), None),
    'run_combos': ('Try every combination of alternative parts and rank them. alternatives: {part name: [part spec or null, ...]}.',
                   S(bey=STR('base bey id', True), alternatives=OBJ('alternatives per part', True), opponent=dict(description='opponent bey for win rate'),
                     n=NUM('runs per variant'), rules=dict(description='ruleset'), stadium=dict(description='stadium'), wait=NUM('seconds to wait')), None),
    'run_calibrate': ('Fit the friction model to real stopwatch spin times. measurements: [{"bey": id, "rpm": launch rpm, "seconds": measured spin time}]. Saves the result for all later sims.',
                      S(measurements=ARR('measured spins', req=True), stadium=dict(description='stadium used'), n=NUM('runs per candidate'), wait=NUM('seconds to wait')), None),
    'get_calibration': ('Current friction calibration (flat_scale, point_scale).', S(), lambda a: api.get_calibration()),
    'list_stadiums': ('Built-in stadium presets (with sources for real stadiums) and saved user stadiums, each with its full spec.', S(), lambda a: api.list_stadiums()),
    'save_stadium': ('Save a stadium design under a name usable anywhere a stadium is accepted.', S(name=STR('name: letters, digits, - or _', True), spec=dict(description=STADIUM_DOC, req=True)),
                     lambda a: api.save_stadium(a['name'], a['spec'])),
    'stadium_profile': ('Exactly what the physics sees: cross-section [[r_mm, z_mm]], a top-down height grid in mm, feature list and gravity vector. Takes a name or a spec.',
                        S(stadium=dict(description=STADIUM_DOC, req=True), grid=NUM('grid cells per side (default 64)')), lambda a: api.stadium_profile(a['stadium'], a.get('grid', 64))),
    'get_job': ('Get a running or finished job.', S(job_id=STR('job id', True), detail=dict(type='boolean'), wait=NUM('seconds to wait')), None),
}

TOOLS['run_optimize'] = (
    'Search numeric design knobs for the best bey. knobs: [{"path": "variables.R", "min": 17, "max": 22, "step": 0.5, "integer": false}] or ["variables.R=17:22"]; any dotted path in the bey config works, e.g. "parts.tip.mass". '
    'goal: stamina (spin seconds), win_rate (against opponents) or weighted (weight * stamina/time + (1 - weight) * win_rate). Illegal candidates (rules or limits) are rejected without simulating. '
    'Returns ranked rows, convergence history, per-knob sensitivity and the best config; save_as saves the best as a new bey.',
    S(bey=STR('bey id to optimize', True), knobs=ARR('knobs to search', req=True), goal=STR('stamina, win_rate or weighted'),
      opponents=ARR('opponent beys for win_rate and weighted', BEY_ITEM), weight=NUM('stamina share for weighted (default 0.5)'),
      budget=NUM('max simulated candidates (default 24)'), n=NUM('runs per candidate per test (default 2)'), time=NUM('stamina time limit, seconds (default 60)'),
      battle_time=NUM('battle time limit, seconds (default min(time, 30))'), quality=STR('fast, normal or fine (default fast)'), stadium=dict(description='stadium'),
      rules=dict(description='ruleset to enforce: team, metal, open or limits object'), limits=OBJ('extra hard limits: max_mass, min_mass, max_diameter, max_height, max_wobble_rpm, min_wobble_rpm'),
      launch=OBJ('launch settings for the optimized bey'), batch=NUM('candidates per round'), seed=NUM('seed shared by every candidate'),
      save_as=STR('save the best design as a new bey with this name'), wait=NUM('seconds to wait')), None)


TOOLS.update({
    'list_launchers': ('Metal Saga launchers (ripcord and string), grips, pull strengths and launch techniques with specs and sources. Use a launcher name or a profile in any launch.',
                       S(), lambda a: api.launchers()),
    'run_robustness': ('Monte Carlo launch robustness: runs a bey (against an opponent, or solo for stamina) over many launches sampled from a person profile. '
                       'Returns win rate with a 95% Wilson interval, stamina or final rpm percentiles, which launch variables drive the result, and a rpm x tilt launch window grid.',
                       S(bey=dict(description='bey id or launch object', req=True), opponent=dict(description='opponent bey; omit for a solo stamina test'),
                         launcher=STR('launcher name from list_launchers'), pull=dict(description='weak, normal, strong, or pull force in N'),
                         technique=STR('flat, bank, sliding or angled'), consistency=NUM('0 (beginner) to 1 (pro)'), grip=STR('none, launcher_grip or grip_compass'),
                         profile=OBJ('full profile object instead of the fields above'), opponent_profile=OBJ('opponent profile (default: same as bey)'),
                         n=NUM('launches (default 40)'), bins=NUM('launch window grid size (default 5)'), time=NUM('time limit, seconds'),
                         quality=STR('fast, normal or fine'), stadium=dict(description='stadium'), seed=NUM('random seed'), wait=NUM('seconds to wait')), None),
})

def _versions(a):
    if a.get('note'):
        api.snapshot(a['bey'], a['note'])
    return api.versions(a['bey'])


PART_KEYS = ('name', 'material', 'verdict', 'safety_factor', 'governs', 'contact_mpa', 'bending_mpa', 'yield_mpa', 'msg')
TOOLS.update({
    'durability_check': ('Estimate impact strength per outer part: contact pressure and blade-root bending at a hit force, safety factor against yield, and ok/warn/fail with a fix. '
                         'Force: given, else the hardest hit of a finished battle job, else 60 N.',
                         S(bey=STR('bey id', True), force=NUM('hit force in N'), job=STR('finished battle job id to take hit forces from'), k=NUM('one battle index in that job')),
                         lambda a: (lambda d: dict(d, parts=[{k: p.get(k) for k in PART_KEYS} for p in d['parts']]))(api.durability(a['bey'], a.get('force'), a.get('job'), a.get('k')))),
    'balance_bey': ('Balance corrections for static (center of mass) and dynamic (axis tilt) imbalance: counterweights to add or holes to drill, one or two planes, with the predicted residual. '
                    'Angles are degrees counterclockwise from +X seen from above.', S(bey=STR('bey id', True)), lambda a: api.balance(a['bey'])),
    'apply_balance': ('Add the counterweight parts of a balance suggestion to the bey and save. Without index, applies the best counterweight suggestion. Returns imbalance before and after.',
                      S(bey=STR('bey id', True), index=NUM('suggestion index from balance_bey')),
                      lambda a: (lambda r: dict(parts=r['parts'], before=r['before'], after=r['after'], msg=r['applied']['msg']))(api.apply_balance(a['bey'], a.get('index')))),
    'list_versions': ('Saved versions of a bey, newest first. Every save keeps the previous config. Pass note to snapshot the current config under that name first.',
                      S(bey=STR('bey id', True), note=STR('snapshot the current config with this note')),
                      _versions),
    'restore_version': ('Restore a saved version. The current config is kept as a version first.', S(bey=STR('bey id', True), version=STR('version id', True)),
                        lambda a: (lambda r: dict(id=r['id'], restored=r['restored'], summary=r.get('summary')))(api.restore_version(a['bey'], a['version']))),
    'diff_versions': ('Config changes (added, removed, changed paths) and stat deltas (mass, diameter, height, wobble rpm, Iz) between two versions. a defaults to the newest version, b to "current".',
                      S(bey=STR('bey id', True), a=STR('version id'), b=STR('version id or "current"')), lambda a: api.diff_versions(a['bey'], a.get('a'), a.get('b', 'current'))),
    'compare_beys': ('Side-by-side stats for 2 or more beys (mass, diameter, height, center of mass height, Iz, I⊥, ratio, wobble rpm, imbalance, tip, materials) with the winner per metric.',
                     S(beys=ARR('bey ids', dict(type='string'), req=True)),
                     lambda a: (lambda r: dict(r, metrics=[{k: v for k, v in m.items() if k != 'values'} for m in r['metrics']]))(api.compare(a['beys']))),
    'design_report': ('Write a self-contained HTML design report (cover, drawing, parts, mass properties, rules, balance, durability, printability, versions, plus sections from finished battle, stamina, robustness or optimize jobs). Returns the file path.',
                      S(bey=STR('bey id', True), jobs=ARR('finished job ids to include', dict(type='string')), out=STR('output .html path (default $BEYSIM_HOME/reports/)')),
                      lambda a: dict(path=api.report_file(a['bey'], dict(jobs=a.get('jobs')), a.get('out')))),
    'pack_bey': ('Write a .bey share package (bey.toml, part files, manifest with checksums). Returns the file path.',
                 S(bey=STR('bey id', True), out=STR('output .bey path (default $BEYSIM_HOME/packages/)')), lambda a: dict(path=api.pack_file(a['bey'], a.get('out')))),
    'unpack_bey': ('Open a .bey share package as a new bey with a fresh id. Never overwrites an existing bey.',
                   S(path=STR('path to the .bey file', True), name=STR('rename the new bey')),
                   lambda a: (lambda r: dict(id=r['id'], name=r['cfg'].get('name'), summary=r.get('summary'), manifest=r['manifest']))(api.unpack(a['path'], a.get('name')))),
})


def compact(j, detail=False):
    if j['state'] != 'done' or detail:
        return j
    r = dict(j['result'])
    if 'results' in r:
        r['results'] = [dict(winner=None if x['winner'] is None else x['beys'][x['winner']], finish=x['finish'], time=x['time'], hits=x['hits'],
                             peak_impact=max([i['peak'] for i in x['impacts']], default=0), moves=len(x['moves'])) for x in r['results']]
    for row in r.get('rows', []):
        row.pop('series', None); row.pop('cfg', None)
    return dict(j, result=r)


def call(name, a):
    if name.startswith('run_'):
        kind = name[4:]
        params = {k: v for k, v in a.items() if k not in ('wait', 'detail')}
        j = api.start_job(kind, params)
        return compact(api.wait(j['id'], a.get('wait', 300)), a.get('detail'))
    if name == 'get_job':
        return compact(api.wait(a['job_id'], a.get('wait', 0)), a.get('detail'))
    return TOOLS[name][2](a)


def tool_list():
    return [dict(name=k, description=v[0], inputSchema=v[1]) for k, v in TOOLS.items()]


def handle(msg):
    m, mid = msg.get('method'), msg.get('id')
    if m == 'initialize':
        res = dict(protocolVersion=msg.get('params', {}).get('protocolVersion', '2025-06-18'), capabilities=dict(tools={}),
                   serverInfo=dict(name='beysim', version='1.0'),
                   instructions='beysim designs and simulates beyblades. Start with list_beys or library. Sims take seconds to minutes; run_* tools wait up to `wait` seconds, then return a job id for get_job.')
    elif m == 'tools/list':
        res = dict(tools=tool_list())
    elif m == 'tools/call':
        p = msg['params']
        try:
            if p['name'] not in TOOLS:
                raise ValueError(f'unknown tool {p["name"]}')
            data = call(p['name'], p.get('arguments') or {})
            res = dict(content=[dict(type='text', text=json.dumps(data, default=str))])
        except Exception as e:
            res = dict(content=[dict(type='text', text=f'{type(e).__name__}: {e}')], isError=True)
            traceback.print_exc(file=sys.stderr)
    elif m == 'ping':
        res = {}
    elif mid is None:
        return None
    else:
        return dict(jsonrpc='2.0', id=mid, error=dict(code=-32601, message=f'method not found: {m}'))
    return None if mid is None else dict(jsonrpc='2.0', id=mid, result=res)


def serve():
    real = sys.stdout
    sys.stdout = sys.stderr
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            real.write(json.dumps(dict(jsonrpc='2.0', id=None, error=dict(code=-32700, message='parse error'))) + '\n'); real.flush()
            continue
        r = handle(msg)
        if r is not None:
            real.write(json.dumps(r, default=str) + '\n')
            real.flush()


if __name__ == '__main__':
    serve()
