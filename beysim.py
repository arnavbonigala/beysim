#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def out(a, data, text=None):
    if a.json or text is None:
        print(json.dumps(data, indent=2, default=str))
    else:
        print(text(data))


def kv(items):
    d = {}
    for it in items or []:
        k, v = it.split('=', 1)
        try:
            v = json.loads(v)
        except ValueError:
            pass
        d[k] = v
    return d


def bey_list(a):
    beys = []
    rpms = [float(x) for x in a.rpm.split(',')] if a.rpm else []
    styles = a.style.split(',') if a.style else []
    moves = dict(m.split(':', 1) for m in a.moves or [])
    for i, bid in enumerate(a.beys):
        b = dict(id=bid)
        if rpms:
            b['rpm'] = rpms[min(i, len(rpms) - 1)]
        if styles:
            b['style'] = styles[min(i, len(styles) - 1)]
        if a.tilt is not None:
            b['tilt'] = a.tilt
        if str(i) in moves or bid in moves:
            b['moves'] = moves.get(str(i), moves.get(bid))
        beys.append(b)
    return beys


def sim_params(a):
    st = dict(preset=a.stadium, **kv(a.stadium_opt)) if a.stadium_opt else a.stadium
    return dict(beys=bey_list(a), n=a.n, time=a.time, stadium=st, quality=a.quality, seed=a.seed, judge=a.judge)


def progress(a):
    if a.json or a.quiet:
        return None
    return lambda d, t: print(f'\r{d}/{t} simulations', end='' if d < t else '\n', file=sys.stderr, flush=True)


def t_check(c):
    return c['report']


def t_battle(r):
    s = r['summary']
    lines = []
    for i, x in enumerate(r['results']):
        if x['winner'] is None:
            w = f'draw ({x["finish"]})'
        elif x['finish'].startswith('time'):
            w = f'{x["beys"][x["winner"]]} wins on spin at the time limit'
        else:
            out_ = ', '.join(f'{e["name"]} {e["how"]}' for e in x['eliminations'])
            w = f'{x["beys"][x["winner"]]} wins ({out_})'
        lines.append(f'battle {i + 1}: {w} at {x["time"]}s, {x["hits"]} hits')
    lines.append('')
    for b in s['beys']:
        fin = ', '.join(f'{k} {v}' for k, v in b['finishes'].items())
        lines.append(f'{b["name"]}: {b["wins"]} wins ({b["win_rate"] * 100:.0f}%), {b["points"]} points{"  [" + fin + "]" if fin else ""}')
    lines.append(f'draws {s["draws"]}, average {s["avg_time"]}s and {s["avg_hits"]} hits, peak impact {s["peak_impact"]} N')
    return '\n'.join(lines)


def t_stamina(r):
    return '\n'.join(f'{x["name"]}: {x["avg_time"]}s average spin ({x["min_time"]} to {x["max_time"]}), drifts {x["avg_drift"]} mm from center'
                     for x in sorted(r['rows'], key=lambda x: -x['avg_time']))


def t_tourn(r):
    return '\n'.join(f'{i + 1}. {s["name"]}: {s["points"]} points, {s["wins"]}/{s["games"]} wins' for i, s in enumerate(r['standings']))


def t_sweep(r):
    lines = []
    for row in r['rows']:
        s = row['summary']
        if 'beys' in s:
            lines.append(f'{r["path"]} = {row["value"]}: ' + ', '.join(f'{b["name"]} {b["win_rate"] * 100:.0f}%' for b in s['beys']) + f', draws {s["draws"]}')
        else:
            lines.append(f'{r["path"]} = {row["value"]}: {s["avg_time"]}s')
    return '\n'.join(lines)


def t_combos(r):
    return '\n'.join(f'{"   " if x["legal"] else "ILLEGAL "}{x["label"]}: {x["mass"]} g, {x["diameter"]} mm, stamina {x["stamina_time"]}s'
                     + (f', wins {x["win_rate"] * 100:.0f}%' if 'win_rate' in x else '') for x in r['rows'])


