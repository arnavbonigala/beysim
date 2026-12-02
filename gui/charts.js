const PALETTES = {
  dark: ['#56b4e9', '#e69f00', '#2fbf8f', '#e78ac3', '#f0e442', '#f07b3f', '#8c9cff', '#b8bcc2'],
  light: ['#0072b2', '#d55e00', '#00845f', '#b14f8c', '#8a6d00', '#3a8fc2', '#5b4fc4', '#5f6368'],
};
const DIVERGE = { dark: { lo: '#e8803a', mid: '#2e3237', hi: '#4f93e6' }, light: { lo: '#e66101', mid: '#eef0f3', hi: '#2b6cc4' } };

const probe = document.createElement('canvas').getContext('2d');
function rgb(c) {
  probe.fillStyle = '#000';
  probe.fillStyle = c;
  const s = probe.fillStyle;
  if (s[0] === '#') return [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16));
  return s.match(/[\d.]+/g).slice(0, 3).map(Number);
}
const lum = c => rgb(c).map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0);
const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
const mix = (a, b, t) => { const p = rgb(a), q = rgb(b); return `rgb(${p.map((v, i) => Math.round(v + (q[i] - v) * t)).join(',')})`; };
const alpha = (c, a) => `rgba(${rgb(c).join(',')},${a})`;

function theme() {
  const s = getComputedStyle(document.documentElement), v = n => s.getPropertyValue(n).trim();
  const t = { ink: v('--ink'), muted: v('--muted'), rule: v('--rule'), panel: v('--panel'), sunk: v('--sunk'), accent: v('--accent'), font: v('--font') || 'system-ui, sans-serif' };
  t.mode = lum(t.panel) < .2 ? 'dark' : 'light';
  t.colors = PALETTES[t.mode];
  return t;
}

export function palette() { return theme().colors; }

export function divergingColor(v, mode = theme().mode) {
  const d = DIVERGE[mode];
  return v < .5 ? mix(d.mid, d.lo, Math.min(1, (.5 - v) * 2)) : mix(d.mid, d.hi, Math.min(1, (v - .5) * 2));
}

export function niceTicks(lo, hi, n = 5) {
  if (!isFinite(lo) || !isFinite(hi)) return [0, 1];
  if (lo === hi) { lo -= Math.abs(lo) * .1 || 1; hi += Math.abs(hi) * .1 || 1; }
  const raw = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map(m => m * p).find(s => s >= raw);
  const out = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toPrecision(12));
  if (out[out.length - 1] < hi) out.push(+(out[out.length - 1] + step).toPrecision(12));
  out.step = step;
  return out;
}

const fmtTick = (v, step) => v.toLocaleString(undefined, { maximumFractionDigits: Math.max(0, -Math.floor(Math.log10(step) + 1e-9)) });
const fmtVal = v => v == null || !isFinite(v) ? 'n/a' : v.toLocaleString(undefined, { maximumSignificantDigits: Math.abs(v) >= 1000 ? 6 : 4 });
const withUnit = (label, unit) => label ? label + (unit ? ` (${unit})` : '') : unit || '';
const extent = arr => { let lo = Infinity, hi = -Infinity; for (const v of arr) if (v != null && isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; } return [lo, hi]; };

