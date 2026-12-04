import json, sys, traceback
import api
import livelink
import matches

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
    'catalog_beys': ('Search the stock catalog: Metal Saga (277 beys), Burst (911 beys, every generation, Takara Tomy and Hasbro) and Beyblade X (296 beys, Basic, Unique and Custom Line) by name, part, generation or series.', S(query=STR('search text'), system=STR('metal, burst or x')), lambda a: api.catalog_beys(a.get('query', ''), a.get('system'))),
    'create_from_catalog': ('Create a workspace bey from a catalog stock bey (published part weights, approximated shapes, modeled gimmicks).', S(id=STR('catalog id or name', True), name=STR('new name')),
                            lambda a: api.create_from_catalog(a['id'], a.get('name'))),
    'catalog_parts': ('List stock parts with weights. Metal Saga: tip, track, wheel, ring. Burst: layer, disc, frame, driver, ring, chassis, chip, weight, blade, armor. X: blade, main_blade, metal_blade, assist_blade, over_blade, lock_chip, ratchet, bit.', S(kind=STR('part kind'), query=STR('search text')), lambda a: api.catalog_parts(a.get('kind'), a.get('query', ''))),
    'swap_part': ('Swap a stock part into a bey of the same system.', S(bey=STR('bey id', True), kind=STR('Metal: tip, track, wheel, ring. Burst: layer, disc, frame, driver, ring, chassis, chip, weight, blade, armor. X: blade, main_blade, metal_blade, assist_blade, over_blade, lock_chip, ratchet, bit', True), name=STR('stock part name, e.g. RF, C145, Storm, Xtreme, Valkyrie', True)),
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
    'run_revisions': ('Battle two versions of one bey against each other. a defaults to the newest version that differs from the current design, b to "current".',
                      S(bey=STR('bey id', True), a=STR('version id'), b=STR('version id or "current"'), n=NUM('battles (default 8)'), time=NUM('seconds per battle'),
                        stadium=dict(description='stadium'), wait=NUM('seconds to wait')), None),
    'link_folder': ('Watch a CAD export folder for a bey. Each saved file replaces the part with the same name (or the part given in map), saves a version, runs rule and fit checks and battles the previous version n times. Events appear in link_status.',
                    S(bey=STR('bey id', True), dir=STR('folder path', True), map=OBJ('file name to part name'), n=NUM('battles per change, 0 to skip (default 4)')),
                    lambda a: (livelink.start(), livelink.link(a['bey'], a['dir'], a.get('map'), a.get('n', 4)))[1]),
    'link_status': ('Live link folder and recent events (re-imported parts, version, check, fit, battle job id) for a bey.', S(bey=STR('bey id', True)), lambda a: livelink.status(a['bey'])),
    'unlink_folder': ('Stop watching the CAD export folder of a bey.', S(bey=STR('bey id', True)), lambda a: livelink.unlink(a['bey'])),
    'log_match': ('Log real matches between two beys: wins per side by finish (ring-out, burst, spin, xtreme), draws, stadium and optional launch rpm.',
                  S(a=STR('bey id', True), b=STR('bey id', True), stadium=STR('stadium name (default classic)'), wins=OBJ('{"a": {"ring-out": 2}, "b": {"burst": 1}}', True),
                    draws=NUM('draws'), rpm_a=NUM('launch rpm of a'), rpm_b=NUM('launch rpm of b'), date=STR('YYYY-MM-DD'), note=STR('note')),
                  lambda a: matches.log_match(a)),
    'list_matches': ('Real matches logged so far.', S(), lambda a: matches.list_matches()),
    'delete_match': ('Delete a logged real match.', S(id=STR('match id', True)), lambda a: matches.delete_match(a['id'])),
    'run_match_compare': ('Simulate every logged matchup and compare: real win rate with 95% interval, sim win rate, difference and finish counts.',
                          S(ids=ARR('match ids (default all)'), n=NUM('battles per matchup (default 8)'), time=NUM('seconds per battle'), wait=NUM('seconds to wait')), None),
    'run_match_fit': ('Tune tip friction (tip_scale), stadium grip and bounciness (restitution) so the logged real results are most likely. Save the result with apply_media_fit, passing its apply, stadium and save_as as name.',
                      S(ids=ARR('match ids (default all)'), fit=ARR('settings to tune'), n=NUM('battles per matchup per try'), budget=NUM('tries'), wait=NUM('seconds to wait')), None),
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
    'compare_beys': ('Side-by-side stats for 2 or more beys (mass, diameter, height, center of mass height, Iz, I⊥, ratio, wobble rpm, imbalance, tip, materials) with a definition per metric.',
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


TOOLS.update({
    'get_prefs': ('App preferences (sim defaults, units, theme, keymap and more) with the schema: type, default, range and description per key.',
                  S(), lambda a: dict(prefs=api.prefs(), schema=api.prefs_schema())),
    'set_prefs': ('Change preferences. patch: {"sim.quality": "fast", "sim.time": 90}. null resets a key. Values are validated against the schema.',
                  S(patch=OBJ('preference keys and values', True)), lambda a: api.set_prefs(a['patch'])),
    'get_logs': ('Recent app log lines: server errors with tracebacks, client errors, failed jobs and crash notices.', S(n=NUM('lines (default 100)')),
                 lambda a: api.logs(int(a.get('n', 100)))),
})


WEAR_P = dict(battles=NUM('battles to wear through (default 20)'), checkpoints=NUM('worn states to re-test (default 4)'), opponent=dict(description='opponent bey: wear comes from battles against it and win rate is tracked'),
              job=STR('finished battle job id: take the per-battle contact work from its results'), n=NUM('runs per checkpoint (default 1)'), time=NUM('seconds per run (default 60)'),
              launch=OBJ('launch settings'), quality=STR('fast, normal or fine (default fast)'), stadium=dict(description='stadium'), seed=NUM('random seed'))
TOOLS.update({
    'run_wear': ('Tip wear over a tournament: Archard wear (V = k F s / H) from the sliding distance and normal force the tips see in sims. Re-tests stamina at each worn state. '
                 'Returns plot-ready series per battle number (wear_mm3, height_loss_mm, flat_mm, contact_radius_mm, friction, stamina_s, final_rpm, win_rate), final geometry and the stamina effect.',
                 S(bey=STR('bey id', True), wait=NUM('seconds to wait'), **WEAR_P), None),
    'apply_wear': ('Create a worn copy of a bey (new id) with tips cut down to the wear after N battles. Runs the wear series first.',
                   S(bey=STR('bey id', True), name=STR('name for the worn copy'), **WEAR_P),
                   lambda a: (lambda r: dict(id=r['id'], name=r['cfg'].get('name'), wear=r['wear']))(api.apply_wear(a['bey'], {k: v for k, v in a.items() if k not in ('bey', 'name')}, a.get('name')))),
})

RULESET_DOC = 'ruleset id from list_rulesets (wbo, wbo-limited, wbo-4d, wbo-2pt-ko, no-4d, takara-only, hasbro-only, open, or a saved one) or a full ruleset object'
DECK_DOC = 'bey refs: workspace bey id, catalog id or name, or a combo {"wheel", "ring", "track", "tip"} of stock part names'
COMPETE_P = dict(ruleset=dict(description=RULESET_DOC), pool=dict(description='"all" (default: every legal catalog bey), "top30", a list of refs, or {"top": n, "tags": ["attack", "Metal Fury", "4D System", "hasbro"], "ids": [...], "designs": true}'),
                 n=NUM('battles per pair, sides alternate (default 2)'), budget=NUM('most new battles to simulate (default 200); pairs beyond it are sampled'), time=NUM('battle time limit, seconds (default 30)'),
                 quality=STR('fast, normal or fine (default fast)'), stadium=dict(description='stadium (default: the ruleset stadium, bb10 for WBO)'), designs=dict(type='boolean', description='add workspace designs to the pool'),
                 seed=NUM('seed'), battle=STR('override battle type: 3on3, 1on1, p3c1, counter'), to=NUM('override points to win a set'), sets=NUM('override sets to win the match'), wait=NUM('seconds to wait'))


def _compete_job(kind, a):
    j = api.start_job(kind, {k: v for k, v in a.items() if k not in ('wait', 'detail')})
    return compact(api.wait(j['id'], a.get('wait', 300)), a.get('detail'))


TOOLS.update({
    'list_rulesets': ('Competitive rulesets: WBO Metal Fight Standard, Limited and 4D (sourced ban lists with as_of dates), house formats, and saved custom rulesets. Pass id for the full ruleset.',
                      S(id=STR('ruleset id for the full ruleset')), lambda a: api.ruleset(a['id']) if a.get('id') else api.rulesets()),
    'save_ruleset': ('Save a custom ruleset. Fields: id, label, points {over, spin, separation}, match {to, sets}, battle (3on3, 1on1, p3c1, counter), deck_size, duplicates (parts, wheels_bottoms, none), '
                     'banned_parts [{kind: wheel|ring|track|tip|face, name, reason?, source?, as_of?, verified?}], banned_beys, banned_combos [{parts: [...], reason}], allowed_series, allowed_systems, releases (takara, hasbro), '
                     'allow_custom, class (team, metal, open or limits), stadium, launcher {spin_match, allowed, note}, time, notes, source, as_of, verified. Unknown fields and bad values are rejected.',
                     S(spec=OBJ('ruleset object', True)), lambda a: api.save_ruleset(a['spec'])),
    'check_legality': ('Check a deck against a ruleset: per bey and per part violations (banned parts, combos, series, system, release, custom parts) and deck violations (size, duplicate parts) with reasons and sources.',
                       S(deck=ARR(DECK_DOC, req=True), ruleset=dict(description=RULESET_DOC)), lambda a: api.legality(a['deck'], a.get('ruleset'))),
    'run_meta': ('Round-robin meta over a pool of legal beys. Results are cached on disk per bey config and engine version, so reruns only simulate new pairs. '
                 'Returns win-rate matrix, finish breakdown, Bradley-Terry Elo with 95% intervals, S to D tier list and the best counters for each bey.', S(**COMPETE_P), None),
    'build_deck': ('Best legal decks against the meta: match win probability by dynamic programming over game states under the ruleset match length, battle type and deck order rules, '
                   'as the expected value against the field or the worst case (objective maximin). Uses meta (a finished run_meta job id) or runs one first.',
                   S(meta=STR('finished run_meta job id'), include=ARR('refs that must be in the deck (must be in the meta pool)'), field=OBJ('opponent weights {bey id: weight}; default by rating'),
                     objective=STR('expected or maximin'), candidates=NUM('top beys considered (default 10)'), field_decks=NUM('opponent decks (default 6)'), top=NUM('decks returned (default 10)'), **COMPETE_P),
                   lambda a: _compete_job('deck', a)),
    'simulate_match': ('Play a full rules-accurate match between two decks with the physics engine: battle order by battle type, points by finish, draws replayed, first to N, sets. Returns a battle-by-battle log.',
                       S(a=ARR(DECK_DOC, req=True), b=ARR(DECK_DOC, req=True), ruleset=dict(description=RULESET_DOC), meta=STR('finished run_meta job id for odds and pick strategy'),
                         time=NUM('battle time limit'), quality=STR('fast, normal or fine'), stadium=dict(description='stadium'), seed=NUM('seed'), max_battles=NUM('battle cap (default 30)'),
                         force=dict(type='boolean', description='play even if a deck is illegal'), battle=STR('override battle type'), to=NUM('override points to win'), sets=NUM('override sets'), wait=NUM('seconds to wait')),
                       lambda a: _compete_job('match', a)),
})

MEDIA_FIT_P = dict(beys=ARR('beys in the clip, as ids or launch objects ({"id", "rpm"}); rpm defaults to the measured launch rpm', BEY_ITEM, req=True),
                   rpm_job=dict(description='finished run_media_rpm job id, or one per bey (null for none)'), track_job=STR('finished run_media_track job id'),
                   rpm=dict(description='measured curves instead of jobs: [{"t": [s], "rpm": [...]}] per bey'), spin_time=ARR('measured spin time per bey, seconds'),
                   fit=ARR('parameters: tip_scale, drag, grip, restitution (default tip_scale, plus grip with a video)', dict(type='string')), stadium=dict(description='stadium used'),
                   max_time=NUM('seconds of the clip to compare (default 20)'), budget=NUM('most optimizer evaluations (default 16)'), n=NUM('sims per evaluation (default 1)'),
                   quality=STR('fast, normal or fine (default fast)'), seed=NUM('seed'), wait=NUM('seconds to wait'))
TOOLS.update({
    'run_media_rpm': ('Spin rpm over time from a recording of a spinning bey (wav, m4a, mp3, aac, or the audio of a video): STFT harmonic tracking with a continuity path. '
                      'Returns t, rpm, confidence, launch_rpm, launch_time, spin_time and decay {a, b, c} for d(omega)/dt = -(a + b omega + c omega^2).',
                      S(path=STR('audio or video file', True), contacts=NUM('sound pulses per turn: tip contacts, blades or ring contact points (default 1)'),
                        rpm_hint=NUM('rough launch rpm; detects contacts when contacts is left out'), rpm_min=NUM('lowest rpm (default 300)'), rpm_max=NUM('highest rpm (default 15000)'),
                        harmonics=NUM('harmonics summed (default 6)'), wait=NUM('seconds to wait')), None),
    'run_media_track': ('Track 1 or 2 beys in a top-down stadium video (mp4, mov, webm). Returns per-bey x, y (stadium mm, +y up), r, speed (m/s) at video fps, collisions, ring_out and still_from times.',
                        S(path=STR('video file', True), circle=OBJ('stadium circle {cx, cy, r_px, r_mm} in video pixels; found automatically when left out'), r_mm=NUM('stadium radius in mm (default 200)'),
                          seeds=ARR('start positions [[x_px, y_px], ...] in video pixels, one per bey'), n_beys=NUM('beys to track (default 2)'),
                          background=STR('median (default) or start: use the first frames as the empty stadium when a bey sits still for most of the clip'),
                          bey_mm=NUM('bey radius in mm (default 22)'), max_side=NUM('analysis width in pixels (default 480)'), wait=NUM('seconds to wait')), None),
    'run_media_fit': ('Fit physics to a real clip: simulates the same matchup and launch and tunes tip friction scale, air drag, stadium grip and contact damping (restitution) '
                      'to match the measured rpm decay, spin time, radius-over-time distribution and collision count. Returns fitted values, before and after loss and series, and apply.',
                      S(**MEDIA_FIT_P), None),
    'apply_media_fit': ('Apply a run_media_fit or run_match_fit result: tip scales go into the saved calibration, grip and damping into a saved stadium, drag into each bey.',
                        S(apply=OBJ('the apply object of a run_media_fit result', True), stadium=dict(description='stadium the clip used'), name=STR('saved stadium name (default calibrated)')),
                        lambda a: api.media_apply(a['apply'], a.get('stadium'), a.get('name', 'calibrated'))),
})

TOOLS.update({
    'cad_solve': ('Solve a 2D constraint sketch. sketch: {entities: [{id, type: point|line|circle|arc|rect|polygon, p|c|r|a|n|rot, construction?}], constraints: [{type, a, b?, value?, axis?, about?, at?}]}. '
                  'Constraint types: coincident, horizontal, vertical, parallel, perpendicular, tangent, equal, distance, radius, diameter, angle, fix, concentric, point_on, symmetric. '
                  'Refs: entity id, "<line>.p0|p1", "<circle|arc|polygon>.c", "<arc>.start|end", "<rect>.p0..p3|e0..e3", "<polygon>.vK|eK", origin, x_axis, y_axis. Returns the solved sketch with solve {dof, status, redundant, residual}.',
                  S(sketch=OBJ('sketch', True), variables=OBJ('variables for =expressions')), lambda a: api.cad_solve(a['sketch'], a.get('variables'))),
    'cad_build': ('Rebuild one part from its feature history (or the features given) and report each feature: ok, volume, sketch DOF, or the error on the failing feature. '
                  'Features: sketch, extrude, revolve, cut, hole, fillet, chamfer, shell, pattern, mirror, boolean. rollback builds only the first N.',
                  S(bey=STR('bey id', True), part=STR('part name', True), features=ARR('feature list, as in bey.toml parts.<name>.features'), rollback=NUM('build only the first N features'), faces=NUM('mesh face budget (default 60000)')),
                  lambda a: {k: v for k, v in api.cad_build(a['bey'], a['part'], a.get('features'), a.get('rollback'), int(a.get('faces', 60000))).items() if k != 'mesh'}),
    'export_step': ('Write a STEP file (AP214) of the whole bey (one named solid per part) or one part. Returns {path, parts, open_meshes}.',
                    S(bey=STR('bey id', True), part=STR('one part only'), out=STR('output file')), lambda a: api.export_step(a['bey'], a.get('part'), a.get('out'))),
    'interference': ('Fit check: pairwise overlap volume and minimum clearance between parts, flagging overlaps and gaps tighter than the print tolerance, with locations.',
                     S(bey=STR('bey id', True), tolerance=NUM('print tolerance in mm (default 0.15)')), lambda a: api.interference(a['bey'], a.get('tolerance', .15))),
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


MFG_PROC = 'binder_jet, bound_fdm (BASF Ultrafuse 316L), metal_x (Markforged), mim, lpbf (SLM/DMLS), sla, fdm, sls; default: each part\'s own process'


def _fea_tool(a):
    j = api.start_job('fea', {k: v for k, v in a.items() if k not in ('wait', 'detail')})
    r = api.wait(j['id'], a.get('wait', 300))
    if r.get('result') and not a.get('detail'):
        r = dict(r, result=dict(r['result'], parts=[{k: v for k, v in p.items() if k != 'surface'} for p in r['result']['parts']]))
    return r


TOOLS.update({
    'fea_analysis': ('Linear-elastic FEA (quadratic tetrahedra) per part or whole bey: clamped at the shaft bore and mating faces, the hardest battle hit at its contact point and normal, '
                     'plus centrifugal load at rpm. Returns max von Mises stress, safety factor vs yield, displacement, hot spots and fatigue life in battles (Goodman + Basquin S-N + Miner, sourced constants). '
                     'detail=true adds per-vertex stress, displacement and safety arrays on a surface mesh.',
                     S(bey=STR('bey id', True), part=STR('one part (default all)'), rpm=NUM('spin rpm (default 6500)'), force=NUM('hit force N (default: hardest hit in job, else 60)'),
                       job=STR('finished battle job id for hit force, location and hit count'), quality=STR('fast, normal (default) or fine'),
                       hits_per_battle=NUM('hits per battle without a job (default 20)'), wait=NUM('seconds to wait'), detail=dict(type='boolean', description='include surface arrays')), _fea_tool),
    'orient_part': ('Best print orientations per part: sphere and flat-face candidates scored on overhang area, support volume, build height, plate contact and supports on critical surfaces (tip contact, attack faces). '
                    'Each candidate has down vector, 3x3 rotation and scores.',
                    S(bey=STR('bey id', True), part=STR('one part (default all)'), process=STR(MFG_PROC), top=NUM('candidates per part (default 5)')),
                    lambda a: api.orient(a['bey'], a.get('part'), a.get('process'), 160, int(a.get('top', 5)))),
    'manufacture_plan': ('Manufacturing plan per part: process, sinter shrink compensation (anisotropic X/Y vs Z with sources), best orientation, support volume, machining stock and a machining operation list with tolerances.',
                         S(bey=STR('bey id', True), process=STR(MFG_PROC), stock=NUM('machining stock in mm (default per process)'), part=STR('one part (default all)')),
                         lambda a: api.manufacture_plan(a['bey'], a.get('process'), a.get('stock'), a.get('part'))),
    'manufacture_pack': ('Write a manufacturing zip: per part a shrink-compensated, oriented print STL, supports STL, build 3MF, finished STL and a JSON + markdown traveler with FEA safety factors. Returns {file}.',
                         S(bey=STR('bey id', True), process=STR(MFG_PROC), stock=NUM('machining stock mm'), fea=dict(type='boolean', description='run FEA for the traveler (default true)'),
                           job=STR('battle job id for FEA loads'), out=STR('zip path (default $BEYSIM_HOME/manufacture/<bey>-<process>.zip)')),
                         lambda a: api.manufacture_pack(a['bey'], a.get('process'), a.get('stock'), a.get('fea', True), 'fast', a.get('job'),
                                                        a.get('out') or str(api.HOME / 'manufacture' / f"{a['bey']}-{a.get('process') or 'auto'}.zip"))),
})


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
