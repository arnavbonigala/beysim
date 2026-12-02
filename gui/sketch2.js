const NP = { point: 2, line: 4, circle: 3, arc: 5, rect: 4, polygon: 4 };
const RAD = Math.PI / 180;
export const CONSTRAINTS = ['coincident', 'horizontal', 'vertical', 'parallel', 'perpendicular', 'tangent', 'equal', 'distance', 'radius', 'diameter', 'angle', 'fix', 'concentric', 'point_on', 'symmetric'];

const FN = { sqrt: Math.sqrt, sin: d => Math.sin(d * RAD), cos: d => Math.cos(d * RAD), tan: d => Math.tan(d * RAD), min: Math.min, max: Math.max, abs: Math.abs, round: Math.round };
export function evalExpr(src, vars = {}) {
  const s = String(src).replace(/^=/, ''); let i = 0;
  const ws = () => { while (s[i] === ' ') i++; };
  const atom = () => {
    ws();
    if (s[i] === '(') { i++; const v = add(); ws(); if (s[i++] !== ')') throw new Error('missing )'); return v; }
    if (s[i] === '-' || s[i] === '+') { const neg = s[i++] === '-'; const v = pow(); return neg ? -v : v; }
    const m = /^(\d+\.?\d*(?:e[+-]?\d+)?|\.\d+)/i.exec(s.slice(i)) || /^[A-Za-z_]\w*/.exec(s.slice(i));
    if (!m) throw new Error(`cannot read "${s}"`);
    i += m[0].length;
    if (/^[\d.]/.test(m[0])) return parseFloat(m[0]);
    ws();
    if (s[i] === '(' && FN[m[0]]) { i++; const args = [add()]; ws(); while (s[i] === ',') { i++; args.push(add()); ws(); } if (s[i++] !== ')') throw new Error('missing )'); return FN[m[0]](...args); }
    if (m[0] === 'pi') return Math.PI;
    if (!(m[0] in vars)) throw new Error(`unknown variable "${m[0]}"`);
    return +vars[m[0]];
  };
  const pow = () => { let v = atom(); ws(); if (s.slice(i, i + 2) === '**') { i += 2; v = v ** pow(); } return v; };
  const mul = () => { let v = pow(); for (;;) { ws(); const c = s[i]; if (c === '*' || c === '/' || c === '%') { i++; const r = pow(); v = c === '*' ? v * r : c === '/' ? v / r : v % r; } else return v; } };
  const add = () => { let v = mul(); for (;;) { ws(); const c = s[i]; if (c === '+' || c === '-') { i++; const r = mul(); v = c === '+' ? v + r : v - r; } else return v; } };
  const v = add(); ws();
  if (i < s.length || !Number.isFinite(v)) throw new Error(`cannot read "${s}"`);
  return v;
}
const num = (v, vars) => typeof v === 'string' && v.startsWith('=') ? evalExpr(v, vars) : +v;

function pack(ents) {
  const x = [], idx = {};
  for (const e of ents) {
    if (!(e.type in NP)) throw new Error(`unknown entity type "${e.type}"`);
    idx[e.id] = [e, x.length];
    if (e.type === 'point') x.push(...e.p);
    else if (e.type === 'line' || e.type === 'rect') x.push(...e.p[0], ...e.p[1]);
    else if (e.type === 'circle') x.push(...e.c, e.r);
    else if (e.type === 'arc') x.push(...e.c, e.r, e.a[0] * RAD, e.a[1] * RAD);
    else x.push(...e.c, e.r, (e.rot || 0) * RAD);
  }
  return [x.map(Number), idx];
}
function unpack(ents, x, idx) {
  const r = v => Math.round(v * 1e6) / 1e6;
  for (const e of ents) {
    const i = idx[e.id][1], v = x.slice(i, i + NP[e.type]).map(r);
    if (e.type === 'point') e.p = v;
    else if (e.type === 'line' || e.type === 'rect') e.p = [v.slice(0, 2), v.slice(2)];
    else if (e.type === 'circle') { e.c = v.slice(0, 2); e.r = v[2]; }
    else if (e.type === 'arc') { e.c = v.slice(0, 2); e.r = v[2]; e.a = [r(x[i + 3] / RAD), r(x[i + 4] / RAD)]; }
    else { e.c = v.slice(0, 2); e.r = v[2]; e.rot = r(x[i + 3] / RAD); }
  }
}
function ref(r, idx) {
  if (r === 'origin' || r === 'x_axis' || r === 'y_axis') return [null, r, ''];
  const [id, k = ''] = String(r).split('.');
  if (!idx[id]) throw new Error(`constraint refers to unknown entity "${id}"`);
  return [idx[id][0], idx[id][1], k];
}
export function kindOf(r, idx) {
  const [e, , k] = ref(r, idx);
  if (!e) return r === 'origin' ? 'point' : 'line';
  if ((e.type === 'line' && !k) || ((e.type === 'rect' || e.type === 'polygon') && k[0] === 'e')) return 'line';
  if (['circle', 'arc', 'polygon'].includes(e.type) && !k) return 'circle';
  if (e.type === 'rect' && !k) throw new Error(`"${r}" is a rectangle: name a corner or an edge`);
  return 'point';
}
const corner = (v, k) => [[v[0], v[1]], [v[2], v[1]], [v[2], v[3]], [v[0], v[3]]][((k % 4) + 4) % 4];
const polyV = (e, v, k) => { const a = v[3] + 2 * Math.PI * k / e.n; return [v[0] + v[2] * Math.cos(a), v[1] + v[2] * Math.sin(a)]; };
function pt(r, x, idx) {
  const [e, i, k] = ref(r, idx);
  if (!e) return [0, 0];
  const v = x.slice(i, i + NP[e.type]);
  if (e.type === 'point') return v;
  if (e.type === 'line') return k === 'p1' ? v.slice(2, 4) : v.slice(0, 2);
  if (k === 'c' || k === 'center' || ((e.type === 'circle' || e.type === 'polygon') && !k)) return v.slice(0, 2);
  if (e.type === 'arc') { const a = k === 'end' ? v[4] : v[3]; return [v[0] + v[2] * Math.cos(a), v[1] + v[2] * Math.sin(a)]; }
  if (e.type === 'rect') return corner(v, +k.slice(1) || 0);
  return polyV(e, v, +k.slice(1) || 0);
}
function ln(r, x, idx) {
  const [e, i, k] = ref(r, idx);
  if (!e) return [[0, 0], r === 'x_axis' ? [1, 0] : [0, 1]];
  const v = x.slice(i, i + NP[e.type]);
  if (e.type === 'line') return [v.slice(0, 2), v.slice(2, 4)];
  const j = +k.slice(1) || 0;
  return e.type === 'rect' ? [corner(v, j), corner(v, j + 1)] : [polyV(e, v, j), polyV(e, v, j + 1)];
}
const cr = (r, x, idx) => { const i = ref(r, idx)[1]; return [[x[i], x[i + 1]], x[i + 2]]; };
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]], dot = (a, b) => a[0] * b[0] + a[1] * b[1], crs = (a, b) => a[0] * b[1] - a[1] * b[0], len = a => Math.hypot(a[0], a[1]);
const plDist = (p, A, B) => crs(sub(p, A), sub(B, A)) / (len(sub(B, A)) + 1e-12);

