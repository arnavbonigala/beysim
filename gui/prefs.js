import { flattenMenus, formatKey } from './palette.js';
import { detectPlatform } from './menubar.js';

export const NAV_PRESETS = {
  beysim: { label: 'beysim', orbit: 'Left drag', pan: 'Right drag', zoom: 'Wheel or middle drag', mouse: ['rotate', 'dolly', 'pan'] },
  blender: { label: 'Blender', orbit: 'Middle drag', pan: 'Shift + middle drag', zoom: 'Wheel or Ctrl + middle drag', mouse: ['none', 'rotate', 'none'], shift: ['none', 'pan', 'none'], ctrl: ['none', 'dolly', 'none'] },
  fusion: { label: 'Fusion 360', orbit: 'Shift + middle drag', pan: 'Middle drag', zoom: 'Wheel', mouse: ['none', 'pan', 'none'], shift: ['none', 'rotate', 'none'] },
  solidworks: { label: 'SolidWorks', orbit: 'Middle drag', pan: 'Ctrl + middle drag', zoom: 'Wheel or Shift + middle drag', mouse: ['none', 'rotate', 'none'], ctrl: ['none', 'pan', 'none'], shift: ['none', 'dolly', 'none'] },
};

export function navButtons(preset, ev = {}, MOUSE = { ROTATE: 0, DOLLY: 1, PAN: 2 }) {
  const p = NAV_PRESETS[preset] || NAV_PRESETS.beysim, m = ((ev.ctrlKey || ev.metaKey) && p.ctrl) || (ev.shiftKey && p.shift) || p.mouse;
  const map = { rotate: MOUSE.ROTATE, pan: MOUSE.PAN, dolly: MOUSE.DOLLY, none: -1 };
  return { LEFT: map[m[0]], MIDDLE: map[m[1]], RIGHT: map[m[2]] };
}

export function resolveTheme(t) {
  return t === 'system' ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : t || 'dark';
}

export function applyKeymap(spec, keymap = {}) {
  const out = JSON.parse(JSON.stringify(spec));
  const walk = items => items.forEach(it => {
    if (it.items) return walk(it.items);
    if (it.id && it.id in keymap) { delete it.win_key; if (keymap[it.id]) it.key = keymap[it.id]; else delete it.key; }
  });
  out.menus.forEach(m => walk(m.items));
  return out;
}

export async function loadPrefs(call) {
  return call('GET', 'prefs');
}