function h(tag, attrs = {}, text) {
  const n = document.createElement(tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (text != null) n.textContent = text;
  return n;
}

let tipEl;
function showTip(cv, ax, ay, rows) {
  tipEl ??= document.body.appendChild(h('div', { class: 'xch-tip', 'aria-hidden': 'true' }));
  tipEl.replaceChildren(...rows.map(([color, a, b]) => {
    const r = h('div', { class: color === 'head' ? 'xch-th' : '' });
    if (color && color !== 'head') r.append(h('i', { style: `background:${color}` }));
    r.append(h('span', {}, a));
    if (b != null) r.append(h('b', {}, b));
    return r;
  }));
  tipEl.hidden = false;
  const c = cv.getBoundingClientRect(), w = tipEl.offsetWidth, ht = tipEl.offsetHeight;
  let x = c.left + ax + 14, y = c.top + ay + 14;
  if (x + w > innerWidth - 6) x = c.left + ax - w - 14;
  if (y + ht > innerHeight - 6) y = c.top + ay - ht - 14;
  tipEl.style.left = Math.max(6, x) + 'px';
  tipEl.style.top = Math.max(6, y) + 'px';
}
const hideTip = () => { if (tipEl) tipEl.hidden = true; };

function base(canvas, opts, impl) {
  const ctx = canvas.getContext('2d');
  let o = opts, hover = null, layout = null, t = null, keyed = false;
  canvas.setAttribute('role', 'img');
  canvas.tabIndex = 0;
  canvas.classList.add('xch');
  const live = h('div', { class: 'sr', 'aria-live': 'polite' });
  const table = h('table', { class: 'sr' });
  canvas.after(live, table);

  function draw() {
    const dpr = devicePixelRatio || 1, w = canvas.clientWidth, ht = canvas.clientHeight;
    if (!w || !ht) return;
    const W = Math.round(w * dpr), H = Math.round(ht * dpr);
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    t = theme();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, ht);
    ctx.textBaseline = 'middle';
    ctx.lineJoin = ctx.lineCap = 'round';
    layout = impl.draw(ctx, w, ht, o, t, hover);
    const tip = hover != null && impl.tip(o, hover, layout, t);
    if (tip) { showTip(canvas, tip.x, tip.y, tip.rows); if (keyed) live.textContent = tip.rows.map(r => [r[1], r[2]].filter(v => v != null).join(' ')).join(', '); }
    else hideTip();
  }

  function describe() {
    canvas.setAttribute('aria-label', o.label || impl.label(o));
    const [head, rows] = impl.table(o);
    table.hidden = o.table === false;
    table.replaceChildren(h('caption', {}, o.title || impl.label(o)), h('tr'), ...rows.map(r => { const tr = h('tr'); r.forEach(c => tr.append(h('td', {}, c))); return tr; }));
    head.forEach(c => table.children[1].append(h('th', { scope: 'col' }, c)));
  }

  const setHover = (v, kb) => { keyed = kb; hover = v; draw(); };
  const pos = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const onMove = e => { if (!layout) return; const v = impl.hit(o, layout, ...pos(e)); canvas.style.cursor = v != null && o.onCell ? 'pointer' : ''; if (JSON.stringify(v) !== JSON.stringify(hover)) setHover(v, false); };
  const onLeave = () => setHover(null, false);
  const onClick = e => { const v = layout && impl.hit(o, layout, ...pos(e)); if (v != null) impl.activate?.(o, v); };
  const onKey = e => {
    if ((e.key === 'Enter' || e.key === ' ') && hover != null && impl.activate) { impl.activate(o, hover); e.preventDefault(); return; }
    if (e.key === 'Escape' && hover != null) { setHover(null, true); e.preventDefault(); return; }
    const v = impl.nav(o, hover, e.key);
    if (v === undefined) return;
    e.preventDefault();
    setHover(v, true);
  };
  const onBlur = () => { if (keyed) setHover(null, false); };
  const ev = [['pointermove', onMove], ['pointerleave', onLeave], ['click', onClick], ['keydown', onKey], ['blur', onBlur]];
  ev.forEach(([n, f]) => canvas.addEventListener(n, f));
  const ro = new ResizeObserver(draw);
  ro.observe(canvas);
  const mo = new MutationObserver(draw);
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class', 'style'] });
  const mq = matchMedia('(prefers-color-scheme: dark)');
  mq.addEventListener('change', draw);
  describe();
  draw();
  return {
    update(next) { o = { ...o, ...next }; hover = null; describe(); draw(); },
    destroy() {
      ev.forEach(([n, f]) => canvas.removeEventListener(n, f));
      ro.disconnect(); mo.disconnect(); mq.removeEventListener('change', draw);
      live.remove(); table.remove(); hideTip();
      canvas.removeAttribute('role'); canvas.removeAttribute('aria-label'); canvas.removeAttribute('tabindex'); canvas.classList.remove('xch');
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height);
    },
  };
}

const font = (t, size = 11.5, weight = 400) => `${weight} ${size}px ${t.font}`;

