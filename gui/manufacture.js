import { download } from './timeline.js';

const VIRIDIS = [[68, 1, 84], [72, 40, 120], [62, 74, 137], [49, 104, 142], [38, 130, 142], [31, 158, 137], [53, 183, 121], [109, 205, 89], [180, 222, 44], [253, 231, 37]];
const FIELDS = { stress: ['Von Mises stress', 'MPa'], displacement: ['Displacement', 'mm'], safety: ['Safety factor', ''] };

export function stressColors(values, min, max) {
  const out = new Float32Array(values.length * 3);
  const span = max - min || 1;
  for (let i = 0; i < values.length; i++) {
    const t = Math.min(1, Math.max(0, (values[i] - min) / span)) * (VIRIDIS.length - 1);
    const k = Math.min(VIRIDIS.length - 2, Math.floor(t)), f = t - k, a = VIRIDIS[k], b = VIRIDIS[k + 1];
    for (let c = 0; c < 3; c++) out[i * 3 + c] = (a[c] + (b[c] - a[c]) * f) / 255;
  }
  return out;
}

const gradient = () => `linear-gradient(90deg, ${VIRIDIS.map((c, i) => `rgb(${c}) ${Math.round(100 * i / (VIRIDIS.length - 1))}%`).join(', ')})`;