const CHOICES = {
  mm: 'Millimeters', in: 'Inches', en: 'English', none: 'None (nothing leaves this computer)', dark: 'Dark', light: 'Light', system: 'Match the system',
  auto: 'Match this computer', mac: 'Mac', windows: 'Windows', gradient: 'Gradient', solid: 'Solid', black: 'Black', white: 'White',
  fast: 'Fast', normal: 'Normal', fine: 'Fine', beysim: 'beysim', blender: 'Blender', fusion: 'Fusion 360', solidworks: 'SolidWorks',
};
const UNIT = { 'sim.time': 's', 'make.tolerance': 'mm', 'autosave.interval': 's', 'journal.max_mb': 'MB', 'console.timeout': 's', 'viewport.pixel_ratio': '×' };
const KEY_RE = /^((mod|ctrl|alt|shift)\+)*([a-z0-9]|f\d{1,2}|enter|escape|backspace|delete|tab|space|arrow(up|down|left|right)|home|end|pageup|pagedown|[-=[\];',./`\\])$/;
const SPECIAL = { ' ': 'space', arrowup: 'arrowup', arrowdown: 'arrowdown', arrowleft: 'arrowleft', arrowright: 'arrowright', esc: 'escape' };

export function comboFromEvent(e, platform = detectPlatform()) {
  if (['Shift', 'Control', 'Alt', 'Meta', 'OS'].includes(e.key)) return null;
  const mods = [];
  if (platform === 'mac' ? e.metaKey : e.ctrlKey) mods.push('mod');
  if (platform === 'mac' && e.ctrlKey) mods.push('ctrl');
  if (e.altKey) mods.push('alt');
  if (e.shiftKey) mods.push('shift');
  let k = /^Key[A-Z]$/.test(e.code) ? e.code.slice(3).toLowerCase() : /^Digit\d$/.test(e.code) ? e.code.slice(5) : e.key.toLowerCase();
  k = SPECIAL[k] || k;
  const c = [...mods, k].join('+');
  return KEY_RE.test(c) ? c : null;
}

export async function openPreferences(ctx) {
  const { call, esc } = ctx, platform = detectPlatform();
  let schema, prefs, menus;
  try {
    [schema, prefs, menus] = await Promise.all([call('GET', 'prefs/schema'), call('GET', 'prefs'), fetch('menus.json').then(r => r.json()).catch(() => ({ menus: [] }))]);
  } catch (e) { ctx.status(`Could not open preferences: ${e.message}`); return; }
  const commands = flattenMenus(menus, platform).filter(c => c.id).map(c => ({ ...c, title: c.title.replace(/…/g, '') }));
  const lists = {};
  call('GET', 'stadiums').then(s => { lists['sim.stadium'] = s.map(x => x.name); }).catch(() => {});
  call('GET', 'launchers').then(l => { lists['sim.launcher'] = Object.keys(l.launchers || {}); }).catch(() => {});
  const byKey = Object.fromEntries(schema.prefs.map(p => [p.key, p]));
  let section = schema.sections[0], capture = null, pending = null;

  ctx.modal(`<div class="pf" id="pf-root">
    <div class="pf-head"><h2 id="pf-title">Preferences</h2>
      <input type="search" id="pf-q" placeholder="Search preferences and shortcuts" aria-label="Search preferences and shortcuts" autocomplete="off">
      <button type="button" class="btn" data-pf="close">Close</button></div>
    <div class="pf-main">
      <nav class="pf-nav" aria-label="Preference sections"><ul>${schema.sections.map(s => `<li><button type="button" data-sec="${esc(s)}">${esc(s)}</button></li>`).join('')}</ul></nav>
      <div class="pf-body" id="pf-body" tabindex="-1"></div>
    </div>
    <div class="sr" role="status" id="pf-live"></div>
  </div>`, true);
  const root = document.getElementById('pf-root'), body = root.querySelector('#pf-body'), q = root.querySelector('#pf-q'), live = root.querySelector('#pf-live');
  root.closest('dialog')?.setAttribute('aria-labelledby', 'pf-title');

  const changed = k => JSON.stringify(prefs[k]) !== JSON.stringify(byKey[k].default);
  const say = m => { live.textContent = m; ctx.status(m); };

  async function save(patch, quiet) {
    const next = await call('PUT', 'prefs', patch);
    prefs = next;
    ctx.applyPrefs?.(prefs);
    if (!quiet) say('Preferences saved');
    return next;
  }

  function control(p) {
    const id = 'pf-' + p.key.replace(/\W/g, '-'), v = prefs[p.key], d = `aria-describedby="${id}-d ${id}-e"`;
    if (p.type === 'bool') return `<label class="pf-switch"><input type="checkbox" role="switch" id="${id}" data-key="${esc(p.key)}" ${v ? 'checked' : ''} ${d}><span aria-hidden="true"></span></label>`;
    if (p.type === 'enum') return `<select id="${id}" data-key="${esc(p.key)}" ${d}>${p.choices.map(c => `<option value="${esc(c)}" ${c === v ? 'selected' : ''}>${esc(CHOICES[c] || c)}</option>`).join('')}</select>`;
    if (p.type === 'int' || p.type === 'float') return `<span class="pf-num"><input type="number" id="${id}" data-key="${esc(p.key)}" value="${esc(v)}" min="${p.min}" max="${p.max}" step="${p.type === 'int' ? 1 : 'any'}" ${d}>${UNIT[p.key] ? `<span class="muted">${UNIT[p.key]}</span>` : ''}</span>`;
    const dl = lists[p.key] ? `<datalist id="${id}-l">${lists[p.key].map(x => `<option value="${esc(x)}">`).join('')}</datalist>` : '';
    return `<input type="text" id="${id}" data-key="${esc(p.key)}" value="${esc(v)}" ${dl ? `list="${id}-l"` : ''} ${d}>${dl}`;
  }

  function row(p) {
    const id = 'pf-' + p.key.replace(/\W/g, '-');
    const nav = p.key === 'nav.preset' ? navTable(prefs['nav.preset']) : '';
    return `<div class="pf-row${changed(p.key) ? ' pf-mod' : ''}" data-row="${esc(p.key)}">
      <div class="pf-lab"><label for="${id}">${esc(p.label)}<span class="tip" aria-hidden="true" data-tip="${esc(p.description)}"></span></label><p class="pf-desc" id="${id}-d"><span class="sr">${esc(p.description)} </span><code>${esc(p.key)}</code></p>${nav}</div>
      <div class="pf-ctl">${control(p)}<button type="button" class="btn icon pf-rf" data-reset="${esc(p.key)}" aria-label="Reset ${esc(p.label)} to default" title="Reset to default" ${changed(p.key) ? '' : 'hidden'}>↺</button></div>
      <p class="pf-err" id="${id}-e" role="alert"></p></div>`;
  }

  function navTable(preset) {
    const n = NAV_PRESETS[preset] || NAV_PRESETS.beysim;
    return `<table class="pf-nav-map"><caption class="sr">Mouse mapping for ${esc(n.label)}</caption><tbody><tr><th scope="row">Orbit</th><td>${esc(n.orbit)}</td></tr><tr><th scope="row">Pan</th><td>${esc(n.pan)}</td></tr><tr><th scope="row">Zoom</th><td>${esc(n.zoom)}${prefs['nav.invert_zoom'] ? ' (inverted)' : ''}</td></tr></tbody></table>`;
  }

  const effective = () => {
    const km = prefs.keymap || {}, m = {};
    for (const c of commands) { const k = c.id in km ? km[c.id] : c.key; if (k) m[c.id] = k; }
    return m;
  };

  function keymapHTML(filter = '') {
    const eff = effective(), km = prefs.keymap || {}, f = filter.toLowerCase();
    const count = {}; Object.values(eff).forEach(k => { count[k] = (count[k] || 0) + 1; });
    const rows = commands.filter(c => !f || c.title.toLowerCase().includes(f) || c.id.includes(f) || (eff[c.id] || '').includes(f));
    if (!rows.length) return '';
    return `<div class="pf-keys">
      <div class="pf-sec-head"><h3>Keyboard shortcuts<span class="tip" aria-hidden="true" data-tip="Change, then press the new keys. Esc cancels. ${platform === 'mac' ? '⌘' : 'Ctrl'} is stored as mod."></span></h3><button type="button" class="btn" data-pf="reset-keys" ${Object.keys(km).length ? '' : 'disabled'}>Reset all</button></div>
      <div id="pf-conflict"></div>
      <table class="pf-ktable"><thead><tr><th scope="col">Command</th><th scope="col">Shortcut</th><th scope="col"><span class="sr">Actions</span></th></tr></thead><tbody>
      ${rows.map(c => {
        const k = eff[c.id], over = c.id in km, dup = k && count[k] > 1;
        return `<tr data-cmd="${esc(c.id)}" class="${over ? 'pf-mod' : ''}"><td>${esc(c.title)}${over ? ' <span class="badge">changed</span>' : ''}${dup ? ' <span class="badge warn">conflict</span>' : ''}</td>
          <td>${k ? `<kbd>${esc(formatKey(k, platform))}</kbd>` : '<span class="muted">None</span>'}</td>
          <td class="pf-kact"><button type="button" class="btn" data-kchange="${esc(c.id)}" aria-label="Change shortcut for ${esc(c.title)}">Change</button>${k ? `<button type="button" class="btn" data-kclear="${esc(c.id)}" aria-label="Remove shortcut for ${esc(c.title)}">Remove</button>` : ''}${over ? `<button type="button" class="btn" data-kreset="${esc(c.id)}" aria-label="Reset shortcut for ${esc(c.title)}">Reset</button>` : ''}</td></tr>`;
      }).join('')}</tbody></table></div>`;
  }

  function render(focusBody) {
    root.querySelectorAll('[data-sec]').forEach(b => b.setAttribute('aria-current', !q.value && b.dataset.sec === section ? 'page' : 'false'));
    const term = q.value.trim().toLowerCase();
    if (term) {
      const hits = schema.prefs.filter(p => p.type !== 'keymap' && [p.label, p.description, p.key, p.section].join(' ').toLowerCase().includes(term));
      const groups = schema.sections.map(s => [s, hits.filter(p => p.section === s)]).filter(([, l]) => l.length);
      const keys = keymapHTML(term);
      body.innerHTML = `<h3 class="pf-results">${hits.length || keys ? `Results for “${esc(q.value.trim())}”` : `No preferences match “${esc(q.value.trim())}”`}</h3>`
        + groups.map(([s, l]) => `<section><h3>${esc(s)}</h3>${l.map(row).join('')}</section>`).join('') + keys;
    } else {
      const list = schema.prefs.filter(p => p.section === section);
      body.innerHTML = `<div class="pf-sec-head"><h3>${esc(section)}</h3><button type="button" class="btn" data-pf="reset-section" ${list.some(p => changed(p.key)) ? '' : 'disabled'}>Reset ${esc(section)}</button></div>`
        + list.map(p => p.type === 'keymap' ? keymapHTML() : row(p)).join('');
    }
    if (focusBody) body.focus();
  }

  async function commit(el) {
    const k = el.dataset.key, p = byKey[k], r = el.closest('.pf-row'), err = r?.querySelector('.pf-err');
    let v = el.type === 'checkbox' ? el.checked : el.value;
    if (p.type === 'int' || p.type === 'float') v = el.value === '' ? null : +el.value;
    try {
      await save({ [k]: v });
      if (err) err.textContent = '';
      el.removeAttribute('aria-invalid');
      r?.classList.toggle('pf-mod', changed(k));
      const rb = r?.querySelector('[data-reset]'); if (rb) rb.hidden = !changed(k);
      if (k === 'nav.preset' || k === 'nav.invert_zoom') { const t = root.querySelector('.pf-nav-map'); if (t) t.outerHTML = navTable(prefs['nav.preset']); }
      root.querySelector('[data-pf="reset-section"]')?.toggleAttribute('disabled', !schema.prefs.some(x => x.section === section && changed(x.key)));
    } catch (e) {
      if (err) err.textContent = e.message;
      el.setAttribute('aria-invalid', 'true');
      say(`Not saved: ${e.message}`);
    }
  }

  async function setKey(id, combo) {
    const km = { ...(prefs.keymap || {}) }, def = commands.find(c => c.id === id)?.key || '';
    if (combo === def) delete km[id]; else km[id] = combo;
    await save({ keymap: km }, true);
    say(combo ? `${commands.find(c => c.id === id)?.title}: ${formatKey(combo, platform)}` : 'Shortcut removed');
    render();
    root.querySelector(`[data-kchange="${CSS.escape(id)}"]`)?.focus();
  }

  function startCapture(btn) {
    endCapture();
    capture = btn; btn.textContent = 'Press keys…'; btn.setAttribute('aria-pressed', 'true');
    say('Press the new shortcut, or Esc to cancel');
  }
  function endCapture() {
    if (!capture) return;
    capture.textContent = 'Change'; capture.removeAttribute('aria-pressed'); capture = null;
  }

  root.addEventListener('keydown', async e => {
    if (capture) {
      e.preventDefault(); e.stopPropagation();
      if (e.key === 'Escape') { endCapture(); say('Shortcut unchanged'); return; }
      const combo = comboFromEvent(e, platform);
      if (!combo) return;
      const id = capture.dataset.kchange; endCapture();
      const other = commands.find(c => c.id !== id && effective()[c.id] === combo);
      if (other) {
        pending = { id, combo, other: other.id };
        const box = root.querySelector('#pf-conflict');
        box.innerHTML = `<div class="pf-alert" role="alert"><p><kbd>${esc(formatKey(combo, platform))}</kbd> already runs <b>${esc(other.title)}</b>. Give it to <b>${esc(commands.find(c => c.id === id).title)}</b> instead?</p>
          <div class="actions"><button type="button" class="btn primary" data-pf="conflict-yes">Reassign</button><button type="button" class="btn" data-pf="conflict-no">Keep the old one</button></div></div>`;
        box.querySelector('[data-pf="conflict-yes"]').focus();
        return;
      }
      try { await setKey(id, combo); } catch (err) { say(`Not saved: ${err.message}`); }
      return;
    }
    if (e.key === 'Enter' && e.target.matches('input:not([type=checkbox])')) {
      e.preventDefault();
      if (e.target === q) return;
      e.target.dispatchEvent(new Event('change', { bubbles: true }));
    }
    if (e.target.closest('.pf-nav') && ['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
      const bs = [...root.querySelectorAll('[data-sec]')], i = bs.indexOf(document.activeElement);
      const j = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: bs.length - 1 }[e.key];
      e.preventDefault(); bs[(j + bs.length) % bs.length].focus();
    }
  }, true);

  root.addEventListener('change', e => { if (e.target.dataset.key) commit(e.target); });
  q.addEventListener('input', () => render());
  root.addEventListener('click', async e => {
    const t = e.target.closest('button'); if (!t) return;
    try {
      if (t.dataset.sec) { section = t.dataset.sec; q.value = ''; render(); return; }
      if (t.dataset.kchange) return startCapture(t);
      if (t.dataset.kclear) return setKey(t.dataset.kclear, '');
      if (t.dataset.kreset) return setKey(t.dataset.kreset, commands.find(c => c.id === t.dataset.kreset)?.key || '');
      if (t.dataset.reset) { await save({ [t.dataset.reset]: null }); render(); root.querySelector(`[data-key="${CSS.escape(t.dataset.reset)}"]`)?.focus(); return; }
      const a = t.dataset.pf;
      if (a === 'close') return ctx.closeModal();
      if (a === 'reset-section') { prefs = await call('POST', 'prefs/reset', { section }); ctx.applyPrefs?.(prefs); say(`${section} reset to defaults`); render(true); }
      if (a === 'reset-keys') { await save({ keymap: null }, true); say('All shortcuts reset'); render(); }
      if (a === 'conflict-no') { pending = null; root.querySelector('#pf-conflict').innerHTML = ''; say('Shortcut unchanged'); }
      if (a === 'conflict-yes' && pending) {
        const { id, combo, other } = pending; pending = null;
        const km = { ...(prefs.keymap || {}), [other]: '' }, def = commands.find(c => c.id === id)?.key || '';
        if (combo === def) delete km[id]; else km[id] = combo;
        await save({ keymap: km }, true);
        say(`${formatKey(combo, platform)} moved to ${commands.find(c => c.id === id).title}`);
        render(); root.querySelector(`[data-kchange="${CSS.escape(id)}"]`)?.focus();
      }
    } catch (err) { say(`Not saved: ${err.message}`); }
  });

  render();
  q.focus();
}