function xyFrame(ctx, w, ht, o, t, xs, ys, legendH) {
  const xt = niceTicks(...extent(xs), Math.max(2, Math.floor(w / 90))), yt = niceTicks(...extent(ys), Math.max(2, Math.floor(ht / 50)));
  ctx.font = font(t);
  const ylw = Math.max(...yt.map(v => ctx.measureText(fmtTick(v, yt.step)).width));
  const L = ylw + 10 + (o.yLabel || o.yUnit ? 18 : 0), R = 12, T = legendH + 10, B = 24 + (o.xLabel || o.xUnit ? 16 : 0);
  const box = { L, T, R: w - R, B: ht - B, x0: xt[0], x1: xt.at(-1), y0: yt[0], y1: yt.at(-1) };
  box.sx = v => L + (v - box.x0) / (box.x1 - box.x0) * (box.R - L);
  box.sy = v => box.B - (v - box.y0) / (box.y1 - box.y0) * (box.B - T);
  box.ix = px => box.x0 + (px - L) / (box.R - L) * (box.x1 - box.x0);
  ctx.strokeStyle = t.rule; ctx.lineWidth = 1; ctx.fillStyle = t.muted;
  ctx.textAlign = 'right';
  for (const v of yt) { const y = Math.round(box.sy(v)) + .5; ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(box.R, y); ctx.stroke(); ctx.fillText(fmtTick(v, yt.step), L - 6, y); }
  ctx.textAlign = 'center';
  for (const v of xt) { const x = Math.round(box.sx(v)) + .5; ctx.beginPath(); ctx.moveTo(x, T); ctx.lineTo(x, box.B + 4); ctx.stroke(); ctx.fillText(fmtTick(v, xt.step), x, box.B + 12); }
  ctx.strokeStyle = t.muted;
  ctx.beginPath(); ctx.moveTo(L + .5, T); ctx.lineTo(L + .5, box.B + .5); ctx.lineTo(box.R, box.B + .5); ctx.stroke();
  ctx.fillStyle = t.ink; ctx.font = font(t, 12, 500);
  if (o.xLabel || o.xUnit) ctx.fillText(withUnit(o.xLabel, o.xUnit), (L + box.R) / 2, ht - 9);
  if (o.yLabel || o.yUnit) { ctx.save(); ctx.translate(9, (T + box.B) / 2); ctx.rotate(-Math.PI / 2); ctx.fillText(withUnit(o.yLabel, o.yUnit), 0, 0); ctx.restore(); }
  return box;
}

function legend(ctx, w, t, entries, draw) {
  ctx.font = font(t, 12);
  let x = 8, y = 10;
  for (const [name, color] of entries) {
    const tw = ctx.measureText(name).width + 26;
    if (x + tw > w - 8 && x > 8) { x = 8; y += 18; }
    if (draw) { ctx.fillStyle = color; ctx.fillRect(x, y - 5, 12, 10); ctx.fillStyle = t.ink; ctx.textAlign = 'left'; ctx.fillText(name, x + 17, y); }
    x += tw;
  }
  return entries.length > 1 ? y + 10 : 0;
}

function nearest(xs, v) {
  let lo = 0, hi = xs.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (xs[m] < v) lo = m; else hi = m; }
  return Math.abs(xs[lo] - v) <= Math.abs(xs[hi] - v) ? lo : hi;
}

const thin = (n, max = 200) => { const k = Math.ceil(n / max), out = []; for (let i = 0; i < n; i += k) out.push(i); return out; };

