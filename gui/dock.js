const MIN = 120;
const DOTS = '<svg viewBox="0 0 16 16" aria-hidden="true" fill="currentColor"><circle cx="3.5" cy="8" r="1.4"/><circle cx="8" cy="8" r="1.4"/><circle cx="12.5" cy="8" r="1.4"/></svg>';
const XICON = '<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 2l6 6M8 2L2 8" stroke="currentColor" stroke-width="1.4" fill="none"/></svg>';
const CHEV = '<svg class="dock-chev" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="1.6" fill="none"/></svg>';
let seq = 0;

const h = (tag, cls, attrs = {}) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  return e;
};

export function createDock(root, opts) {
  const defs = opts.panels, ids = Object.keys(defs), P = `dock${++seq}-`, key = opts.storageKey;
  const has = id => typeof id === 'string' && Object.hasOwn(defs, id);
  const closable = id => defs[id].closable !== false;
  const title = id => defs[id].title ?? id;

  const norm = (n, seen) => {
    if (!n || typeof n !== 'object') return null;
    if (n.type === 'tabs') {
      const panels = (Array.isArray(n.panels) ? n.panels : []).filter(id => has(id) && !seen.has(id) && seen.add(id));
      return panels.length ? { type: 'tabs', panels, active: panels.includes(n.active) ? n.active : panels[0] } : null;
    }
    if ((n.type !== 'row' && n.type !== 'col') || !Array.isArray(n.children)) return null;
    const children = [], sizes = [];
    n.children.forEach((c, i) => {
      const k = norm(c, seen), v = Array.isArray(n.sizes) ? +n.sizes[i] : NaN;
      if (!k) return;
      const s = v > 0 && v < 1e6 ? v : 1 / n.children.length;
      if (k.type === n.type) k.children.forEach((g, j) => { children.push(g); sizes.push(s * k.sizes[j]); });
      else { children.push(k); sizes.push(s); }
    });
    if (children.length < 2) return children[0] || null;
    const t = sizes.reduce((a, b) => a + b, 0);
    return { type: n.type, sizes: sizes.map(s => s / t), children };
  };
  const N = t => norm(t, new Set());
  const init = JSON.stringify(N(opts.layout) || { type: 'tabs', panels: ids, active: ids[0] });

  let tree, closed = {}, maximized = null, drag = null, shown = null, menuFor = null;
  let groupUI = new Map(), nodeOf = new WeakMap(), sashOf = new WeakMap();
  const collapsed = new Set(), mq = matchMedia('(max-width: 759px)');
  const wrap = Object.fromEntries(ids.map(id => {
    const w = h('div', 'dock-panel', { id: `${P}p-${id}`, 'data-panel': id });
    w.append(defs[id].el);
    return [id, w];
  }));
  const preview = h('div', 'dock-drop'), menu = h('div', 'dock-menu', { role: 'menu' });
  menu.hidden = true;
  root.classList.add('dock');

  const path = (test, n = tree, p = []) => {
    p = [...p, n];
    if (test(n)) return p;
    for (const c of n.children || []) { const r = path(test, c, p); if (r) return r; }
    return null;
  };
  const find = id => path(n => n.type === 'tabs' && n.panels.includes(id));
  const isOpen = id => !!find(id);
  const openCount = () => ids.filter(isOpen).length;
  const groups = (n = tree, a = 1, out = []) => {
    if (n.type === 'tabs') out.push([n, a]); else n.children.forEach((c, i) => groups(c, a * n.sizes[i], out));
    return out;
  };
  const largest = () => groups().sort((x, y) => y[1] - x[1])[0][0];
  const firstPanel = n => n.type === 'tabs' ? n.active : firstPanel(n.children[0]);
  const replace = (p, x) => { const par = p.at(-2); if (par) par.children[par.children.indexOf(p.at(-1))] = x; else tree = x; };
  const tabsOf = id => ({ type: 'tabs', panels: [id], active: id });

  const remove = id => {
    const g = find(id).at(-1), i = g.panels.indexOf(id);
    g.panels.splice(i, 1);
    if (g.active === id) g.active = g.panels[Math.max(0, i - 1)];
  };
  const split = (g, side, id) => {
    const type = side === 'left' || side === 'right' ? 'row' : 'col', after = +(side === 'right' || side === 'bottom');
    const p = path(n => n === g), par = p.at(-2), ng = tabsOf(id);
    if (par?.type === type) {
      const i = par.children.indexOf(g), s = par.sizes[i] / 2;
      par.sizes[i] = s;
      par.children.splice(i + after, 0, ng);
      par.sizes.splice(i + after, 0, s);
    } else replace(p, { type, sizes: [0.5, 0.5], children: after ? [g, ng] : [ng, g] });
  };
  const insertBeside = (p, type, after, size, id) => {
    const ng = tabsOf(id);
    for (let k = p.length - 1; k > 0; k--) {
      const par = p[k - 1];
      if (par.type !== type) continue;
      const i = par.children.indexOf(p[k]) + after;
      par.sizes = par.sizes.map(s => s * (1 - size));
      par.children.splice(i, 0, ng);
      par.sizes.splice(i, 0, size);
      return;
    }
    replace(p, { type, sizes: after ? [1 - size, size] : [size, 1 - size], children: after ? [p.at(-1), ng] : [ng, p.at(-1)] });
  };

  const load = (layout, cl, append) => {
    let t = null;
    try { t = N(layout); } catch { t = null; }
    if (!t) { t = N(JSON.parse(init)); cl = {}; append = false; }
    tree = t; closed = {};
    cl = cl && typeof cl === 'object' ? cl : {};
    for (const id of ids) {
      if (isOpen(id)) continue;
      if (append && !Object.hasOwn(cl, id)) largest().panels.push(id);
      else closed[id] = cl[id] && typeof cl[id] === 'object' ? cl[id] : {};
    }
  };

  const getLayout = () => JSON.parse(JSON.stringify(tree));
  const save = () => {
    if (key) try { localStorage.setItem(key, JSON.stringify({ layout: tree, closed })); } catch {}
    opts.onChange?.(getLayout());
  };
  const commit = f => { render(f); save(); };

  const notify = () => {
    const vis = new Set(ids.filter(id => wrap[id].isConnected && !wrap[id].hidden));
    if (shown) for (const id of vis) if (!shown.has(id)) opts.onActivate?.(id);
    shown = vis;
  };

  const paint = g => {
    const ui = groupUI.get(g);
    if (!ui) return;
    for (const t of ui.strip.children) {
      const on = t.dataset.tab === g.active;
      t.setAttribute('aria-selected', on);
      t.tabIndex = on ? 0 : -1;
    }
    for (const id of g.panels) wrap[id].hidden = id !== g.active;
    ui.slot.replaceChildren(...(defs[g.active].header ? [defs[g.active].header] : []));
    ui.btn.setAttribute('aria-label', `${title(g.active)} panel options`);
  };
  const activate = (g, id) => {
    if (g.active === id) return;
    g.active = id; paint(g); notify(); save();
  };

  const setAria = (n, sashes) => {
    let acc = 0;
    sashes.forEach((s, i) => { acc += n.sizes[i]; s.setAttribute('aria-valuenow', Math.round(acc * 100)); });
  };
  const setSizes = ({ n, cells, sashes }, s) => {
    n.sizes = s;
    cells.forEach((c, k) => { c.style.flexGrow = s[k] * 100; });
    setAria(n, sashes);
  };
  const measure = ({ n, cells }) => cells.map(c => { const r = c.getBoundingClientRect(); return n.type === 'row' ? r.width : r.height; });
  const resized = (px, i, d) => {
    const pair = px[i] + px[i + 1], lo = Math.min(MIN, pair / 2), a = Math.max(lo, Math.min(pair - lo, px[i] + d));
    const out = px.slice();
    out[i] = a; out[i + 1] = pair - a;
    const t = out.reduce((x, y) => x + y, 0);
    return out.map(v => v / t);
  };

  const buildGroup = g => {
    const el = h('div', 'dock-group'), head = h('div', 'dock-head'), body = h('div', 'dock-body');
    const strip = h('div', 'dock-tabs', { role: 'tablist', 'aria-label': 'Panel tabs' }), slot = h('div', 'dock-slot');
    const btn = h('button', 'dock-menubtn', { type: 'button', 'aria-haspopup': 'menu', 'aria-expanded': 'false' });
    btn.innerHTML = DOTS;
    for (const id of g.panels) {
      const d = defs[id], t = h('div', 'dock-tab', { role: 'tab', id: `${P}t-${id}`, 'data-tab': id, 'aria-controls': `${P}p-${id}` });
      if (d.icon) t.append(Object.assign(h('span', 'dock-ico', { 'aria-hidden': 'true' }), { innerHTML: d.icon }));
      t.append(Object.assign(h('span', 'dock-title'), { textContent: title(id) }));
      if (closable(id)) t.append(Object.assign(h('span', 'dock-x', { 'aria-hidden': 'true', title: 'Close' }), { innerHTML: XICON }));
      strip.append(t);
      wrap[id].setAttribute('role', 'tabpanel');
      wrap[id].setAttribute('aria-labelledby', t.id);
      body.append(wrap[id]);
    }
    head.append(strip, slot, btn);
    el.append(head, body);
    nodeOf.set(el, g);
    groupUI.set(g, { strip, slot, btn });
    paint(g);
    return el;
  };
  const build = n => {
    if (n.type === 'tabs') return buildGroup(n);
    const el = h('div', `dock-split dock-${n.type}`), cells = n.children.map(build), sashes = [], info = { n, cells, sashes };
    cells.forEach((c, i) => {
      c.style.flex = `${n.sizes[i] * 100} 1 0px`;
      if (i) {
        const s = h('div', 'dock-sash', { role: 'separator', tabindex: 0, 'aria-orientation': n.type === 'row' ? 'vertical' : 'horizontal', 'aria-label': 'Resize panels', 'aria-valuemin': 0, 'aria-valuemax': 100 });
        sashes.push(s);
        sashOf.set(s, { ...info, i: i - 1 });
        el.append(s);
      }
      el.append(c);
    });
    setAria(n, sashes);
    return el;
  };
  const buildStack = () => {
    const list = h('div', 'dock-stacklist');
    for (const [g] of groups()) for (const id of g.panels) {
      const d = defs[id], open = !collapsed.has(id), sec = h('section', 'dock-sec'), hd = h('div', 'dock-sechead');
      const b = h('button', 'dock-secbtn', { type: 'button', id: `${P}t-${id}`, 'data-tab': id, 'aria-expanded': open, 'aria-controls': `${P}p-${id}` });
      b.innerHTML = CHEV + (d.icon ? `<span class="dock-ico" aria-hidden="true">${d.icon}</span>` : '');
      b.append(Object.assign(h('span', 'dock-title'), { textContent: title(id) }));
      hd.append(b);
      if (d.header) hd.append(d.header);
      wrap[id].setAttribute('role', 'region');
      wrap[id].setAttribute('aria-labelledby', b.id);
      wrap[id].hidden = !open;
      sec.append(hd, wrap[id]);
      list.append(sec);
    }
    return list;
  };

  const render = focusId => {
    const a = document.activeElement, fid = focusId ?? (root.contains(a) ? a.closest('[data-tab]')?.dataset.tab : null);
    const scroll = ids.map(id => wrap[id].scrollTop);
    closeMenu();
    groupUI = new Map();
    const stack = mq.matches;
    root.classList.toggle('dock-stack', stack);
    root.classList.toggle('dock-maxed', !!maximized && !stack);
    root.replaceChildren(stack ? buildStack() : build(maximized ? tabsOf(maximized) : tree), preview, menu);
    ids.forEach((id, i) => { if (scroll[i]) wrap[id].scrollTop = scroll[i]; });
    for (const { strip } of groupUI.values()) {
      const t = strip.querySelector('[aria-selected="true"]');
      if (t) strip.scrollLeft = Math.min(t.offsetLeft, Math.max(strip.scrollLeft, t.offsetLeft + t.offsetWidth - strip.clientWidth));
    }
    if (fid) document.getElementById(`${P}t-${fid}`)?.focus();
    notify();
  };

  const close = id => {
    const p = has(id) && find(id);
    if (!p || openCount() < 2) return;
    const g = p.at(-1), par = p.at(-2);
    if (g.panels.length > 1) closed[id] = { with: g.panels.filter(x => x !== id), index: g.panels.indexOf(id) };
    else if (par) {
      const i = par.children.indexOf(g), j = i ? i - 1 : 1;
      closed[id] = { near: firstPanel(par.children[j]), type: par.type, after: j < i, size: par.sizes[i] };
    } else closed[id] = {};
    remove(id);
    tree = N(tree);
    if (maximized === id) maximized = null;
    commit();
  };
  const show = id => {
    if (!has(id)) return;
    if (maximized && maximized !== id) maximized = null;
    const p = find(id);
    if (p) p.at(-1).active = id;
    else {
      const c = closed[id] || {};
      delete closed[id];
      const g = Array.isArray(c.with) && c.with.map(x => has(x) && find(x)).find(Boolean)?.at(-1);
      if (g) { g.panels.splice(Math.max(0, Math.min(+c.index || 0, g.panels.length)), 0, id); g.active = id; }
      else if (has(c.near) && isOpen(c.near) && (c.type === 'row' || c.type === 'col')) insertBeside(find(c.near), c.type, +!!c.after, c.size > 0 && c.size < 1 ? c.size : 0.25, id);
      else { const L = largest(); L.panels.push(id); L.active = id; }
      tree = N(tree);
    }
    commit();
  };
  const maximize = id => {
    if (id == null || maximized === id) maximized = null;
    else if (has(id)) { if (!isOpen(id)) show(id); maximized = id; }
    else return;
    render();
  };
  const splitOut = (g, id, side) => { remove(id); split(g, side, id); tree = N(tree); commit(id); };

  function closeMenu(refocus) {
    if (menu.hidden) return;
    menu.hidden = true;
    menuFor.btn.setAttribute('aria-expanded', 'false');
    if (refocus) menuFor.btn.focus();
    menuFor = null;
  }
  const openMenu = (g, btn) => {
    closeMenu();
    const id = g.active, multi = g.panels.length > 1 && !maximized;
    const items = [
      [maximized ? 'Restore' : 'Maximize', () => maximize(id), true],
      ['Close panel', () => close(id), closable(id) && openCount() > 1],
      ['Split right', () => splitOut(g, id, 'right'), multi],
      ['Split down', () => splitOut(g, id, 'bottom'), multi],
    ];
    menu.replaceChildren(...items.map(([label, fn, ok]) => {
      const b = h('button', '', { type: 'button', role: 'menuitem', tabindex: -1 });
      b.textContent = label;
      b.disabled = !ok;
      b.onclick = () => {
        closeMenu();
        fn();
        [id, ...g.panels].map(x => document.getElementById(`${P}t-${x}`)).find(Boolean)?.focus();
      };
      return b;
    }));
    const r = btn.getBoundingClientRect(), R = root.getBoundingClientRect();
    menu.style.top = `${r.bottom - R.top + 2}px`;
    menu.style.right = `${R.right - r.right}px`;
    menu.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    menuFor = { btn };
    menu.querySelector('button:not(:disabled)')?.focus();
  };

  const hit = (x, y) => {
    const el = document.elementFromPoint(x, y), gel = el?.closest('.dock-group');
    if (!gel || !root.contains(gel)) return null;
    const g = nodeOf.get(gel), alone = g === drag.src && g.panels.length === 1, strip = el.closest('.dock-tabs');
    if (alone) return null;
    if (strip) {
      const tabs = [...strip.children], sr = strip.getBoundingClientRect();
      const index = tabs.filter(t => { const r = t.getBoundingClientRect(); return r.left + r.width / 2 < x; }).length;
      const X = tabs[index] ? tabs[index].getBoundingClientRect().left : tabs.at(-1).getBoundingClientRect().right;
      return { g, zone: 'tab', index, rect: { left: Math.max(sr.left, Math.min(sr.right - 2, X - 1)), top: sr.top, width: 2, height: sr.height } };
    }
    const r = gel.getBoundingClientRect(), rx = (x - r.left) / r.width, ry = (y - r.top) / r.height;
    const [d, zone] = [[rx, 'left'], [1 - rx, 'right'], [ry, 'top'], [1 - ry, 'bottom']].sort((a, b) => a[0] - b[0])[0];
    if (d >= 0.25) return g === drag.src ? null : { g, zone: 'center', rect: r };
    const w = r.width / 2, ht = r.height / 2;
    const rect = { left: [r.left, r.top, w, r.height], right: [r.left + w, r.top, w, r.height], top: [r.left, r.top, r.width, ht], bottom: [r.left, r.top + ht, r.width, ht] }[zone];
    return { g, zone, rect: { left: rect[0], top: rect[1], width: rect[2], height: rect[3] } };
  };
  const drop = ({ id, src, hit: { g, zone, index } }) => {
    if (zone === 'tab' || zone === 'center') {
      const i = src.panels.indexOf(id);
      remove(id);
      g.panels.splice(zone === 'center' ? g.panels.length : index - (g === src && i < index ? 1 : 0), 0, id);
      g.active = id;
    } else { remove(id); split(g, zone, id); }
    tree = N(tree);
    commit(id);
  };
  const endDrag = () => {
    drag?.ghost?.remove();
    drag = null;
    preview.style.display = 'none';
    root.classList.remove('dock-dragging');
  };

  const startSash = (e, s) => {
    e.preventDefault();
    const info = sashOf.get(s), horiz = info.n.type === 'row', at = ev => horiz ? ev.clientX : ev.clientY, px = measure(info), p0 = at(e);
    s.setPointerCapture(e.pointerId);
    s.classList.add('on');
    const move = ev => setSizes(info, resized(px, info.i, at(ev) - p0));
    const up = () => {
      s.removeEventListener('pointermove', move);
      s.removeEventListener('pointerup', up);
      s.removeEventListener('pointercancel', up);
      s.classList.remove('on');
      save();
    };
    s.addEventListener('pointermove', move);
    s.addEventListener('pointerup', up);
    s.addEventListener('pointercancel', up);
  };

  root.addEventListener('pointerdown', e => {
    const sash = e.target.closest('.dock-sash');
    if (sash && e.button === 0) return startSash(e, sash);
    const tab = e.target.closest('.dock-tab');
    if (!tab || e.button !== 0 || e.target.closest('.dock-x')) return;
    const g = nodeOf.get(tab.closest('.dock-group'));
    activate(g, tab.dataset.tab);
    if (!maximized) drag = { id: tab.dataset.tab, src: g, x: e.clientX, y: e.clientY, on: false };
  });
  addEventListener('pointermove', e => {
    if (!drag) return;
    if (!drag.on) {
      if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;
      drag.on = true;
      drag.ghost = h('div', 'dock-ghost');
      drag.ghost.textContent = title(drag.id);
      root.append(drag.ghost);
      root.classList.add('dock-dragging');
    }
    drag.ghost.style.transform = `translate(${e.clientX + 12}px, ${e.clientY + 10}px)`;
    drag.hit = hit(e.clientX, e.clientY);
    const r = drag.hit?.rect, R = root.getBoundingClientRect();
    preview.style.display = r ? 'block' : 'none';
    if (r) Object.assign(preview.style, { left: `${r.left - R.left}px`, top: `${r.top - R.top}px`, width: `${r.width}px`, height: `${r.height}px` });
  });
  addEventListener('pointerup', () => {
    const d = drag;
    endDrag();
    if (d?.on && d.hit) drop(d);
  });
  addEventListener('pointercancel', endDrag);
  root.addEventListener('mousedown', e => { if (e.button === 1 && e.target.closest('.dock-tab')) e.preventDefault(); });
  root.addEventListener('auxclick', e => {
    const t = e.button === 1 && e.target.closest('.dock-tab');
    if (t && closable(t.dataset.tab)) close(t.dataset.tab);
  });
  root.addEventListener('click', e => {
    const x = e.target.closest('.dock-x');
    if (x) return close(x.closest('.dock-tab').dataset.tab);
    const mb = e.target.closest('.dock-menubtn');
    if (mb) return menuFor?.btn === mb ? closeMenu() : openMenu(nodeOf.get(mb.closest('.dock-group')), mb);
    const sb = e.target.closest('.dock-secbtn');
    if (!sb) return;
    const id = sb.dataset.tab, open = collapsed.has(id);
    if (open) collapsed.delete(id); else collapsed.add(id);
    sb.setAttribute('aria-expanded', open);
    wrap[id].hidden = !open;
    notify();
  });
  root.addEventListener('dblclick', e => {
    const s = e.target.closest('.dock-sash');
    if (!s) return;
    const info = sashOf.get(s);
    setSizes(info, info.cells.map(() => 1 / info.cells.length));
    save();
  });
  root.addEventListener('wheel', e => {
    const strip = e.target.closest('.dock-tabs');
    if (!strip || strip.scrollWidth <= strip.clientWidth || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
    strip.scrollLeft += e.deltaY;
    e.preventDefault();
  }, { passive: false });
  root.addEventListener('keydown', e => {
    if (menu.contains(e.target)) {
      const items = [...menu.querySelectorAll('button:not(:disabled)')], i = items.indexOf(e.target);
      const j = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: items.length - 1 }[e.key];
      if (j != null) items[(j + items.length) % items.length].focus();
      else if (e.key === 'Escape') closeMenu(true);
      else if (e.key === 'Tab') return closeMenu();
      else return;
      return e.preventDefault();
    }
    const sash = e.target.closest('.dock-sash');
    if (sash) {
      const step = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const info = sashOf.get(sash);
      setSizes(info, resized(measure(info), info.i, step * (e.shiftKey ? 50 : 10)));
      return save();
    }
    const tab = e.target.closest('.dock-tab');
    if (!tab) return;
    const tabs = [...tab.parentNode.children], i = tabs.indexOf(tab), id = tab.dataset.tab;
    const j = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (j != null) {
      const k = (j + tabs.length) % tabs.length;
      tabs.forEach((t, n) => { t.tabIndex = n === k ? 0 : -1; });
      tabs[k].focus();
    } else if (e.key === 'Enter' || e.key === ' ') activate(nodeOf.get(tab.closest('.dock-group')), id);
    else if (e.key === 'Delete' && closable(id)) close(id);
    else return;
    e.preventDefault();
  });
  document.addEventListener('pointerdown', e => {
    if (!menu.hidden && !menu.contains(e.target) && e.target.closest?.('.dock-menubtn') !== menuFor.btn) closeMenu();
  }, true);
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (drag) endDrag();
    else if (maximized && !e.defaultPrevented) maximize(null);
  });
  mq.addEventListener('change', () => render());

  let saved = null;
  if (key) try { saved = JSON.parse(localStorage.getItem(key)); } catch { saved = null; }
  if (saved?.layout) load(saved.layout, saved.closed, true); else load(JSON.parse(init), {}, false);
  render();

  return {
    setLayout: layout => { maximized = null; load(layout, closed, false); commit(); },
    getLayout,
    reset: () => { maximized = null; collapsed.clear(); load(JSON.parse(init), {}, false); commit(); },
    show,
    close,
    isOpen: id => has(id) && isOpen(id),
    maximize,
    panels: () => [...ids],
  };
}
