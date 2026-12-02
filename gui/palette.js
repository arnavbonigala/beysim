import { detectPlatform } from './menubar.js';

const GLYPH = { ctrl: '⌃', alt: '⌥', shift: '⇧', mod: '⌘' };
const NAMES = { enter: ['↩', 'Enter'], backspace: ['⌫', 'Backspace'], delete: ['⌦', 'Del'], escape: ['⎋', 'Esc'] };
const RECENT = 'beysim.palette.recent';

export function formatKey(combo, platform = detectPlatform()) {
  const mods = combo.toLowerCase().split('+'), key = mods.pop(), has = m => mods.includes(m);
  const name = NAMES[key]?.[platform === 'mac' ? 0 : 1] || key.toUpperCase();
  if (platform === 'mac') return ['ctrl', 'alt', 'shift', 'mod'].filter(has).map(m => GLYPH[m]).join('') + name;
  return [(has('mod') || has('ctrl')) && 'Ctrl', has('alt') && 'Alt', has('shift') && 'Shift', name].filter(Boolean).join('+');
}

export function flattenMenus(spec, platform = detectPlatform()) {
  const out = [], seen = new Set();
  const walk = (items, trail, group) => {
    for (const it of items) {
      if (it.sep || it[platform] === false) continue;
      const t = [...trail, it.label];
      if (it.items) walk(it.items, t, group);
      else if (!seen.has(it.id)) {
        seen.add(it.id);
        out.push({ id: it.id, label: it.label, title: t.slice(1).join(' › '), path: t.join(' › '), group, key: (platform === 'win' && it.win_key) || it.key, hint: it.hint, type: it.type });
      }
    }
  };
  for (const m of spec.menus) if (m[platform] !== false) walk(m.items, [m.label], m.label);
  return out;
}