export function lineChart(canvas, opts) {
  const colorOf = (o, t, i) => o.series[i].color || t.colors[i % t.colors.length];
  return base(canvas, opts, {
    draw(ctx, w, ht, o, t, hover) {
      const S = o.series.filter(s => s.x.length);
      if (!S.length) { ctx.fillStyle = t.muted; ctx.font = font(t, 13); ctx.textAlign = 'center'; ctx.fillText('No data', w / 2, ht / 2); return null; }
      const ents = S.map((s, i) => [s.name, colorOf(o, t, i)]);
      const lh = S.length > 1 ? legend(ctx, w, t, ents, false) : 0;
      const ys = S.flatMap(s => [...s.y, ...(s.band ? [...s.band.lo, ...s.band.hi] : [])]);
      const box = xyFrame(ctx, w, ht, o, t, S.flatMap(s => s.x), ys, lh);
      legend(ctx, w, t, ents, true);
      ctx.save(); ctx.beginPath(); ctx.rect(box.L, box.T - 2, box.R - box.L, box.B - box.T + 4); ctx.clip();
      S.forEach((s, i) => {
        if (!s.band) return;
        ctx.fillStyle = alpha(colorOf(o, t, i), t.mode === 'dark' ? .2 : .16);
        ctx.beginPath();
        s.x.forEach((x, j) => ctx.lineTo(box.sx(x), box.sy(s.band.hi[j])));
        for (let j = s.x.length - 1; j >= 0; j--) ctx.lineTo(box.sx(s.x[j]), box.sy(s.band.lo[j]));
        ctx.fill();
      });
      S.forEach((s, i) => {
        ctx.strokeStyle = colorOf(o, t, i); ctx.lineWidth = 2; ctx.beginPath();
        let pen = false;
        s.x.forEach((x, j) => { const y = s.y[j]; if (y == null || !isFinite(y)) { pen = false; return; } pen ? ctx.lineTo(box.sx(x), box.sy(y)) : ctx.moveTo(box.sx(x), box.sy(y)); pen = true; });
        ctx.stroke();
      });
      ctx.restore();
      ctx.font = font(t, 11); ctx.textAlign = 'left';
      for (const m of o.markers || []) {
        if (m.x < box.x0 || m.x > box.x1) continue;
        const x = Math.round(box.sx(m.x)) + .5;
        ctx.strokeStyle = t.muted; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(x, box.T); ctx.lineTo(x, box.B); ctx.stroke(); ctx.setLineDash([]);
        if (m.label) { ctx.fillStyle = t.muted; ctx.fillText(m.label, Math.min(x + 4, box.R - ctx.measureText(m.label).width), box.T + 7); }
      }
      if (hover) {
        const x = Math.round(box.sx(hover.x)) + .5;
        ctx.strokeStyle = t.ink; ctx.globalAlpha = .5; ctx.beginPath(); ctx.moveTo(x, box.T); ctx.lineTo(x, box.B); ctx.stroke(); ctx.globalAlpha = 1;
        S.forEach((s, i) => { const j = nearest(s.x, hover.x), y = s.y[j]; if (y == null) return; ctx.fillStyle = colorOf(o, t, i); ctx.strokeStyle = t.panel; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(box.sx(s.x[j]), box.sy(y), 4, 0, 7); ctx.fill(); ctx.stroke(); });
      }
      return box;
    },
    hit(o, box, x, y) { return box && o.series[0]?.x.length && x >= box.L && x <= box.R && y >= box.T && y <= box.B ? { x: o.series[0].x[nearest(o.series[0].x, box.ix(x))] } : null; },
    nav(o, hover, key) {
      const xs = o.series[0]?.x || [];
      if (!xs.length) return;
      const i = hover ? nearest(xs, hover.x) : -1, step = Math.max(1, Math.round(xs.length / 20));
      const j = { ArrowRight: i + 1, ArrowLeft: i < 0 ? xs.length - 1 : i - 1, PageUp: i + step, PageDown: i - step, Home: 0, End: xs.length - 1 }[key];
      return j === undefined ? undefined : { x: xs[Math.max(0, Math.min(xs.length - 1, j))] };
    },
    tip(o, hover, box, t) {
      if (!box) return null;
      const rows = [['head', withUnit(o.xLabel || 'x', ''), fmtVal(hover.x) + (o.xUnit ? ' ' + o.xUnit : '')]];
      o.series.forEach((s, i) => {
        if (!s.x.length) return;
        const j = nearest(s.x, hover.x), b = s.band ? ` (${fmtVal(s.band.lo[j])} to ${fmtVal(s.band.hi[j])})` : '';
        rows.push([colorOf(o, t, i), s.name, fmtVal(s.y[j]) + (o.yUnit ? ' ' + o.yUnit : '') + b]);
      });
      return { x: box.sx(hover.x), y: box.T, rows };
    },
    label(o) {
      const S = o.series.filter(s => s.y.length);
      return `Line chart of ${withUnit(o.yLabel || 'value', o.yUnit)} against ${withUnit(o.xLabel || 'x', o.xUnit)}. ` + S.map(s => { const [lo, hi] = extent(s.y); return `${s.name}: starts at ${fmtVal(s.y[0])}, ends at ${fmtVal(s.y.at(-1))}, ranges ${fmtVal(lo)} to ${fmtVal(hi)}`; }).join('. ') + (S.length ? '.' : 'No data.');
    },
    table(o) {
      return [['Series', withUnit(o.xLabel || 'x', o.xUnit), withUnit(o.yLabel || 'y', o.yUnit)], o.series.flatMap(s => thin(s.x.length).map(j => [s.name, fmtVal(s.x[j]), fmtVal(s.y[j])]))];
    },
  });
}

