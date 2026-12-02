const POOLS = [['top12', 'Top 12'], ['top24', 'Top 24'], ['top30', 'Top 30'], ['all', 'Whole legal catalog'], ['deck', 'My deck slots only'], ['pick', 'Beys I pick']];
const pct = v => v == null ? 'n/a' : Math.round(v * 100) + '%';

export async function renderCompete(el, ctx) {
  const { call, runJob, status, esc, charts, tip, th, stat, hlp } = ctx;
  const st = el._cp ||= { rulesets: [], rid: 'wbo', rule: null, deck: ['', '', ''], deckB: ['', '', ''], legal: null, legalB: null, meta: null, deckRes: null, match: null, catalog: null,
    pool: 'top12', picks: [], n: 2, budget: 120, time: 20, designs: false, objective: 'expected', err: null, editor: false, editText: '', editMsg: null, sel: null, charts: [] };
  if (!st.catalog) {
    const [rs, cat] = await Promise.all([call('GET', 'rulesets'), call('GET', 'catalog/beys')]);
    st.rulesets = rs; st.catalog = cat;
  }
  if (!st.rule || st.rule.id !== st.rid) st.rule = await call('GET', 'rulesets/' + encodeURIComponent(st.rid));
  const size = () => st.rule.deck_size;
  const fit = d => Array.from({ length: size() }, (_, i) => d[i] || '');
  st.deck = fit(st.deck); st.deckB = fit(st.deckB);
  const names = new Map([...(st.catalog || []).map(b => [b.id, b.name]), ...(ctx.beys || []).map(b => [b.id, b.name || b.id])]);
  const nm = id => names.get(id) || id;

  const opts = () => [...(ctx.beys || []).map(b => `<option value="${esc(b.id)}">${esc(b.name || b.id)} (my design)</option>`),
    ...(st.catalog || []).map(b => `<option value="${esc(b.id)}">${esc(b.name)}</option>`)].join('');

  const badge = (L, i) => {
    if (!L) return '<span class="badge cp-unknown">not checked</span>';
    const b = L.beys[i];
    if (!b) return '';
    return b.ok ? '<span class="badge ok">Legal</span>' : `<span class="badge error">Not legal</span><ul class="cp-why">${b.violations.map(v => `<li>${esc(v.reason)}${v.verified === false ? ' <em>(unverified source)</em>' : ''}</li>`).join('')}</ul>`;
  };

  const dv = (key, L) => L.deck_violations.filter(v => v.rule !== 'deck_size' || st[key].every(Boolean));
  const slots = (key, L, label) => `<fieldset class="cp-slots"><legend>${label}</legend>${st[key].map((v, i) => `<div class="cp-slot">
      <label for="cp-${key}-${i}">Bey ${i + 1}</label>
      <input id="cp-${key}-${i}" list="cp-beys" data-slot="${key}" data-i="${i}" value="${esc(v)}" autocomplete="off" spellcheck="false" placeholder="Search a bey">
      <div class="cp-badge" aria-live="polite">${v ? badge(L, i) : ''}${v && names.has(v) ? `<span class="muted cp-nm">${esc(nm(v))}</span>` : ''}</div></div>`).join('')}
    ${L && dv(key, L).length ? `<ul class="cp-deckerr" role="alert">${dv(key, L).map(v => `<li>${esc(v.reason)}</li>`).join('')}</ul>` : ''}
    ${L && L.ok ? '<p class="cp-okline"><span class="badge ok">Deck legal</span></p>' : ''}</fieldset>`;

  const R = st.rule;
  const summary = `<dl class="cp-sum">
      <dt>Battle</dt><dd>${esc(R.battle)}, deck of ${R.deck_size}</dd>
      <dt>Match</dt><dd>First to ${R.match.to} point${R.match.to > 1 ? 's' : ''}${R.match.sets > 1 ? `, win ${R.match.sets} sets` : ''}</dd>
      <dt>Points</dt><dd>Over ${R.points.over}, Spin ${R.points.spin}, Separation ${R.points.separation}</dd>
      <dt>Duplicates</dt><dd>${{ parts: 'No part twice except Faces', wheels_bottoms: 'No repeated wheels or bottoms', none: 'Allowed' }[R.duplicates]}</dd>
      <dt>Stadium</dt><dd>${esc(typeof R.stadium === 'string' ? R.stadium : 'custom')}</dd>
      <dt>Source</dt><dd>${esc(R.source)}${R.as_of ? `, as of ${esc(R.as_of)}` : ''} ${R.verified ? '<span class="badge ok">Verified</span>' : '<span class="badge warn">Unverified</span>'}</dd>
    </dl>
    <details class="cp-bans"><summary>${R.banned_parts.length + R.banned_combos.length + R.banned_beys.length} bans</summary><ul>
      ${R.banned_parts.map(b => `<li><b>${esc(b.name)}</b> <span class="muted">${esc(b.kind)}</span>${b.verified === false ? ' <span class="badge warn">Unverified</span>' : ''}<br><span class="muted">${esc(b.reason || '')}</span></li>`).join('')}
      ${R.banned_combos.map(c => `<li><b>${esc(c.parts.map(p => p.name).join(' + '))}</b> <span class="muted">combination</span><br><span class="muted">${esc(c.reason || '')}</span></li>`).join('')}
    </ul></details>
    ${R.notes?.length ? `<details class="cp-bans"><summary>Rule notes</summary><ul>${R.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></details>` : ''}`;

  const editor = st.editor ? `<div class="cp-editor">
      <label for="cp-json">Custom ruleset JSON${tip('Fields: id, label, points, match, battle, deck_size, duplicates, banned_parts, banned_beys, banned_combos, allowed_series, allowed_systems, releases, allow_custom, class, stadium, launcher, time, notes')}</label>
      <textarea id="cp-json" rows="14" spellcheck="false" aria-describedby="cp-json-msg">${esc(st.editText)}</textarea>
      <p id="cp-json-msg" class="${st.editMsg?.ok ? 'cp-ok' : 'cp-err'}" role="status">${esc(st.editMsg?.text || '')}</p>
      <div class="cp-row"><button type="button" class="btn" data-act="validate">Validate</button><button type="button" class="btn primary" data-act="save-rules">Save ruleset</button><button type="button" class="btn" data-act="close-editor">Close</button></div></div>` : '';

  const M = st.meta;
  const ratings = M ? `<div class="table-scroll cp-rat"><table class="cp-table sortable" aria-label="Ratings"><thead><tr>${th('#')}${th('Bey', '', false)}${th('Elo', 'Rating from the round robin')}${th('Low', '95% interval, lower')}${th('High', '95% interval, upper')}${th('Win %', 'Overall win rate in the round robin')}${th('Battles')}</tr></thead>
      <tbody>${M.ratings.map((r, i) => `<tr class="click${st.sel === r.id ? ' sel' : ''}" tabindex="0" data-act="pick" data-id="${esc(r.id)}" aria-selected="${st.sel === r.id}"><td class="n">${i + 1}</td><td>${esc(r.name || nm(r.id))}</td><td class="n">${Math.round(r.elo)}</td><td class="n">${Math.round(r.lo)}</td><td class="n">${Math.round(r.hi)}</td><td class="n">${r.win_rate == null ? '–' : Math.round(100 * r.win_rate)}</td><td class="n">${r.games}</td></tr>`).join('')}</tbody></table></div>` : '';
  const counters = M && st.sel ? (() => {
    const cs = M.counters[st.sel] || [];
    return `<div class="cp-counter" aria-live="polite"><div class="sec-head"><h4>${esc(nm(st.sel))}${tip('Opponents with a win rate above 50% against this bey')}</h4><button type="button" class="btn" data-act="add" data-id="${esc(st.sel)}">Add to deck</button></div>
      ${cs.length ? `<table class="cp-table"><thead><tr>${th('Counter', '', false)}${th('Win %')}</tr></thead><tbody>${cs.map(c => `<tr><td>${esc(c.name)}</td><td class="n">${c.win_rate == null ? '–' : Math.round(100 * c.win_rate)}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">No counters in the sample</p>'}</div>`;
  })() : '';

  const D = st.deckRes;
  const decks = D ? `<div class="table-scroll"><table class="cp-table" aria-label="Best decks"><thead><tr><th scope="col">#</th><th scope="col">Deck</th><th scope="col" class="n">Vs field${tip('Mean win rate against the pool')}</th><th scope="col" class="n">Worst${tip('Win rate against the hardest opponent')}</th><th scope="col" class="n">Pts${tip('Expected points per battle')}</th></tr></thead>
      <tbody>${D.rows.map((r, i) => `<tr><td class="n">${i + 1}</td><td>${r.beys.map(b => esc(b.name)).join(', ')}<div class="muted cp-small">Hardest: ${esc(r.hardest.join(', '))}</div><button type="button" class="chip cp-use" data-act="use-deck" data-i="${i}" aria-label="Use deck ${i + 1}">Use</button></td><td class="n">${pct(r.expected)}</td><td class="n">${pct(r.worst)}</td><td class="n">${r.points_per_game.toFixed(2)}</td></tr>`).join('')}</tbody></table></div>` : '';

  const X = st.match;
  const log = X ? `<div class="stat-grid s4">${stat(X.winner ? X.winner.toUpperCase() : '–', 'Winner')}${stat(`${X.sets.a}-${X.sets.b}`, 'Sets')}${stat(`${X.score.a}-${X.score.b}`, 'Last score')}${stat(X.odds != null ? pct(X.odds) : '–', 'Predicted A', 'Deck A win probability from the meta')}</div>
      <div class="table-scroll"><table class="cp-table" aria-label="Battle log"><thead><tr><th scope="col">#</th><th scope="col">Deck A</th><th scope="col">Deck B</th><th scope="col">Result</th><th scope="col" class="n">Score</th></tr></thead>
      <tbody>${X.log.map(l => `<tr><td class="n">${l.battle}</td><td>${esc(l.a.name)}</td><td>${esc(l.b.name)}</td><td>${l.winner ? `<b>${l.winner.toUpperCase()}</b> ${esc(l.result)}` : 'Draw, replayed'}</td><td class="n">${l.score.a}-${l.score.b}${l.set_won ? ' set' : ''}</td></tr>`).join('')}</tbody></table></div>` : '';

  st.charts.forEach(c => c.destroy?.()); st.charts = [];
  el.innerHTML = `<div class="cp">${st.err ? `<div class="error-box cp-wide" role="alert">${esc(st.err)}</div>` : ''}
    <datalist id="cp-beys">${opts()}</datalist>
    <section class="cp-card" aria-labelledby="cp-h-rules"><h3 id="cp-h-rules">Ruleset${hlp('new-competitive', 'competitive play')}</h3>
      <div class="cp-row"><label for="cp-rid" class="sr">Ruleset</label><select id="cp-rid">${st.rulesets.map(r => `<option value="${esc(r.id)}"${r.id === st.rid ? ' selected' : ''}>${esc(r.label)}</option>`).join('')}</select>
      <button type="button" class="btn" data-act="edit">${st.editor ? 'Reset editor' : 'Custom'}</button></div>${summary}${editor}</section>
    <section class="cp-card" aria-labelledby="cp-h-deck"><h3 id="cp-h-deck">My deck</h3>${slots('deck', st.legal, 'Deck A')}</section>
    <section class="cp-card cp-wide" aria-labelledby="cp-h-meta"><h3 id="cp-h-meta">Meta${hlp('new-competitive-meta', 'meta')}</h3>
      <div class="cp-form">
        <div class="field"><label for="cp-pool">Pool</label><select id="cp-pool">${POOLS.map(([v, l]) => `<option value="${v}"${st.pool === v ? ' selected' : ''}>${l}</option>`).join('')}</select></div>
        <div class="field"><label for="cp-n">Battles per pair</label><input id="cp-n" type="number" min="1" max="20" value="${st.n}"></div>
        <div class="field"><label for="cp-budget">Battle budget${tip('Most new battles to simulate. Cached pairs are free.')}</label><input id="cp-budget" type="number" min="1" max="5000" value="${st.budget}"></div>
        <div class="field"><label for="cp-time">Battle time (s)</label><input id="cp-time" type="number" min="5" max="180" value="${st.time}"></div>
        <div class="field"><label for="cp-designs">My designs</label><input id="cp-designs" type="checkbox"${st.designs ? ' checked' : ''}></div>
      </div>
      ${st.pool === 'pick' ? `<fieldset class="cp-picks"><legend>Beys in the pool${tip('Your designs. Beys that break the ruleset are listed as excluded after the run; pick the beysim Open ruleset to allow any design.')}</legend>${(ctx.beys || []).map(b => `<label class="check-row"><input type="checkbox" data-pick-bey="${esc(b.id)}"${st.picks.includes(b.id) ? ' checked' : ''}> ${esc(b.name || b.id)}</label>`).join('')}</fieldset>` : ''}
      <div class="cp-row"><button type="button" class="btn primary" data-act="meta">Run meta</button></div><div id="cp-meta-prog"></div>
      ${M ? `<div class="stat-grid s4">${stat(M.ids.length, 'Beys')}${stat(M.cache.sims, 'New battles')}${stat(M.cache.hits, 'Cached')}${stat(`${M.cache.pairs_sampled}/${M.cache.pairs_total}`, 'Pairs')}</div>` : '<p class="muted">No meta run yet.</p>'}
      <div class="cp-metagrid">${ratings}${counters}</div>${M ? `<div class="cp-heat" style="height:${Math.min(640, 150 + Math.min(40, M.ids.length) * 44)}px"><canvas id="cp-heat"></canvas></div>` : ''}</section>
    <section class="cp-card" aria-labelledby="cp-h-build"><h3 id="cp-h-build">Deck builder</h3>
      <div class="field"><label for="cp-obj">Goal</label><select id="cp-obj"><option value="expected"${st.objective === 'expected' ? ' selected' : ''}>Max mean win rate</option><option value="maximin"${st.objective === 'maximin' ? ' selected' : ''}>Max worst-case win rate</option></select></div>
      <div class="cp-row"><button type="button" class="btn primary" data-act="build"${M ? '' : ' disabled'}>Build decks</button>${M ? '' : '<span class="muted">Needs a meta run</span>'}</div><div id="cp-build-prog"></div>${decks}</section>
    <section class="cp-card" aria-labelledby="cp-h-match"><h3 id="cp-h-match">Match simulator</h3>${slots('deckB', st.legalB, 'Deck B')}
      <div class="cp-row"><button type="button" class="btn primary" data-act="match">Play match</button></div><div id="cp-match-prog"></div>${log}</section>
  </div>`;

  if (M) {
    const order = M.ratings.map(r => M.ids.indexOf(r.id)).slice(0, 40);
    st.charts.push(charts.heatmap(el.querySelector('#cp-heat'), { title: 'Win rate, row against column', rows: order.map(i => M.names[i]), cols: order.map(i => M.names[i]),
      values: order.map(i => order.map(j => M.matrix[i][j])), valueLabel: 'Win rate', onCell: r => { st.sel = M.ids[order[r]]; renderCompete(el, ctx); } }));
  }

  const legal = async key => {
    const d = st[key].filter(Boolean);
    const L = d.length ? await call('POST', 'legality', { deck: st[key].filter(Boolean), ruleset: st.rid }).catch(e => (status(e.message), null)) : null;
    if (L) L.beys = st[key].map(v => v ? L.beys.shift() : null);
    st[key === 'deck' ? 'legal' : 'legalB'] = L;
  };
  const num = (id, lo, hi) => Math.max(lo, Math.min(hi, +el.querySelector(id).value || lo));
  const readForm = () => {
    st.pool = el.querySelector('#cp-pool').value; st.n = num('#cp-n', 1, 20); st.budget = num('#cp-budget', 1, 5000); st.time = num('#cp-time', 5, 180);
    st.designs = el.querySelector('#cp-designs').checked; st.objective = el.querySelector('#cp-obj').value;
    if (el.querySelector('[data-pick-bey]')) st.picks = [...el.querySelectorAll('[data-pick-bey]:checked')].map(i => i.dataset.pickBey);
  };
  const params = () => ({ ruleset: st.rid, pool: st.pool === 'deck' ? [...st.deck, ...st.deckB].filter(Boolean) : st.pool === 'pick' ? st.picks : st.pool, n: st.n, budget: st.budget, time: st.time, quality: 'fast', designs: st.designs });

  if (el._cpBound) return;
  el._cpBound = true;
  el.addEventListener('change', async e => {
    const t = e.target;
    if (t.id === 'cp-pool') { readForm(); return renderCompete(el, ctx); }
    if (t.id === 'cp-rid') { st.rid = t.value; st.legal = st.legalB = null; await renderCompete(el, ctx); await legal('deck'); await legal('deckB'); return renderCompete(el, ctx); }
    if (t.dataset.slot) { st[t.dataset.slot][+t.dataset.i] = t.value.trim(); await legal(t.dataset.slot); readForm(); renderCompete(el, ctx); el.querySelector(`#${t.id}`)?.focus(); }
  });
  el.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches?.('tr[data-act]')) e.target.click(); });
  el.addEventListener('click', async e => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    const act = b.dataset.act;
    st.err = null;
    try {
      if (act === 'edit') { st.editor = true; st.editText = JSON.stringify({ ...st.rule, id: 'my-rules', label: 'My rules', source: 'custom', verified: false }, null, 1); st.editMsg = null; }
      if (act === 'close-editor') st.editor = false;
      if (act === 'validate' || act === 'save-rules') {
        st.editText = el.querySelector('#cp-json').value;
        let spec; try { spec = JSON.parse(st.editText); } catch (err) { st.editMsg = { ok: false, text: 'Not valid JSON: ' + err.message }; return renderCompete(el, ctx); }
        try {
          const r = await call('POST', act === 'validate' ? 'rulesets/validate' : 'rulesets', spec);
          st.editMsg = { ok: true, text: act === 'validate' ? 'Valid ruleset.' : `Saved "${r.label}".` };
          if (act === 'save-rules') { st.rulesets = await call('GET', 'rulesets'); st.rid = r.id; st.rule = null; }
        } catch (err) { st.editMsg = { ok: false, text: err.message }; }
      }
      if (act === 'pick') st.sel = b.dataset.id;
      if (act === 'add') { const i = st.deck.indexOf(''); st.deck[i < 0 ? st.deck.length - 1 : i] = b.dataset.id; await legal('deck'); }
      if (act === 'use-deck') { st.deck = st.deckRes.rows[+b.dataset.i].beys.map(x => x.id); await legal('deck'); }
      if (act === 'meta') { readForm(); b.disabled = true; st.meta = await runJob('meta', params(), el.querySelector('#cp-meta-prog'));  }
      if (act === 'build') { readForm(); b.disabled = true; st.deckRes = await runJob('deck', { ...params(), meta: st.meta.job, objective: st.objective, include: st.deck.filter(x => (ctx.beys || []).some(d => d.id === x) && st.meta.ids.includes(x)) }, el.querySelector('#cp-build-prog')); }
      if (act === 'match') {
        readForm(); b.disabled = true;
        st.match = await runJob('match', { a: st.deck.filter(Boolean), b: st.deckB.filter(Boolean), ruleset: st.rid, time: st.time, quality: 'fast', meta: st.meta?.job }, el.querySelector('#cp-match-prog'));
      }
    } catch (err) { st.err = err.message; status(err.message); }
    renderCompete(el, ctx);
  });
}