def t_optimize(r):
    lines = []
    for x in r['rows'][:10]:
        kn = ', '.join(f'{k}={v}' for k, v in x['knobs'].items())
        if x['legal']:
            extra = (f', stamina {x["stamina_time"]}s' if 'stamina_time' in x else '') + (f', wins {x["win_rate"] * 100:.0f}%' if 'win_rate' in x else '')
            lines.append(f'{x["rank"]:>3}. {kn}: score {x["score"]} ± {x["std"]}{extra}, {x["mass"]} g, {x["diameter"]} mm')
        else:
            lines.append(f'  rejected {kn}: {"; ".join(x["reasons"])}')
    lines.append(f'{r["evaluated"]} simulated, {r["rejected"]} rejected without simulating, {r["sims"]} simulations')
    lines.append('sensitivity: ' + ', '.join(f'{k} {v:+.2f}' if v is not None else f'{k} flat' for k, v in r['sensitivity'].items()))
    if r.get('saved'):
        lines.append(f'saved the best design as {r["saved"]}')
    return '\n'.join(lines)


def t_durability(r):
    return f'{r["verdict"].upper()} at {r["force"]:g} N ({r["force_source"]})\n' + '\n'.join(f'  {p["verdict"].upper():5} {p["msg"]}' for p in r['parts']) + f'\n{r["note"]}'


def t_diff(r):
    lines = [f'{r["a"]} -> {r["b"]}']
    lines += [f'  {c["kind"]:8} {c["path"]}: ' + (f'{c["old"]} -> {c["new"]}' if c['kind'] == 'changed' else str(c.get('new', c.get('old')))) for c in r['changes']]
    lines += [f'  {k}: {v["a"]} -> {v["b"]} ({v["delta"]:+g})' for k, v in r['stats'].items()]
    return '\n'.join(lines)


def t_compare(r):
    lines = ['metric'.ljust(24) + ''.join(b['id'][:18].ljust(20) for b in r['beys']) + 'winner']
    for m in r['metrics']:
        lines.append(m['label'][:23].ljust(24) + ''.join(str(m['values'][b['id']]).ljust(20) for b in r['beys']) + (m['winner'] or ''))
    lines.append('tip'.ljust(24) + ''.join((f'{b["tip"]["type"]} {b["tip"]["size_mm"]} mm' if b['tip'] else '-').ljust(20) for b in r['beys']))
    return '\n'.join(lines)


def t_launchers(r):
    lines = [f'{k:18} {v["label"]:26} {v["kind"]:8} {"/".join(v["spins"]):11} up to {v["max_rpm"]} rpm' for k, v in r['launchers'].items()]
    lines += ['', 'grips: ' + ', '.join(r['grips']), 'pulls: ' + ', '.join(f'{k} ({v["force"]} N)' for k, v in r['pulls'].items()),
              'techniques: ' + ', '.join(f'{k} ({v["label"]})' for k, v in r['techniques'].items())]
    return '\n'.join(lines)


def t_robust(r):
    pr = r['profile']
    head = f'{r["bey"]} over {r["n"]} launches: {pr["launcher"]}, {pr["pull"]} pull, {pr["technique"]}, consistency {pr["consistency"]}, {pr["grip"]}'
    if r['mode'] == 'battle':
        body = [f'vs {r["opponent"]}: win rate {r["win_rate"]:.0%} (95% CI {r["ci"][0]:.0%} to {r["ci"][1]:.0%}), {r["wins"]} W {r["draws"]} D {r["losses"]} L']
    else:
        body = ['spin time ' + ', '.join(f'{k} {v} s' for k, v in r['spin_time'].items())]
    body += ['drivers: ' + ', '.join(f'{x["variable"]} {x["effect"]:+.2f}' for x in r['sensitivity'])]
    w = r['window']
    body += [f'launch window ({w["metric"]}, rows tilt {w["tilt_edges"][0]} to {w["tilt_edges"][-1]} deg, cols rpm {w["rpm_edges"][0]} to {w["rpm_edges"][-1]}):']
    body += ['  ' + ' '.join('  .  ' if v is None else f'{v:5.2f}' for v in row) for row in w['value']]
    return '\n'.join([head] + body)