export function heatmap(canvas, opts) {
  const fmt = o => o.format || (v => Math.round(v * 100) + '%');
  const at = (o, r, c) => o.values[r]?.[c];
  return base(canvas, opts, {
    draw(ctx, w, ht, o, t, hover) {
      const nr = o.rows.length, nc = o.cols.length, f = fmt(o);
      if (!nr || !nc) return null;
      ctx.font = font(t, 12);
      const th = o.title ? 22 : 0, legH = 40;
      const rlw = Math.min(Math.max(...o.rows.map(r => ctx.measureText(r).width)) + 12, w * .32);
      const clw = Math.max(...o.cols.map(c => ctx.measureText(c).width));
      let cs = Math.min((w - rlw - 8) / nc, 64);
      const rotate = clw + 8 > cs;
      const chH = rotate ? Math.min(clw, 110) * .71 + 14 : 20;
      cs = Math.max(4, Math.min(cs, (ht - th - chH - legH) / nr));
      const L = rlw + Math.max(0, (w - rlw - nc * cs - 8) / 2), T = th + chH, box = { L, T, cs, nr, nc };
      if (o.title) { ctx.fillStyle = t.ink; ctx.font = font(t, 13, 600); ctx.textAlign = 'left'; ctx.fillText(o.title, 4, 11); }
      const clip = (s, max) => { if (ctx.measureText(s).width <= max) return s; while (s.length > 1 && ctx.measureText(s + '…').width > max) s = s.slice(0, -1); return s + '…'; };
      ctx.font = font(t, 12);
      o.rows.forEach((r, i) => { const on = hover?.r === i; ctx.fillStyle = on ? t.ink : t.muted; ctx.font = font(t, 12, on ? 600 : 400); ctx.textAlign = 'right'; ctx.fillText(clip(r, rlw - 10), L - 6, T + (i + .5) * cs); });
      o.cols.forEach((c, j) => {
        const on = hover?.c === j, x = L + (j + .5) * cs;
        ctx.fillStyle = on ? t.ink : t.muted; ctx.font = font(t, 12, on ? 600 : 400);
        if (rotate) { ctx.save(); ctx.translate(x, T - 6); ctx.rotate(-Math.PI / 4); ctx.textAlign = 'left'; ctx.fillText(clip(c, Math.min(110, (w - x - 4) / .71)), 0, 0); ctx.restore(); }
        else { ctx.textAlign = 'center'; ctx.fillText(clip(c, cs - 4), x, T - 10); }
      });
      const fs = Math.min(12, cs * .3);
      for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) {
        const v = at(o, i, j), x = L + j * cs, y = T + i * cs;
        const bg = v == null ? t.sunk : divergingColor(v, t.mode);
        ctx.fillStyle = bg; ctx.fillRect(x + .5, y + .5, cs - 1, cs - 1);
        if (v == null && cs >= 8) { ctx.strokeStyle = t.rule; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x + 3, y + cs - 3); ctx.lineTo(x + cs - 3, y + 3); ctx.stroke(); }
        if (v != null && cs >= 26) {
          ctx.fillStyle = contrast(bg, '#ffffff') >= contrast(bg, '#111418') ? '#ffffff' : '#111418';
          ctx.font = font(t, fs, 500); ctx.textAlign = 'center'; ctx.fillText(f(v), x + cs / 2, y + cs / 2 + .5);
        }
      }
      if (hover) { ctx.strokeStyle = t.ink; ctx.lineWidth = 2; ctx.strokeRect(L + hover.c * cs + 1, T + hover.r * cs + 1, cs - 2, cs - 2); }
      const gw = Math.min(220, Math.max(120, nc * cs)), gy = T + nr * cs + 10, g = ctx.createLinearGradient(L, 0, L + gw, 0);
      for (let k = 0; k <= 10; k++) g.addColorStop(k / 10, divergingColor(k / 10, t.mode));
      ctx.fillStyle = g; ctx.fillRect(L, gy, gw, 8);
      ctx.fillStyle = t.muted; ctx.font = font(t, 11);
      [[0, 'left'], [.5, 'center'], [1, 'right']].forEach(([v, a]) => { ctx.textAlign = a; ctx.fillText(f(v), L + gw * v, gy + 19); });
      return box;
    },
    hit(o, b, x, y) {
      if (!b) return null;
      const c = Math.floor((x - b.L) / b.cs), r = Math.floor((y - b.T) / b.cs);
      return r >= 0 && c >= 0 && r < b.nr && c < b.nc ? { r, c } : null;
    },
    nav(o, hv, key) {
      const nr = o.rows.length, nc = o.cols.length, cl = (v, n) => Math.max(0, Math.min(n - 1, v));
      if (!nr || !nc) return;
      const { r = 0, c = 0 } = hv || {};
      if (!hv && key.startsWith('Arrow')) return { r: 0, c: 0 };
      const m = { ArrowUp: [r - 1, c], ArrowDown: [r + 1, c], ArrowLeft: [r, c - 1], ArrowRight: [r, c + 1], Home: [r, 0], End: [r, nc - 1], PageUp: [0, c], PageDown: [nr - 1, c] }[key];
      return m && { r: cl(m[0], nr), c: cl(m[1], nc) };
    },
    tip(o, hv, b) {
      if (!b) return null;
      const v = at(o, hv.r, hv.c);
      return { x: b.L + (hv.c + 1) * b.cs, y: b.T + hv.r * b.cs, rows: [['head', `${o.rows[hv.r]} vs ${o.cols[hv.c]}`], [null, o.valueLabel || 'Win rate', v == null ? 'n/a' : fmt(o)(v)]] };
    },
    activate(o, hv) { o.onCell?.(hv.r, hv.c, at(o, hv.r, hv.c)); },
    label(o) {
      const f = fmt(o), cells = [];
      o.rows.forEach((r, i) => o.cols.forEach((c, j) => { const v = at(o, i, j); if (v != null) cells.push([v, r, c]); }));
      cells.sort((a, b) => b[0] - a[0]);
      const best = cells[0], worst = cells.at(-1);
      return `${o.title || 'Matchup heatmap'}: ${o.rows.length} rows by ${o.cols.length} columns of ${(o.valueLabel || 'win rate').toLowerCase()}, row against column.` + (best ? ` Highest ${f(best[0])}, ${best[1]} vs ${best[2]}. Lowest ${f(worst[0])}, ${worst[1]} vs ${worst[2]}.` : '') + ' Use arrow keys to read cells.';
    },
    table(o) { const f = fmt(o); return [['', ...o.cols], o.rows.map((r, i) => [r, ...o.cols.map((_, j) => { const v = at(o, i, j); return v == null ? 'n/a' : f(v); })])]; },
  });
}

