import html, math, re, time
from pathlib import Path
import numpy as np
import trimesh
import api
import engine as E
import analysis as A

esc = lambda x: html.escape(str(x), quote=True)
IMG = re.compile(r'data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=\s]+')
MAX_IMG = 8 * 2 ** 20
INK, MUTED, GRID, ACCENT = '#1b1f24', '#57606a', '#d0d7de', '#0b5f8a'
VERDICT = {'ok': 'pass', 'pass': 'pass', 'warn': 'warn', 'warning': 'warn', 'fail': 'fail', 'error': 'fail'}

CSS = '''
*{box-sizing:border-box}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;background:#fff;color:#1b1f24;font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:980px;margin:0 auto;padding:48px 32px 64px}
h1{font-size:40px;line-height:1.1;margin:0 0 6px;letter-spacing:-.02em}
h2{font-size:21px;margin:44px 0 12px;padding-bottom:6px;border-bottom:2px solid #1b1f24;letter-spacing:-.01em}
h3{font-size:15px;margin:22px 0 8px}
p{margin:6px 0}
.muted{color:#57606a}
.cover{padding-bottom:28px;border-bottom:1px solid #d0d7de}
.kicker{font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:#0b5f8a;font-weight:700;margin-bottom:10px}
.status{display:inline-block;margin:14px 0 4px;padding:6px 14px;border-radius:4px;font-weight:700;font-size:14px;letter-spacing:.04em}
.status.pass{background:#dafbe1;color:#116329}.status.fail{background:#ffebe9;color:#a40e26}
.stats{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid #d0d7de;border-left:1px solid #d0d7de;margin:22px 0 0}
.stat{padding:12px 14px;border-right:1px solid #d0d7de;border-bottom:1px solid #d0d7de}.stat b{display:block;font-size:20px;letter-spacing:-.01em}.stat span{font-size:12px;color:#57606a;text-transform:uppercase;letter-spacing:.06em}

.tw{overflow-x:auto;margin:8px 0 4px}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #d0d7de;vertical-align:top}
th{font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;color:#57606a;font-weight:600;border-bottom:1.5px solid #1b1f24}
td.n,th.n{text-align:right;white-space:nowrap}
.tag{display:inline-block;min-width:44px;text-align:center;font-size:11px;font-weight:700;letter-spacing:.05em;padding:2px 6px;border-radius:3px;text-transform:uppercase}
.tag.pass{background:#dafbe1;color:#116329}.tag.fail{background:#ffebe9;color:#a40e26}.tag.warn{background:#fff8c5;color:#7d4e00}.tag.note{background:#ddf4ff;color:#0a4a75}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:24px}.grid2>*{min-width:0}
figure{margin:14px 0;break-inside:avoid}figure img{max-width:100%;border:1px solid #d0d7de;border-radius:4px}
figcaption{font-size:12.5px;color:#57606a;margin-top:6px}
svg{max-width:100%;height:auto;display:block}
svg text{font-family:inherit}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px}
footer{margin-top:48px;padding-top:12px;border-top:1px solid #d0d7de;font-size:12px;color:#57606a}
section{break-inside:auto}
table,tr,.stats{break-inside:avoid}
h2,h3{break-after:avoid}
@media (max-width:640px){main{padding:28px 16px 48px}.stats{grid-template-columns:repeat(2,1fr)}h1{font-size:30px}.grid2{grid-template-columns:1fr}table{font-size:12.5px}table.wide{min-width:560px}th,td{padding:6px}}
@page{margin:14mm 12mm}
@media print{body{font-size:11pt}.tw{overflow:visible}main{max-width:none;padding:0}.cover{break-after:page;border:0}h2{margin-top:28px}}
'''


def _job(j):
    if isinstance(j, dict):
        return j.get('result', j) if 'kind' not in j else j
    if j not in api.JOBS:
        raise KeyError(f'no job "{j}"')
    if api.JOBS[j]['state'] != 'done':
        raise ValueError(f'job {j} has not finished')
    return api.JOBS[j]['result']


def _f(v, d=1):
    return '' if v is None else f'{round(v, d) + 0.0:,.{d}f}' if isinstance(v, (int, float)) else esc(v)


