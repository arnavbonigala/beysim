import { detectPlatform } from './menubar.js';

let DATA = null;
const load = async () => DATA || (DATA = await fetch('help.json').then(r => { if (!r.ok) throw new Error('help.json missing'); return r.json(); }));

export async function helpTopics() {
  return (await load()).topics.map(({ id, title, parent }) => ({ id, title, parent }));
}

const PANEL_TOPICS = {
  outliner: 'design-outliner', properties: 'design-properties', props: 'design-properties', viewport: 'design-view-tools', library: 'design-parts',
  battle: 'sim-battle', timeline: 'sim-timeline', graphs: 'sim-graphs', hits: 'sim-hits', lab: 'analyze', chart: 'analyze', make: 'make', check: 'make',
  compare: 'analyze-compare', stadium: 'sim-stadium', console: 'console', history: 'history', discover: 'library', agents: 'agents',
  prefs: 'preferences', preferences: 'preferences', palette: 'palette', recovery: 'recovery', features: 'design-cad', calibrate: 'analyze-calibrate',
  wear: 'make-wear', fab: 'make-fea', compete: 'compete', pyconsole: 'console',
};

export function helpFor(panelId) {
  return PANEL_TOPICS[panelId] || 'start';
}

const ESC = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function keyName(k, mac) {
  return k.split('+').map(p => p === 'Mod' ? (mac ? '⌘' : 'Ctrl') : p === 'Alt' && mac ? '⌥' : p === 'Shift' && mac ? '⇧' : p === 'Ctrl' && mac ? '⌃' : p).join(mac ? '' : '+');
}

function inline(s, mac) {
  return s.split('`').map((seg, i) => i % 2 ? `<code>${ESC(seg)}</code>` : ESC(seg)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/!\[([^\]]*)\]\(([\w./-]+)\)/g, '<img src="$2" alt="$1" loading="lazy">')
    .replace(/\{\{(.+?)\}\}/g, (_, k) => `<kbd>${keyName(k, mac)}</kbd>`)
    .replace(/\[([^\]]+)\]\(#([\w-]+)\)/g, '<a href="#$2" data-topic="$2">$1</a>')
    .replace(/\[([^\]]+)\]\((https:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\[([^\]]+)\]\(run:([\w:-]+)\)/g, '<button type="button" class="btn hp-show" data-run="$2">$1</button>')).join('');
}

export function renderMarkdown(md, mac = detectPlatform() === 'mac') {
  const out = [];
  md.split(/^```\w*$/m).forEach((part, i) => {
    if (i % 2) { out.push(`<pre class="code">${ESC(part.replace(/^\n|\n$/g, ''))}</pre>`); return; }
    for (const block of part.split(/\n{2,}/)) {
      const b = block.trim();
      if (!b) continue;
      const h = b.match(/^(#{2,4})\s+(.*)$/);
      if (h) { out.push(`<h${h[1].length + 1}>${inline(h[2], mac)}</h${h[1].length + 1}>`); continue; }
      const lines = b.split('\n');
      if (lines.every(l => /^\s*-\s/.test(l))) { out.push(`<ul>${lines.map(l => `<li>${inline(l.replace(/^\s*-\s/, ''), mac)}</li>`).join('')}</ul>`); continue; }
      if (lines.length > 1 && lines.every(l => /^\s*\|.*\|\s*$/.test(l))) {
        const cells = l => l.trim().slice(1, -1).split('|').map(c => c.trim());
        const sep = /^[\s|:-]+$/.test(lines[1]), head = sep ? cells(lines[0]) : null, body = lines.slice(sep ? 2 : 0).map(cells);
        out.push(`<div class="table-scroll"><table>${head ? `<thead><tr>${head.map(c => `<th scope="col">${inline(c, mac)}</th>`).join('')}</tr></thead>` : ''}<tbody>${body.map(r => `<tr>${r.map(c => `<td>${inline(c, mac)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
        continue;
      }
      if (lines.every(l => /^\s*\d+\.\s/.test(l))) { out.push(`<ol>${lines.map(l => `<li>${inline(l.replace(/^\s*\d+\.\s/, ''), mac)}</li>`).join('')}</ol>`); continue; }
      out.push(`<p>${inline(b.replace(/\n/g, ' '), mac)}</p>`);
    }
  });
  return out.join('');
}

