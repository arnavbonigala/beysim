#!/usr/bin/env python3
import argparse, json, sys, time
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


def t_matches(r):
    s = [f'{r["inside"]} of {r["matchups"]} matchups inside the 95% interval, loss {r["loss"]}']
    for x in r['rows']:
        s.append(f'  {x["a_name"]} vs {x["b_name"]} ({x["stadium"]}): real {x["real_win_rate"]:.0%} {x["interval"]}, sim {x["sim_win_rate"]:.0%}, '
                 f'{x["rounds"]} rounds, sim finishes {x["sim_finishes"]}, real {x["real_finishes"]}')
    return '\n'.join(s)


def t_link(ev):
    if ev.get('error'):
        return f'{ev["time"]} {", ".join(ev["files"])}: {ev["error"]}'
    if not ev['parts']:
        return f'{ev["time"]} {", ".join(ev["files"])}: {ev.get("note", "no change")}'
    c, fit = ev.get('check') or {}, ev.get('fit') or {}
    s = [f'{ev["time"]} re-imported {", ".join(p["part"] for p in ev["parts"])} as version {ev["version"]}',
         f'  {c.get("mass")} g, {c.get("diameter")} mm, {c.get("height")} mm, rules {"pass" if c.get("ok") else "fail"}']
    s += [f'  rule: {m}' for m in c.get('failed', [])]
    s += [f'  fit: {p["a"]} / {p["b"]} {p["status"]}' + (f' {p["overlap_volume"]} mm³' if p['overlap_volume'] else '') for p in fit.get('pairs', [])]
    return '\n'.join(s + ([f'  {ev["check_error"]}'] if ev.get('check_error') else []))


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


def t_fea(r):
    def life(p):
        f = p.get('fatigue')
        return '' if not f else ', fatigue life unlimited' if f.get('infinite') else f', fatigue life {f["life_battles"]:g} battles'
    rows = [f'  {p["verdict"].upper():5} {p["name"]}: ' + (f'{p["max_mpa"]:g} MPa peak von Mises, SF {p["safety_factor"]:g} vs {p["yield_mpa"]:g} MPa yield, {p["max_disp_mm"]:g} mm max displacement{life(p)}'
                                                     if 'max_mpa' in p else p.get('msg', '')) for p in r['parts']]
    return f'{r["bey"]}: {r["verdict"].upper()} at {r["rpm"]:g} rpm, {r["force"]:g} N hit on the {r["hit_part"]} ({r["force_source"]})\n' + '\n'.join(rows) + f'\n{r["note"]}'


def t_orient(r):
    return '\n'.join(f'{p["name"]} ({p["process"]}):' + ''.join(f'\n  [{i}] down {c["down"]}  score {c["score"]}  height {c["height_mm"]} mm  overhang {c["overhang_mm2"]} mm²  supports {c["support_mm3"]} mm³  plate {c["plate_mm2"]} mm²  critical supported {c["critical_supported_pct"]}%'
                                                         for i, c in enumerate(p['candidates'])) for p in r['parts'])