export function barChart(canvas, opts) {
  const bars = o => o.sort ? [...o.bars].sort((a, b) => b.value - a.value) : o.bars;
  const vfmt = (o, b) => fmtVal(b.value) + (b.err ? ' ± ' + fmtVal(b.err) : '') + (o.unit ? ' ' + o.unit : '');
  return base(canvas, opts, {
    draw(ctx, w, ht, o, t, hover) {
      const B = bars(o);
      if (!B.length) return null;
      ctx.font = font(t, 12);
      const lw = Math.min(Math.max(...B.map(b => ctx.measureText(b.label).width)) + 12, w * .35);
      const lo = Math.min(0, ...B.map(b => b.value - (b.err || 0))), hi = Math.max(0, ...B.map(b => b.value + (b.err || 0)));
      const ticks = niceTicks(lo, hi, Math.max(2, Math.floor((w - lw) / 90)));
      const L = lw, R = w - 14, T = 6, Bt = ht - 24, rh = (Bt - T) / B.length;
      const sx = v => L + (v - ticks[0]) / (ticks.at(-1) - ticks[0]) * (R - L);
      ctx.strokeStyle = t.rule; ctx.lineWidth = 1; ctx.fillStyle = t.muted; ctx.textAlign = 'center'; ctx.font = font(t, 11.5);
      for (const v of ticks) { const x = Math.round(sx(v)) + .5; ctx.beginPath(); ctx.moveTo(x, T); ctx.lineTo(x, Bt + 4); ctx.stroke(); ctx.fillText(fmtTick(v, ticks.step) + (o.unit && v === ticks.at(-1) ? ' ' + o.unit : ''), Math.min(x, R - 4), Bt + 13); }
      const th = Math.min(22, rh * .66), x0 = sx(0);
      B.forEach((b, i) => {
        const yc = T + (i + .5) * rh, x1 = sx(b.value), on = hover === i;
        ctx.fillStyle = b.color || t.colors[0];
        ctx.globalAlpha = hover == null || on ? 1 : .55;
        ctx.fillRect(Math.min(x0, x1), yc - th / 2, Math.abs(x1 - x0), th);
        ctx.globalAlpha = 1;
        if (b.err) {
          const a = sx(b.value - b.err), z = sx(b.value + b.err), c = th * .3;
          ctx.strokeStyle = t.ink; ctx.lineWidth = 1.5; ctx.beginPath();
          ctx.moveTo(a, yc); ctx.lineTo(z, yc); ctx.moveTo(a, yc - c); ctx.lineTo(a, yc + c); ctx.moveTo(z, yc - c); ctx.lineTo(z, yc + c); ctx.stroke();
        }
        ctx.fillStyle = on ? t.ink : t.muted; ctx.font = font(t, 12, on ? 600 : 400); ctx.textAlign = 'right';
        let s = b.label;
        while (s.length > 1 && ctx.measureText(s).width > lw - 10) s = s.slice(0, -2) + '…';
        ctx.fillText(s, L - 8, yc);
      });
      ctx.strokeStyle = t.muted; ctx.beginPath(); ctx.moveTo(Math.round(x0) + .5, T); ctx.lineTo(Math.round(x0) + .5, Bt); ctx.stroke();
      return { L, R, T, Bt, rh, sx, th, n: B.length };
    },
    hit(o, b, x, y) { if (!b || y < b.T || y > b.Bt) return null; const i = Math.floor((y - b.T) / b.rh); return i >= 0 && i < b.n ? i : null; },
    nav(o, hv, key) {
      const n = o.bars.length;
      if (!n) return;
      const i = hv ?? -1, j = { ArrowDown: i + 1, ArrowUp: i < 0 ? n - 1 : i - 1, Home: 0, End: n - 1 }[key];
      return j === undefined ? undefined : Math.max(0, Math.min(n - 1, j));
    },
    tip(o, i, b, t) { if (!b) return null; const bar = bars(o)[i]; return { x: Math.max(b.sx(bar.value), b.sx(0)), y: b.T + i * b.rh, rows: [[bar.color || t.colors[0], bar.label, vfmt(o, bar)]] }; },
    activate(o, i) { o.onBar?.(bars(o)[i], i); },
    label(o) { const B = bars(o); return `Bar chart${o.title ? ' of ' + o.title : ''}: ` + B.map(b => `${b.label} ${vfmt(o, b)}`).join(', ') + '.'; },
    table(o) { return [['Item', 'Value' + (o.unit ? ` (${o.unit})` : ''), 'Error'], bars(o).map(b => [b.label, fmtVal(b.value), b.err ? fmtVal(b.err) : ''])]; },
  });
}

