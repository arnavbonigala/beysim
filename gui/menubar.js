const GLYPH = { ctrl: '⌃', alt: '⌥', shift: '⇧', mod: '⌘' };
const NAMES = { enter: ['↩', 'Enter', 'Enter'], backspace: ['⌫', 'Backspace', 'Backspace'], delete: ['⌦', 'Del', 'Delete'] };
const TEXT_KEYS = new Set(['mod+z', 'mod+shift+z', 'mod+y', 'mod+a', 'mod+c', 'mod+v', 'mod+x']);

export function detectPlatform() {
  return /mac|iphone|ipad/i.test(navigator.userAgentData?.platform || navigator.platform || '') ? 'mac' : 'win';
}

const parse = combo => { const mods = combo.toLowerCase().split('+'); const key = mods.pop(); return { key, mods: new Set(mods) }; };

function format(combo, platform) {
  const { key, mods } = parse(combo);
  const name = NAMES[key]?.[platform === 'mac' ? 0 : 1] || key.toUpperCase();
  if (platform === 'mac') return ['ctrl', 'alt', 'shift', 'mod'].filter(m => mods.has(m)).map(m => GLYPH[m]).join('') + name;
  return [(mods.has('mod') || mods.has('ctrl')) && 'Ctrl', mods.has('alt') && 'Alt', mods.has('shift') && 'Shift', name].filter(Boolean).join('+');
}

function ariaKeys(combo, platform) {
  const { key, mods } = parse(combo);
  const mac = platform === 'mac';
  return [(mods.has('ctrl') || (!mac && mods.has('mod'))) && 'Control', mac && mods.has('mod') && 'Meta', mods.has('alt') && 'Alt', mods.has('shift') && 'Shift', NAMES[key]?.[2] || key.toUpperCase()].filter(Boolean).join('+');
}

function matches(e, combo, platform) {
  const { key, mods } = parse(combo);
  const mac = platform === 'mac';
  const meta = mac && mods.has('mod'), ctrl = mods.has('ctrl') || (!mac && mods.has('mod'));
  if (e.metaKey !== meta || e.ctrlKey !== ctrl || e.altKey !== mods.has('alt') || e.shiftKey !== mods.has('shift')) return false;
  const typed = e.key.length === 1 ? e.key.toLowerCase() : '';
  if (/^[a-z]$/.test(key)) return typed === key || (!/^[a-z]$/.test(typed) && e.code === 'Key' + key.toUpperCase());
  if (/^[0-9]$/.test(key)) return e.code === 'Digit' + key || e.code === 'Numpad' + key;
  return e.key.toLowerCase() === key;
}

