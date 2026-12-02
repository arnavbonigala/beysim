import { openConstraintSketch } from './sketch2.js';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clone = o => JSON.parse(JSON.stringify(o ?? null));
const OPS = ['join', 'cut', 'intersect'];
const EDGES = ['top', 'bottom', 'top_bottom', 'all', 'outer', 'concave', 'z range', 'r range'];
export const FEATURE_TYPES = {
  sketch: { label: 'Sketch', fields: [['plane', 'select', ['XY', 'XZ', 'YZ']], ['offset', 'num', 'mm along the plane normal']] },
  extrude: { label: 'Extrude', fields: [['sketch', 'sketch'], ['distance', 'num', 'mm'], ['op', 'select', OPS], ['symmetric', 'bool'], ['reverse', 'bool'], ['through', 'bool', 'through all'], ['taper', 'num', 'draft in degrees']] },
  revolve: { label: 'Revolve', fields: [['sketch', 'sketch', 'u = radius, v = height'], ['angle', 'num', 'degrees'], ['op', 'select', OPS]] },
  cut: { label: 'Cut', fields: [['sketch', 'sketch'], ['mode', 'select', ['extrude', 'revolve']], ['distance', 'num', 'mm'], ['through', 'bool', 'through all'], ['symmetric', 'bool'], ['angle', 'num', 'degrees, revolve mode']] },
  hole: { label: 'Hole', fields: [['at', 'points', 'x,y; x,y'], ['d', 'num', 'diameter mm'], ['depth', 'num', 'mm, empty for through'], ['from', 'select', ['top', 'bottom']]] },
  fillet: { label: 'Fillet', fields: [['radius', 'num', 'mm'], ['edges', 'edges']] },
  chamfer: { label: 'Chamfer', fields: [['distance', 'num', 'mm'], ['edges', 'edges']] },
  shell: { label: 'Shell', fields: [['thickness', 'num', 'mm'], ['open', 'select', ['top', 'bottom', 'none']]] },
  pattern: { label: 'Circular pattern', fields: [['of', 'of'], ['n', 'num', 'copies in total'], ['angle', 'num', 'degrees spanned']] },
  mirror: { label: 'Mirror', fields: [['of', 'of'], ['plane', 'select', ['YZ', 'XZ', 'XY']]] },
  boolean: { label: 'Boolean', fields: [['op', 'select', ['cut', 'union', 'intersect']], ['part', 'text', 'another part of this bey'], ['file', 'text', 'or a CAD file in the bey folder'], ['shift', 'vec3', 'mm'], ['rotate', 'vec3', 'degrees']] },
};
const DEFAULTS = {
  sketch: { plane: 'XY', offset: 0, entities: [], constraints: [] }, extrude: { distance: 5 }, revolve: { angle: 360 }, cut: { distance: 2 },
  hole: { at: [[0, 0]], d: 3 }, fillet: { radius: 1, edges: 'top' }, chamfer: { distance: .5, edges: 'top' }, shell: { thickness: 1, open: 'top' },
  pattern: { n: 3, angle: 360 }, mirror: { plane: 'YZ' }, boolean: { op: 'cut', file: '' },
};
const TOOLS = new Set(['extrude', 'revolve', 'cut', 'hole', 'pattern', 'mirror', 'boolean']);
const parseNum = s => { s = String(s).trim(); if (s === '') return undefined; if (s.startsWith('=')) return s; const v = +s; return Number.isFinite(v) ? v : s; };