export function paretoFrontier(points) {
  const out = [];
  for (const p of [...points].sort((a, b) => a.x - b.x || b.y - a.y)) if (!out.length || p.y > out.at(-1).y) out.push(p);
  return out;
}

export function scatter(canvas, opts) {
  const order = o => [...o.points].sort((a, b) => a.x - b.x);
  return base(canvas, opts, {
    draw(ctx, w, ht, o, t, hover) {
      const P = o.points;
      if (!P.length) return null;
      const box = xyFrame(ctx, w, ht, o, t, P.map(p => p.x), P.map(p => p.y), 0);
      const front = o.frontier ? paretoFrontier(P) : [];
      if (front.length > 1) {
        ctx.strokeStyle = t.ink; ctx.globalAlpha = .7; ctx.lineWidth = 1.5; ctx.setLineDash([5, 4]); ctx.beginPath();
        front.forEach(p => ctx.lineTo(box.sx(p.x), box.sy(p.y)));
        ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
      }
      const fs = new Set(front), hp = hover == null ? null : order(o)[hover];
      for (const p of P) {
        const r = p.size || 4, on = p === hp;
        ctx.fillStyle = p.color || t.colors[0];
        ctx.globalAlpha = fs.size && !fs.has(p) && !on ? .6 : 1;
        ctx.beginPath(); ctx.arc(box.sx(p.x), box.sy(p.y), on ? r + 2 : r, 0, 7); ctx.fill();
        ctx.globalAlpha = 1;
        if (fs.has(p) || on) { ctx.strokeStyle = t.ink; ctx.lineWidth = 1.5; ctx.stroke(); }
      }
      return box;
    },
    hit(o, b, x, y) {
      if (!b) return null;
      let best = null, bd = 14;
      order(o).forEach((p, i) => { const d = Math.hypot(b.sx(p.x) - x, b.sy(p.y) - y); if (d < bd) { bd = d; best = i; } });
      return best;
    },
    nav(o, hv, key) {
      const n = o.points.length;
      if (!n) return;
      const i = hv ?? -1, j = { ArrowRight: i + 1, ArrowLeft: i < 0 ? n - 1 : i - 1, Home: 0, End: n - 1 }[key];
      return j === undefined ? undefined : Math.max(0, Math.min(n - 1, j));
    },
    tip(o, i, b, t) {
      if (!b) return null;
      const p = order(o)[i], on = o.frontier && paretoFrontier(o.points).includes(p);
      const rows = [[p.color || t.colors[0], p.label || 'Point'], [null, withUnit(o.xLabel || 'x', ''), fmtVal(p.x) + (o.xUnit ? ' ' + o.xUnit : '')], [null, withUnit(o.yLabel || 'y', ''), fmtVal(p.y) + (o.yUnit ? ' ' + o.yUnit : '')]];
      if (on) rows.push([null, 'On the Pareto frontier']);
      return { x: b.sx(p.x), y: b.sy(p.y), rows };
    },
    activate(o, i) { o.onPoint?.(order(o)[i], i); },
    label(o) {
      const f = o.frontier ? paretoFrontier(o.points) : [];
      return `Scatter plot of ${o.points.length} points, ${withUnit(o.yLabel || 'y', o.yUnit)} against ${withUnit(o.xLabel || 'x', o.xUnit)}.` + (f.length ? ` Pareto frontier (lowest ${o.xLabel || 'x'}, highest ${o.yLabel || 'y'}): ${f.map(p => p.label || `${fmtVal(p.x)}, ${fmtVal(p.y)}`).join(', ')}.` : '');
    },
    table(o) { const f = new Set(o.frontier ? paretoFrontier(o.points) : []); return [['Label', withUnit(o.xLabel || 'x', o.xUnit), withUnit(o.yLabel || 'y', o.yUnit), ...(o.frontier ? ['Frontier'] : [])], order(o).map(p => [p.label || '', fmtVal(p.x), fmtVal(p.y), ...(o.frontier ? [f.has(p) ? 'yes' : 'no'] : [])])]; },
  });
}