def _table(head, rows, num=()):
    th = ''.join(f'<th class="n">{esc(h)}</th>' if i in num else f'<th>{esc(h)}</th>' for i, h in enumerate(head))
    tr = ''.join('<tr>' + ''.join(f'<td class="n">{c}</td>' if i in num else f'<td>{c}</td>' for i, c in enumerate(r)) + '</tr>' for r in rows)
    return f'<div class="tw"><table{" class=\"wide\"" if len(head) > 4 else ""}><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def _tag(v):
    k = VERDICT.get(str(v).lower(), 'note')
    return f'<span class="tag {k}">{esc(v)}</span>'


def _svg(w, h, body, label):
    return f'<svg viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" role="img" aria-label="{esc(label)}">{body}</svg>'


def _outline_top(pts, bins=180):
    a = np.arctan2(pts[:, 1], pts[:, 0])
    r = np.hypot(pts[:, 0], pts[:, 1])
    k = ((a + math.pi) / (2 * math.pi) * bins).astype(int) % bins
    rmax = np.zeros(bins)
    np.maximum.at(rmax, k, r)
    ang = (np.arange(bins) + .5) / bins * 2 * math.pi - math.pi
    keep = rmax > 0
    return np.c_[rmax[keep] * np.cos(ang[keep]), rmax[keep] * np.sin(ang[keep])]


def _outline_side(pts):
    z0, z1 = pts[:, 2].min(), pts[:, 2].max()
    nb = int(np.clip((z1 - z0) / .25, 8, 200))
    k = np.clip(((pts[:, 2] - z0) / max(z1 - z0, 1e-9) * nb).astype(int), 0, nb - 1)
    lo, hi = np.full(nb, np.inf), np.full(nb, -np.inf)
    np.minimum.at(lo, k, pts[:, 0])
    np.maximum.at(hi, k, pts[:, 0])
    keep = np.isfinite(lo)
    z = z0 + (np.arange(nb) + .5) / nb * (z1 - z0)
    right = np.c_[hi[keep], z[keep]]
    left = np.c_[lo[keep], z[keep]][::-1]
    return np.r_[[[hi[keep][0], z0]], right, [[hi[keep][-1], z1], [lo[keep][-1], z1]], left, [[lo[keep][0], z0]]]