export async function renderManufacture(el, ctx) {
  const { call, runJob, status, esc, fmt, tip, th, hlp } = ctx;
  const st = el._mf ||= { bey: ctx.id || ctx.bey?.id || ctx.beys?.[0]?.id || '', process: '', stock: '', part: '', plan: null, fea: null, field: 'stress', cand: 0, supports: true, preview: null,
    rpm: 6500, force: '', quality: 'normal', job: '', busy: false, err: null, shown: null };
  if (!st.bey) { el.innerHTML = '<p class="empty">No bey open.</p>'; return; }
  const q = o => Object.entries(o).filter(([, v]) => v !== '' && v != null).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');
  const base = () => `beys/${encodeURIComponent(st.bey)}/`;
  if (!st.plan || st.plan._key !== st.bey + st.process + st.stock) {
    try { st.plan = await call('GET', base() + 'manufacture?' + q({ process: st.process, stock: st.stock })); st.plan._key = st.bey + st.process + st.stock; st.err = null; }
    catch (e) { st.err = e.message; st.plan = null; }
  }
  const parts = st.plan?.parts || [];
  if (!parts.some(p => p.name === st.part)) st.part = (parts.find(p => p.printed) || parts[0])?.name || '';
  const pl = parts.find(p => p.name === st.part);
  const fp = st.fea?.parts.find(p => p.name === st.part);
  const life = f => !f ? '–' : f.infinite ? '∞' : f.life_battles == null ? '–' : fmt(f.life_battles, 0);

  const range = (p = fp) => {
    if (!p?.surface) return null;
    const v = p.surface[st.field];
    let lo = Infinity, hi = -Infinity;
    for (const x of v) { if (x < lo) lo = x; if (x > hi) hi = x; }
    if (st.field === 'safety') hi = Math.min(hi, Math.max(lo * 4, 3));
    return [lo, hi];
  };
  const legend = () => {
    const r = range();
    if (!r) return '';
    const [name, unit] = FIELDS[st.field], span = Math.abs(r[1] - r[0]) || Math.abs(r[1]) || 1, d = Math.min(6, Math.max(st.field === 'displacement' ? 4 : 1, 2 - Math.floor(Math.log10(span))));
    return `<figure class="mf-legend" aria-label="${esc(name)} color scale from ${fmt(r[0], d)} to ${fmt(r[1], d)} ${unit}">
      <div class="mf-bar" style="background:${gradient()}"></div>
      <figcaption class="mf-ticks num"><span>${fmt(r[0], d)}</span><span>${fmt((r[0] + r[1]) / 2, d)}</span><span>${fmt(r[1], d)}${st.field === 'safety' ? '+' : ''}</span></figcaption>
      <p class="muted mf-cap">${esc(name)}${unit ? ` (${unit})` : ''}${st.field === 'safety' ? `, clipped at ${fmt(r[1], d)}` : ''}</p></figure>`;
  };

  const procOpts = `<option value="">Each part's own process</option>` + Object.entries(st.plan?.processes || {}).map(([k, v]) => `<option value="${esc(k)}" ${k === st.process ? 'selected' : ''}>${esc(v)}</option>`).join('');
  const F = st.fea, v = (x, k = 1) => x == null ? '–' : fmt(x, k);
  const feaTable = F ? `<dl class="kv"><dt>Hit</dt><dd>${fmt(F.force, 0)} N on ${esc(F.hit_part)}, ${esc(F.force_source)}</dd><dt>Spin</dt><dd>${fmt(F.rpm, 0)} rpm</dd>${F.hits_per_battle != null ? `<dt>Hits per battle</dt><dd>${F.hits_per_battle}</dd>` : ''}</dl>
      <div class="table-scroll"><table class="mf-table sortable"><caption class="sr">FEA results per part</caption><thead><tr>${th('Part', '', false)}${th('Material', '', false)}${th('Peak σ MPa', 'Peak von Mises stress')}${th('Yield MPa', 'Material yield strength')}${th('SF', 'Yield / peak stress')}${th('Fatigue MPa', 'Endurance limit used for the S-N curve')}${th('Life battles', 'Goodman + Basquin S-N + Miner damage sum. ∞ when damage is negligible.')}<th scope="col"><span class="sr">Show</span></th></tr></thead><tbody>
      ${F.parts.map(p => `<tr${p.name === st.part ? ' aria-current="true"' : ''}><td>${esc(p.name)}</td><td>${esc(p.material || '–')}</td>
        ${p.max_mpa == null ? `<td colspan="5" class="muted">not solved${p.msg ? tip(p.msg) : ''}</td>` : `<td class="n">${v(p.max_mpa)}</td><td class="n">${v(p.yield_mpa, 0)}</td><td class="n"><b>${p.safety_factor >= 100 ? '≥100' : v(p.safety_factor, 2)}</b></td><td class="n">${v(p.fatigue?.fatigue_mpa, 0)}</td><td class="n">${life(p.fatigue)}</td>`}
        <td>${p.surface ? `<button type="button" class="chip" data-act="show" data-part="${esc(p.name)}">Show</button>` : ''}</td></tr>`).join('')}</tbody></table></div>` : '';
  const cands = pl?.candidates || [];
  const preview = st.preview && st.preview.name === st.part ? st.preview : null;

  el.innerHTML = `<div class="mf">
    ${st.err ? `<div class="error-box" role="alert">${esc(st.err)}</div>` : ''}
    <section class="mf-card" aria-labelledby="mf-h-proc"><h3 id="mf-h-proc">Process</h3>
      <div class="mf-grid">
        <label>Bey<select id="mf-bey">${(ctx.beys || []).map(b => `<option value="${esc(b.id)}" ${b.id === st.bey ? 'selected' : ''}>${esc(b.name || b.id)}</option>`).join('')}</select></label>
        <label>Process<select id="mf-proc">${procOpts}</select></label>
        <label>Machining stock (mm)<input id="mf-stock" type="number" min="0" max="2" step="0.05" inputmode="decimal" value="${esc(st.stock)}" placeholder="per process"></label>
        <label>Part<select id="mf-part">${parts.map(p => `<option value="${esc(p.name)}" ${p.name === st.part ? 'selected' : ''}>${esc(p.name)}${p.printed ? '' : ' (not printed)'}</option>`).join('')}</select></label>
      </div>
      ${pl?.printed ? `<dl class="mf-dl"><dt>Process</dt><dd>${esc(pl.process_label)}</dd>
        <dt>Shrink${tip(pl.shrink.source)}</dt><dd class="num">X/Y ${fmt(pl.shrink.xy * 100)}% (scale ${pl.shrink.scale_xy}), Z ${fmt(pl.shrink.z * 100)}% (scale ${pl.shrink.scale_z})</dd>
        <dt>Build size</dt><dd class="num">${pl.build_mm.map(v => fmt(v)).join(' x ')} mm</dd>
        <dt>Volume</dt><dd class="num">${fmt(pl.volume_printed_mm3, 0)} mm³ printed, ${fmt(pl.volume_finished_mm3, 0)} mm³ finished</dd></dl>` : pl ? `<dl class="mf-dl"><dt>Process</dt><dd>${esc(pl.process_label || pl.process || '–')}</dd><dt>Print plan</dt><dd>none</dd></dl>` : ''}
      <div class="mf-row"><button type="button" class="btn primary" data-act="export" ${st.busy ? 'disabled' : ''} title="Print files, supports and FEA traveler">Export zip</button><span id="mf-exp" class="muted" role="status"></span></div>
    </section>
    <section class="mf-card" aria-labelledby="mf-h-fea"><h3 id="mf-h-fea">Stress analysis (FEA)${hlp('make-fea', 'FEA')}</h3>
      <div class="mf-grid">
        <label>Spin (rpm)<input id="mf-rpm" type="number" min="0" step="500" value="${esc(st.rpm)}"></label>
        <label>Hit force (N)<input id="mf-force" type="number" min="0" step="10" value="${esc(st.force)}" placeholder="from battle or 60"></label>
        <label>Quality<select id="mf-q">${['fast', 'normal', 'fine'].map(k => `<option ${k === st.quality ? 'selected' : ''}>${k}</option>`).join('')}</select></label>
        <label>Battle job id<input id="mf-job" value="${esc(st.job)}" placeholder="optional" spellcheck="false"></label>
      </div>
      <div class="mf-row"><button type="button" class="btn primary" data-act="fea" ${st.busy ? 'disabled' : ''}>Run FEA</button>
        <label class="mf-inline">Color by<select id="mf-field">${Object.entries(FIELDS).map(([k, [n]]) => `<option value="${k}" ${k === st.field ? 'selected' : ''}>${n}</option>`).join('')}</select></label></div>
      <div id="mf-fea-prog"></div>${legend()}${feaTable}
    </section>
    <section class="mf-card" aria-labelledby="mf-h-or"><h3 id="mf-h-or">Print orientation${hlp('make-print', 'print orientation')}</h3>
      ${cands.length ? `<div class="table-scroll"><table class="mf-table sortable"><thead><tr>${th('#')}${th('Down', 'Build-plate normal, part frame', false)}${th('Height mm')}${th('Overhang mm²')}${th('Support mm³')}${th('Plate mm²', 'Contact area on the build plate')}${th('Critical %', 'Share of critical faces touched by supports')}<th scope="col"><span class="sr">Preview</span></th></tr></thead><tbody>
        ${cands.map((c, i) => `<tr${preview?.candidate === i ? ' aria-current="true"' : ''}><td class="n">${i + 1}</td><td class="num">${c.down.map(v => fmt(v, 2)).join(', ')}</td><td class="n">${fmt(c.height_mm)}</td><td class="n">${fmt(c.overhang_mm2, 0)}</td><td class="n">${fmt(c.support_mm3, 0)}</td><td class="n">${fmt(c.plate_mm2, 0)}</td><td class="n">${fmt(c.critical_supported_pct, 0)}</td><td><button type="button" class="chip" data-act="cand" data-i="${i}" aria-pressed="${preview?.candidate === i}">Preview</button></td></tr>`).join('')}</tbody></table></div>
        <label class="mf-inline"><input type="checkbox" id="mf-sup" ${st.supports ? 'checked' : ''} ${pl?.supports ? '' : 'disabled'}> Show supports${pl?.supports ? '' : ' (none for this process)'}</label>` : '<p class="muted">No printed part selected.</p>'}
    </section>
    <section class="mf-card" aria-labelledby="mf-h-mach"><h3 id="mf-h-mach">Machining</h3>
      ${pl?.machining?.length ? `<div class="table-scroll"><table class="mf-table"><thead><tr>${th('#')}${th('Op', '', false)}${th('Feature', '', false)}${th('Ø mm')}${th('Stock mm', 'Material left for machining')}${th('Tolerance', '', false)}</tr></thead><tbody>${pl.machining.map((o, i) => `<tr><td class="n">${i + 1}</td><td>${esc(o.op[0].toUpperCase() + o.op.slice(1))}</td><td>${esc(o.feature)}</td><td class="n">${o.dia_mm ? fmt(o.dia_mm, 3) : '–'}</td><td class="n">${fmt(o.stock_mm, 2)}</td><td>${esc(o.tolerance)}</td></tr>`).join('')}</tbody></table></div>`
        : '<p class="muted">No machining steps.</p>'}
    </section></div>`;

  const paint = name => {
    const p = st.fea?.parts.find(x => x.name === name);
    if (!p?.surface || !ctx.showOverlayMesh) return;
    st.shown = name; st.part = name;
    const r = range(p) || [0, 1];
    ctx.showOverlayMesh({ vertices: p.surface.vertices, faces: p.surface.faces }, stressColors(p.surface[st.field], r[0], r[1]));
  };
  const showPreview = () => {
    const pv = st.preview;
    if (!pv?.part || pv.name !== st.part || !ctx.showOverlayMesh) return;
    const a = pv.part, s = st.supports && pv.supports;
    if (!s) return ctx.showOverlayMesh(a, null);
    const n = a.vertices.length / 3, cols = new Float32Array((n + s.vertices.length / 3) * 3);
    cols.fill(.62, 0, n * 3); cols.fill(.38, n * 3);
    for (let i = 0; i < n; i++) { cols[i * 3] = .36; cols[i * 3 + 1] = .55; cols[i * 3 + 2] = 1; }
    ctx.showOverlayMesh({ vertices: a.vertices.concat(s.vertices), faces: a.faces.concat(s.faces.map(f => f + n)) }, cols);
  };
  const rerender = () => renderManufacture(el, ctx);
  const val = id => el.querySelector(id).value;
  el.querySelector('#mf-bey')?.addEventListener('change', e => { st.bey = e.target.value; st.fea = null; st.preview = null; rerender(); });
  el.querySelector('#mf-proc').addEventListener('change', e => { st.process = e.target.value; st.preview = null; rerender(); });
  el.querySelector('#mf-stock').addEventListener('change', e => { st.stock = e.target.value; st.preview = null; rerender(); });
  el.querySelector('#mf-part').addEventListener('change', e => { st.part = e.target.value; st.preview = null; rerender(); if (st.fea) paint(st.part); });
  el.querySelector('#mf-field').addEventListener('change', e => { st.field = e.target.value; rerender().then(() => st.shown && paint(st.shown)); });
  el.querySelector('#mf-sup')?.addEventListener('change', e => { st.supports = e.target.checked; showPreview(); });
  el.onclick = async e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const act = b.dataset.act;
    try {
      if (act === 'show') { paint(b.dataset.part); return rerender(); }
      if (act === 'cand') {
        b.setAttribute('aria-busy', 'true');
        st.preview = await call('GET', base() + 'manufacture/preview?' + q({ part: st.part, process: st.process, stock: st.stock, candidate: b.dataset.i }));
        st.preview.name = st.part;
        await rerender(); showPreview(); return;
      }
      if (act === 'fea') {
        st.rpm = +val('#mf-rpm') || 6500; st.force = val('#mf-force'); st.quality = val('#mf-q'); st.job = val('#mf-job').trim();
        st.busy = true; b.disabled = true;
        const p = { bey: st.bey, rpm: st.rpm, quality: st.quality };
        if (st.force) p.force = +st.force;
        if (st.job) p.job = st.job;
        st.fea = await runJob('fea', p, el.querySelector('#mf-fea-prog'));
        st.busy = false;
        const w = st.fea.parts.find(x => x.name === st.fea.worst) || st.fea.parts.find(x => x.surface);
        if (w) st.part = w.name;
        await rerender(); if (w) paint(w.name); return;
      }
      if (act === 'export') {
        st.busy = true; b.disabled = true;
        el.querySelector('#mf-exp').textContent = 'Building…';
        const r = await call('GET', base() + 'manufacture.zip?' + q({ process: st.process, stock: st.stock, job: st.job, fea: 1 }), undefined, { raw: true });
        download(`${st.bey}-manufacture.zip`, await r.blob());
        st.busy = false; el.querySelector('#mf-exp').textContent = 'Saved.'; b.disabled = false;
        status('Manufacturing zip saved');
      }
    } catch (err) { st.busy = false; st.err = err.message; status(err.message); rerender(); }
  };
}