function residual(c, x, idx, init) {
  const { type: t, a, b } = c, v = c.value, ka = kindOf(a, idx), kb = b != null ? kindOf(b, idx) : null;
  const P = r => pt(r, x, idx), L = r => ln(r, x, idx), C = r => cr(r, x, idx);
  if ((t === 'coincident' || t === 'point_on') && (ka === 'point' || kb === 'point') && [ka, kb].some(k => k === 'line' || k === 'circle')) {
    const [p, o, ko] = kb === 'line' || kb === 'circle' ? [a, b, kb] : [b, a, ka];
    if (ko === 'line') return [plDist(P(p), ...L(o))];
    const [cc, r] = C(o); return [len(sub(P(p), cc)) - r];
  }
  if (t === 'coincident') return sub(P(a), P(b));
  if (t === 'horizontal' || t === 'vertical') { const k = t === 'horizontal' ? 1 : 0; const [A, B] = ka === 'line' ? L(a) : [P(a), P(b)]; return [B[k] - A[k]]; }
  if (t === 'parallel' || t === 'perpendicular' || t === 'angle') {
    const la = L(a), lb = L(b), da = sub(la[1], la[0]), db = sub(lb[1], lb[0]), n = len(da) * len(db) + 1e-12;
    if (t === 'parallel') return [crs(da, db) / n];
    if (t === 'perpendicular') return [dot(da, db) / n];
    let d = Math.atan2(crs(da, db), dot(da, db)) - v * RAD; d = ((d + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; return [d];
  }
  if (t === 'equal') return ka === 'line' ? [len(sub(...L(a))) - len(sub(...L(b)))] : [C(a)[1] - C(b)[1]];
  if (t === 'radius' || t === 'diameter') return [C(a)[1] * (t === 'diameter' ? 2 : 1) - v];
  if (t === 'concentric') { const ctr = (r, k) => k === 'circle' ? C(r)[0] : P(r); return sub(ctr(a, ka), ctr(b, kb)); }
  if (t === 'tangent') {
    if (ka === 'line' || kb === 'line') { const [l, o] = ka === 'line' ? [a, b] : [b, a]; const [cc, r] = C(o); return [Math.abs(plDist(cc, ...L(l))) - r]; }
    const [c1, r1] = C(a), [c2, r2] = C(b), d = len(sub(c1, c2));
    return [init.inner ? d - Math.abs(r1 - r2) : d - (r1 + r2)];
  }
  if (t === 'symmetric') {
    const [A, B] = L(c.about || c.line), pa = P(a), pb = P(b), d = sub(B, A), n = len(d) + 1e-12;
    return [plDist([(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2], A, B), dot(sub(pb, pa), d) / n];
  }
  if (t === 'fix') { if (init.slice) { const [i, n] = init.slice; return x.slice(i, i + n).map((q, j) => q - init.x0[i + j]); } return sub(P(a), init.at); }
  if (t === 'distance') {
    if (b == null && ka === 'line') return [len(sub(...L(a))) - v];
    if (ka === 'line' || kb === 'line') {
      const [l, o, ko] = ka === 'line' ? [a, b, kb] : [b, a, ka];
      const p = ko === 'line' ? L(o)[0] : ko === 'point' ? P(o) : C(o)[0];
      return [Math.abs(plDist(p, ...L(l))) - v];
    }
    const pa = ka === 'circle' ? C(a)[0] : P(a), pb = kb === 'circle' ? C(b)[0] : P(b);
    if (c.axis === 'x' || c.axis === 'y') { const k = c.axis === 'x' ? 0 : 1; return [init.sign * (pb[k] - pa[k]) - v]; }
    return [len(sub(pb, pa)) - v];
  }
  throw new Error(`unknown constraint "${t}"`);
}
function setup(c, x0, idx) {
  if (!CONSTRAINTS.includes(c.type)) throw new Error(`unknown constraint "${c.type}"`);
  for (const k of ['a', 'b', 'about', 'line']) if (c[k] != null) ref(c[k], idx);
  const init = {};
  if (c.type === 'fix') {
    if (c.at) init.at = c.at.map(Number);
    else if (kindOf(c.a, idx) === 'point') init.at = pt(c.a, x0, idx);
    else { const [e, i] = ref(c.a, idx); init.slice = [i, NP[e.type]]; init.x0 = x0.slice(); }
  }
  if (c.type === 'tangent' && kindOf(c.a, idx) !== 'line' && kindOf(c.b, idx) !== 'line') { const [c1, r1] = cr(c.a, x0, idx), [c2, r2] = cr(c.b, x0, idx); init.inner = len(sub(c1, c2)) < Math.max(r1, r2); }
  if (c.type === 'distance' && (c.axis === 'x' || c.axis === 'y') && c.b != null) {
    const k = c.axis === 'x' ? 0 : 1, circ = [c.a, c.b].some(r => kindOf(r, idx) === 'circle');
    init.sign = circ || pt(c.b, x0, idx)[k] - pt(c.a, x0, idx)[k] >= 0 ? 1 : -1;
  }
  return init;
}
function rank(rows, n) {
  const A = rows.map(r => r.slice()); let rk = 0;
  const scale = Math.max(1, ...A.flat().map(Math.abs));
  for (let col = 0; col < n && rk < A.length; col++) {
    let p = rk; for (let i = rk + 1; i < A.length; i++) if (Math.abs(A[i][col]) > Math.abs(A[p][col])) p = i;
    if (Math.abs(A[p][col]) < 1e-7 * scale) continue;
    [A[rk], A[p]] = [A[p], A[rk]];
    for (let i = rk + 1; i < A.length; i++) { const f = A[i][col] / A[rk][col]; if (f) for (let j = col; j < n; j++) A[i][j] -= f * A[rk][j]; }
    rk++;
  }
  return rk;
}
function linsolve(A, b) {
  const n = b.length, M = A.map((r, i) => [...r, b[i]]);
  for (let c = 0; c < n; c++) {
    let p = c; for (let i = c + 1; i < n; i++) if (Math.abs(M[i][c]) > Math.abs(M[p][c])) p = i;
    [M[c], M[p]] = [M[p], M[c]];
    const d = M[c][c] || 1e-30;
    for (let i = c + 1; i < n; i++) { const f = M[i][c] / d; if (f) for (let j = c; j <= n; j++) M[i][j] -= f * M[c][j]; }
  }
  const x = new Array(n).fill(0);
  for (let i = n - 1; i >= 0; i--) { let s = M[i][n]; for (let j = i + 1; j < n; j++) s -= M[i][j] * x[j]; x[i] = s / (M[i][i] || 1e-30); }
  return x;
}

export function solve(sketch, vars = {}) {
  const sk = JSON.parse(JSON.stringify(sketch)), ents = sk.entities = sk.entities || [];
  const cons = (sk.constraints || []).filter(c => !c.suppress).map(c => ({ ...c, value: c.value == null ? c.value : num(c.value, vars) }));
  let [x, idx] = pack(ents);
  const inits = cons.map(c => setup(c, x, idx));
  const f = y => cons.flatMap((c, k) => residual(c, y, idx, inits[k]));
  const jac = y => { const n = y.length, J = f(y).map(() => new Array(n)); for (let i = 0; i < n; i++) { const p = y.slice(), m = y.slice(); p[i] += 1e-6; m[i] -= 1e-6; const fp = f(p), fm = f(m); fp.forEach((v, r) => J[r][i] = (v - fm[r]) / 2e-6); } return J; };
  const n = x.length, nrm = r => r.reduce((s, v) => s + v * v, 0);
  if (cons.length && n) {
    let lam = 1e-3, r = f(x), e = nrm(r);
    for (let it = 0; it < 200 && e > 1e-24; it++) {
      const J = jac(x), A = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => J.reduce((s, row) => s + row[i] * row[j], 0)));
      const g = Array.from({ length: n }, (_, i) => J.reduce((s, row, k) => s + row[i] * r[k], 0));
      let ok = false;
      for (let tries = 0; tries < 12; tries++) {
        const dx = linsolve(A.map((row, i) => row.map((v, j) => v + (i === j ? lam * (1 + v) : 0))), g.map(v => -v));
        const xn = x.map((v, i) => v + dx[i]), rn = f(xn), en = nrm(rn);
        if (en < e) { x = xn; r = rn; ok = e - en > 1e-30; e = en; lam = Math.max(lam / 3, 1e-12); break; }
        lam *= 4;
      }
      if (!ok) break;
    }
  }
  const J = cons.length ? jac(x) : [], rows = cons.map((c, k) => residual(c, x, idx, inits[k]).length);
  let rk = 0, at = 0; const redundant = [];
  rows.forEach((m, k) => { const r2 = rank(J.slice(0, at + m), n); if (r2 - rk < m) redundant.push(cons[k].id ?? k); rk = r2; at += m; });
  const resid = cons.length ? Math.max(0, ...f(x).map(Math.abs)) : 0;
  unpack(ents, x, idx);
  const dof = n - rk;
  const status = resid > 1e-6 ? 'inconsistent' : redundant.length ? 'over' : dof === 0 ? 'ok' : 'under';
  const message = { inconsistent: 'constraints conflict and cannot all hold', over: 'some constraints repeat others', ok: 'fully constrained', under: `${dof} degrees of freedom left` }[status];
  sk.solve = { dof, status, message, residual: resid, redundant, equations: at, unknowns: n };
  return sk;
}

const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const TOOLS = [['select', 'Select', 'Escape'], ['line', 'Line', 'L'], ['rect', 'Rectangle', 'R'], ['circle', 'Circle', 'C'], ['arc', 'Arc (center, start, end)', 'A'], ['point', 'Point', 'P'], ['polygon', 'Polygon', 'G']];
const CTOOLS = [['coincident', 'Coincident', 'I'], ['horizontal', 'Horizontal', 'H'], ['vertical', 'Vertical', 'V'], ['parallel', 'Parallel', '/'], ['perpendicular', 'Perpendicular', 'Shift+P'], ['tangent', 'Tangent', 'T'], ['equal', 'Equal', 'E'],
  ['concentric', 'Concentric', 'O'], ['point_on', 'On curve', 'Shift+O'], ['symmetric', 'Symmetric', 'Y'], ['fix', 'Fix', 'F'], ['dimension', 'Dimension', 'D']];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function openConstraintSketch(el, { sketch, onApply, onCancel, title, variables = {} }) {
  let sk = JSON.parse(JSON.stringify(sketch || {})); sk.entities = sk.entities || []; sk.constraints = sk.constraints || [];
  let escUsed = false, tool = 'select', sel = [], draft = null, drag = null, view = null, snap = 0.5, hover = null, undo = [], solved = null;
  el.innerHTML = `<div class="cad-sketch" role="region" aria-label="Constraint sketch">
    <div class="sec-head"><h2>${esc(title || `Sketch ${sk.name || ''}`)}</h2>
      <div class="cad-dof" id="cs-dof" role="status" aria-live="polite"></div></div>
    <div class="cad-toolbar" role="toolbar" aria-label="Sketch tools">${TOOLS.map(([k, l, s]) => `<button type="button" class="btn icon" data-tool="${k}" aria-pressed="false" title="${l} (${s})">${l.split(' ')[0]}</button>`).join('')}
      <span class="cad-sep" aria-hidden="true"></span>
      <label class="muted" for="cs-snap">Snap</label><select id="cs-snap" class="mini">${[0, .1, .25, .5, 1, 2].map(v => `<option value="${v}" ${v === snap ? 'selected' : ''}>${v ? v + ' mm' : 'off'}</option>`).join('')}</select>
      <button type="button" class="btn icon" id="cs-cons" title="Toggle construction (X)">Construction</button>
      <button type="button" class="btn icon" id="cs-fit" title="Fit view (Shift+F)">Fit</button><button type="button" class="btn icon" id="cs-undo" title="Undo (Ctrl+Z)">Undo</button><span class="tip" aria-hidden="true" data-tip="Select with clicks (Shift adds). Double-click a dimension to edit it. Values take numbers or =expressions. Delete removes the selection." style="align-self:center"></span></div>
    <div class="cad-toolbar" role="toolbar" aria-label="Constraints">${CTOOLS.map(([k, l, s]) => `<button type="button" class="btn icon" data-con="${k}" title="${l} (${s})">${l}</button>`).join('')}</div>
    <div class="cad-sketch-body"><canvas id="cs-cv" class="sketch-cv cad-cv" tabindex="0" aria-label="Sketch canvas. Pick a tool, click to place points. Arrow keys nudge the selected point." aria-describedby="cs-help"></canvas>
      <div class="cad-side"><h3>Entities</h3><ul id="cs-ents" class="cad-list"></ul><h3>Constraints</h3><ul id="cs-cons-list" class="cad-list"></ul></div></div>
    <p class="sr" id="cs-help">Select with clicks (Shift adds). Double-click a dimension to edit it. Values take numbers or =expressions. Delete removes the selection.</p>
    <div id="cs-edit" class="cad-dim-edit" hidden><label for="cs-val" class="sr">Dimension value</label><input id="cs-val" type="text" inputmode="decimal" autocomplete="off"></div>
    <div id="cs-msg" role="alert" class="cad-msg"></div>
    <div class="actions"><button type="button" class="btn primary" id="cs-apply">Apply sketch</button><button type="button" class="btn" id="cs-cancel">Cancel</button></div></div>`;
  const $ = s => el.querySelector(s), cv = $('#cs-cv');
  const ids = () => new Set(sk.entities.map(e => e.id));
  const newId = p => { const s = ids(); let i = 1; while (s.has(p + i)) i++; return p + i; };
  const push = () => { undo.push(JSON.stringify(sk)); if (undo.length > 100) undo.shift(); };
  const msg = t => { $('#cs-msg').textContent = t || ''; };
  const resolve = (extra) => {
    try {
      const s = solve(extra ? { ...sk, constraints: [...sk.constraints, ...extra] } : sk, variables);
      sk.entities = s.entities; solved = s.solve; msg(solved.status === 'inconsistent' ? 'Those constraints conflict. Undo or delete one.' : '');
    } catch (e) { msg(e.message); }
  };
  const fit = () => {
    const pts = sk.entities.flatMap(geomPts);
    const xs = pts.map(p => p[0]).concat([-5, 5]), ys = pts.map(p => p[1]).concat([-5, 5]);
    const w = cv.clientWidth || 600, h = cv.clientHeight || 400, x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const s = Math.min((w - 60) / (x1 - x0), (h - 60) / (y1 - y0));
    view = { s, ox: w / 2 - (x0 + x1) / 2 * s, oy: h / 2 + (y0 + y1) / 2 * s };
  };
  const px = p => [view.ox + p[0] * view.s, view.oy - p[1] * view.s];
  const mm = (x, y) => [(x - view.ox) / view.s, (view.oy - y) / view.s];
  const sn = p => snap ? p.map(v => Math.round(v / snap) * snap) : p;
  const [X, IDX] = [() => pack(sk.entities)[0], () => pack(sk.entities)[1]];
  const P = r => pt(r, X(), IDX());
  function pointRefs(e) {
    if (e.type === 'point') return [e.id];
    if (e.type === 'line') return [e.id + '.p0', e.id + '.p1'];
    if (e.type === 'circle') return [e.id + '.c'];
    if (e.type === 'arc') return [e.id + '.c', e.id + '.start', e.id + '.end'];
    if (e.type === 'rect') return [0, 1, 2, 3].map(k => `${e.id}.p${k}`);
    return [e.id + '.c', ...Array.from({ length: e.n }, (_, k) => `${e.id}.v${k}`)];
  }
  function geomPts(e) { const x = pack([e]), p = pointRefs(e).map(r => pt(r, x[0], x[1])); return e.type === 'circle' || e.type === 'arc' || e.type === 'polygon' ? [...p, [e.c[0] - e.r, e.c[1] - e.r], [e.c[0] + e.r, e.c[1] + e.r]] : p; }
  const allPoints = () => [['origin', [0, 0]], ...sk.entities.flatMap(e => pointRefs(e).map(r => [r, P(r)]))];
  function hit(x, y) {
    let best = null, bd = 8;
    for (const [r, p] of allPoints()) { const [qx, qy] = px(p), d = Math.hypot(qx - x, qy - y); if (d < bd) { bd = d; best = r; } }
    if (best) return best;
    const m = mm(x, y), tol = 6 / view.s;
    for (const e of sk.entities) {
      const x0 = pack([e]);
      if (e.type === 'line' && Math.abs(plDist(m, ...ln(e.id, x0[0], x0[1]))) < tol && segT(m, ...ln(e.id, x0[0], x0[1]))) return e.id;
      if (e.type === 'rect' || e.type === 'polygon') { const n = e.type === 'rect' ? 4 : e.n; for (let k = 0; k < n; k++) { const L = ln(`${e.id}.e${k}`, x0[0], x0[1]); if (Math.abs(plDist(m, ...L)) < tol && segT(m, ...L)) return `${e.id}.e${k}`; } if (e.type === 'polygon' && Math.abs(len(sub(m, e.c)) - e.r) < tol) return e.id; }
      if ((e.type === 'circle' || e.type === 'arc') && Math.abs(len(sub(m, e.c)) - e.r) < tol) return e.id;
    }
    return null;
  }
  const segT = (p, A, B) => { const d = sub(B, A), t = dot(sub(p, A), d) / (dot(d, d) || 1); return t > -0.02 && t < 1.02; };
  function measure(c) {
    try {
      const x = X(), idx = IDX(), init = setup({ ...c, value: 0 }, x, idx);
      return residual({ ...c, value: 0 }, x, idx, init)[0];
    } catch { return 0; }
  }
  function dimLabelPos(c) {
    const idx = IDX(), x = X(), k = r => kindOf(r, idx);
    try {
      if (c.type === 'radius' || c.type === 'diameter') { const [cc, r] = cr(c.a, x, idx); return [cc[0] + r * .7, cc[1] + r * .7]; }
      if (c.b == null && k(c.a) === 'line') { const [A, B] = ln(c.a, x, idx); return [(A[0] + B[0]) / 2, (A[1] + B[1]) / 2]; }
      const pa = k(c.a) === 'line' ? ln(c.a, x, idx)[0] : k(c.a) === 'circle' ? cr(c.a, x, idx)[0] : pt(c.a, x, idx);
      const pb = k(c.b) === 'line' ? ln(c.b, x, idx)[1] : k(c.b) === 'circle' ? cr(c.b, x, idx)[0] : pt(c.b, x, idx);
      return [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2];
    } catch { return [0, 0]; }
  }
  function draw() {
    const dpr = devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    if (!view) fit();
    const step = [.5, 1, 2, 5, 10, 20].find(v => v * view.s > 16) || 50;
    g.strokeStyle = css('--rule'); g.lineWidth = 1;
    for (let gx = Math.floor(mm(0, 0)[0] / step) * step; px([gx, 0])[0] < w; gx += step) { const q = px([gx, 0])[0]; g.beginPath(); g.moveTo(q, 0); g.lineTo(q, h); g.stroke(); }
    for (let gy = Math.floor(mm(0, h)[1] / step) * step; px([0, gy])[1] > 0; gy += step) { const q = px([0, gy])[1]; g.beginPath(); g.moveTo(0, q); g.lineTo(w, q); g.stroke(); }
    g.strokeStyle = css('--muted'); g.setLineDash([4, 4]); g.beginPath(); g.moveTo(0, view.oy); g.lineTo(w, view.oy); g.moveTo(view.ox, 0); g.lineTo(view.ox, h); g.stroke(); g.setLineDash([]);
    g.fillStyle = css('--muted'); g.font = '11px "Source Sans 3", system-ui'; g.fillText(`grid ${step} mm`, 8, h - 8);
    const isSel = r => sel.includes(r);
    for (const e of sk.entities) {
      const x0 = pack([e]); g.lineWidth = 2; g.setLineDash(e.construction ? [6, 4] : []);
      const col = r => isSel(r) || isSel(e.id) ? css('--sel') : hover === r ? css('--ink') : e.construction ? css('--muted') : css('--accent');
      const seg = (A, B, r) => { g.strokeStyle = col(r); g.beginPath(); g.moveTo(...px(A)); g.lineTo(...px(B)); g.stroke(); };
      if (e.type === 'line') seg(...ln(e.id, x0[0], x0[1]), e.id);
      if (e.type === 'rect' || e.type === 'polygon') for (let k = 0; k < (e.type === 'rect' ? 4 : e.n); k++) seg(...ln(`${e.id}.e${k}`, x0[0], x0[1]), `${e.id}.e${k}`);
      if (e.type === 'circle' || e.type === 'arc') {
        g.strokeStyle = col(e.id); g.beginPath();
        const [cx, cy] = px(e.c); const a0 = e.type === 'arc' ? -e.a[0] * RAD : 0, a1 = e.type === 'arc' ? -e.a[1] * RAD : 2 * Math.PI;
        g.arc(cx, cy, e.r * view.s, a0, a1, e.type === 'arc'); g.stroke();
      }
    }
    g.setLineDash([]);
    for (const [r, p] of allPoints()) { const [qx, qy] = px(p); g.fillStyle = isSel(r) ? css('--sel') : hover === r ? css('--ink') : css('--panel'); g.strokeStyle = r === 'origin' ? css('--muted') : css('--accent'); g.lineWidth = 1.5; g.beginPath(); g.arc(qx, qy, isSel(r) || hover === r ? 5 : 3.5, 0, 7); g.fill(); g.stroke(); }
    g.font = '12px "Source Sans 3", system-ui';
    sk.constraints.forEach((c, i) => {
      if (c.value == null) return;
      const [qx, qy] = px(dimLabelPos(c)), t = (c.type === 'diameter' ? '⌀' : c.type === 'radius' ? 'R' : '') + (typeof c.value === 'string' ? c.value : +(+c.value).toFixed(3)) + (c.type === 'angle' ? '°' : '');
      const tw = g.measureText(t).width + 8; c._box = [qx - tw / 2, qy - 9, tw, 18];
      g.fillStyle = isSel('c:' + i) ? css('--accent-soft') : css('--raised'); g.fillRect(...c._box); g.strokeStyle = css('--rule'); g.strokeRect(...c._box);
      g.fillStyle = css('--ink'); g.fillText(t, qx - tw / 2 + 4, qy + 4);
    });
    if (draft) {
      g.strokeStyle = css('--sel'); g.setLineDash([3, 3]); g.lineWidth = 1.5; g.beginPath();
      const [a, b] = [px(draft.p[0]), px(draft.cur)];
      if (draft.tool === 'line') { g.moveTo(...a); g.lineTo(...b); }
      if (draft.tool === 'rect') g.rect(a[0], a[1], b[0] - a[0], b[1] - a[1]);
      if (draft.tool === 'circle' || draft.tool === 'polygon' || draft.tool === 'arc') { g.arc(a[0], a[1], Math.hypot(b[0] - a[0], b[1] - a[1]), 0, 7); }
      g.stroke(); g.setLineDash([]);
    }
    const d = solved || {};
    $('#cs-dof').textContent = solved ? `DOF ${d.dof} · ${d.message}` : 'Not solved yet';
    $('#cs-dof').dataset.status = d.status || '';
    el.querySelectorAll('[data-tool]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tool === tool)));
    lists();
  }
  function lists() {
    $('#cs-ents').innerHTML = sk.entities.map(e => `<li><button type="button" class="cad-item${sel.includes(e.id) ? ' on' : ''}" data-sel="${esc(e.id)}" aria-pressed="${sel.includes(e.id)}">${esc(e.id)} <span class="muted">${e.type}${e.construction ? ', construction' : ''}</span></button></li>`).join('') || '<li class="muted">None yet</li>';
    $('#cs-cons-list').innerHTML = sk.constraints.map((c, i) => `<li><button type="button" class="cad-item${sel.includes('c:' + i) ? ' on' : ''}" data-sel="c:${i}" aria-pressed="${sel.includes('c:' + i)}">${c.type} <span class="muted">${esc([c.a, c.b, c.about].filter(v => v != null).join(', '))}${c.value != null ? ' = ' + esc(c.value) : ''}</span></button>${solved?.redundant?.includes(i) ? ' <span class="badge warn">repeats</span>' : ''}</li>`).join('') || '<li class="muted">None yet</li>';
  }
  const addCon = c => { push(); sk.constraints.push(c); resolve(); };
  function applyConstraint(kind) {
    const idx = IDX(), refs = sel.filter(r => !r.startsWith('c:')), k = r => kindOf(r, idx);
    const pts = refs.filter(r => k(r) === 'point'), lines = refs.filter(r => k(r) === 'line'), circs = refs.filter(r => k(r) === 'circle');
    const need = t => msg(`${kind.replace('_', ' ')}: select ${t}`);
    if (kind === 'coincident') return pts.length === 2 ? addCon({ type: 'coincident', a: pts[0], b: pts[1] }) : pts.length === 1 && refs.length === 2 ? addCon({ type: 'coincident', a: pts[0], b: refs.find(r => r !== pts[0]) }) : need('two points, or a point and a curve');
    if (kind === 'horizontal' || kind === 'vertical') { if (lines.length) { push(); lines.forEach(l => sk.constraints.push({ type: kind, a: l })); return resolve(); } return pts.length === 2 ? addCon({ type: kind, a: pts[0], b: pts[1] }) : need('lines or two points'); }
    if (kind === 'parallel' || kind === 'perpendicular') return lines.length === 2 ? addCon({ type: kind, a: lines[0], b: lines[1] }) : need('two lines');
    if (kind === 'tangent') return refs.length === 2 && circs.length >= 1 ? addCon({ type: 'tangent', a: refs[0], b: refs[1] }) : need('a circle or arc and a line or another circle');
    if (kind === 'equal') return lines.length === 2 ? addCon({ type: 'equal', a: lines[0], b: lines[1] }) : circs.length === 2 ? addCon({ type: 'equal', a: circs[0], b: circs[1] }) : need('two lines or two circles');
    if (kind === 'concentric') return circs.length === 2 ? addCon({ type: 'concentric', a: circs[0], b: circs[1] }) : need('two circles or arcs');
    if (kind === 'point_on') return pts.length === 1 && refs.length === 2 ? addCon({ type: 'point_on', a: pts[0], b: refs.find(r => r !== pts[0]) }) : need('a point and a line or circle');
    if (kind === 'symmetric') return pts.length === 2 && lines.length === 1 ? addCon({ type: 'symmetric', a: pts[0], b: pts[1], about: lines[0] }) : need('two points and a line');
    if (kind === 'fix') { if (!refs.length) return need('points or entities'); push(); refs.forEach(r => sk.constraints.push({ type: 'fix', a: r })); return resolve(); }
    if (kind === 'dimension') {
      let c = null;
      if (circs.length === 1 && refs.length === 1) c = { type: IDX()[circs[0].split('.')[0]][0].type === 'arc' ? 'radius' : 'diameter', a: circs[0] };
      else if (lines.length === 1 && refs.length === 1) c = { type: 'distance', a: lines[0] };
      else if (lines.length === 2) c = { type: 'angle', a: lines[0], b: lines[1] };
      else if (refs.length === 2) c = { type: 'distance', a: refs[0], b: refs[1] };
      if (!c) return need('a line, a circle, two points, a point and a line, or two lines');
      const m = measure(c);
      c.value = +(c.type === 'angle' ? m / RAD : Math.abs(m)).toFixed(3);
      addCon(c); sel = ['c:' + (sk.constraints.length - 1)]; draw(); editDim(sk.constraints.length - 1);
    }
  }
  function editDim(i) {
    const c = sk.constraints[i]; if (!c || c.value == null || !c._box) return;
    const box = $('#cs-edit'), inp = $('#cs-val'), r = cv.getBoundingClientRect(), host = el.getBoundingClientRect();
    box.hidden = false; box.style.left = (r.left - host.left + c._box[0]) + 'px'; box.style.top = (r.top - host.top + c._box[1] - 4) + 'px';
    inp.value = c.value; inp.focus(); inp.select();
    const done = ok => {
      inp.onkeydown = inp.onblur = null; box.hidden = true;
      if (ok) {
        const v = inp.value.trim(), val = v.startsWith('=') ? v : +v;
        if (v.startsWith('=') ? (() => { try { evalExpr(v, variables); return true; } catch (e) { msg(e.message); return false; } })() : Number.isFinite(val)) { push(); c.value = val; resolve(); }
        else if (!v.startsWith('=')) msg('Enter a number or an =expression');
      }
      draw(); cv.focus();
    };
    inp.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); done(true); } if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); done(false); } };
    inp.onblur = () => done(true);
  }
  const snapTo = (p, x, y) => { const r = hit(x, y); if (r && allPoints().some(([q]) => q === r)) return [P(r), r]; return [sn(p), null]; };
  function place(m, ref) {
    if (tool === 'point') { push(); const id = newId('p'); sk.entities.push({ id, type: 'point', p: m }); if (ref) sk.constraints.push({ type: 'coincident', a: id, b: ref }); resolve(); return; }
    if (!draft) { draft = { tool, p: [m], refs: [ref], cur: m }; return; }
    draft.p.push(m); draft.refs.push(ref);
    const [a, b] = draft.p;
    if (tool === 'arc' && draft.p.length < 3) return;
    push();
    if (tool === 'line') {
      if (len(sub(a, b)) < 1e-9) { draft.p.pop(); draft.refs.pop(); undo.pop(); return; }
      const id = newId('l'); sk.entities.push({ id, type: 'line', p: [a, b] });
      draft.refs.forEach((r, k) => r && sk.constraints.push({ type: 'coincident', a: `${id}.p${k}`, b: r }));
      const d = sub(b, a);
      if (Math.abs(d[1]) < Math.abs(d[0]) * Math.tan(2 * RAD)) sk.constraints.push({ type: 'horizontal', a: id });
      else if (Math.abs(d[0]) < Math.abs(d[1]) * Math.tan(2 * RAD)) sk.constraints.push({ type: 'vertical', a: id });
      resolve(); draft = { tool, p: [b], refs: [`${id}.p1`], cur: b }; return;
    }
    if (tool === 'rect') { const id = newId('r'); sk.entities.push({ id, type: 'rect', p: [[Math.min(a[0], b[0]), Math.min(a[1], b[1])], [Math.max(a[0], b[0]), Math.max(a[1], b[1])]] }); }
    if (tool === 'circle' || tool === 'polygon') {
      const id = newId(tool === 'circle' ? 'c' : 'g'), r = len(sub(b, a)) || 1;
      sk.entities.push(tool === 'circle' ? { id, type: 'circle', c: a, r } : { id, type: 'polygon', c: a, r, n: 6, rot: Math.atan2(b[1] - a[1], b[0] - a[0]) / RAD });
      if (draft.refs[0]) sk.constraints.push({ type: 'coincident', a: `${id}.c`, b: draft.refs[0] });
    }
    if (tool === 'arc') {
      const id = newId('a'), c = draft.p[0], r = len(sub(draft.p[1], c)) || 1;
      const ang = q => Math.atan2(q[1] - c[1], q[0] - c[0]) / RAD;
      sk.entities.push({ id, type: 'arc', c, r, a: [ang(draft.p[1]), ang(draft.p[2])] });
      ['c', 'start', 'end'].forEach((k, i) => draft.refs[i] && sk.constraints.push({ type: 'coincident', a: `${id}.${k}`, b: draft.refs[i] }));
    }
    draft = null; resolve();
  }
  cv.addEventListener('pointerdown', e => {
    cv.focus(); const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const dim = sk.constraints.findIndex(c => c._box && x >= c._box[0] && x <= c._box[0] + c._box[2] && y >= c._box[1] && y <= c._box[1] + c._box[3]);
    if (tool === 'select') {
      if (dim >= 0) { sel = e.shiftKey ? [...sel, 'c:' + dim] : ['c:' + dim]; if (e.detail > 1) editDim(dim); return draw(); }
      const h = hit(x, y);
      sel = h ? (e.shiftKey ? (sel.includes(h) ? sel.filter(s => s !== h) : [...sel, h]) : [h]) : (e.shiftKey ? sel : []);
      if (h && h !== 'origin' && kindOf(h, IDX()) === 'point') { push(); drag = h; cv.setPointerCapture(e.pointerId); }
      else if (!h) drag = { pan: [x, y, view.ox, view.oy] }, cv.setPointerCapture(e.pointerId);
      return draw();
    }
    const [m, ref] = snapTo(mm(x, y), x, y); place(m, ref); draw();
  });
  cv.addEventListener('pointermove', e => {
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    if (drag?.pan) { view.ox = drag.pan[2] + x - drag.pan[0]; view.oy = drag.pan[3] + y - drag.pan[1]; return draw(); }
    if (drag) { resolve([{ type: 'fix', a: drag, at: sn(mm(x, y)) }]); return draw(); }
    hover = hit(x, y); if (draft) draft.cur = snapTo(mm(x, y), x, y)[0]; draw();
  });
  cv.addEventListener('pointerup', () => { if (drag && !drag.pan) resolve(); drag = null; draw(); });
  cv.addEventListener('wheel', e => { e.preventDefault(); const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, m = mm(x, y), f = e.deltaY < 0 ? 1.15 : 1 / 1.15; view.s *= f; view.ox = x - m[0] * view.s; view.oy = y + m[1] * view.s; draw(); }, { passive: false });
  const delSel = () => {
    if (!sel.length) return; push();
    const dead = new Set(sel.filter(s => !s.startsWith('c:') && !s.includes('.')));
    const cdead = new Set(sel.filter(s => s.startsWith('c:')).map(s => +s.slice(2)));
    sk.entities = sk.entities.filter(e => !dead.has(e.id));
    const uses = r => r != null && dead.has(String(r).split('.')[0]);
    sk.constraints = sk.constraints.filter((c, i) => !cdead.has(i) && !uses(c.a) && !uses(c.b) && !uses(c.about) && !uses(c.line));
    sel = []; resolve(); draw();
  };
  const keymap = { l: 'line', r: 'rect', c: 'circle', a: 'arc', p: 'point', g: 'polygon' };
  const cmap = { i: 'coincident', h: 'horizontal', v: 'vertical', '/': 'parallel', P: 'perpendicular', t: 'tangent', e: 'equal', o: 'concentric', O: 'point_on', y: 'symmetric', f: 'fix', d: 'dimension' };
  el.addEventListener('keydown', e => {
    if (e.target.closest('input, select, textarea')) return;
    const k = e.key;
    if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === 'z') { e.preventDefault(); if (undo.length) { sk = JSON.parse(undo.pop()); resolve(); draw(); } return; }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (k === 'Escape') { escUsed = !!(draft || tool !== 'select' || !$('#cs-edit').hidden); if (escUsed) { e.preventDefault(); e.stopPropagation(); } draft = null; tool = 'select'; return draw(); }
    if (k === 'Delete' || k === 'Backspace') { e.preventDefault(); return delSel(); }
    if (k === 'Enter' && sel.length === 1 && sel[0].startsWith('c:')) { e.preventDefault(); return editDim(+sel[0].slice(2)); }
    if (k.startsWith('Arrow') && sel.length === 1 && !sel[0].startsWith('c:') && sel[0] !== 'origin' && kindOf(sel[0], IDX()) === 'point') {
      e.preventDefault(); const st = snap || .1, p = P(sel[0]); const d = { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, st], ArrowDown: [0, -st] }[k];
      push(); resolve([{ type: 'fix', a: sel[0], at: [p[0] + d[0], p[1] + d[1]] }]); resolve(); return draw();
    }
    if (k === 'F' && e.shiftKey) { fit(); return draw(); }
    if (k === 'x') { toggleConstruction(); return; }
    if (cmap[k] && (tool === 'select' || k === 'd')) { e.preventDefault(); applyConstraint(cmap[k]); return draw(); }
    if (keymap[k]) { tool = keymap[k]; draft = null; draw(); }
  });
  const toggleConstruction = () => { const s = new Set(sel.map(r => r.split('.')[0])); if (!s.size) return msg('Select entities to toggle construction'); push(); sk.entities.forEach(e => { if (s.has(e.id)) e.construction = !e.construction; }); draw(); };
  el.querySelectorAll('[data-tool]').forEach(b => b.onclick = () => { tool = b.dataset.tool; draft = null; draw(); cv.focus(); });
  el.querySelectorAll('[data-con]').forEach(b => b.onclick = () => { applyConstraint(b.dataset.con); draw(); });
  el.addEventListener('click', e => { const b = e.target.closest('[data-sel]'); if (!b) return; const s = b.dataset.sel; sel = e.shiftKey ? (sel.includes(s) ? sel.filter(q => q !== s) : [...sel, s]) : [s]; draw(); el.querySelector(`[data-sel="${CSS.escape(s)}"]`)?.focus(); });
  el.addEventListener('dblclick', e => { const b = e.target.closest('[data-sel^="c:"]'); if (b) editDim(+b.dataset.sel.slice(2)); });
  el.addEventListener('cancel', e => { if (escUsed) e.preventDefault(); escUsed = false; });
  $('#cs-snap').onchange = e => { snap = +e.target.value; };
  $('#cs-cons').onclick = toggleConstruction;
  $('#cs-fit').onclick = () => { fit(); draw(); };
  $('#cs-undo').onclick = () => { if (undo.length) { sk = JSON.parse(undo.pop()); resolve(); draw(); } };
  const clean = () => ({ ...sk, entities: sk.entities, constraints: sk.constraints.map(({ _box, ...c }) => c), solve: undefined });
  $('#cs-apply').onclick = () => onApply?.(clean(), solved);
  $('#cs-cancel').onclick = () => onCancel?.();
  const ro = new ResizeObserver(() => { if (el.isConnected) draw(); else ro.disconnect(); }); ro.observe(cv);
  resolve(); requestAnimationFrame(() => { fit(); draw(); });
  return { get sketch() { return clean(); }, get solve() { return solved; }, redraw: draw };
}