export async function openHelp(ctx, topic) {
  const esc = ctx.esc || ESC, mac = detectPlatform() === 'mac';
  let data;
  try { data = await load(); } catch (e) { ctx.status?.(`Help is unavailable: ${e.message}`); return; }
  const T = Object.fromEntries(data.topics.map(t => [t.id, t]));
  const kids = id => data.topics.filter(t => (t.parent || null) === id);
  const back = [];
  let cur = T[topic] ? topic : 'start';

  ctx.modal(`<div class="hp" id="hp-root">
    <div class="hp-head">
      <button type="button" class="btn icon" data-hp="back" aria-label="Back" disabled>←</button>
      <h2 id="hp-title">Help</h2>
      <input type="search" id="hp-q" placeholder="Search help" aria-label="Search help" autocomplete="off">
      <button type="button" class="btn" data-hp="close">Close</button>
    </div>
    <div class="hp-main">
      <nav class="hp-nav" aria-label="Help topics" id="hp-nav"></nav>
      <article class="hp-art" id="hp-art" tabindex="-1" aria-labelledby="hp-h"></article>
    </div>
    <div class="sr" role="status" id="hp-live"></div>
  </div>`, true);
  const root = document.getElementById('hp-root'), nav = root.querySelector('#hp-nav'), art = root.querySelector('#hp-art'), q = root.querySelector('#hp-q');
  root.closest('dialog')?.setAttribute('aria-labelledby', 'hp-title');

  function tree(parent = null) {
    const list = kids(parent);
    return list.length ? `<ul class="hp-tree">${list.map(t => `<li><button type="button" class="hp-t" data-topic="${esc(t.id)}" ${t.id === cur ? 'aria-current="page"' : ''}>${esc(t.title)}</button>${tree(t.id)}</li>`).join('')}</ul>` : '';
  }

  function search(term) {
    const w = term.toLowerCase().split(/\s+/).filter(Boolean);
    const scored = data.topics.map(t => {
      const title = t.title.toLowerCase(), hay = `${title} ${t.keywords || ''} ${t.body.toLowerCase()}`;
      if (!w.every(x => hay.includes(x))) return null;
      return [t, w.reduce((s, x) => s + (title.includes(x) ? 10 : 0) + ((t.keywords || '').includes(x) ? 4 : 0) + 1, 0)];
    }).filter(Boolean).sort((a, b) => b[1] - a[1]);
    const snip = t => { const plain = t.body.replace(/[`*#{}[\]]|\(#[\w-]+\)|\(run:[\w:-]+\)/g, ''), i = plain.toLowerCase().indexOf(w[0]); return plain.slice(Math.max(0, i - 40), i + 90).replace(/\s+/g, ' ').trim(); };
    nav.innerHTML = scored.length ? `<ul class="hp-results">${scored.map(([t]) => `<li><button type="button" class="hp-t" data-topic="${esc(t.id)}"><b>${esc(t.title)}</b><span class="hp-snip">${esc(snip(t))}</span></button></li>`).join('')}</ul>`
      : `<p class="muted hp-none">No topics match “${esc(term)}”.</p>`;
    root.querySelector('#hp-live').textContent = `${scored.length} topic${scored.length === 1 ? '' : 's'} found`;
  }

  function show(id, push = true, focus = true) {
    if (!T[id]) return;
    if (push && id !== cur) back.push(cur);
    cur = id;
    const t = T[id], chain = [];
    for (let p = t.parent; p && T[p]; p = T[p].parent) chain.unshift(T[p]);
    const sub = kids(id).filter(k => !t.body.includes(`(#${k.id})`));
    art.innerHTML = `${chain.length ? `<nav class="hp-crumbs" aria-label="Breadcrumb">${chain.map(c => `<a href="#${esc(c.id)}" data-topic="${esc(c.id)}">${esc(c.title)}</a>`).join(' › ')}</nav>` : ''}
      <h2 id="hp-h">${esc(t.title)}</h2>
      ${renderMarkdown(t.body, mac)}
      ${sub.length ? `<h3>In this section</h3><ul>${sub.map(k => `<li><a href="#${esc(k.id)}" data-topic="${esc(k.id)}">${esc(k.title)}</a></li>`).join('')}</ul>` : ''}
      ${t.show?.length ? `<div class="hp-showme"><h3>Show me</h3><div class="actions">${t.show.map(s => `<button type="button" class="btn" data-run="${esc(s.run)}">${esc(s.label)}</button>`).join('')}</div></div>` : ''}`;
    root.querySelector('[data-hp="back"]').disabled = !back.length;
    if (!q.value.trim()) nav.innerHTML = tree();
    else nav.querySelectorAll('[data-topic]').forEach(b => b.toggleAttribute('aria-current', b.dataset.topic === id));
    art.scrollTop = 0;
    if (focus) art.focus();
  }

  root.addEventListener('click', e => {
    const a = e.target.closest('[data-topic], [data-run], [data-hp]');
    if (!a) return;
    e.preventDefault();
    if (a.dataset.topic) return show(a.dataset.topic);
    if (a.dataset.run) {
      const d = root.closest('dialog'), go = () => setTimeout(() => ctx.run?.(a.dataset.run));
      if (d?.open) { d.addEventListener('close', go, { once: true }); ctx.closeModal(); } else go();
      return;
    }
    if (a.dataset.hp === 'close') return ctx.closeModal();
    if (a.dataset.hp === 'back' && back.length) show(back.pop(), false);
  });
  root.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target === q) { e.preventDefault(); nav.querySelector('[data-topic]')?.click(); return; }
    if (e.target.closest('.hp-nav') && ['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
      const bs = [...nav.querySelectorAll('.hp-t')], i = bs.indexOf(document.activeElement);
      const j = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: bs.length - 1 }[e.key];
      e.preventDefault(); bs[(j + bs.length) % bs.length]?.focus();
    }
    if (e.altKey && e.key === 'ArrowLeft' && back.length) { e.preventDefault(); show(back.pop(), false); }
  });
  q.addEventListener('input', () => { const v = q.value.trim(); if (v) search(v); else nav.innerHTML = tree(); });

  show(cur, false, false);
  q.focus();
}