function h(tag, attrs, text) {
  const n = document.createElement(tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (text) n.textContent = text;
  return n;
}

let MB_AC = null;
export function mountMenuBar(el, { spec, run, state, platform = detectPlatform() }) {
  const visible = it => it[platform] !== false;
  const keyOf = it => (platform === 'win' && it.win_key) || it.key;
  const accels = [];
  const collect = list => list.filter(visible).forEach(it => it.items ? collect(it.items) : keyOf(it) && accels.push(it));
  spec.menus.filter(visible).forEach(m => collect(m.items));

  let openTop = null, returnFocus = null, altAlone = false, tops = [];
  MB_AC?.abort(); MB_AC = new AbortController(); const sig = { signal: MB_AC.signal };
  document.addEventListener('keydown', e => {
    altAlone = e.key === 'Alt';
    if (platform === 'win' && e.key === 'F10' && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey && tops.length) { e.preventDefault(); focusTop(tops[0]); return; }
    if (e.defaultPrevented || e.isComposing) return;
    const it = accels.find(a => matches(e, keyOf(a), platform));
    if (!it) return;
    const k = keyOf(it), t = e.target;
    if ((t.isContentEditable || t.matches?.('input, textarea, select')) && (!/(^|\+)(mod|ctrl)\+/.test(k) || TEXT_KEYS.has(k) || /backspace|delete/.test(k))) return;
    e.preventDefault();
    const s = state(it.id) || {};
    if (s.disabled || s.hidden) return;
    if (openTop) leave();
    run(it.id);
  }, sig);

  if (new URLSearchParams(location.search).get('native') === 'mac') { el.hidden = true; return; }

  el.classList.add('mb', 'mb-' + platform);
  el.setAttribute('aria-label', 'Application menu');
  const bar = h('div', { role: 'menubar', 'aria-label': 'beysim', class: 'mb-bar' });

  function buildMenu(list, label) {
    const menu = h('div', { role: 'menu', 'aria-label': label, class: 'mb-menu', hidden: '' });
    for (const it of list.filter(visible)) {
      if (it.sep) { menu.append(h('div', { role: 'separator', class: 'mb-sep' })); continue; }
      const b = h('button', { type: 'button', tabindex: '-1', class: 'mb-item', role: { check: 'menuitemcheckbox', radio: 'menuitemradio' }[it.type] || 'menuitem' });
      b.append(h('span', { class: 'mb-label' }, it.label));
      const k = keyOf(it);
      if (k || it.hint) b.append(h('span', { class: 'mb-key', 'aria-hidden': 'true' }, k ? format(k, platform) : it.hint));
      if (k) b.setAttribute('aria-keyshortcuts', ariaKeys(k, platform));
      if (it.items) {
        b.setAttribute('aria-haspopup', 'menu');
        b.setAttribute('aria-expanded', 'false');
        b._sub = buildMenu(it.items, it.label);
        const wrap = h('div', { role: 'none', class: 'mb-wrap' });
        wrap.append(b, b._sub);
        menu.append(wrap);
      } else {
        b.dataset.id = it.id;
        menu.append(b);
      }
    }
    return menu;
  }

  tops = spec.menus.filter(visible).map(m => {
    const b = h('button', { type: 'button', role: 'menuitem', tabindex: '-1', class: 'mb-top' + (m.app ? ' mb-app' : ''), 'aria-haspopup': 'menu', 'aria-expanded': 'false' }, m.label);
    b._sub = buildMenu(m.items, m.label);
    const wrap = h('div', { role: 'none' });
    wrap.append(b, b._sub);
    bar.append(wrap);
    return b;
  });
  tops[0].tabIndex = 0;
  el.append(bar);

  const itemsOf = menu => [...menu.children].map(c => c.classList.contains('mb-wrap') ? c.firstChild : c).filter(c => c.tagName === 'BUTTON' && !c.hidden);

  function refresh(menu) {
    let lastSep = null, afterSep = true;
    for (const c of menu.children) {
      const b = c.classList.contains('mb-wrap') ? c.firstChild : c;
      if (b.dataset.id) {
        const s = state(b.dataset.id) || {};
        b.hidden = !!s.hidden;
        b.setAttribute('aria-disabled', String(!!s.disabled));
        if (b.getAttribute('role') !== 'menuitem') b.setAttribute('aria-checked', String(!!s.checked));
      }
      if (c.classList.contains('mb-sep')) { c.hidden = afterSep; if (!afterSep) lastSep = c; afterSep = true; }
      else if (!b.hidden) { afterSep = false; lastSep = null; }
    }
    if (lastSep) lastSep.hidden = true;
  }

  function place(menu, anchor) {
    const side = !anchor.classList.contains('mb-top');
    const r = anchor.getBoundingClientRect();
    menu.hidden = false;
    menu.style.maxHeight = (side ? innerHeight - 8 : innerHeight - r.bottom - 8) + 'px';
    const w = menu.offsetWidth, hgt = menu.offsetHeight;
    let x = side ? r.right - 2 : r.left, y = side ? r.top - 5 : r.bottom;
    if (side && x + w > innerWidth - 4) { x = r.left - w + 2; if (x < 4) y = r.bottom; }
    x = Math.max(4, Math.min(x, innerWidth - w - 4));
    if (side) y = Math.max(4, Math.min(y, innerHeight - hgt - 4));
    menu.style.left = x + 'px';
    menu.style.top = y + 'px';
  }

  function openMenu(btn, focus) {
    refresh(btn._sub);
    btn.setAttribute('aria-expanded', 'true');
    place(btn._sub, btn);
    const list = itemsOf(btn._sub);
    if (focus) list.at(focus === 'last' ? -1 : 0)?.focus();
  }

  function closeMenu(btn) {
    btn._sub.querySelectorAll('[aria-expanded="true"]').forEach(closeMenu);
    btn.setAttribute('aria-expanded', 'false');
    btn._sub.hidden = true;
    if (btn === openTop) openTop = null;
  }

  function focusTop(btn) {
    tops.forEach(b => { b.tabIndex = b === btn ? 0 : -1; });
    btn.focus();
  }

  function openTopMenu(btn, focus) {
    if (openTop && openTop !== btn) closeMenu(openTop);
    focusTop(btn);
    openTop = btn;
    openMenu(btn, focus);
  }

  function closeAll() { if (openTop) closeMenu(openTop); }

  function leave() {
    closeAll();
    const r = returnFocus;
    returnFocus = null;
    if (r && r.isConnected && !el.contains(r)) r.focus();
    else if (el.contains(document.activeElement)) document.activeElement.blur();
  }

  function activate(b, keyboard) {
    if (b._sub) return openMenu(b, keyboard && 'first');
    if (b.getAttribute('aria-disabled') === 'true') return;
    leave();
    run(b.dataset.id);
  }

  const shiftTop = (from, dir) => openTopMenu(tops.at((tops.indexOf(from) + dir) % tops.length), 'first');

  el.addEventListener('focusin', e => { if (!el.contains(e.relatedTarget)) returnFocus = e.relatedTarget; });
  el.addEventListener('focusout', e => { if (e.relatedTarget && !el.contains(e.relatedTarget)) closeAll(); });

  el.addEventListener('click', e => {
    const t = e.target.closest('button');
    if (!t) return;
    if (!t.classList.contains('mb-top')) return activate(t, e.detail === 0);
    if (openTop === t) closeAll();
    else openTopMenu(t, e.detail === 0 && 'first');
  });

  el.addEventListener('pointerover', e => {
    const t = e.target.closest('button');
    if (e.pointerType !== 'mouse' || !t || !openTop) return;
    if (t.classList.contains('mb-top')) { if (t !== openTop) openTopMenu(t); return; }
    itemsOf(t.closest('[role=menu]')).forEach(b => { if (b !== t && b.getAttribute('aria-expanded') === 'true') closeMenu(b); });
    t.focus();
    if (t._sub && t.getAttribute('aria-expanded') !== 'true') openMenu(t);
  });

  el.addEventListener('keydown', e => {
    const t = e.target.closest('button');
    if (!t) return;
    const k = e.key;
    let handled = true;
    if (t.classList.contains('mb-top')) {
      const i = tops.indexOf(t);
      if (k === 'ArrowRight' || k === 'ArrowLeft') {
        const n = tops.at((i + (k === 'ArrowRight' ? 1 : -1)) % tops.length);
        openTop ? openTopMenu(n, 'first') : focusTop(n);
      } else if (k === 'Home' || k === 'End') focusTop(tops.at(k === 'Home' ? 0 : -1));
      else if (k === 'ArrowDown') openTopMenu(t, 'first');
      else if (k === 'ArrowUp') openTopMenu(t, 'last');
      else if (k === 'Escape') openTop ? closeAll() : leave();
      else handled = false;
    } else {
      const menu = t.closest('[role=menu]'), trigger = menu.previousElementSibling;
      const topBtn = menu.closest('.mb-bar > div').firstChild;
      const list = itemsOf(menu), i = list.indexOf(t);
      if (k === 'ArrowDown') list[(i + 1) % list.length].focus();
      else if (k === 'ArrowUp') list.at(i - 1).focus();
      else if (k === 'Home') list[0].focus();
      else if (k === 'End') list.at(-1).focus();
      else if (k === 'ArrowRight') t._sub ? openMenu(t, 'first') : shiftTop(topBtn, 1);
      else if (k === 'ArrowLeft') {
        if (trigger === topBtn) shiftTop(topBtn, -1);
        else { closeMenu(trigger); trigger.focus(); }
      } else if (k === 'Escape') { closeMenu(trigger); trigger.focus(); }
      else if (k === 'Tab') { closeAll(); handled = false; }
      else if (k.length === 1 && /\S/.test(k) && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const order = list.slice(i + 1).concat(list.slice(0, i + 1));
        order.find(b => b.firstChild.textContent.toLowerCase().startsWith(k.toLowerCase()))?.focus();
      } else handled = false;
    }
    if (handled) { e.preventDefault(); e.stopPropagation(); }
  });

  document.addEventListener('pointerdown', e => { altAlone = false; if (openTop && !el.contains(e.target)) closeAll(); }, { capture: true, signal: MB_AC.signal });
  addEventListener('resize', closeAll, sig);
  bar.addEventListener('scroll', closeAll);
  document.addEventListener('keyup', e => {
    if (platform !== 'win' || e.key !== 'Alt' || !altAlone) return;
    altAlone = false;
    e.preventDefault();
    el.contains(document.activeElement) ? leave() : focusTop(tops[0]);
  }, sig);
}