def drawing(b):
    clouds = []
    for p in b['parts']:
        m = p['mesh']
        pts = np.r_[m.vertices, trimesh.sample.sample_surface(m, 12000, seed=1)[0]] if len(m.faces) else m.vertices
        clouds.append((p['name'], pts))
    allp = np.vstack([c for _, c in clouds])
    R = float(np.hypot(allp[:, 0], allp[:, 1]).max())
    H = float(allp[:, 2].max())
    s = 150 / max(R, 1)
    pad, gap = 34, 60
    W1 = 2 * R * s
    Hh = H * s
    W, Ht = 2 * pad + W1 * 2 + gap, 2 * pad + max(W1, Hh) + 26
    cx1, cy1 = pad + W1 / 2, pad + W1 / 2
    cx2, base = pad + W1 + gap + W1 / 2, pad + max(W1, Hh) / 2 + Hh / 2
    out, order = [], sorted(range(len(clouds)), key=lambda i: -float(np.hypot(clouds[i][1][:, 0], clouds[i][1][:, 1]).max()))
    for n, i in enumerate(order):
        col = E.COLORS[i % len(E.COLORS)]
        top = _outline_top(clouds[i][1])
        out.append(f'<polygon points="{" ".join(f"{cx1 + x * s:.1f},{cy1 - y * s:.1f}" for x, y in top)}" fill="{col}" fill-opacity=".16" stroke="{col}" stroke-width="1.2"><title>{esc(clouds[i][0])}</title></polygon>')
    for i, (name, pts) in enumerate(clouds):
        col = E.COLORS[i % len(E.COLORS)]
        side = _outline_side(pts)
        out.append(f'<polygon points="{" ".join(f"{cx2 + x * s:.1f},{base - z * s:.1f}" for x, z in side)}" fill="{col}" fill-opacity=".16" stroke="{col}" stroke-width="1.2"><title>{esc(name)}</title></polygon>')
    ax = f'stroke="{MUTED}" stroke-width=".8" stroke-dasharray="6 3 1 3"'
    out.append(f'<line x1="{cx1 - W1 / 2 - 10:.1f}" y1="{cy1:.1f}" x2="{cx1 + W1 / 2 + 10:.1f}" y2="{cy1:.1f}" {ax}/><line x1="{cx1:.1f}" y1="{cy1 - W1 / 2 - 10:.1f}" x2="{cx1:.1f}" y2="{cy1 + W1 / 2 + 10:.1f}" {ax}/>')
    out.append(f'<line x1="{cx2:.1f}" y1="{base - Hh - 12:.1f}" x2="{cx2:.1f}" y2="{base + 8:.1f}" {ax}/>')
    dim = f'stroke="{INK}" stroke-width=".8"'
    yd = cy1 + W1 / 2 + 18
    out.append(f'<line x1="{cx1 - W1 / 2:.1f}" y1="{yd:.1f}" x2="{cx1 + W1 / 2:.1f}" y2="{yd:.1f}" {dim}/><text x="{cx1:.1f}" y="{yd + 14:.1f}" font-size="11" text-anchor="middle" fill="{INK}">⌀ {2 * R:.2f} mm</text>')
    xd = cx2 + W1 / 2 + 16
    out.append(f'<line x1="{xd:.1f}" y1="{base:.1f}" x2="{xd:.1f}" y2="{base - Hh:.1f}" {dim}/><text x="{xd + 6:.1f}" y="{base - Hh / 2 + 4:.1f}" font-size="11" fill="{INK}">{H:.2f} mm</text>')
    out.append(f'<text x="{cx1:.1f}" y="16" font-size="11" text-anchor="middle" fill="{MUTED}" letter-spacing="1">TOP</text><text x="{cx2:.1f}" y="16" font-size="11" text-anchor="middle" fill="{MUTED}" letter-spacing="1">SIDE</text>')
    legend = ''.join(f'<span style="display:inline-block;margin-right:14px"><span style="display:inline-block;width:10px;height:10px;background:{E.COLORS[i % len(E.COLORS)]};border-radius:2px;margin-right:5px"></span>{esc(n)}</span>' for i, (n, _) in enumerate(clouds))
    return f'<figure>{_svg(W + 60, Ht, "".join(out), "Orthographic top and side silhouettes of " + b["name"])}<figcaption>{legend}<br>Orthographic silhouettes in millimetres, spin axis dashed.</figcaption></figure>'


def bars(rows, label):
    h = 26 * len(rows) + 10
    out = []
    for i, (name, v, txt) in enumerate(rows):
        y = 6 + i * 26
        out.append(f'<text x="0" y="{y + 14}" font-size="12" fill="{INK}">{esc(name)[:28]}</text><rect x="180" y="{y}" width="360" height="18" fill="#eef1f4"/>'
                   f'<rect x="180" y="{y}" width="{360 * max(0, min(1, v)):.1f}" height="18" fill="{ACCENT}"/><text x="548" y="{y + 14}" font-size="12" fill="{INK}">{esc(txt)}</text>')
    return _svg(640, h, ''.join(out), label)


