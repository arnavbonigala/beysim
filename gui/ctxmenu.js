import { detectPlatform } from './menubar.js';
import { formatKey } from './palette.js';

function h(tag, attrs = {}, text) {
  const n = document.createElement(tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (text != null) n.textContent = text;
  return n;
}

let current = null;

export function contextMenu(x, y, items, { run, state = () => ({}), platform = detectPlatform(), keyboard = false, label = 'Context menu' } = {}) {
  current?.close(false);
  const back = document.activeElement, stack = [];

  function build(list, name) {
    const m = h('div', { role: 'menu', class: 'xc', tabindex: '-1', 'aria-label': name });
    let afterSep = true, lastSep = null;
    for (const it of list) {
      if (it[platform] === false) continue;
      if (it.sep) { if (!afterSep) m.append(lastSep = h('div', { role: 'separator', class: 'xc-sep' })); afterSep = true; continue; }
      const s = (it.id && state(it.id)) || {};
      if (s.hidden) continue;
      const b = h('button', { type: 'button', tabindex: '-1', class: 'xc-i', role: { check: 'menuitemcheckbox', radio: 'menuitemradio' }[it.type] || 'menuitem' });
      b.append(h('span', { class: 'xc-l' }, it.label));
      const k = (platform === 'win' && it.win_key) || it.key;
      if (k || it.hint) b.append(h('span', { class: 'xc-k', 'aria-hidden': 'true' }, k ? formatKey(k, platform) : it.hint));
      if (it.type) b.setAttribute('aria-checked', String(!!s.checked));
      if (s.disabled) b.setAttribute('aria-disabled', 'true');
      if (it.items) { b.setAttribute('aria-haspopup', 'menu'); b.setAttribute('aria-expanded', 'false'); }
      b._it = it;
      m.append(b);
      afterSep = false; lastSep = null;
    }
    lastSep?.remove();
    m.addEventListener('keydown', onKey);
    m.addEventListener('pointerover', onOver);
    m.addEventListener('click', e => { const b = e.target.closest('.xc-i'); if (b) activate(b, e.detail === 0); });
    m.addEventListener('contextmenu', e => e.preventDefault());
    return m;
  }

  function place(m, px, py, anchor) {
    m.style.maxHeight = innerHeight - 8 + 'px';
    document.body.append(m);
    const w = m.offsetWidth, ht = m.offsetHeight;
    if (anchor) {
      px = anchor.right - 2; py = anchor.top - 5;
      if (px + w > innerWidth - 4) px = anchor.left - w + 2;
    } else {
      if (px + w > innerWidth - 4) px -= w;
      if (py + ht > innerHeight - 4) py -= ht;
    }
    m.style.left = Math.max(4, Math.min(px, innerWidth - w - 4)) + 'px';
    m.style.top = Math.max(4, Math.min(py, innerHeight - ht - 4)) + 'px';
  }

  const itemsOf = m => [...m.querySelectorAll('.xc-i')];
  const levelOf = el => stack.findIndex(m => m.contains(el));

  function trim(level) {
    while (stack.length > level + 1) {
      const m = stack.pop();
      m._trigger.setAttribute('aria-expanded', 'false');
      m.remove();
    }
  }

  function openSub(b, focus) {
    const lv = levelOf(b);
    if (b.getAttribute('aria-expanded') === 'true') { trim(lv + 1); if (focus) itemsOf(stack[lv + 1])[0]?.focus(); return; }
    trim(lv);
    const m = build(b._it.items, b._it.label);
    m._trigger = b;
    b.setAttribute('aria-expanded', 'true');
    stack.push(m);
    place(m, 0, 0, b.getBoundingClientRect());
    if (focus) itemsOf(m)[0]?.focus();
  }

  function activate(b, keyboard) {
    if (b.getAttribute('aria-disabled') === 'true') return;
    if (b._it.items) return openSub(b, keyboard);
    close();
    run(b._it.id, b._it);
  }

  function onOver(e) {
    const b = e.target.closest('.xc-i');
    if (e.pointerType !== 'mouse' || !b) return;
    b.focus();
    if (b._it.items) openSub(b, false);
    else trim(levelOf(b));
  }

  function onKey(e) {
    const m = e.currentTarget, lv = stack.indexOf(m), list = itemsOf(m), i = list.indexOf(document.activeElement), k = e.key;
    if (k === 'ArrowDown') list[(i + 1) % list.length]?.focus();
    else if (k === 'ArrowUp') list.at(i < 0 ? -1 : i - 1)?.focus();
    else if (k === 'Home') list[0]?.focus();
    else if (k === 'End') list.at(-1)?.focus();
    else if (k === 'ArrowRight' && list[i]?._it.items) openSub(list[i], true);
    else if ((k === 'ArrowLeft' || k === 'Escape') && lv > 0) { const t = m._trigger; trim(lv - 1); t.focus(); }
    else if (k === 'Escape' || k === 'Tab') close();
    else if ((k === 'Enter' || k === ' ') && list[i]) activate(list[i], true);
    else if (k.length === 1 && /\S/.test(k) && !e.ctrlKey && !e.metaKey && !e.altKey) {
      list.slice(i + 1).concat(list.slice(0, i + 1)).find(b => b.textContent.toLowerCase().startsWith(k.toLowerCase()))?.focus();
    } else return;
    e.preventDefault();
    e.stopPropagation();
  }

  const outside = e => { if (levelOf(e.target) < 0) close(false); };
  const scroll = e => { if (!(e.target instanceof Node) || levelOf(e.target) < 0) close(false); };
  const blur = () => close(false);

  function close(restore = true) {
    if (current !== api) return;
    current = null;
    stack.splice(0).forEach(m => m.remove());
    document.removeEventListener('pointerdown', outside, true);
    document.removeEventListener('scroll', scroll, true);
    removeEventListener('blur', blur);
    removeEventListener('resize', blur);
    if (restore && back?.isConnected) back.focus?.();
  }

  const root = build(items, label);
  root._trigger = null;
  stack.push(root);
  place(root, x, y);
  const api = { close, el: root };
  current = api;
  document.addEventListener('pointerdown', outside, true);
  document.addEventListener('scroll', scroll, true);
  addEventListener('blur', blur);
  addEventListener('resize', blur);
  (keyboard ? itemsOf(root)[0] || root : root).focus();
  return api;
}

export function bindContextMenu(el, getItems, opts = {}) {
  let timer = 0, start = null, until = 0;
  const show = (e, x, y, keyboard) => {
    const items = getItems(e);
    if (!items?.length) return false;
    contextMenu(x, y, items, { ...opts, keyboard });
    return true;
  };
  const cancel = () => { clearTimeout(timer); timer = 0; start = null; };
  const onCtx = e => {
    if (Date.now() < until) return e.preventDefault();
    const kb = e.pointerType === '' || (!e.clientX && !e.clientY);
    const r = e.target.getBoundingClientRect();
    if (show(e, kb ? r.left + 8 : e.clientX, kb ? r.top + Math.min(r.height, 24) : e.clientY, kb)) e.preventDefault();
  };
  const onDown = e => {
    if (e.pointerType === 'mouse' || !e.isPrimary) return;
    cancel();
    start = [e.clientX, e.clientY];
    timer = setTimeout(() => { const [x, y] = start; cancel(); if (show(e, x, y, false)) { until = Date.now() + 800; navigator.vibrate?.(10); } }, 500);
  };
  const onMove = e => { if (start && Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 10) cancel(); };
  const onClick = e => { if (Date.now() < until) { e.preventDefault(); e.stopPropagation(); } };
  const ev = [['contextmenu', onCtx], ['pointerdown', onDown], ['pointermove', onMove], ['pointerup', cancel], ['pointercancel', cancel], ['click', onClick, true]];
  ev.forEach(([n, f, c]) => el.addEventListener(n, f, c));
  el.style.webkitTouchCallout = 'none';
  return () => { cancel(); ev.forEach(([n, f, c]) => el.removeEventListener(n, f, c)); };
}