def t_stadium(r):
    sec = r['section']
    lines = [f'{r["spec"].get("label", "stadium")}: radius {r["radius"]} mm, depth {r["depth"]} mm, wall {r["wall"]} mm, shape {r["spec"]["shape"]}']
    lines += [f'  {x["type"]}: ' + ', '.join(f'{k} {v}' for k, v in x.items() if k != 'type') for x in r['features']]
    lines += ['cross-section (r mm: z mm): ' + ', '.join(f'{x:g}: {z:.1f}' for x, z in sec[::max(1, len(sec) // 12)])]
    return '\n'.join(lines + ([f'source: {r["spec"]["source"]}'] if r['spec'].get('source') else []))

def main(argv=None):
    for st in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(st, 'reconfigure'):
            st.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(prog='beysim', description='Design, check, battle and export beyblades. Add --json to any command for machine-readable output.')
    ap.add_argument('--json', action='store_true', help='print JSON')
    ap.add_argument('-q', '--quiet', action='store_true')
    sp = ap.add_subparsers(dest='cmd', required=True)

    g = sp.add_parser('gui', help='open the app')
    g.add_argument('--port', type=int, default=8765)
    g.add_argument('--no-browser', action='store_true')
    sp.add_parser('mcp', help='run as an MCP server over stdio for AI agents')
    sp.add_parser('library', help='list part templates, materials, processes, rulesets and stadiums')
    sp.add_parser('list', help='list beys in the workspace')
    s = sp.add_parser('show', help='show a bey'); s.add_argument('bey')
    c = sp.add_parser('check', help='rules, balance and printability'); c.add_argument('bey'); c.add_argument('--rules', help='team, metal, open, or JSON')
    e = sp.add_parser('export', help='print-ready STLs and a report'); e.add_argument('bey'); e.add_argument('-o', '--out'); e.add_argument('--keep-orientation', action='store_true')
    n = sp.add_parser('new', help='create a bey'); n.add_argument('name', nargs='?'); n.add_argument('--preset'); n.add_argument('--copy'); n.add_argument('--catalog', help='stock bey id or name from the catalog command')
    ca = sp.add_parser('catalog', help='search the Metal Saga catalog of stock beys or parts'); ca.add_argument('query', nargs='?', default=''); ca.add_argument('--parts', choices=['tip', 'track', 'wheel', 'ring'], help='list stock parts of this kind instead of beys')
    sw_ = sp.add_parser('swap', help='swap a stock part into a bey'); sw_.add_argument('bey'); sw_.add_argument('kind', choices=['tip', 'track', 'wheel', 'ring']); sw_.add_argument('name')
    d = sp.add_parser('delete', help='delete a bey'); d.add_argument('bey')
    im = sp.add_parser('import', help='import files, a ZIP, a folder of parts, or a Printables / direct link')
    im.add_argument('sources', nargs='+'); im.add_argument('--name'); im.add_argument('--files', help='comma-separated Printables file ids')
    se = sp.add_parser('search', help='search Printables for designs'); se.add_argument('query', nargs='?', default='beyblade'); se.add_argument('--limit', type=int, default=20); se.add_argument('--offset', type=int, default=0)

    def sim_args(p, n_default, t_default):
        p.add_argument('beys', nargs='+', help='bey ids or folders')
        p.add_argument('-n', type=int, default=n_default, help='runs per matchup')
        p.add_argument('--time', type=float, default=t_default, help='time limit in seconds')
        p.add_argument('--rpm', help='launch rpm, one value or one per bey (e.g. 6500,7900)')
        p.add_argument('--style', help='attack, stamina, defense or random; one or one per bey')
        p.add_argument('--tilt', type=float, help='launch tilt in degrees')
        p.add_argument('--moves', action='append', help='moves for a bey: "0:phantom_step@2,anvil@5" or "azrael:ch5@3"')
        p.add_argument('--stadium', default='classic', help='built-in or saved stadium name, see: beysim stadium list')
        p.add_argument('--stadium-opt', action='append', help='override a stadium setting, e.g. radius=180 depth=25 pockets=3 grip=1.3')
        p.add_argument('--quality', default='normal', choices=['fast', 'normal', 'fine'])
        p.add_argument('--seed', type=int, default=0)
        p.add_argument('--judge', default='spin', choices=['spin', 'draw'], help='how to decide battles that hit the time limit')

    b = sp.add_parser('battle', help='battle 2 to 6 beys'); sim_args(b, 8, 60); b.add_argument('--replays', type=int, default=0)
    st = sp.add_parser('stamina', help='solo spin test'); sim_args(st, 4, 600)
    to = sp.add_parser('tournament', help='round robin'); sim_args(to, 4, 60)
    sw = sp.add_parser('sweep', help='vary one setting'); sim_args(sw, 6, 60)
    sw.add_argument('--path', required=True, help='setting to vary, e.g. beys.0.rpm, stadium.grip, beys.1.style, time')
    sw.add_argument('--values', required=True, help='comma-separated values')
    sp.add_parser('launchers', help='list Metal Saga launchers, grips, pulls and techniques')
    rb = sp.add_parser('robustness', help='win rate or spin time over many sampled launches, with a launch window')
    rb.add_argument('bey'); rb.add_argument('--opponent'); rb.add_argument('--launcher', default='light_launcher_2')
    rb.add_argument('--pull', default='normal', help='weak, normal, strong or force in N'); rb.add_argument('--technique', default='flat', choices=['flat', 'bank', 'sliding', 'angled'])
    rb.add_argument('--consistency', type=float, default=.7); rb.add_argument('--grip'); rb.add_argument('-n', type=int, default=40)
    rb.add_argument('--time', type=float, default=60); rb.add_argument('--quality', default='normal', choices=['fast', 'normal', 'fine'])
    rb.add_argument('--stadium', default='classic'); rb.add_argument('--seed', type=int, default=0); rb.add_argument('--bins', type=int, default=5)
    co = sp.add_parser('combos', help='rank part combinations')
    co.add_argument('spec', help='JSON file or string: {"bey": id, "alternatives": {part: [spec, ...]}, "opponent": id, "n": 4}')
    op = sp.add_parser('optimize', help='search numeric knobs for the best design')
    op.add_argument('bey')
    op.add_argument('--knob', action='append', required=True, help='path=min:max[:step], e.g. variables.R=17:22 or parts.tip.mass=0.5:2:0.25')
    op.add_argument('--goal', default='stamina', choices=['stamina', 'win_rate', 'weighted'])
    op.add_argument('--opponent', action='append', help='opponent bey for win_rate and weighted (repeatable)')
    op.add_argument('--weight', type=float, default=.5, help='stamina share of the weighted score')
    op.add_argument('--budget', type=int, default=24, help='max simulated candidates')
    op.add_argument('-n', type=int, default=2, help='runs per candidate per test')
    op.add_argument('--time', type=float, default=60, help='stamina time limit in seconds')
    op.add_argument('--battle-time', type=float, help='battle time limit in seconds')
    op.add_argument('--quality', default='fast', choices=['fast', 'normal', 'fine'])
    op.add_argument('--stadium', default='classic')
    op.add_argument('--rules', help='team, metal, open, or JSON')
    op.add_argument('--limit', action='append', help='hard limit, e.g. max_mass=60 max_diameter=44 max_wobble_rpm=900')
    op.add_argument('--seed', type=int, default=0)
    op.add_argument('--save-as', help='save the best design as a new bey with this name')
    cal = sp.add_parser('calibrate', help='fit the friction model to real stopwatch spin times')
    cal.add_argument('measurements', nargs='*', help='bey:rpm:seconds, e.g. stock-attack:7000:31.5')
    cal.add_argument('--reset', action='store_true', help='go back to the default calibration')
    cal.add_argument('--stadium', default='classic')
    du = sp.add_parser('durability', help='impact strength estimate per outer part'); du.add_argument('bey'); du.add_argument('--force', type=float, help='hit force in N (default 60)')
    ba = sp.add_parser('balance', help='counterweights or holes that fix imbalance'); ba.add_argument('bey')
    ba.add_argument('--apply', type=int, nargs='?', const=-1, help='add the counterweights of suggestion N (best one if N is left out)')
    ve = sp.add_parser('versions', help='list, snapshot, diff or restore saved versions'); ve.add_argument('bey')
    ve.add_argument('action', nargs='?', default='list', choices=['list', 'snapshot', 'diff', 'restore']); ve.add_argument('args', nargs='*', help='snapshot: note; diff: [a] [b]; restore: version id')
    cp = sp.add_parser('compare', help='side-by-side stats with a winner per metric'); cp.add_argument('beys', nargs='+')
    rp = sp.add_parser('report', help='self-contained HTML design report'); rp.add_argument('bey'); rp.add_argument('-o', '--out')
    rp.add_argument('--job', action='append', default=[], help='finished job result: a JSON file saved from --json battle/stamina/robustness/optimize output (repeatable)')
    pk = sp.add_parser('pack', help='write a .bey share package'); pk.add_argument('bey'); pk.add_argument('-o', '--out'); pk.add_argument('--thumbnail', help='PNG file to embed')
    up = sp.add_parser('unpack', help='open a .bey share package as a new bey'); up.add_argument('file'); up.add_argument('--name')
    sd = sp.add_parser('stadium', help='list, show or save stadium designs'); sd.add_argument('action', choices=['list', 'show', 'save'])
    sd.add_argument('args', nargs='*', help='show: name or JSON spec; save: name and JSON spec or .json file'); sd.add_argument('--grid', type=int, default=64)
    ap_ = sp.add_parser('api', help='call any api function with JSON arguments (for agents)')
    ap_.add_argument('function'); ap_.add_argument('args', nargs='?', default='{}')

    a = ap.parse_args(argv)
    import api

    if a.cmd == 'gui':
        import server
        server.run(a.port, not a.no_browser)
    elif a.cmd == 'mcp':
        import mcp_server
        mcp_server.serve()
    elif a.cmd == 'library':
        out(a, api.library())
    elif a.cmd == 'list':
        out(a, api.list_beys(), lambda r: '\n'.join(f'{x["id"]:24} {x["name"]}  ({x.get("parts", "?")} parts, {x.get("spin", "?")} spin)' for x in r))
    elif a.cmd == 'show':
        out(a, api.get_bey(a.bey))
    elif a.cmd == 'check':
        r = api.check(a.bey, rules=json.loads(a.rules) if a.rules and a.rules.startswith('{') else a.rules)
        out(a, r, t_check)
        sys.exit(0 if r['ok'] else 1)
    elif a.cmd == 'export':
        r = api.export(a.bey, a.out, not a.keep_orientation)
        out(a, r, lambda r: f'wrote {len(r["files"])} files to {r["folder"]}' + ('' if r['ok'] else ' (check reports errors, see REPORT.md)'))
    elif a.cmd == 'new':
        if a.catalog:
            r = api.create_from_catalog(a.catalog, a.name)
        else:
            if not a.name:
                sys.exit('give a name, or use --catalog')
            r = api.create_bey(a.name, a.preset, a.copy)
        out(a, r, lambda r: f'created {r["id"]}')
    elif a.cmd == 'catalog':
        if a.parts:
            out(a, api.catalog_parts(a.parts, a.query), lambda r: '\n'.join(f'{x["name"]:28} {x["weight"] or "?":>5} g  {x["gimmick"]}' for x in r))
        else:
            out(a, api.catalog_beys(a.query), lambda r: '\n'.join(f'{x["id"]:44} {x["series"] or "":14} {x["type"] or "":8} {x["spin"]}' for x in r) + f'\n{len(r)} beys')
    elif a.cmd == 'swap':
        out(a, api.swap_part(a.bey, a.kind, a.name), lambda r: f'{r["id"]}: swapped in {a.kind} {a.name}')
    elif a.cmd == 'delete':
        out(a, api.delete_bey(a.bey), lambda r: f'deleted {r["deleted"]}')
    elif a.cmd == 'import':
        if len(a.sources) == 1 and a.sources[0].startswith(('http://', 'https://')):
            r = api.import_url(a.sources[0], a.name, a.files.split(',') if a.files else None)
        else:
            paths = []
            for s_ in a.sources:
                p = Path(s_)
                paths += sorted(x for x in p.iterdir() if x.is_file()) if p.is_dir() else [p]
            r = api.import_paths(paths, a.name)
        out(a, r, lambda r: f'imported {r["id"]} with {len(r["cfg"]["parts"])} parts' + (' (parts were laid out for printing: centered and stacked in file order, check the stack)' if r['import_info']['laid_out'] else ''))
    elif a.cmd == 'search':
        out(a, api.search_designs(a.query, a.limit, a.offset), lambda r: f'{r["total"]} results\n' + '\n'.join(f'{x["name"]}  by {x["author"]}  [{x["license"]}]\n  {x["url"]}' for x in r['items']))
    elif a.cmd in ('battle', 'stamina', 'tournament'):
        p = sim_params(a)
        if a.cmd == 'battle':
            p['replays'] = a.replays
            r = api.battle(p, progress(a))
        elif a.cmd == 'stamina':
            r = api.stamina(p, progress(a))
        else:
            p['beys'] = a.beys
            r = api.tournament(p, progress(a))
        if a.json:
            r = {k: ([api._strip(x) for x in v] if k == 'results' else v) for k, v in r.items()}
        out(a, r, {'battle': t_battle, 'stamina': t_stamina, 'tournament': t_tourn}[a.cmd])
    elif a.cmd == 'sweep':
        vals = [json.loads(v) if v.replace('.', '', 1).replace('-', '', 1).isdigit() else v for v in a.values.split(',')]
        out(a, api.sweep(dict(base=sim_params(a), path=a.path, values=vals), progress(a)), t_sweep)
    elif a.cmd == 'combos':
        spec = json.loads(Path(a.spec).read_text(encoding='utf-8') if Path(a.spec).exists() else a.spec)
        out(a, api.combos(spec, progress(a)), t_combos)
    elif a.cmd == 'optimize':
        p = dict(bey=a.bey, knobs=a.knob, goal=a.goal, opponents=a.opponent or [], weight=a.weight, budget=a.budget, n=a.n, time=a.time,
                 quality=a.quality, stadium=a.stadium, rules=json.loads(a.rules) if a.rules and a.rules.startswith('{') else a.rules,
                 limits=kv(a.limit), seed=a.seed, save_as=a.save_as)
        if a.battle_time:
            p['battle_time'] = a.battle_time
        r = api.optimize(p, progress(a))
        if a.json:
            for row in r['rows']:
                row.pop('cfg', None)
        out(a, r, t_optimize)
    elif a.cmd == 'calibrate':
        if a.reset:
            out(a, api.reset_calibration(), lambda r: f'calibration reset: {r}')
        elif not a.measurements:
            out(a, api.get_calibration(), lambda r: f'current calibration: {r}')
        else:
            meas = [dict(bey=m.rsplit(':', 2)[0], rpm=float(m.rsplit(':', 2)[1]), seconds=float(m.rsplit(':', 2)[2])) for m in a.measurements]
            out(a, api.calibrate(dict(measurements=meas, stadium=a.stadium), progress(a)), lambda r: f'saved calibration {r["calibration"]}\n' + '\n'.join(f'  {x["setting"]} {x["value"]}: error {x["rms_log_error"]}' for x in r['table']))
    elif a.cmd == 'stadium':
        spec = lambda x: json.loads(Path(x).read_text(encoding='utf-8') if Path(x).is_file() else x) if x.lstrip().startswith('{') or Path(x).is_file() else x
        if a.action == 'list':
            out(a, api.list_stadiums(), lambda r: '\n'.join(f'{x["name"]:16} {"built-in" if x["builtin"] else "saved":9} {x["label"]}' for x in r))
        elif a.action == 'show':
            out(a, api.stadium_profile(spec(a.args[0]) if a.args else None, a.grid), t_stadium)
        else:
            if len(a.args) != 2:
                sys.exit('usage: beysim stadium save NAME SPEC_JSON_OR_FILE')
            out(a, api.save_stadium(a.args[0], spec(a.args[1])), lambda r: f'saved stadium {r["name"]}')
    elif a.cmd == 'durability':
        out(a, api.durability(a.bey, a.force), t_durability)
    elif a.cmd == 'balance':
        if a.apply is None:
            out(a, api.balance(a.bey), lambda r: r['msg'] + ''.join(f'\n  [{x["index"]}] {x["msg"]} Leaves {x["residual"]["imbalance_gmm"]} g·mm, {x["residual"]["axis_tilt"]}°.' for x in r['suggestions']))
        else:
            out(a, api.apply_balance(a.bey, None if a.apply < 0 else a.apply), lambda r: f'added {", ".join(r["parts"])}: imbalance {r["before"]["imbalance_gmm"]} to {r["after"]["imbalance_gmm"]} g·mm, tilt {r["before"]["axis_tilt"]} to {r["after"]["axis_tilt"]}°')
    elif a.cmd == 'versions':
        if a.action == 'snapshot':
            out(a, api.snapshot(a.bey, ' '.join(a.args)), lambda r: f'saved version {r["id"]}')
        elif a.action == 'restore':
            out(a, api.restore_version(a.bey, a.args[0]), lambda r: f'restored {r["restored"]}')
        elif a.action == 'diff':
            out(a, api.diff_versions(a.bey, *a.args[:2]), t_diff)
        else:
            out(a, api.versions(a.bey), lambda r: '\n'.join(f'{x["id"]}  {x["time"]}  {x["summary"]["mass"]} g  {x["summary"]["diameter"]} mm  {x["note"]}' for x in r) or 'no versions yet')
    elif a.cmd == 'report':
        jobs = [json.loads(Path(j).read_text(encoding='utf-8')) if Path(j).is_file() else j for j in a.job]
        out(a, dict(path=api.report_file(a.bey, dict(jobs=jobs), a.out)), lambda r: f'wrote {r["path"]}')
    elif a.cmd == 'pack':
        out(a, dict(path=api.pack_file(a.bey, a.out, Path(a.thumbnail).read_bytes() if a.thumbnail else None)), lambda r: f'wrote {r["path"]}')
    elif a.cmd == 'unpack':
        out(a, api.unpack(a.file, a.name), lambda r: f'created {r["id"]} ({r["cfg"].get("name")}, {len(r["cfg"]["parts"])} parts)')
    elif a.cmd == 'compare':
        out(a, api.compare(a.beys), t_compare)
    elif a.cmd == 'launchers':
        out(a, api.launchers(), t_launchers)
    elif a.cmd == 'robustness':
        pull = float(a.pull) if a.pull.replace('.', '', 1).isdigit() else a.pull
        p = dict(bey=a.bey, opponent=a.opponent, launcher=a.launcher, pull=pull, technique=a.technique, consistency=a.consistency, grip=a.grip,
                 n=a.n, time=a.time, quality=a.quality, stadium=a.stadium, seed=a.seed, bins=a.bins)
        out(a, api.robustness(p, progress(a)), t_robust)
    elif a.cmd == 'api':
        fn = getattr(api, a.function, None)
        if a.function.startswith('_') or not callable(fn):
            sys.exit(f'unknown function {a.function}')
        args = json.loads(Path(a.args).read_text(encoding='utf-8') if Path(a.args).exists() else a.args)
        r = fn(**args) if isinstance(args, dict) else fn(*args)
        print(json.dumps(r if not isinstance(r, bytes) else dict(bytes=len(r)), indent=2, default=str))


if __name__ == '__main__':
    main()
