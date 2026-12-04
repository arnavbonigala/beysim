const SPIN = { free_spin: { damping: 1e-8, friction: 2e-5, label: 'Free spin (bushing)' }, bearing: { damping: 1e-9, friction: 2e-6, label: 'Ball bearing' } };
const WHEN = [['rpm_below', 'Spin drops below (rpm)'], ['rpm_above', 'Spin rises above (rpm)'], ['time', 'Time reaches (s)'], ['impact_above', 'Hit harder than (N)'], ['spin_ratio_below', 'Spin falls below share of launch (0 to 1)']];
let uid = 0;
const nid = () => 'wr' + (++uid);
const h = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function gimmickEventsForTimeline(result) {
  const names = result?.beys || [];
  const modes = (result?.mode_events || []).map(e => ({ t: e.t, bey: e.bey, label: `${e.to} mode (${e.reason})`, kind: 'mode' }));
  const trig = (result?.moves || []).filter(m => m.cause === 'trigger').map(m => ({ t: m.t, bey: Math.max(0, names.indexOf(m.bey)), label: `${m.part} ${m.action}`, kind: 'trigger' }));
  return [...modes, ...trig].sort((a, b) => a.t - b.t);
}

const tip = t => t ? `<span class="tip" aria-hidden="true" data-tip="${h(t)}"></span><span class="sr">. ${h(t)}</span>` : '';
function row(label, control, id, hint) {
  return `<div class="field"><label for="${id}">${h(label)}${tip(hint)}</label>${control}</div>`;
}

export function jointsUI(part) {
  const name = part.name, spec = part.spec || {}, cfg = part.cfg || {};
  const j = typeof spec.joint === 'string' ? { type: spec.joint } : spec.joint || {};
  const P = `parts.${name}.joint`, kind = SPIN[j.type];
  const tid = nid();
  let out = `<div class="group wr-joint"><h4>Spin joint</h4>${!spec.joint ? `<p class="muted">None${tip('Set Mechanism to free to spin this part on its own bushing or bearing')}</p>` : row('Joint', `<select id="${tid}" data-path="${h(P)}.type" data-type="str">${[['free_spin', SPIN.free_spin.label], ['bearing', SPIN.bearing.label], ['hinge', 'Custom hinge'], ['slide', 'Custom slide']]
      .map(([v, l]) => `<option value="${v}"${(j.type || 'hinge') === v ? ' selected' : ''}>${h(l)}</option>`).join('')}</select>`, tid, 'Free spin and bearing parts turn independently about the spin axis')}`;
  if (kind) {
    const d = nid(), f = nid();
    out += row('Drag (N·m·s/rad)', `<input id="${d}" type="text" inputmode="decimal" spellcheck="false" data-path="${h(P)}.damping" data-type="num" value="${h(j.damping)}" placeholder="${kind.damping}">`, d, 'Viscous drag between the part and the body.')
      + row('Friction (N·m)', `<input id="${f}" type="text" inputmode="decimal" spellcheck="false" data-path="${h(P)}.friction" data-type="num" value="${h(j.friction)}" placeholder="${kind.friction}">`, f, 'Constant torque the bushing or bearing needs to slip.');
  }
  out += '</div>';
  const trig = Array.isArray(cfg.triggers) ? cfg.triggers : Object.values(cfg.triggers || {});
  const modes = ['default', ...Object.keys(cfg.modes || {})];
  out += `<div class="group wr-trig"><h4>Mode triggers${tip('Switch modes mid-battle on spin, time or hit force')}</h4>`;
  out += trig.length ? trig.map((t, i) => {
    const w = nid(), v = nid(), m = nid();
    return `<fieldset class="wr-trow"><legend>Trigger ${i + 1}</legend>
      ${row('When', `<select id="${w}" data-path="triggers.${i}.when" data-type="str">${WHEN.map(([k, l]) => `<option value="${k}"${t.when === k ? ' selected' : ''}>${h(l)}</option>`).join('')}</select>`, w)}
      ${row('Value', `<input id="${v}" type="text" inputmode="decimal" spellcheck="false" data-path="triggers.${i}.value" data-type="num" value="${h(t.value)}">`, v)}
      ${row('Switch to', `<select id="${m}" data-path="triggers.${i}.mode" data-type="str">${modes.map(k => `<option value="${h(k)}"${t.mode === k ? ' selected' : ''}>${h(k)}</option>`).join('')}</select>`, m)}
      <button type="button" class="btn danger" data-wear-act="trigger-rm" data-i="${i}" aria-label="Remove trigger ${i + 1}">Remove</button></fieldset>`;
  }).join('') : `<p class="muted">${modes.length > 1 ? 'None' : 'None, no modes defined'}</p>`;
  out += `<button type="button" class="btn" data-wear-act="trigger-add"${modes.length > 1 ? '' : ' disabled'}>Add trigger</button></div>`;
  return out;
}