def lines(series, xl, yl, label, zero=True):
    xs = [x for _, X, _ in series for x in X]
    ys = [y for _, _, Y in series for y in Y]
    if not xs:
        return ''
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    y0 = min(0, y0) if zero else y0 - .1 * (y1 - y0 or abs(y1) or 1)
    x1, y1 = (x1 if x1 > x0 else x0 + 1), (y1 if y1 > y0 else y0 + 1)
    L, T, Wd, Hd = 56, 12, 560, 200
    px = lambda x: L + (x - x0) / (x1 - x0) * Wd
    py = lambda y: T + Hd - (y - y0) / (y1 - y0) * Hd
    out = [f'<line x1="{L}" y1="{T + Hd}" x2="{L + Wd}" y2="{T + Hd}" stroke="{INK}" stroke-width=".8"/><line x1="{L}" y1="{T}" x2="{L}" y2="{T + Hd}" stroke="{INK}" stroke-width=".8"/>']
    for f in (0, .25, .5, .75, 1):
        yv = y0 + f * (y1 - y0)
        out.append(f'<line x1="{L}" y1="{py(yv):.1f}" x2="{L + Wd}" y2="{py(yv):.1f}" stroke="{GRID}" stroke-width=".5"/><text x="{L - 6}" y="{py(yv) + 4:.1f}" font-size="10" text-anchor="end" fill="{MUTED}">{yv:,.4g}</text>')
        xv = x0 + f * (x1 - x0)
        out.append(f'<text x="{px(xv):.1f}" y="{T + Hd + 14}" font-size="10" text-anchor="middle" fill="{MUTED}">{xv:,.4g}</text>')
    for i, (name, X, Y) in enumerate(series):
        col = E.COLORS[i % len(E.COLORS)]
        step = max(1, len(X) // 400)
        out.append(f'<polyline points="{" ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in list(zip(X, Y))[::step])}" fill="none" stroke="{col}" stroke-width="1.8"><title>{esc(name)}</title></polyline>')
        out.append(f'<rect x="{L + 10 + i * 150}" y="{T + Hd + 26}" width="10" height="10" fill="{col}"/><text x="{L + 24 + i * 150}" y="{T + Hd + 35}" font-size="11" fill="{INK}">{esc(name)[:20]}</text>')
    out.append(f'<text x="{L + Wd / 2}" y="{T + Hd + 56}" font-size="11" text-anchor="middle" fill="{MUTED}">{esc(xl)}</text>'
               f'<text x="12" y="{T + Hd / 2}" font-size="11" text-anchor="middle" fill="{MUTED}" transform="rotate(-90 12 {T + Hd / 2})">{esc(yl)}</text>')
    return _svg(640, T + Hd + 64, ''.join(out), label)


def heatmap(w):
    val, g = w['value'], len(w['value'])
    vs = [v for row in val for v in row if v is not None]
    lo, hi = (min(vs), max(vs)) if vs else (0, 1)
    hi = hi if hi > lo else lo + 1
    L, T, c = 70, 10, 64
    out = []
    for a in range(g):
        for k in range(g):
            v = val[a][k]
            x, y = L + k * c, T + (g - 1 - a) * c
            if v is None:
                out.append(f'<rect x="{x}" y="{y}" width="{c}" height="{c}" fill="#f6f8fa" stroke="#fff"/>')
                continue
            f = (v - lo) / (hi - lo)
            fill = f'rgb({int(235 - 224 * f)},{int(244 - 149 * f)},{int(250 - 112 * f)})'
            ink = '#fff' if f > .55 else INK
            edge = f' stroke="{INK}" stroke-width="2"' if w['inside'][a][k] else ' stroke="#fff"'
            out.append(f'<rect x="{x}" y="{y}" width="{c}" height="{c}" fill="{fill}"{edge}/><text x="{x + c / 2}" y="{y + c / 2 + 4}" font-size="11" text-anchor="middle" fill="{ink}">{v:.2f}</text>')
    for k, e in enumerate(w['rpm_edges']):
        out.append(f'<text x="{L + k * c}" y="{T + g * c + 14}" font-size="10" text-anchor="middle" fill="{MUTED}">{e:,.0f}</text>')
    for a, e in enumerate(w['tilt_edges']):
        out.append(f'<text x="{L - 6}" y="{T + (g - a) * c + 4}" font-size="10" text-anchor="end" fill="{MUTED}">{e:.1f}°</text>')
    out.append(f'<text x="{L + g * c / 2}" y="{T + g * c + 32}" font-size="11" text-anchor="middle" fill="{MUTED}">launch rpm</text>'
               f'<text x="14" y="{T + g * c / 2}" font-size="11" text-anchor="middle" fill="{MUTED}" transform="rotate(-90 14 {T + g * c / 2})">launch tilt</text>')
    return _svg(L + g * c + 20, T + g * c + 42, ''.join(out), f'Launch window heatmap of {w["metric"]} by rpm and tilt')


def _battle(r):
    s = r['summary']
    out = [f'<p>{s["battles"]} battles, {s["draws"]} draws, {s["avg_hits"]} hits and {s["avg_time"]} s per battle on average. '
           f'Peak impact {s["peak_impact"]} N, median {s["median_impact"]} N.</p>',
           bars([(x['name'], x['win_rate'], f'{x["win_rate"] * 100:.0f}% ({x["wins"]} wins)') for x in s['beys']], 'Win rate per bey'),
           _table(['bey', 'wins', 'win rate', 'points', 'finishes', 'avg final rpm'],
                  [[esc(x['name']), x['wins'], f'{x["win_rate"] * 100:.1f}%', x['points'], esc(', '.join(f'{k} {v}' for k, v in x['finishes'].items()) or '-'), f'{x["avg_final_rpm"]:,}']
                   for x in s['beys']], num=(1, 2, 3, 5))]
    hits = sorted(((x['peak'], k, x, rr) for k, rr in enumerate(r.get('results', [])) for x in rr['impacts']), key=lambda t: -t[0])[:8]
    if hits:
        out.append('<h3>Hardest hits</h3>' + _table(['battle', 'time s', 'between', 'peak N'],
                   [[k + 1, _f(x.get('t_peak', x['t']), 2), esc(f'{rr["beys"][x["a"]]} and {rr["beys"][x["b"]]}'), _f(p)] for p, k, x, rr in hits], num=(0, 1, 3)))
    return '<h2>Battle summary</h2>' + ''.join(out)


def _stamina(r):
    groups = {}
    for x in r.get('results', []):
        groups.setdefault(x['beys'][0], []).append(x['time'])
    rows = []
    for row in r['rows']:
        p = api._pct(groups.get(row['name']) or [row['avg_time']])
        rows.append([esc(row['name'])] + [_f(p[k], 2) for k in ('p5', 'p25', 'p50', 'p75', 'p95', 'mean')] + [_f(row['avg_drift'])])
    chart = lines([(x['name'], x['series']['t'], x['series']['rpm']) for x in r['rows'] if x.get('series')], 'time (s)', 'rpm', 'Spin decay per bey')
    return ('<h2>Stamina</h2><p>Spin time percentiles in seconds over every run.</p>'
            + _table(['bey', 'p5', 'p25', 'median', 'p75', 'p95', 'mean', 'drift mm'], rows, num=(1, 2, 3, 4, 5, 6, 7)) + chart)


def _robust(r):
    prof = r.get('profile') or {}
    who = ', '.join(f'{k} {v}' for k, v in prof.items() if isinstance(v, (str, int, float)))
    if r['mode'] == 'battle':
        head = (f'<p><b>{r["win_rate"] * 100:.1f}%</b> win rate against {esc(r["opponent"])} over {r["n"]} sampled launches '
                f'(95% CI {r["ci"][0] * 100:.1f}% to {r["ci"][1] * 100:.1f}%). {r["wins"]} wins, {r["draws"]} draws, {r["losses"]} losses.</p>')
    else:
        st = r['spin_time']
        head = f'<p>Spin time over {r["n"]} sampled launches: median <b>{st["p50"]} s</b>, p5 {st["p5"]} s, p95 {st["p95"]} s.</p>'
    sens = _table(['launch variable', 'correlation'], [[esc(s['variable']), _f(s['effect'], 3)] for s in r['sensitivity']], num=(1,))
    return (f'<h2>Launch robustness</h2>{head}<p class="muted">Launcher profile: {esc(who) or "default"}.</p>'
            f'<div class="grid2"><div><h3>Launch window</h3>{heatmap(r["window"])}<p class="muted">Outlined cells beat the threshold of {r["window"]["threshold"]} ({esc(r["window"]["metric"])}).</p></div>'
            f'<div><h3>What drives the result</h3>{sens}</div></div>')


def _optimize(r):
    best = r.get('best')
    out = [f'<h2>Optimizer</h2><p>Goal: <b>{esc(r["goal"])}</b>. {r["evaluated"]} candidates simulated, {r["rejected"]} rejected as illegal.</p>']
    if best:
        base = r.get('baseline')
        out.append(f'<p>Best score <b>{_f(best["score"], 3)}</b> ± {_f(best["stderr"], 3)}' + (f', baseline {_f(base["score"], 3)}' if base and base.get('score') is not None else '') + '.</p>')
        out.append(_table(['knob', 'best value'], [[esc(k), _f(v, 3)] for k, v in best['knobs'].items()], num=(1,)))
    h = r.get('history') or []
    if h:
        out.append('<h3>Convergence</h3>' + lines([('best so far', [x['eval'] for x in h], [x['best'] for x in h]),
                                                   ('candidate', [x['eval'] for x in h], [x['score'] for x in h])], 'simulations', 'score', 'Optimizer convergence', zero=False))
    return ''.join(out)


SECTIONS = dict(battle=_battle, stamina=_stamina, robustness=_robust, optimize=_optimize)


def build(bid, opts=None):
    opts = opts or {}
    f = api.folder(bid)
    b = E.load_bey(f)
    cfg = b['cfg']
    c = E.check(b, opts.get('rules'))
    mt = E.mass_table(b)
    T = mt['total']
    jobs = [_job(j) for j in opts.get('jobs') or []]
    battle = next((j for j in jobs if j.get('kind') == 'battle'), None)
    dur = A.durability(b)
    if battle:
        try:
            dur = api.durability(bid, job=battle)
        except ValueError:
            pass
    bal = A.balance(b)
    rules = cfg.get('rules', 'open')
    rname = rules if isinstance(rules, str) else 'custom'
    hard = [r for r in c['rules'] if not r.get('advice')]
    ok = all(r['ok'] for r in hard)
    stamp = time.strftime('%Y-%m-%d %H:%M')
    stats = [('mass', f'{c["mass"]:.2f} g'), ('diameter', f'{c["diameter"]:.2f} mm'), ('height', f'{c["height"]:.2f} mm'),
             ('wobble below', f'{c["wobble_rpm"]:,} rpm'), ('Iz', f'{c["Iz"]:,.0f} g·mm²'), ('Iz / I⊥', f'{c["ratio"]:.3f}')]
    H = [f'<header class="cover"><div class="kicker">beysim design report</div><h1>{esc(b["name"])}</h1>'
         f'<p class="muted">{esc(cfg.get("spin", "right")).capitalize()} spin · {len(b["parts"])} parts · {esc(rname)} rules · {stamp}</p>'
         f'<div class="status {"pass" if ok else "fail"}">{"PASSES" if ok else "FAILS"} {esc(rname.upper())} CLASS RULES</div>'
         + (f'<p class="muted">Ready to print.</p>' if c['ok'] else '<p class="muted">Fix the errors marked below before printing.</p>')
         + '<div class="stats">' + ''.join(f'<div class="stat"><b>{v}</b><span>{k}</span></div>' for k, v in stats) + '</div>' + drawing(b)
         + ''.join(f'<figure><img src="{u}" alt="{esc(n)}"><figcaption>{esc(n)}</figcaption></figure>' for n, u in _images(opts.get('images'))) + '</header>']
    vol = {p['name']: p for p in mt['parts']}
    H.append('<section><h2>Parts</h2>' + _table(['part', 'source', 'material', 'mass g', 'volume mm³', 'process'],
             [[esc(p['name']) + (' <span class="muted">(tip)</span>' if p['role'] == 'tip' else ''), f'<span class="mono">{esc(p["source"] or "-")}</span>', esc(p['material']),
               _f(p['mass'], 2) + (' set' if p['mass_set'] else ''), _f(vol.get(p['name'], {}).get('volume'), 1), esc(p['process_label'])] for p in c['parts']], num=(3, 4)) + '</section>')
    I = T['inertia']
    H.append('<section><h2>Mass properties</h2><div class="grid2"><div>' + _table(['quantity', 'value'], [
        ['total mass', f'{T["mass"]:.3f} g'], ['center of mass', ', '.join(_f(x, 3) for x in T['com']) + ' mm'],
        ['principal moments', ', '.join(_f(x, 1) for x in T['principal']) + ' g·mm²'], ['radii of gyration', ', '.join(_f(x, 2) for x in T['gyration']) + ' mm'],
        ['critical spin', f'{T["wcrit_rpm"]:,} rpm'], ['wobbles out below', f'{T["wobble_rpm"]:,} rpm']], num=(1,)) + '</div><div><h3>Inertia tensor about the center of mass (g·mm²)</h3>'
        + _table(['', 'x', 'y', 'z'], [[a] + [_f(v, 1) for v in row] for a, row in zip('xyz', I)], num=(1, 2, 3)) + '</div></div>'
        + _table(['part', 'mass g', 'volume mm³', 'density g/cm³', 'principal moments g·mm²', 'closed'],
                 [[esc(p['name']), _f(p['mass'], 3), _f(p['volume'], 1), _f(p['density'], 3), ', '.join(f'{x:,.0f}' for x in p['principal']), 'yes' if p['watertight'] else 'no'] for p in mt['parts']], num=(1, 2, 3)) + '</section>')
    H.append('<section><h2>Rules and balance</h2>' + _table(['', 'check'], [[_tag('pass' if r['ok'] else 'note' if r.get('advice') else 'fail'), esc(r['msg'])] for r in c['rules']])
             + f'<p>Balance: {esc(bal["msg"])} Imbalance {bal["imbalance_gmm"]} g·mm, axis tilt {bal["axis_tilt"]}°.</p>'
             + ''.join(f'<p class="muted">Option {i + 1}: {esc(s["msg"])}</p>' for i, s in enumerate(bal.get('suggestions', [])[:3])) + '</section>')
    H.append(f'<section><h2>Durability</h2><p>Rated at a {dur["force"]:.0f} N hit ({esc(dur["force_source"])}). {esc(dur["msg"])}</p>'
             + _table(['part', 'material', 'verdict', 'safety factor', 'governs', 'finding'],
                      [[esc(p['name']), esc(p['material']), _tag(p['verdict']), _f(p.get('safety_factor'), 2), esc(p.get('governs', '-')), esc(p['msg'])] for p in dur['parts']], num=(3,))
             + f'<p class="muted">{esc(dur["note"])}</p></section>')
    dfm = [[esc(p['name']), _tag(d['level']), esc(d['msg'])] for p in c['parts'] for d in p['dfm']]
    H.append('<section><h2>Printability</h2>' + (_table(['part', 'level', 'finding'], dfm) if dfm else '<p>Every part prints as modeled.</p>') + '</section>')
    vs = api.versions(bid)
    H.append('<section><h2>Version history</h2>' + (f'<p>{len(vs)} saved version{"s" * (len(vs) != 1)}, newest first.</p>' + _table(['version', 'saved', 'mass g', 'diameter mm', 'note'],
             [[f'<span class="mono">{esc(v["id"])}</span>', esc(v['time']), _f(v['summary']['mass'], 2), _f(v['summary']['diameter'], 2), esc(v['note'] or '-')] for v in vs[:8]], num=(2, 3))
             if vs else '<p>No saved versions yet. Every save keeps the previous config.</p>') + '</section>')
    for j in jobs:
        if j.get('kind') in SECTIONS:
            H.append('<section>' + SECTIONS[j['kind']](j) + '</section>')
    notes = [x for x in cfg.get('notes', []) if isinstance(x, str)]
    if notes:
        H.append('<section><h2>Notes</h2>' + ''.join(f'<p>{esc(n)}</p>' for n in notes) + '</section>')
    src = cfg.get('source') or {}
    H.append(f'<footer>Generated by beysim on {stamp}. Units: millimetres, grams, Z up, Z = 0 at the lowest tip point.'
             + (f' Source: {esc(src.get("title") or "")} {esc(src.get("url") or "")}.' if src else '') + '</footer>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(b["name"])} design report</title><style>{CSS}</style></head><body><main>{"".join(H)}</main></body></html>')


def _images(images):
    out = []
    for n, u in (images or {}).items():
        u = str(u)
        if len(u) > MAX_IMG or not IMG.fullmatch(u):
            raise ValueError(f'image "{n}" must be a PNG, JPEG or WebP data URL under 8 MB')
        out.append((n, re.sub(r'\s', '', u)))
    return out


def write(bid, opts=None, out=None):
    out = Path(out) if out else api.HOME / 'reports' / f'{Path(str(bid)).name}-{time.strftime("%Y%m%d-%H%M%S")}.html'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(bid, opts), encoding='utf-8')
    return str(out)