def t_wear(r):
    S = r['series']
    lines = [f'{r["bey"]}: wear over {r["battles"]} battles ({r["basis"]})']
    for t in r['final']:
        lines += [f'  {t} ({r["parts"][t]["material"]})'] + [f'    battle {b:>4}: {v:.3g} mm³ worn, {h:.3g} mm lower, flat r {f:.2f} mm, stamina {s}s'
                                                             for b, v, h, f, s in zip(S['battle'], S['wear_mm3'][t], S['height_loss_mm'][t], S['flat_mm'][t], S['stamina_s'])]
    e = r['effect']
    lines.append(f'stamina {e["stamina_new_s"]}s new, {e["stamina_worn_s"]}s worn ({e["stamina_change_pct"]:+g}%), final rpm {e["final_rpm_new"]} -> {e["final_rpm_worn"]}')
    return '\n'.join(lines)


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
    ca = sp.add_parser('catalog', help='search the Metal Saga, Burst and Beyblade X catalogs of stock beys or parts'); ca.add_argument('query', nargs='?', default=''); ca.add_argument('--system', choices=['metal', 'burst', 'x'])
    ca.add_argument('--parts', choices=['tip', 'track', 'wheel', 'ring', 'layer', 'disc', 'frame', 'driver', 'chassis', 'chip', 'weight', 'blade', 'armor', 'gravity_ring', 'armor_tip', 'main_blade', 'metal_blade', 'assist_blade', 'over_blade', 'lock_chip', 'ratchet', 'bit'], help='list stock parts of this kind instead of beys')
    sw_ = sp.add_parser('swap', help='swap a stock part into a bey'); sw_.add_argument('bey'); sw_.add_argument('kind', choices=['tip', 'track', 'wheel', 'ring', 'layer', 'disc', 'frame', 'driver', 'chassis', 'chip', 'weight', 'blade', 'armor', 'gravity_ring', 'armor_tip', 'main_blade', 'metal_blade', 'assist_blade', 'over_blade', 'lock_chip', 'ratchet', 'bit']); sw_.add_argument('name')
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
    ra = sp.add_parser('rpm-from-audio', help='spin rpm over time from a recording (wav, m4a, mp3, aac, or a video)')
    ra.add_argument('file'); ra.add_argument('--contacts', type=int, help='sound pulses per turn (tip contacts, blades)'); ra.add_argument('--rpm-hint', type=float, help='rough launch rpm, detects contacts')
    ra.add_argument('--rpm-min', type=float); ra.add_argument('--rpm-max', type=float)
    tv = sp.add_parser('track-video', help='track beys in a top-down stadium video')
    tv.add_argument('file'); tv.add_argument('--circle', help='stadium circle in video pixels: cx,cy,r_px (found automatically if left out)'); tv.add_argument('--radius-mm', type=float, default=200, help='real stadium radius')
    tv.add_argument('--seed', action='append', help='start position of a bey in video pixels: x,y (repeat per bey)'); tv.add_argument('--beys', type=int, default=2); tv.add_argument('--background', default='median', choices=['median', 'start'])
    fm = sp.add_parser('fit-media', help='fit tip friction, drag, grip and restitution to a real recording and video')
    fm.add_argument('beys', nargs='+'); fm.add_argument('--audio', action='append', default=[], help='recording per bey, in bey order'); fm.add_argument('--video', help='top-down video of the same launch')
    fm.add_argument('--contacts', type=int); fm.add_argument('--rpm', type=float, help='launch rpm if there is no recording'); fm.add_argument('--spin-time', type=float, action='append', help='measured spin time per bey')
    fm.add_argument('--circle'); fm.add_argument('--radius-mm', type=float, default=200); fm.add_argument('--fit', help='comma list of tip_scale, drag, grip, restitution')
    fm.add_argument('--stadium', default='classic'); fm.add_argument('--max-time', type=float, default=20); fm.add_argument('--budget', type=int, default=16); fm.add_argument('--apply', action='store_true', help='save the fitted values')
    du = sp.add_parser('durability', help='impact strength estimate per outer part'); du.add_argument('bey'); du.add_argument('--force', type=float, help='hit force in N (default 60)')
    fe = sp.add_parser('fea', help='linear-elastic FEA: stress, safety factor, fatigue life'); fe.add_argument('bey'); fe.add_argument('--part')
    fe.add_argument('--battle-job', help='JSON file saved from --json battle: hit force, location and count'); fe.add_argument('--force', type=float); fe.add_argument('--rpm', type=float, default=6500)
    fe.add_argument('--quality', default='normal', choices=['fast', 'normal', 'fine']); fe.add_argument('--hits', type=int, default=20, help='hits per battle without a battle job'); fe.add_argument('--surface', action='store_true', help='keep per-vertex arrays in --json output')
    ori = sp.add_parser('orient', help='best print orientations per part'); ori.add_argument('bey'); ori.add_argument('--part'); ori.add_argument('--process'); ori.add_argument('--top', type=int, default=5)
    mf = sp.add_parser('manufacture', help='print plan or manufacturing zip: shrink compensation, orientation, supports, machining, traveler'); mf.add_argument('bey')
    mf.add_argument('--process', help='binder_jet, bound_fdm, metal_x, mim, lpbf, sla, fdm, sls (default: per part)'); mf.add_argument('--stock', type=float, help='machining stock in mm')
    mf.add_argument('-o', '--out', help='write the zip here (otherwise print the plan)'); mf.add_argument('--no-fea', action='store_true'); mf.add_argument('--battle-job')
    we = sp.add_parser('wear', help='tip wear over a tournament and its effect on stamina'); we.add_argument('bey')
    we.add_argument('--battles', type=int, default=20); we.add_argument('--checkpoints', type=int, default=4); we.add_argument('--opponent')
    we.add_argument('--time', type=float, default=60); we.add_argument('--n', type=int, default=1); we.add_argument('--stadium'); we.add_argument('--quality', default='fast')
    we.add_argument('--apply', action='store_true', help='also save a worn copy as a new bey'); we.add_argument('--name', help='name for the worn copy')
    ba = sp.add_parser('balance', help='counterweights or holes that fix imbalance'); ba.add_argument('bey')
    ba.add_argument('--apply', type=int, nargs='?', const=-1, help='add the counterweights of suggestion N (best one if N is left out)')
    ve = sp.add_parser('versions', help='list, snapshot, diff, battle or restore saved versions'); ve.add_argument('bey')
    ve.add_argument('action', nargs='?', default='list', choices=['list', 'snapshot', 'diff', 'battle', 'restore']); ve.add_argument('args', nargs='*', help='snapshot: note; diff and battle: [a] [b] (a defaults to the previous version, b to current); restore: version id')
    ve.add_argument('-n', type=int, default=8, help='battle: battles to run')
    mt = sp.add_parser('matches', help='log real matches, compare them with the sim and tune the sim to them')
    mt.add_argument('action', nargs='?', default='list', choices=['list', 'add', 'rm', 'compare', 'fit'])
    mt.add_argument('args', nargs='*', help='add: A B [FINISH=WINS for A ...] [/ FINISH=WINS for B ...]; rm: match id')
    mt.add_argument('--stadium', default='classic'); mt.add_argument('--draws', type=int, default=0); mt.add_argument('--note', default='')
    mt.add_argument('--rpm-a', type=float); mt.add_argument('--rpm-b', type=float); mt.add_argument('-n', type=int, default=8, help='battles per matchup')
    mt.add_argument('--fit', default='tip_scale', help='fit: comma list of tip_scale, grip, restitution'); mt.add_argument('--budget', type=int, default=12)
    mt.add_argument('--apply', action='store_true', help='fit: save the best values')
    lk = sp.add_parser('link', help='watch a CAD export folder: every saved file re-imports its part, runs fit checks and battles the previous version')
    lk.add_argument('bey'); lk.add_argument('folder'); lk.add_argument('-n', type=int, default=4, help='battles per change, 0 to skip')
    lk.add_argument('--map', action='append', default=[], metavar='FILE=PART', help='send a file to a part with a different name')
    cp = sp.add_parser('compare', help='side-by-side stats with a winner per metric'); cp.add_argument('beys', nargs='+')
    rp = sp.add_parser('report', help='self-contained HTML design report'); rp.add_argument('bey'); rp.add_argument('-o', '--out')
    rp.add_argument('--job', action='append', default=[], help='finished job result: a JSON file saved from --json battle/stamina/robustness/optimize output (repeatable)')
    pk = sp.add_parser('pack', help='write a .bey share package'); pk.add_argument('bey'); pk.add_argument('-o', '--out'); pk.add_argument('--thumbnail', help='PNG file to embed')
    stp = sp.add_parser('step', help='export a STEP file of the bey or one part'); stp.add_argument('bey'); stp.add_argument('-o', '--out'); stp.add_argument('--part')
    itf = sp.add_parser('interference', help='overlap volume and clearance between every pair of parts'); itf.add_argument('bey'); itf.add_argument('--tolerance', type=float, default=.15)
    up = sp.add_parser('unpack', help='open a .bey share package as a new bey'); up.add_argument('file'); up.add_argument('--name')
    sd = sp.add_parser('stadium', help='list, show or save stadium designs'); sd.add_argument('action', choices=['list', 'show', 'save'])
    sd.add_argument('args', nargs='*', help='show: name or JSON spec; save: name and JSON spec or .json file'); sd.add_argument('--grid', type=int, default=64)
    pf = sp.add_parser('prefs', help='show, set or reset preferences'); pf.add_argument('action', nargs='?', default='get', choices=['get', 'set', 'reset', 'schema'])
    pf.add_argument('args', nargs='*', help='get: [key]; set: key value; reset: [section]')
    rc = sp.add_parser('recover', help='list, restore or discard unsaved work left by a crash'); rc.add_argument('action', nargs='?', default='list', choices=['list', 'restore', 'discard'])
    rc.add_argument('items', nargs='*', help='item ids from the list (default: all)')
    lg = sp.add_parser('logs', help='recent errors and warnings from the app'); lg.add_argument('-n', type=int, default=50)
    ap_ = sp.add_parser('api', help='call any api function with JSON arguments (for agents)')
    ap_.add_argument('function'); ap_.add_argument('args', nargs='?', default='{}')
    import compete
    compete.cli_add(sp)

    a = ap.parse_args(argv)
    import api

    if a.cmd in compete.CLI:
        compete.cli_run(a, out, progress)
    elif a.cmd == 'gui':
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
            out(a, [x for x in api.catalog_parts(a.parts, a.query) if not a.system or x['system'] == a.system],
                lambda r: '\n'.join(f'{x["name"]:28} {x["weight"] or "?":>5} g  {x.get("generation") or x["system"]:11} {x["gimmick"]}' for x in r))
        else:
            out(a, api.catalog_beys(a.query, a.system), lambda r: '\n'.join(f'{x["id"]:52} {x.get("generation") or x["series"] or "":14} {x["type"] or "":8} {x["spin"]}' for x in r) + f'\n{len(r)} beys')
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
    elif a.cmd in ('rpm-from-audio', 'track-video', 'fit-media'):
        import calibrate_media as CM
        circ = lambda: dict(zip(('cx', 'cy', 'r_px'), map(float, a.circle.split(','))), r_mm=a.radius_mm) if a.circle else None
        if a.cmd == 'rpm-from-audio':
            r = CM.rpm_from_audio(a.file, **{k: v for k, v in dict(contacts=a.contacts, rpm_hint=a.rpm_hint, rpm_min=a.rpm_min, rpm_max=a.rpm_max).items() if v})
            d = r.get('decay') or {}
            out(a, r, lambda r: f'launch {r["launch_rpm"]} rpm at {r["launch_time"]} s, spun {r["spin_time"]} s, {r["contacts"]} contact(s)' + (f'\ndecay: d(omega)/dt = -({d["a"]:.3g} + {d["b"]:.3g} omega + {d["c"]:.3g} omega^2), model stop {d["predicted_stop"]} s' if d else ''))
        elif a.cmd == 'track-video':
            r = CM.track_video(a.file, circle=circ(), r_mm=a.radius_mm, seeds=[list(map(float, x.split(','))) for x in a.seed] if a.seed else None, n_beys=a.beys, background=a.background)
            out(a, r, lambda r: f'{r["frames"]} frames at {r["fps"]:g} fps, stadium circle {r["circle"]}\n' + '\n'.join(f'  bey {i}: max r {max([v for v in b["r"] if v is not None], default=0):.0f} mm, ring-out {b["ring_out"]}, still from {b["still_from"]}' for i, b in enumerate(r['beys'])) + f'\n  collisions at {[h["t"] for h in r["collisions"]]}')
        else:
            rpm = [CM.rpm_from_audio(f, **({'contacts': a.contacts} if a.contacts else {})) for f in a.audio]
            track = CM.track_video(a.video, circle=circ(), r_mm=a.radius_mm, n_beys=len(a.beys)) if a.video else None
            beys = [dict(id=b, **({'rpm': a.rpm} if a.rpm else {})) for b in a.beys]
            r = CM.fit(dict(beys=beys, rpm=rpm, track=track, spin_time=a.spin_time, fit=a.fit.split(',') if a.fit else None, stadium=a.stadium, max_time=a.max_time, budget=a.budget), progress(a))
            if a.apply:
                r['applied'] = CM.apply_fit(r['apply'], a.stadium)
            out(a, r, lambda r: f'fitted {r["fitted"]} in {r["evaluations"]} sims, loss {r["loss_before"]} -> {r["loss_after"]}\napply: {r["apply"]}' + ('\nsaved' if a.apply else '\nrun again with --apply to save'))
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
    elif a.cmd == 'fea':
        job = json.loads(Path(a.battle_job).read_text(encoding='utf-8')) if a.battle_job else None
        r = api.fea(dict(bey=a.bey, part=a.part, job=job, force=a.force, rpm=a.rpm, quality=a.quality, hits_per_battle=a.hits))
        if not a.surface:
            r['parts'] = [{k: v for k, v in p.items() if k != 'surface'} for p in r['parts']]
        out(a, {k: v for k, v in r.items() if k != 'params'}, t_fea)
    elif a.cmd == 'orient':
        out(a, api.orient(a.bey, a.part, a.process, 160, a.top), t_orient)
    elif a.cmd == 'manufacture':
        job = json.loads(Path(a.battle_job).read_text(encoding='utf-8')) if a.battle_job else None
        if a.out:
            out(a, api.manufacture_pack(a.bey, a.process, a.stock, not a.no_fea, 'fast', job, a.out), lambda r: f'wrote {r["file"]} ({", ".join(r["parts"])})')
        else:
            out(a, api.manufacture_plan(a.bey, a.process, a.stock), lambda r: '\n'.join(
                f'{p["name"]}: ' + (f'{p["process_label"]}, scale X/Y x{p["shrink"]["scale_xy"]} Z x{p["shrink"]["scale_z"]}, down {p["orientation"]["down"]}, supports {p["support_mm3"]} mm³, '
                                    f'build {p["build_mm"]} mm' + ''.join(f'\n  {o["op"]} {o["feature"]}: {o["tolerance"]}' for o in p['machining']) if p['printed'] else p['msg']) for p in r['parts']))
    elif a.cmd == 'wear':
        p = {k: v for k, v in dict(battles=a.battles, checkpoints=a.checkpoints, opponent=a.opponent, time=a.time, n=a.n, stadium=a.stadium, quality=a.quality).items() if v is not None}
        r = api.wear(a.bey, p)
        if a.apply:
            r['worn_copy'] = api.apply_wear(a.bey, dict(result=r), a.name)['id']
        out(a, r, lambda r: t_wear(r) + (f'\nsaved worn copy as {r["worn_copy"]}' if r.get('worn_copy') else ''))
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
        elif a.action == 'battle':
            out(a, api.revisions(dict(bey=a.bey, a=(a.args[:1] or [None])[0], b=(a.args[1:2] or ['current'])[0], n=a.n), progress(a)), t_battle)
        else:
            out(a, api.versions(a.bey), lambda r: '\n'.join(f'{x["id"]}  {x["time"]}  {x["summary"]["mass"]} g  {x["summary"]["diameter"]} mm  {x["note"]}' for x in r) or 'no versions yet')
    elif a.cmd == 'matches':
        import matches as MT
        if a.action == 'add':
            if len(a.args) < 2:
                raise SystemExit('usage: beysim matches add A B ring-out=2 burst=1 / spin=1')
            side, wins = 'a', dict(a={}, b={})
            for t in a.args[2:]:
                if t == '/':
                    side = 'b'
                    continue
                k, _, v = t.partition('=')
                wins[side][k] = int(v or 1)
            out(a, MT.log_match(dict(a=a.args[0], b=a.args[1], stadium=a.stadium, wins=wins, draws=a.draws, note=a.note, rpm_a=a.rpm_a, rpm_b=a.rpm_b)), lambda r: f'logged {r["id"]}')
        elif a.action == 'rm':
            out(a, MT.delete_match(a.args[0]), lambda r: f'deleted {r["deleted"]}')
        elif a.action == 'compare':
            out(a, MT.compare(dict(n=a.n, ids=a.args or None), progress(a)), t_matches)
        elif a.action == 'fit':
            r = MT.fit(dict(n=a.n, ids=a.args or None, fit=a.fit.split(','), budget=a.budget), progress(a))
            if a.apply:
                r['applied'] = api.media_apply(r['apply'], r['stadium'], r['save_as'])
            out(a, r, lambda r: '\n'.join([f'loss {r["loss_before"]} -> {r["loss_after"]}, best {r["fitted"]}'] + [f'  {x}' for x in r['table']] + (['saved'] if r.get('applied') else ['add --apply to save'])))
        else:
            out(a, MT.list_matches(), lambda r: '\n'.join(f'{m["id"]}  {m["date"]}  {m["a"]} {sum(m["wins"]["a"].values())} : {sum(m["wins"]["b"].values())} {m["b"]}  draws {m["draws"]}  {m["stadium"]}  {m["note"]}' for m in r) or 'no matches logged')
    elif a.cmd == 'link':
        import livelink, time as _t
        livelink.link(a.bey, a.folder, dict(x.split('=', 1) for x in a.map), a.n)
        print(f'watching {a.folder} for {a.bey}; press Ctrl+C to stop', flush=True)
        seen = 0
        try:
            while True:
                livelink.poll()
                for ev in livelink.status(a.bey)['events']:
                    if ev['seq'] > seen:
                        seen = ev['seq']
                        print(t_link(ev), flush=True)
                        if ev.get('job'):
                            j = api.wait(ev['job'])
                            print(t_battle(j['result']) if j['state'] == 'done' else j.get('error'), flush=True)
                _t.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            livelink.unlink(a.bey)
    elif a.cmd == 'report':
        jobs = [json.loads(Path(j).read_text(encoding='utf-8')) if Path(j).is_file() else j for j in a.job]
        out(a, dict(path=api.report_file(a.bey, dict(jobs=jobs), a.out)), lambda r: f'wrote {r["path"]}')
    elif a.cmd == 'pack':
        out(a, dict(path=api.pack_file(a.bey, a.out, Path(a.thumbnail).read_bytes() if a.thumbnail else None)), lambda r: f'wrote {r["path"]}')
    elif a.cmd == 'step':
        out(a, api.export_step(a.bey, a.part, a.out), lambda r: f'wrote {r["path"]} ({", ".join(r["parts"])})')
    elif a.cmd == 'interference':
        out(a, api.interference(a.bey, a.tolerance), lambda r: '\n'.join(f'{x["status"]:8} {x["a"]} / {x["b"]}  overlap {x["overlap_volume"]} mm³  clearance {x["clearance"]} mm  at {x["location"]}' for x in r['pairs']) + f'\n{"OK" if r["ok"] else str(r["flagged"]) + " flagged"} at {r["tolerance"]} mm tolerance')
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
    elif a.cmd == 'prefs':
        if a.action == 'schema':
            out(a, api.prefs_schema(), lambda r: '\n'.join(f'{c["key"]:22} {json.dumps(c["default"]):18} {c["description"]}' for c in r['prefs']))
        elif a.action == 'set':
            if len(a.args) != 2:
                sys.exit('usage: beysim prefs set KEY VALUE')
            v = a.args[1]
            try:
                v = json.loads(v)
            except ValueError:
                pass
            out(a, api.set_prefs({a.args[0]: v}), lambda r: f'{a.args[0]} = {json.dumps(r[a.args[0]])}')
        elif a.action == 'reset':
            out(a, api.reset_prefs(' '.join(a.args) or None), lambda r: 'preferences reset')
        else:
            r = api.prefs()
            if a.args:
                if a.args[0] not in r:
                    sys.exit(f'unknown preference {a.args[0]}')
                r = {a.args[0]: r[a.args[0]]}
            out(a, r, lambda r: '\n'.join(f'{k:22} {json.dumps(v)}' for k, v in r.items()))
    elif a.cmd == 'recover':
        if a.action == 'restore':
            out(a, api.recover(a.items or None), lambda r: f'restored beys: {", ".join(r["restored"]) or "none"}; drafts: {", ".join(r["drafts"]) or "none"}; jobs rerun: {", ".join(f"{k} as {v}" for k, v in r["jobs"].items()) or "none"}'
                + ''.join(f'\n  {k}: {v}' for k, v in r['errors'].items()))
        elif a.action == 'discard':
            out(a, api.discard_recovery(a.items or None), lambda r: f'discarded {len(r["discarded"])} items')
        else:
            out(a, api.recovery(), lambda r: ('The last session ended without a clean shutdown.\n' if r['crashed'] else '')
                + ('\n'.join(f'{x["id"]:40} {x["kind"]:8} {time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(x["time"]))}' for x in r['items']) or 'nothing to recover'))
    elif a.cmd == 'logs':
        out(a, api.logs(a.n), lambda r: '\n'.join(r['lines']) or f'no log entries in {r["folder"]}')
    elif a.cmd == 'api':
        fn = getattr(api, a.function, None)
        if a.function.startswith('_') or not callable(fn):
            sys.exit(f'unknown function {a.function}')
        args = json.loads(Path(a.args).read_text(encoding='utf-8') if Path(a.args).exists() else a.args)
        r = fn(**args) if isinstance(args, dict) else fn(*args)
        print(json.dumps(r if not isinstance(r, bytes) else dict(bytes=len(r)), indent=2, default=str))


if __name__ == '__main__':
    main()
