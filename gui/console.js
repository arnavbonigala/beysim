const HIST = 'beysim.console.history';
const lsGet = k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { } };

export const EXAMPLES = [
  ['List beys', 'beys()'],
  ['Inspect a bey', 'b = bey(beys()[0])\nb, b.summary()'],
  ['Mass properties', "bey(beys()[0]).props()['total']"],
  ['Edit a part and save', "b = bey(beys()[0])\nname = next(iter(b.parts))\nb.parts[name]['material'] = 'tungsten'\nb.save()\nshow(b)"],
  ['Quick stamina test', "r = run('stamina', beys()[0], n=2, time=20, quality='fast')\n[(x['name'], x['avg_time']) for x in r['rows']]"],
  ['Battle two beys', "r = run('battle', *beys()[:2], n=4, time=30, quality='fast')\n[(x['name'], x['win_rate']) for x in r['summary']['beys']]"],
  ['Spin time across launch rpm', "bid = beys()[0]\n[(int(v), run('stamina', beys=[dict(id=bid, rpm=float(v))], n=1, time=20, quality='fast')['rows'][0]['avg_time']) for v in np.linspace(5000, 9000, 3)]"],
  ['Open a bey in the app', 'show(beys()[0])'],
];

export function renderConsole(el, ctx) {
  if (el.querySelector('.cs')) return;
  const { call, esc } = ctx, sid = 'gui-' + Math.random().toString(36).slice(2, 8);
  let hist = lsGet(HIST) || [], hi = hist.length, draft = '', busy = false, escaped = false;

  el.innerHTML = `<div class="cs">
    <aside class="cs-side" aria-label="Scripts and examples">
      <div class="cs-side-head"><h3 id="cs-sh">Scripts</h3><button type="button" class="btn" data-cs="refresh" aria-label="Refresh scripts">↻</button></div>
      <ul class="cs-list" aria-labelledby="cs-sh" id="cs-scripts"><li class="muted">Loading…</li></ul>
      <h3 id="cs-eh">Examples</h3>
      <ul class="cs-list" aria-labelledby="cs-eh">${EXAMPLES.map(([t], i) => `<li><button type="button" class="cs-item" data-ex="${i}">${esc(t)}</button></li>`).join('')}</ul>
    </aside>
    <div class="cs-main">
      <div class="cs-bar">
        <label class="sr" for="cs-name">Script name</label><input id="cs-name" type="text" placeholder="script name" autocomplete="off" spellcheck="false">
        <button type="button" class="btn" data-cs="save">Save</button>
        <span class="cs-sp"></span>
        <button type="button" class="btn" data-cs="clear">Clear</button>
        <button type="button" class="btn" data-cs="reset" title="Forget every variable in this console">Reset</button>
      </div>
      <div class="cs-out" id="cs-out" role="log" aria-label="Console output" tabindex="0"><div class="cs-msg muted">Python with <code>api</code>, <code>engine</code>, <code>np</code>, <code>bey(id)</code>, <code>beys()</code>, <code>run(kind, *beys, **params)</code> and <code>show(id)</code> ready to use.</div></div>
      <div class="cs-in"><span class="cs-prompt" aria-hidden="true">&gt;&gt;&gt;</span><textarea id="cs-input" rows="1" spellcheck="false" autocomplete="off" aria-label="Python input" aria-describedby="cs-hint"></textarea>
        <button type="button" class="btn primary" data-cs="run">Run</button><span class="tip" aria-hidden="true" data-tip="Enter runs, Shift+Enter adds a line, Tab completes, ↑ and ↓ walk history, Esc then Tab leaves the input." style="align-self:center"></span></div>
      <p class="sr" id="cs-hint">Enter runs, Shift+Enter adds a line, Tab completes, ↑ and ↓ walk history, Esc then Tab leaves the input.</p>
    </div></div>`;
  const out = el.querySelector('#cs-out'), inp = el.querySelector('#cs-input'), nameEl = el.querySelector('#cs-name'), runBtn = el.querySelector('[data-cs="run"]');

  const grow = () => { inp.style.height = 'auto'; inp.style.height = Math.min(inp.scrollHeight, 260) + 'px'; };
  function print(text, cls = '') {
    const p = document.createElement('pre');
    p.className = 'cs-line ' + cls;
    p.textContent = text;
    out.append(p);
    out.scrollTop = out.scrollHeight;
    return p;
  }
  const echo = code => print(code.split('\n').map((l, i) => (i ? '... ' : '>>> ') + l).join('\n'), 'cs-echo');

  function show(r) {
    for (const o of r.output || []) print(o.text.replace(/\n$/, ''), o.stream === 'err' ? 'cs-err' : 'cs-stdout');
    if (r.result != null) print(r.result, 'cs-res');
    if (r.error) print(r.error.replace(/\n$/, ''), 'cs-err cs-tb');
    if (r.truncated) print('Output was cut off at the size limit.', 'cs-note');
    for (const ev of r.events || []) if (ev.type === 'show') { ctx.selectBey?.(ev.bey); print(`Opened ${ev.bey} in the app.`, 'cs-note'); }
  }

  async function exec(code, label) {
    if (busy) return;
    busy = true; runBtn.disabled = true; runBtn.textContent = 'Running…'; el.querySelector('.cs').setAttribute('aria-busy', 'true');
    try {
      const r = label ? await call('POST', `scripts/${encodeURIComponent(label)}/run`, { session: sid }) : await call('POST', 'console/exec', { code, session: sid });
      show(r);
      ctx.status?.(r.error ? (r.timed_out ? 'Console command stopped at the time limit' : `Console: ${r.exception || 'error'}`) : `Ran in ${r.seconds} s`);
    } catch (e) { print(e.message, 'cs-err'); ctx.status?.(`Console: ${e.message}`); }
    finally { busy = false; runBtn.disabled = false; runBtn.textContent = 'Run'; el.querySelector('.cs').removeAttribute('aria-busy'); }
  }

  async function submit() {
    const code = inp.value.replace(/\s+$/, '');
    if (!code.trim() || busy) return;
    if (hist.at(-1) !== code) { hist.push(code); hist = hist.slice(-200); lsSet(HIST, hist); }
    hi = hist.length; draft = '';
    echo(code); inp.value = ''; grow();
    await exec(code);
    inp.focus();
  }

  function insert(text, from = inp.selectionStart, to = inp.selectionEnd) {
    inp.setRangeText(text, from, to, 'end'); grow();
  }

  async function complete() {
    const before = inp.value.slice(0, inp.selectionStart), tok = before.match(/[\w.]+$/)?.[0];
    if (!tok) { insert('    '); return; }
    try {
      const { matches } = await call('POST', 'console/complete', { text: tok, session: sid });
      if (!matches.length) { ctx.status?.('No completions'); return; }
      let pre = matches[0];
      for (const m of matches) while (!m.startsWith(pre)) pre = pre.slice(0, -1);
      if (pre.length > tok.length) insert(pre, inp.selectionStart - tok.length, inp.selectionStart);
      if (matches.length > 1) print(matches.join('   '), 'cs-note');
    } catch (e) { ctx.status?.(e.message); }
  }

  inp.addEventListener('input', grow);
  inp.addEventListener('keydown', e => {
    const v = inp.value, s = inp.selectionStart;
    if (e.key === 'Escape') { escaped = true; return; }
    if (e.key === 'Tab' && !e.shiftKey && !escaped && v.trim()) { e.preventDefault(); complete(); return; }
    escaped = false;
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      const lines = v.split('\n'), last = lines.at(-1), atEnd = s === v.length;
      const block = atEnd && (/:\s*$/.test(last) || (lines.length > 1 && last.trim() && /^\s/.test(last)));
      e.preventDefault();
      if (block) { insert('\n' + (last.match(/^\s*/)[0] + (/:\s*$/.test(last) ? '    ' : ''))); return; }
      submit();
      return;
    }
    if (e.key === 'ArrowUp' && !v.slice(0, s).includes('\n') && hi > 0) {
      e.preventDefault(); if (hi === hist.length) draft = v; inp.value = hist[--hi]; grow(); inp.setSelectionRange(inp.value.length, inp.value.length);
    } else if (e.key === 'ArrowDown' && !v.slice(s).includes('\n') && hi < hist.length) {
      e.preventDefault(); inp.value = ++hi === hist.length ? draft : hist[hi]; grow();
    }
  });

  async function loadScripts() {
    const ul = el.querySelector('#cs-scripts');
    try {
      const list = await call('GET', 'scripts');
      ul.innerHTML = list.length ? list.map(s => `<li class="cs-script"><button type="button" class="cs-item" data-open="${esc(s.name)}" title="Open ${esc(s.name)}.py in the input">${esc(s.name)}.py</button>
        <button type="button" class="btn icon" data-run="${esc(s.name)}" aria-label="Run ${esc(s.name)}.py">▶</button><button type="button" class="btn icon" data-del="${esc(s.name)}" aria-label="Delete ${esc(s.name)}.py">×</button></li>`).join('')
        : '<li class="muted cs-empty">No scripts yet. Write code below, name it, and choose Save script.</li>';
    } catch (e) { ul.innerHTML = `<li class="cs-err">${esc(e.message)}</li>`; }
  }

  el.addEventListener('click', async e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.ex) { inp.value = EXAMPLES[+b.dataset.ex][1]; grow(); inp.focus(); return; }
    if (b.dataset.open) {
      try { const s = await call('GET', `scripts/${encodeURIComponent(b.dataset.open)}`); inp.value = s.code; nameEl.value = s.name; grow(); inp.focus(); }
      catch (err) { print(err.message, 'cs-err'); }
      return;
    }
    if (b.dataset.run) { print(`>>> run ${b.dataset.run}.py`, 'cs-echo'); return exec(null, b.dataset.run); }
    if (b.dataset.del) {
      if (!confirm(`Delete ${b.dataset.del}.py?`)) return;
      try { await call('DELETE', `scripts/${encodeURIComponent(b.dataset.del)}`); ctx.status?.(`Deleted ${b.dataset.del}.py`); loadScripts(); } catch (err) { print(err.message, 'cs-err'); }
      return;
    }
    const a = b.dataset.cs;
    if (a === 'run') submit();
    if (a === 'refresh') loadScripts();
    if (a === 'clear') { out.replaceChildren(); inp.focus(); }
    if (a === 'reset') { await call('POST', 'console/reset', { session: sid }).catch(() => {}); print('Session reset. Every variable is gone.', 'cs-note'); }
    if (a === 'save') {
      const name = nameEl.value.trim().replace(/\.py$/, '');
      if (!name) { nameEl.focus(); ctx.status?.('Name the script first'); return; }
      if (!inp.value.trim()) { ctx.status?.('Write some code to save first'); inp.focus(); return; }
      try { await call('PUT', `scripts/${encodeURIComponent(name)}`, { code: inp.value }); ctx.status?.(`Saved ${name}.py`); loadScripts(); }
      catch (err) { ctx.status?.(err.message); nameEl.setAttribute('aria-invalid', 'true'); }
    }
  });
  nameEl.addEventListener('input', () => nameEl.removeAttribute('aria-invalid'));
  nameEl.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); el.querySelector('[data-cs="save"]').click(); } });

  loadScripts();
}