const wordStart = (s, i) => i === 0 || /[\s›\-_/(:.,]/.test(s[i - 1]) || (/[a-z]/.test(s[i - 1]) && /[A-Z]/.test(s[i]));
const span = (a, n) => Array.from({ length: n }, (_, i) => a + i);

export function fuzzy(query, text) {
  const q = query.toLowerCase().trim(), s = text.toLowerCase();
  if (!q) return { score: 0, idx: [] };
  if (s.startsWith(q)) return { score: 3000 - s.length, idx: span(0, q.length) };
  const first = s.indexOf(q);
  for (let j = first; j >= 0; j = s.indexOf(q, j + 1)) if (wordStart(text, j)) return { score: 2000 - j - s.length / 10, idx: span(j, q.length) };
  if (first >= 0) return { score: 1500 - first, idx: span(first, q.length) };
  const idx = [];
  let score = 1000, p = 0;
  for (const c of q.replace(/\s+/g, '')) {
    const k = s.indexOf(c, p);
    if (k < 0) return null;
    score += (wordStart(text, k) ? 30 : 0) + (k === p && idx.length ? 20 : 0) - Math.min(k - p, 10);
    idx.push(k);
    p = k + 1;
  }
  return { score: score - s.length / 10, idx };
}

const recents = () => { try { return JSON.parse(localStorage.getItem(RECENT)) || []; } catch { return []; } };
const remember = id => { try { localStorage.setItem(RECENT, JSON.stringify([id, ...recents().filter(r => r !== id)].slice(0, 8))); } catch {} };

function h(tag, attrs = {}, text) {
  const n = document.createElement(tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (text != null) n.textContent = text;
  return n;
}

let current = null;

export function openPalette({ commands = [], extra = [], run, state = () => ({}), platform = detectPlatform(), formatKey: fk = formatKey, placeholder = 'Search commands, beys, and parts' } = {}) {
  current?.close();
  const back = document.activeElement;
  const all = [...commands, ...extra].map(e => ({ ...e, title: e.title || e.label, group: e.group || 'Commands' }));
  const st = id => state(id) || {};

  const dlg = h('dialog', { class: 'xp', 'aria-label': 'Command palette' });
  const bar = h('div', { class: 'xp-bar' });
  bar.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.6" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
  const input = h('input', { type: 'text', class: 'xp-input', role: 'combobox', 'aria-expanded': 'true', 'aria-controls': 'xp-list', 'aria-autocomplete': 'list', 'aria-label': 'Search commands', autocomplete: 'off', spellcheck: 'false', placeholder });
  const list = h('div', { id: 'xp-list', class: 'xp-list', role: 'listbox', 'aria-label': 'Results' });
  const live = h('div', { class: 'sr', role: 'status' });
  const foot = h('div', { class: 'xp-foot', 'aria-hidden': 'true' });
  foot.innerHTML = '<span><kbd>↑</kbd><kbd>↓</kbd> move</span><span><kbd>↵</kbd> run</span><span><kbd>esc</kbd> close</span>';
  bar.append(input);
  dlg.append(bar, list, foot, live);

  let opts = [], active = -1;

  function option(e, m) {
    const s = st(e.id), o = h('div', { role: 'option', id: 'xp-o-' + opts.length, class: 'xp-o', 'aria-selected': 'false' });
    if (s.disabled) o.setAttribute('aria-disabled', 'true');
    o.append(h('span', { class: 'xp-ck', 'aria-hidden': 'true' }, s.checked ? '✓' : ''));
    const t = h('span', { class: 'xp-t' }), idx = new Set(m?.idx || []);
    let buf = '', hit = false;
    const flush = () => { if (buf) t.append(hit ? h('mark', {}, buf) : document.createTextNode(buf)); buf = ''; };
    [...e.title].forEach((c, i) => { if (idx.has(i) !== hit) { flush(); hit = !hit; } buf += c; });
    flush();
    if (s.checked) t.append(h('span', { class: 'sr' }, ', on'));
    o.append(t, h('span', { class: 'xp-g' }, e.group));
    const k = e.key ? fk(e.key, platform) : e.hint;
    if (k) o.append(h('kbd', { class: 'xp-k' }, k));
    o._e = e;
    opts.push(o);
    return o;
  }

  function group(name, items) {
    if (!items.length) return;
    const id = 'xp-g-' + list.children.length, g = h('div', { role: 'group', 'aria-labelledby': id, class: 'xp-grp' });
    g.append(h('div', { id, class: 'xp-gh', role: 'presentation' }, name), ...items.map(([e, m]) => option(e, m)));
    list.append(g);
  }

  function render() {
    const q = input.value.trim(), rec = recents(), vis = all.filter(e => !st(e.id).hidden);
    list.replaceChildren();
    opts = [];
    if (!q) {
      group('Recent', rec.map(id => vis.find(e => e.id === id)).filter(Boolean).slice(0, 5).map(e => [e]));
      [...new Set(vis.map(e => e.group))].forEach(g => group(g, vis.filter(e => e.group === g).map(e => [e])));
    } else {
      const ranked = [];
      for (const e of vis) {
        let m = fuzzy(q, e.title);
        if (!m && e.path) {
          const pm = fuzzy(q, e.path), off = e.path.length - e.title.length;
          if (pm) m = { score: pm.score - 200, idx: pm.idx.filter(i => i >= off).map(i => i - off) };
        }
        if (m) ranked.push([e, { ...m, score: m.score + (rec.includes(e.id) ? (8 - rec.indexOf(e.id)) * 15 : 0) }]);
      }
      ranked.sort((a, b) => b[1].score - a[1].score).slice(0, 100).forEach(r => list.append(option(...r)));
    }
    if (!opts.length) list.append(h('div', { class: 'xp-empty', role: 'presentation' }, 'No matches'));
    live.textContent = opts.length ? `${opts.length} result${opts.length > 1 ? 's' : ''}` : 'No matches';
    setActive(Math.max(0, opts.findIndex(o => !o.hasAttribute('aria-disabled'))));
  }

  function setActive(i, scroll = true) {
    opts[active]?.setAttribute('aria-selected', 'false');
    active = opts.length ? Math.max(0, Math.min(opts.length - 1, i)) : -1;
    const o = opts[active];
    if (!o) return input.removeAttribute('aria-activedescendant');
    o.setAttribute('aria-selected', 'true');
    input.setAttribute('aria-activedescendant', o.id);
    if (scroll) o.scrollIntoView({ block: 'nearest' });
  }

  function close() {
    if (current !== api) return;
    current = null;
    dlg.close();
    dlg.remove();
    if (back?.isConnected) back.focus?.();
  }

  function choose(o) {
    if (!o || o.hasAttribute('aria-disabled')) return;
    remember(o._e.id);
    close();
    run(o._e.id, o._e);
  }

  input.addEventListener('input', render);
  input.addEventListener('keydown', e => {
    const page = Math.max(1, Math.floor(list.clientHeight / (opts[0]?.offsetHeight || 30)) - 1);
    const n = opts.length, moves = { ArrowDown: (active + 1) % n, ArrowUp: (active - 1 + n) % n, PageDown: active + page, PageUp: active - page, Home: 0, End: n - 1 };
    if (e.key in moves) { if (n) setActive(moves[e.key]); }
    else if (e.key === 'Enter') choose(opts[active]);
    else if (e.key === 'Escape') close();
    else if (e.key === 'Tab') {}
    else return;
    e.preventDefault();
  });
  dlg.addEventListener('cancel', e => { e.preventDefault(); close(); });
  dlg.addEventListener('click', e => { if (e.target === dlg) close(); });
  list.addEventListener('mousedown', e => e.preventDefault());
  list.addEventListener('pointermove', e => { const o = e.target.closest('.xp-o'); if (o && opts[active] !== o) setActive(opts.indexOf(o), false); });
  list.addEventListener('click', e => choose(e.target.closest('.xp-o')));

  const api = { close, input, dialog: dlg };
  current = api;
  document.body.append(dlg);
  dlg.showModal();
  render();
  input.focus();
  return api;
}