export function renderFeatureTree(el, ctx) {
  let feats = clone(ctx.features) || [], rb = ctx.rollback ?? null, report = [], error = null, open = -1, timer = 0, seq = 0, busy = false, result = null;
  const nameOf = (f, i) => f.name || `${f.type}${i + 1}`;
  const end = () => rb == null ? feats.length : Math.min(rb, feats.length);
  let dirty = false;
  const commit = () => { dirty = true; schedule(); };
  const schedule = () => { clearTimeout(timer); timer = setTimeout(rebuild, 220); };
  async function rebuild() {
    const my = ++seq; busy = true; draw();
    try {
      const r = await ctx.call('POST', `beys/${encodeURIComponent(ctx.bid)}/cad`, { part: ctx.part, features: feats, rollback: rb });
      if (my !== seq) return;
      report = r.features || []; error = r.error; result = r; ctx.onPreview?.(r);
      if (dirty) { dirty = false; ctx.onChange?.(clone(feats), rb, { ok: !error && report.every(x => x.ok !== false), result: r }); }
    } catch (e) { if (my === seq) { error = e.message; report = []; } }
    if (my === seq) { busy = false; draw(); }
  }
  const status = i => {
    const f = feats[i], r = report.find(x => x.index === i);
    if (f.suppress) return ['muted', 'suppressed'];
    if (i >= end()) return ['muted', 'rolled back'];
    if (!r) return busy ? ['muted', 'building'] : report.some(x => x.ok === false && x.index < i) ? ['muted', 'not built'] : ['muted', ''];
    if (r.ok === false) return ['error', 'error'];
    if (r.sketch) return [r.sketch.status === 'ok' ? 'ok' : r.sketch.status === 'under' ? 'warn' : 'error', r.sketch.status === 'ok' ? 'DOF 0' : r.sketch.status === 'under' ? `DOF ${r.sketch.dof}` : r.sketch.status];
    return ['ok', r.volume != null ? `${(+r.volume).toFixed(1)} mm³` : 'ok'];
  };
  const summary = f => {
    const t = f.type;
    if (t === 'sketch') return `${f.plane || 'XY'}${f.offset ? ' @ ' + f.offset : ''} · ${(f.entities || []).length} entities, ${(f.constraints || []).length} constraints`;
    if (t === 'extrude' || t === 'cut') return `${f.sketch || '?'} · ${f.through ? 'through' : (f.distance ?? '') + ' mm'}${f.op && t === 'extrude' ? ' · ' + f.op : ''}`;
    if (t === 'revolve') return `${f.sketch || '?'} · ${f.angle ?? 360}°`;
    if (t === 'fillet' || t === 'chamfer') return `${f.radius ?? f.distance} mm · ${typeof f.edges === 'object' ? JSON.stringify(f.edges) : f.edges || 'top'}`;
    if (t === 'pattern') return `${f.of || 'previous'} × ${f.n ?? 3} over ${f.angle ?? 360}°`;
    if (t === 'mirror') return `${f.of || 'previous'} about ${f.plane || 'YZ'}`;
    if (t === 'hole') return `⌀${f.d} × ${(f.at || []).length}`;
    if (t === 'shell') return `${f.thickness} mm · open ${f.open || 'top'}`;
    if (t === 'boolean') return `${f.op || 'cut'} ${f.part || f.file || '?'}`;
    return '';
  };
  const fieldHtml = (f, i, [k, kind, hint]) => {
    const id = `cf-${i}-${k}`, lab = `<label for="${id}">${k}</label>`, h = typeof hint === 'string' ? `<span class="muted cad-hint">${esc(hint)}</span>` : '';
    const v = f[k];
    if (kind === 'bool') return `<div class="cad-field cad-check"><input type="checkbox" id="${id}" data-k="${k}" data-kind="bool" ${v ? 'checked' : ''}><label for="${id}">${k}</label>${h}</div>`;
    if (kind === 'select') return `<div class="cad-field">${lab}<select id="${id}" data-k="${k}">${hint.map(o => `<option ${String(v ?? hint[0]) === o ? 'selected' : ''}>${o}</option>`).join('')}</select></div>`;
    if (kind === 'sketch' || kind === 'of') {
      const opts = kind === 'sketch' ? feats.slice(0, i).filter(x => x.type === 'sketch').map(nameOf) : ['', ...feats.slice(0, i).map((x, j) => TOOLS.has(x.type) ? nameOf(x, j) : null).filter(Boolean), 'body'];
      return `<div class="cad-field">${lab}<select id="${id}" data-k="${k}">${opts.map(o => `<option value="${esc(o)}" ${String(v ?? '') === o ? 'selected' : ''}>${esc(o || 'previous feature')}</option>`).join('')}</select>${h}</div>`;
    }
    if (kind === 'vec3') return `<fieldset class="cad-field cad-vec"><legend>${k} <span class="muted">${esc(hint)}</span></legend>${[0, 1, 2].map(j => `<input type="text" inputmode="decimal" aria-label="${k} ${'xyz'[j]}" data-k="${k}" data-kind="vec" data-j="${j}" value="${esc((v || [])[j] ?? '')}">`).join('')}</fieldset>`;
    if (kind === 'points') return `<div class="cad-field">${lab}<input type="text" id="${id}" data-k="${k}" data-kind="points" value="${esc((v || []).map(p => p.join(',')).join('; '))}">${h}</div>`;
    if (kind === 'edges') {
      const isObj = v && typeof v === 'object', mode = isObj ? (v.z ? 'z range' : 'r range') : v || 'top', rng = isObj ? (v.z || v.r) : ['', ''];
      return `<div class="cad-field">${lab}<select id="${id}" data-k="${k}" data-kind="edges">${EDGES.map(o => `<option ${o === mode ? 'selected' : ''}>${o}</option>`).join('')}</select></div>
        <div class="cad-field cad-range" ${isObj ? '' : 'hidden'}><span class="muted">from</span><input type="text" inputmode="decimal" aria-label="range start mm" data-k="${k}" data-kind="range" data-j="0" value="${esc(rng[0])}"><span class="muted">to</span><input type="text" inputmode="decimal" aria-label="range end mm" data-k="${k}" data-kind="range" data-j="1" value="${esc(rng[1])}"></div>`;
    }
    return `<div class="cad-field">${lab}<input type="text" ${kind === 'num' ? 'inputmode="decimal"' : ''} id="${id}" data-k="${k}" data-kind="${kind}" value="${esc(v ?? '')}">${h}</div>`;
  };
  function draw() {
    const fe = document.activeElement && el.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
    const rows = feats.map((f, i) => {
      const [cls, txt] = status(i), r = report.find(x => x.index === i), err = r && r.ok === false ? r.error : '';
      const marker = rb != null && rb === i + 1 && rb < feats.length ? `<li class="cad-rollback" tabindex="0" role="separator" aria-valuenow="${rb}" aria-valuemin="0" aria-valuemax="${feats.length}" aria-label="Rollback marker after feature ${rb}. Arrow keys move it, End rolls to the end." data-focus="rb">
        <span>Rollback</span><button type="button" class="btn icon" data-act="rb-end" data-focus="rb-end">Roll to end</button></li>` : '';
      return `<li class="cad-feat${i >= end() ? ' rolled' : ''}${f.suppress ? ' sup' : ''}${err ? ' err' : ''}${open === i ? ' open' : ''}" data-i="${i}">
        <div class="cad-feat-row"><span class="cad-n">${i + 1}</span>
          <button type="button" class="cad-feat-name" data-act="edit" data-focus="edit-${i}" aria-expanded="${open === i}" ${err ? `aria-describedby="cf-err-${i}"` : ''}><b>${esc(FEATURE_TYPES[f.type]?.label || f.type)}</b> ${esc(nameOf(f, i))}<span class="muted cad-sum">${esc(summary(f))}</span></button>
          ${txt ? `<span class="badge ${cls}">${esc(txt)}</span>` : ''}
          <span class="cad-acts">
            <button type="button" class="btn icon" data-act="up" data-focus="up-${i}" aria-label="Move ${esc(nameOf(f, i))} up" ${i ? '' : 'disabled'}>↑</button>
            <button type="button" class="btn icon" data-act="down" data-focus="down-${i}" aria-label="Move ${esc(nameOf(f, i))} down" ${i < feats.length - 1 ? '' : 'disabled'}>↓</button>
            <button type="button" class="btn icon" data-act="suppress" data-focus="sup-${i}" aria-pressed="${!!f.suppress}" aria-label="Suppress ${esc(nameOf(f, i))}">${f.suppress ? 'Unsuppress' : 'Suppress'}</button>
            <button type="button" class="btn icon" data-act="rollback" data-focus="rb-${i}" aria-label="Roll back to after ${esc(nameOf(f, i))}">Roll here</button>
            <button type="button" class="btn icon danger" data-act="delete" data-focus="del-${i}" aria-label="Delete ${esc(nameOf(f, i))}">Delete</button></span></div>
        ${err ? `<p class="cad-err" id="cf-err-${i}" role="alert">${esc(err)}</p>` : ''}
        ${open === i ? `<div class="cad-editor"><div class="cad-field"><label for="cf-${i}-name">name</label><input type="text" id="cf-${i}-name" data-k="name" data-kind="text" value="${esc(f.name || '')}" placeholder="${esc(nameOf(f, i))}"></div>
          ${(FEATURE_TYPES[f.type]?.fields || []).map(fd => fieldHtml(f, i, fd)).join('')}
          ${f.type === 'sketch' ? `<button type="button" class="btn primary" data-act="sketch" data-focus="sk-${i}">Edit sketch</button>` : ''}</div>` : ''}
      </li>${marker}`;
    }).join('');
    const vol = result?.volume != null ? `Volume ${(+result.volume).toFixed(2)} mm³${result.watertight === false ? ', open mesh' : ''}` : '';
    el.innerHTML = `<div class="cad-tree"><div class="sec-head"><h3>Features${ctx.part ? ' · ' + esc(ctx.part) : ''}</h3>
      <div class="actions"><label class="sr" for="cf-add">Add feature</label><select id="cf-add" class="mini" data-focus="add"><option value="">Add feature…</option>${Object.entries(FEATURE_TYPES).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join('')}</select>
      <button type="button" class="btn icon" data-act="rebuild" data-focus="rebuild">Rebuild</button></div></div>
      ${error && !report.some(r => r.ok === false) ? `<p class="cad-err" role="alert">${esc(error)}</p>` : ''}
      ${feats.length ? `<ol class="cad-feats">${rb === 0 ? `<li class="cad-rollback" tabindex="0" role="separator" aria-valuenow="0" aria-label="Rollback marker before every feature" data-focus="rb"><span>Rollback</span><button type="button" class="btn icon" data-act="rb-end" data-focus="rb-end">Roll to end</button></li>` : ''}${rows}</ol>` : '<p class="muted">No features yet. Add a sketch, then extrude or revolve it. Features run top to bottom on top of the part\'s template or file, if it has one.</p>'}
      <p class="muted cad-status" role="status" aria-live="polite">${busy ? 'Rebuilding…' : esc(vol)}</p></div>`;
    if (fe) el.querySelector(`[data-focus="${fe}"]`)?.focus();
  }
  function openSketchDialog(i) {
    const dlg = document.createElement('dialog'); dlg.className = 'cad-dialog'; dlg.setAttribute('aria-label', `Edit sketch ${nameOf(feats[i], i)}`);
    document.body.append(dlg);
    const close = () => { dlg.close(); dlg.remove(); el.querySelector(`[data-focus="sk-${i}"]`)?.focus(); };
    dlg.addEventListener('close', () => dlg.remove());
    dlg.showModal();
    openConstraintSketch(dlg, { sketch: feats[i], title: `Sketch ${nameOf(feats[i], i)} on ${feats[i].plane || 'XY'}`, variables: ctx.variables || {},
      onApply: s => { feats[i] = { ...feats[i], entities: s.entities, constraints: s.constraints }; close(); commit(); draw(); }, onCancel: close });
  }
  el.onclick = e => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    const li = b.closest('[data-i]'), i = li ? +li.dataset.i : -1, a = b.dataset.act;
    if (a === 'edit') { open = open === i ? -1 : i; return draw(); }
    if (a === 'rebuild') return rebuild();
    if (a === 'rb-end') { rb = null; commit(); return draw(); }
    if (a === 'sketch') return openSketchDialog(i);
    if (a === 'up' || a === 'down') { const j = a === 'up' ? i - 1 : i + 1; [feats[i], feats[j]] = [feats[j], feats[i]]; if (open === i) open = j; b.dataset.focus = `${a}-${j}`; commit(); draw(); el.querySelector(`[data-focus="${a}-${j}"]`)?.focus(); return; }
    if (a === 'suppress') feats[i].suppress = !feats[i].suppress || undefined;
    if (a === 'rollback') rb = i + 1 >= feats.length ? null : i + 1;
    if (a === 'delete') { feats.splice(i, 1); if (rb != null && rb > i) rb--; open = -1; }
    commit(); draw();
  };
  el.onchange = e => {
    const t = e.target;
    if (t.id === 'cf-add') {
      const type = t.value; if (!type) return;
      const n = feats.filter(f => f.type === type).length + 1, f = { type, name: `${type}${n}`, ...clone(DEFAULTS[type]) };
      const sk = feats.filter(x => x.type === 'sketch').map(nameOf).at(-1);
      if ('sketch' in Object.fromEntries((FEATURE_TYPES[type].fields || []).map(x => [x[0], 1])) && sk) f.sketch = sk;
      const at = end(); feats.splice(at, 0, f); if (rb != null) rb++; open = at;
      commit(); draw(); if (type === 'sketch') openSketchDialog(at); else el.querySelector(`[data-focus="edit-${at}"]`)?.focus();
      return;
    }
    const li = t.closest('[data-i]'); if (!li || !t.dataset.k) return;
    const f = feats[+li.dataset.i], k = t.dataset.k, kind = t.dataset.kind;
    if (kind === 'bool') f[k] = t.checked || undefined;
    else if (kind === 'num') f[k] = parseNum(t.value);
    else if (kind === 'vec') { const v = [...(f[k] || [0, 0, 0])]; v[+t.dataset.j] = parseNum(t.value) ?? 0; f[k] = v; }
    else if (kind === 'points') f[k] = t.value.split(';').map(s => s.split(',').map(parseNum)).filter(p => p.length === 2 && p.every(v => v !== undefined));
    else if (kind === 'edges') { f[k] = t.value === 'z range' ? { z: [0, 1] } : t.value === 'r range' ? { r: [0, 10] } : t.value; }
    else if (kind === 'range') { const key = f[k]?.z ? 'z' : 'r', v = [...(f[k]?.[key] || [0, 0])]; v[+t.dataset.j] = parseNum(t.value) ?? 0; f[k] = { [key]: v }; }
    else f[k] = t.value === '' ? undefined : t.value;
    Object.keys(f).forEach(q => f[q] === undefined && delete f[q]);
    commit(); draw();
  };
  el.onkeydown = e => {
    const m = e.target.closest('.cad-rollback');
    if (m && ['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(e.key)) {
      e.preventDefault(); const cur = rb ?? feats.length;
      rb = e.key === 'Home' ? 0 : e.key === 'End' ? null : Math.max(0, Math.min(feats.length, cur + (e.key === 'ArrowUp' ? -1 : 1)));
      if (rb === feats.length) rb = null;
      commit(); draw(); el.querySelector('.cad-rollback')?.focus(); return;
    }
    const li = e.target.closest('[data-i]');
    if (li && e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) { e.preventDefault(); el.querySelector(`[data-i="${li.dataset.i}"] [data-act="${e.key === 'ArrowUp' ? 'up' : 'down'}"]`)?.click(); }
  };
  draw(); rebuild();
  return { get features() { return clone(feats); }, get rollback() { return rb; }, rebuild, set(features, rollback = null) { feats = clone(features) || []; rb = rollback; open = -1; draw(); rebuild(); } };
}