export function jointsAction(target, cfg) {
  const act = target?.closest?.('[data-wear-act]')?.dataset.wearAct;
  if (!act) return false;
  cfg.triggers = Array.isArray(cfg.triggers) ? cfg.triggers : Object.values(cfg.triggers || {});
  if (act === 'trigger-add') cfg.triggers.push({ when: 'rpm_below', value: 3000, mode: Object.keys(cfg.modes || {})[0] || 'default' });
  if (act === 'trigger-rm') cfg.triggers.splice(+target.closest('[data-i]').dataset.i, 1);
  if (!cfg.triggers.length) delete cfg.triggers;
  return true;
}

export function renderWear(el, ctx) {
  const { call, runJob, status, esc, charts, stat, th, hlp } = ctx;
  const beys = ctx.beys || [];
  const st = el._wear ||= { result: null, charts: [], bey: ctx.bey || beys[0]?.id || '' };
  if (ctx.bey && !st.result) st.bey = ctx.bey;
  const opt = (v, l, sel) => `<option value="${esc(v)}"${v === sel ? ' selected' : ''}>${esc(l)}</option>`;
  const ids = { bey: nid(), opp: nid(), n: nid(), cp: nid(), time: nid(), q: nid() };
  el.innerHTML = `<div class="wr">
    <form class="wr-form" novalidate>
      ${row('Bey', `<select id="${ids.bey}" name="bey">${beys.map(b => opt(b.id, b.name || b.id, st.bey)).join('')}</select>`, ids.bey)}
      ${row('Battles', `<input id="${ids.n}" name="battles" type="number" min="1" max="10000" step="1" value="${st.battles ?? 20}">`, ids.n, 'Tournament length to wear through')}
      ${row('Re-tests', `<input id="${ids.cp}" name="checkpoints" type="number" min="1" max="12" step="1" value="${st.checkpoints ?? 4}">`, ids.cp, 'Worn states to re-run stamina at')}
      ${row('Seconds each', `<input id="${ids.time}" name="time" type="number" min="2" max="300" step="1" value="${st.time ?? 60}">`, ids.time, 'Length of one battle spin')}
      ${row('Opponent', `<select id="${ids.opp}" name="opponent">${opt('', 'None (stamina spins)', st.opponent || '')}${beys.map(b => opt(b.id, b.name || b.id, st.opponent || '')).join('')}</select>`, ids.opp, 'Wear from battles against this bey, and track win rate')}
      ${row('Quality', `<select id="${ids.q}" name="quality">${['fast', 'normal', 'fine'].map(q => opt(q, q, st.quality || 'fast')).join('')}</select>`, ids.q)}
      <div class="wr-actions"><button type="submit" class="btn primary">Run wear</button>
        <button type="button" class="btn" data-w="apply"${st.result ? '' : ' disabled'}>Save worn copy</button>${hlp('make-wear', 'wear')}</div>
    </form>
    <div class="wr-prog" aria-live="polite"></div>
    <div class="wr-out" aria-live="polite"></div>
  </div>`;
  const form = el.querySelector('.wr-form'), prog = el.querySelector('.wr-prog'), out = el.querySelector('.wr-out'), applyBtn = el.querySelector('[data-w="apply"]');

  function draw() {
    for (const c of st.charts) c.destroy?.();
    st.charts = [];
    const r = st.result;
    if (!r) { out.innerHTML = '<p class="empty">No wear run yet.</p>'; return; }
    const S = r.series, tips = Object.keys(r.final), e = r.effect;
    const pct = e.stamina_change_pct;
    out.innerHTML = `<div class="stat-grid s4">${stat(r.battles, 'Battles', 'Wear basis: ' + r.basis)}${stat(e.stamina_new_s + ' s', 'Stamina new')}${stat(e.stamina_worn_s + ' s', 'Stamina worn')}${stat((pct > 0 ? '+' : '') + pct + '%', 'Stamina change')}${stat(e.final_rpm_new, 'Final rpm new')}${stat(e.final_rpm_worn, 'Final rpm worn')}${e.win_rate_new != null ? stat(Math.round(100 * e.win_rate_new) + '%', 'Win rate new') + stat(Math.round(100 * e.win_rate_worn) + '%', 'Win rate worn') : ''}</div>
      <div class="wr-charts">
        <figure><figcaption>Worn volume</figcaption><canvas class="xch" style="height:200px"></canvas></figure>
        <figure><figcaption>Stamina</figcaption><canvas class="xch" style="height:200px"></canvas></figure>
        <figure><figcaption>Tip shape</figcaption><canvas class="xch" style="height:200px"></canvas></figure>
      </div>
      <div class="wr-tab"><table class="sortable"><caption class="sr">Tip state after ${r.battles} battles</caption>
        <thead><tr>${th('Tip', '', false)}${th('Material', '', false)}${th('Worn mm³')}${th('Height lost mm')}${th('Flat r mm', 'Radius of the worn flat at the tip')}${th('Friction', 'Tip friction coefficient after wear')}</tr></thead>
        <tbody>${tips.map(t => { const f = r.final[t]; return `<tr><th scope="row">${esc(t)}</th><td>${esc(r.parts[t].material)}</td><td class="n">${f.wear_mm3.toPrecision(3)}</td><td class="n">${f.height_loss_mm.toFixed(3)}</td><td class="n">${f.flat_mm.toFixed(2)}</td><td class="n">${f.friction}</td></tr>`; }).join('')}</tbody></table></div>`;
    const cv = out.querySelectorAll('canvas'), x = S.battle;
    st.charts.push(charts.lineChart(cv[0], { series: tips.map(t => ({ name: t, x, y: S.wear_mm3[t] })), xLabel: 'Battle', yLabel: 'Worn volume', yUnit: 'mm³' }));
    st.charts.push(charts.lineChart(cv[1], { series: [{ name: 'Spin time', x, y: S.stamina_s }, ...(S.win_rate ? [{ name: 'Win rate %', x, y: S.win_rate.map(v => 100 * v) }] : [])], xLabel: 'Battle', yLabel: S.win_rate ? 'Spin time (s) and win rate' : 'Spin time', yUnit: S.win_rate ? '' : 's' }));
    st.charts.push(charts.lineChart(cv[2], { series: tips.flatMap(t => [{ name: `${t} height lost`, x, y: S.height_loss_mm[t] }, { name: `${t} flat radius`, x, y: S.flat_mm[t] }]), xLabel: 'Battle', yLabel: 'Size', yUnit: 'mm' }));
  }

  form.addEventListener('submit', async ev => {
    ev.preventDefault();
    const fd = new FormData(form), num = k => +fd.get(k);
    Object.assign(st, { bey: fd.get('bey'), battles: num('battles'), checkpoints: num('checkpoints'), time: num('time'), opponent: fd.get('opponent'), quality: fd.get('quality') });
    if (!st.bey) { status('No bey picked'); return; }
    const bad = ['battles', 'checkpoints', 'time'].find(k => !(st[k] > 0));
    if (bad) { form.elements[bad].setAttribute('aria-invalid', 'true'); form.elements[bad].focus(); return; }
    const btn = form.querySelector('[type="submit"]');
    btn.disabled = true;
    try {
      st.result = await runJob('wear', { bey: st.bey, battles: st.battles, checkpoints: st.checkpoints, time: st.time, quality: st.quality, ...(st.opponent ? { opponent: st.opponent } : {}) }, prog);
      applyBtn.disabled = false;
      draw();
    } catch (e) { status('Wear run failed: ' + e.message); }
    finally { btn.disabled = false; }
  });
  form.addEventListener('input', e => e.target.removeAttribute('aria-invalid'));
  applyBtn.addEventListener('click', async () => {
    if (!st.result) return;
    applyBtn.disabled = true;
    try {
      const r = await call('POST', `beys/${encodeURIComponent(st.bey)}/wear/apply`, { result: st.result });
      status(`Saved ${r.cfg?.name || r.id}`);
      await ctx.refresh?.();
    } catch (e) { status('Worn copy failed: ' + e.message); }
    finally { applyBtn.disabled = false; }
  });
  draw();
}
