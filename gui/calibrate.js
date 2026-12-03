const M = { matches: null, mcmp: null, mfit: null, mapplied: null, mparams: ['tip_scale'], ma: '', mb: '', mst: '', watch: null, rows: null, rpm: null, track: null, fit: null, video: null, circle: null, auto: true, seeds: [], mode: 'circle', charts: [], beys: ['', ''] };

export function renderCalibrate(el, ctx) {
  const { esc, fmt, charts, tip, hlp } = ctx;
  M.charts.forEach(c => c.destroy()); M.charts = [];
  const beyOpts = sel => `<option value="">None</option>` + (ctx.beys || []).map(b => `<option value="${esc(b.id)}"${b.id === sel ? ' selected' : ''}>${esc(b.name || b.id)}</option>`).join('');
  const stadiums = Object.entries(ctx.lib?.stadiums || { classic: { label: 'Classic' } });
  const c = M.circle;
  M.rows ??= [{ bey: ctx.bey || ctx.beys?.[0]?.id || '', rpm: 7000, seconds: '' }];
  el.innerHTML = `<div class="calm">
  <section class="calm-sec" aria-labelledby="calm-h-rpm">
    <h3 id="calm-h-rpm">Spin from sound${tip('Phone recording of a launch near the stadium. rpm comes from the spin tone.')}${hlp('new-av-calibration', 'video and sound calibration')}</h3>
    <label class="calm-drop" data-drop="audio" tabindex="0"><input type="file" accept="audio/*,video/*,.wav,.m4a,.mp3,.aac,.mp4,.mov,.webm" data-file="audio" class="sr" tabindex="-1">
      <span>${M.audioName ? esc(M.audioName) : 'Drop audio or click to choose'}</span></label>
    <div class="calm-fields">
      <div class="field"><label for="calm-contacts">Contacts per turn${tip('Sound pulses per turn: blades or ring points that rub. Blank plus a rough rpm detects it.')}</label><input id="calm-contacts" type="number" min="1" max="12" step="1" placeholder="1" value="${esc(M.contacts ?? '')}"></div>
      <div class="field"><label for="calm-hint">Rough launch rpm</label><input id="calm-hint" type="number" min="300" max="20000" step="100" placeholder="optional" value="${esc(M.hint ?? '')}"></div>
    </div>
    <button class="btn primary" data-act="rpm"${M.audioFile ? '' : ' disabled'}>Read spin</button>
    <div data-prog="rpm" aria-live="polite"></div>
    <div data-out="rpm">${M.rpm ? rpmStats(M.rpm, fmt) : ''}</div>
    ${M.rpm ? '<canvas class="xch calm-chart" data-chart="rpm"></canvas>' : ''}
  </section>
  <section class="calm-sec" aria-labelledby="calm-h-vid">
    <h3 id="calm-h-vid">Paths from video${tip('Top-down video. Drag the circle onto the stadium edge or use auto detect.')}</h3>
    <label class="calm-drop" data-drop="video" tabindex="0"><input type="file" accept="video/*,.mp4,.mov,.webm" data-file="video" class="sr" tabindex="-1">
      <span>${M.videoName ? esc(M.videoName) : 'Drop video or click to choose'}</span></label>
    ${M.video ? `<div class="calm-video" style="aspect-ratio:${M.vw || 16} / ${M.vh || 9};width:min(100%, calc(70vh * ${((M.vw || 16) / (M.vh || 9)).toFixed(4)}))"><video src="${M.video}" playsinline muted preload="auto" aria-label="Stadium video"></video>
      <canvas class="calm-overlay" tabindex="0" aria-label="Stadium circle and tracked paths. Arrow keys move the circle, Shift with up or down arrows resizes it."></canvas></div>
      <div class="calm-tools" role="group" aria-label="Playback">
        <button class="btn" data-act="play" aria-label="Play or pause">Play</button>
        <input type="range" class="calm-scrub" data-scrub min="0" max="1" step="0.01" value="0" aria-label="Video position, seconds">
        <span class="muted small" data-clock>0.00 s</span>
      </div>
      <div class="calm-tools" role="group" aria-label="Video tools">
        <button class="btn${M.mode === 'seed' ? ' primary' : ''}" data-act="seed-mode" aria-pressed="${M.mode === 'seed'}">Start points</button>
        <button class="btn" data-act="seed-clear"${M.seeds.length ? '' : ' disabled'}>Clear points (${M.seeds.length})</button>
        <label class="check-row"><input type="checkbox" data-auto ${M.auto ? 'checked' : ''}> Auto edge</label>
      </div>` : ''}
    <div class="calm-fields">
      <div class="field"><label for="calm-cx">Center x (px)</label><input id="calm-cx" type="number" step="1" value="${c ? Math.round(c.cx) : ''}" data-circ="cx"${M.video ? '' : ' disabled'}></div>
      <div class="field"><label for="calm-cy">Center y (px)</label><input id="calm-cy" type="number" step="1" value="${c ? Math.round(c.cy) : ''}" data-circ="cy"${M.video ? '' : ' disabled'}></div>
      <div class="field"><label for="calm-r">Radius (px)</label><input id="calm-r" type="number" step="1" min="10" value="${c ? Math.round(c.r_px) : ''}" data-circ="r_px"${M.video ? '' : ' disabled'}></div>
      <div class="field"><label for="calm-rmm">Real radius (mm)</label><input id="calm-rmm" type="number" step="1" min="50" value="${esc(M.rmm ?? 200)}"></div>
      <div class="field"><label for="calm-n">Beys</label><select id="calm-n"><option value="1"${M.n === 1 ? ' selected' : ''}>1</option><option value="2"${M.n !== 1 ? ' selected' : ''}>2</option></select></div>
      <div class="field"><label for="calm-bg">Background</label><select id="calm-bg"><option value="median">Whole clip</option><option value="start"${M.bg === 'start' ? ' selected' : ''}>First frames (empty stadium)</option></select></div>
    </div>
    <button class="btn primary" data-act="track"${M.videoFile ? '' : ' disabled'}>Track beys</button>
    <div data-prog="track" aria-live="polite"></div>
    <div data-out="track">${M.track ? trackStats(M.track, fmt, esc) : ''}</div>
    ${M.track ? '<canvas class="xch calm-chart" data-chart="radius"></canvas>' : ''}
  </section>
  <section class="calm-sec" aria-labelledby="calm-h-watch">
    <h3 id="calm-h-watch">Spin times from a stopwatch${tip('Bey, launch rpm and measured spin time on the stadium picked below. Fits the flat and point tip friction scales.')}</h3>
    <table class="calm-rows"><thead><tr><th>Bey</th><th class="n">Launch rpm</th><th class="n">Seconds</th><th><span class="sr">Remove</span></th></tr></thead><tbody>
    ${M.rows.map((r, i) => `<tr><td><select aria-label="Bey, row ${i + 1}" data-row="${i}" data-k="bey">${(ctx.beys || []).map(b => `<option value="${esc(b.id)}"${b.id === r.bey ? ' selected' : ''}>${esc(b.name || b.id)}</option>`).join('')}</select></td>
      <td><input type="number" aria-label="Launch rpm, row ${i + 1}" data-row="${i}" data-k="rpm" value="${esc(r.rpm)}"></td><td><input type="number" step="any" aria-label="Measured seconds, row ${i + 1}" data-row="${i}" data-k="seconds" value="${esc(r.seconds)}"></td>
      <td><button class="btn icon" data-act="row-rm" data-i="${i}" aria-label="Remove row ${i + 1}">✕</button></td></tr>`).join('')}</tbody></table>
    <div class="actions"><button class="btn" data-act="row-add">Add row</button><button class="btn primary" data-act="watch">Fit spin times</button><button class="btn" data-act="cal-reset">Reset calibration</button></div>
    <div data-prog="watch" aria-live="polite"></div>
    <div data-out="watch">${M.watch ? watchStats(M.watch, esc) : ''}</div>
  </section>
  <section class="calm-sec" aria-labelledby="calm-h-fit">
    <h3 id="calm-h-fit">Fit the physics${tip('Simulates the same beys and launch and tunes the checked settings to match the clip')}</h3>
    <div class="calm-fields">
      <div class="field"><label for="calm-b0">Bey</label><select id="calm-b0">${beyOpts(M.beys[0])}</select></div>
      <div class="field"><label for="calm-b1">Second bey</label><select id="calm-b1">${beyOpts(M.beys[1])}</select></div>
      <div class="field"><label for="calm-st">Stadium${tip('Used by the stopwatch fit and the clip fit')}</label><select id="calm-st">${stadiums.map(([k, v]) => `<option value="${esc(k)}"${k === (M.stadium || 'classic') ? ' selected' : ''}>${esc(v.label || k)}</option>`).join('')}</select></div>
      <div class="field"><label for="calm-time">Seconds to compare</label><input id="calm-time" type="number" min="2" max="120" step="1" value="${esc(M.maxTime ?? 20)}"></div>
      <div class="field"><label for="calm-budget">Simulations</label><input id="calm-budget" type="number" min="4" max="80" step="1" value="${esc(M.budget ?? 16)}"></div>
    </div>
    <fieldset class="calm-params"><legend>Tune</legend>
      ${[['tip_scale', 'Tip friction'], ['drag', 'Air drag'], ['grip', 'Stadium grip'], ['restitution', 'Bounciness']].map(([k, l]) => `<label class="check-row"><input type="checkbox" data-param="${k}" ${(M.params || ['tip_scale', ...(M.track ? ['grip'] : [])]).includes(k) ? 'checked' : ''}> ${l}</label>`).join('')}
    </fieldset>
    <button class="btn primary" data-act="fit"${M.rpm || M.track ? '' : ' disabled'}>Fit</button>
    <span class="muted small">${M.rpm || M.track ? '' : 'Needs a spin read or track'}</span>
    <div data-prog="fit" aria-live="polite"></div>
    <div data-out="fit">${M.fit ? fitStats(M.fit, esc) : ''}</div>
    ${M.fit ? '<canvas class="xch calm-chart" data-chart="fit"></canvas>' : ''}
  </section>
  <section class="calm-sec" aria-labelledby="calm-h-match">
    <h3 id="calm-h-match">Real matches${tip('Results of real battles between two beys. Compare shows where the sim disagrees; Fit tunes the sim to them.')}</h3>
    ${matchForm(ctx, beyOpts, stadiums)}
    ${M.matches === null ? '<p class="muted">Loading…</p>' : matchList(M.matches, ctx)}
    <div class="calm-fields">
      <div class="field"><label for="calm-mn">Battles per matchup</label><input id="calm-mn" type="number" min="2" max="64" step="1" value="${esc(M.mn ?? 8)}"></div>
      <div class="field"><label for="calm-mbudget">Tries${tip('Candidate settings simulated by Fit, spread over a grid')}</label><input id="calm-mbudget" type="number" min="3" max="64" step="1" value="${esc(M.mbudget ?? 9)}"></div>
    </div>
    <fieldset class="calm-params"><legend>Tune</legend>
      ${[['tip_scale', 'Tip friction'], ['grip', 'Stadium grip'], ['restitution', 'Bounciness']].map(([k, l]) => `<label class="check-row"><input type="checkbox" data-mparam="${k}" ${M.mparams.includes(k) ? 'checked' : ''}> ${l}</label>`).join('')}
    </fieldset>
    <div class="actions"><button class="btn" data-act="m-compare"${M.matches?.length ? '' : ' disabled'}>Compare with sim</button><button class="btn primary" data-act="m-fit"${M.matches?.length ? '' : ' disabled'}>Fit to matches</button></div>
    <div data-prog="match" aria-live="polite"></div>
    <div data-out="match">${M.mcmp ? compareStats(M.mcmp, esc, fmt) : ''}${M.mfit ? matchFitStats(M.mfit, esc, fmt) : ''}</div>
  </section></div>`;
  if (M.matches === null) ctx.call('GET', 'matches').then(r => { M.matches = r; if (el.isConnected) renderCalibrate(el, ctx); }).catch(e => ctx.status(e.message));

  const root = el.firstElementChild, $ = s => root.querySelector(s);
  const pal = charts.palette ? charts.palette() : [];
  if (M.rpm) {
    const r = M.rpm, [i0, i1] = r.active, d = r.decay;
    const series = [{ name: 'Measured', x: r.t.slice(i0, i1 + 1).map(t => +(t - r.launch_time).toFixed(3)), y: r.rpm.slice(i0, i1 + 1) }];
    if (d) series.push({ name: 'Decay fit', x: d.t, y: d.rpm });
    M.charts.push(charts.lineChart($('[data-chart=rpm]'), { series, xLabel: 'Time after launch', xUnit: 's', yLabel: 'Spin', yUnit: 'rpm', markers: [{ x: 0, label: `Launch ${r.launch_rpm} rpm` }] }));
  }
  if (M.track) {
    const t = M.track.t;
    M.charts.push(charts.lineChart($('[data-chart=radius]'), { series: M.track.beys.map((b, i) => ({ name: `Bey ${i + 1}`, x: t, y: b.r })), xLabel: 'Time', xUnit: 's', yLabel: 'Distance from center', yUnit: 'mm', markers: M.track.collisions.map(h => ({ x: h.t })) }));
  }
  if (M.fit) {
    const s = M.fit.series, series = [];
    s.measured.forEach((m, i) => { if (m) series.push({ name: `Measured ${i + 1}`, x: m.t, y: m.rpm }); });
    s.before.forEach((m, i) => series.push({ name: `Before ${i + 1}`, x: m.t, y: m.rpm }));
    s.after.forEach((m, i) => series.push({ name: `After ${i + 1}`, x: m.t, y: m.rpm }));
    M.charts.push(charts.lineChart($('[data-chart=fit]'), { series, xLabel: 'Time after launch', xUnit: 's', yLabel: 'Spin', yUnit: 'rpm' }));
  }

  const video = $('.calm-video video'), ov = $('.calm-overlay');
  const draw = () => {
    if (!ov || !video) return;
    const w = ov.clientWidth, h = ov.clientHeight, dpr = devicePixelRatio || 1, k = w / (M.vw || 1);
    ov.width = Math.round(w * dpr); ov.height = Math.round(h * dpr);
    const g = ov.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    const css = getComputedStyle(el), accent = css.getPropertyValue('--accent').trim() || '#5b8cff';
    if (M.circle) {
      const { cx, cy, r_px } = M.circle;
      g.lineWidth = 2; g.strokeStyle = accent; g.setLineDash([6, 4]); g.beginPath(); g.arc(cx * k, cy * k, r_px * k, 0, 7); g.stroke(); g.setLineDash([]);
      g.fillStyle = accent; g.beginPath(); g.arc(cx * k, cy * k, 5, 0, 7); g.fill();
      g.beginPath(); g.arc((cx + r_px) * k, cy * k, 5, 0, 7); g.fill();
    }
    M.seeds.forEach(([x, y], i) => { g.strokeStyle = pal[i % pal.length] || '#fff'; g.lineWidth = 3; g.beginPath(); g.arc(x * k, y * k, 9, 0, 7); g.stroke(); });
    const T = M.track;
    if (!T) return;
    const C = T.circle, px = (x, y) => [(C.cx + x / C.r_mm * C.r_px) * k, (C.cy - y / C.r_mm * C.r_px) * k];
    let j = 0; const now = video.currentTime;
    while (j < T.t.length - 1 && T.t[j + 1] <= now) j++;
    T.beys.forEach((b, i) => {
      const col = pal[i % pal.length] || accent;
      g.strokeStyle = col; g.globalAlpha = .45; g.lineWidth = 1.5; g.beginPath();
      let pen = false;
      b.x.forEach((x, n) => { if (x == null || n > j) { pen = pen && n <= j; return; } const [u, v] = px(x, b.y[n]); pen ? g.lineTo(u, v) : g.moveTo(u, v); pen = true; });
      g.stroke(); g.globalAlpha = 1;
      if (b.x[j] != null) { const [u, v] = px(b.x[j], b.y[j]); g.fillStyle = col; g.strokeStyle = '#000'; g.lineWidth = 2; g.beginPath(); g.arc(u, v, 6, 0, 7); g.fill(); g.stroke(); }
    });
  };
  if (video) {
    video.addEventListener('loadedmetadata', () => {
      if (M.vw !== video.videoWidth || M.vh !== video.videoHeight) {
        M.vw = video.videoWidth; M.vh = video.videoHeight;
        if (!M.circle) M.circle = { cx: M.vw / 2, cy: M.vh / 2, r_px: .45 * Math.min(M.vw, M.vh) };
        renderCalibrate(el, ctx); return;
      }
      draw();
    });
    video.addEventListener('error', () => { const n = root.querySelector('[data-prog=track]'); if (n) n.innerHTML = '<p class="muted small">No preview in this browser. Tracking uses auto edge.</p>'; });
    let raf = 0;
    const loop = () => { draw(); if (!video.paused) raf = requestAnimationFrame(loop); };
    video.addEventListener('play', () => { cancelAnimationFrame(raf); loop(); });
    const scrub = $('[data-scrub]'), clock = $('[data-clock]'), playBtn = $('[data-act=play]');
    const tick = () => { scrub.max = video.duration || 1; scrub.value = video.currentTime; clock.textContent = video.currentTime.toFixed(2) + ' s'; playBtn.textContent = video.paused ? 'Play' : 'Pause'; };
    ['seeked', 'timeupdate', 'pause', 'play', 'loadeddata'].forEach(e => { video.addEventListener(e, draw); video.addEventListener(e, tick); });
    scrub.addEventListener('input', () => { video.currentTime = +scrub.value; });
    new ResizeObserver(draw).observe(ov);
    let drag = null;
    const at = e => { const r = ov.getBoundingClientRect(), k = (M.vw || 1) / r.width; return [(e.clientX - r.left) * k, (e.clientY - r.top) * k, k]; };
    const syncInputs = () => ['cx', 'cy', 'r_px'].forEach(f => { const i = el.querySelector(`[data-circ=${f}]`); if (i && M.circle) i.value = Math.round(M.circle[f]); });
    ov.addEventListener('pointerdown', e => {
      const [x, y, k] = at(e);
      if (M.mode === 'seed') {
        M.seeds.push([Math.round(x), Math.round(y)]);
        if (M.seeds.length >= (+$('#calm-n').value || 2)) M.mode = 'circle';
        readForm(); renderCalibrate(el, ctx); return;
      }
      if (!M.circle) return;
      const d = Math.hypot(x - M.circle.cx, y - M.circle.cy);
      drag = Math.abs(d - M.circle.r_px) < 14 * k ? { kind: 'r' } : d < M.circle.r_px * .9 ? { kind: 'move', dx: x - M.circle.cx, dy: y - M.circle.cy } : null;
      if (drag) { ov.setPointerCapture(e.pointerId); e.preventDefault(); }
    });
    ov.addEventListener('pointermove', e => {
      if (!drag) return;
      const [x, y] = at(e);
      if (drag.kind === 'r') M.circle.r_px = Math.max(10, Math.hypot(x - M.circle.cx, y - M.circle.cy));
      else { M.circle.cx = x - drag.dx; M.circle.cy = y - drag.dy; }
      M.auto = false; const a = $('[data-auto]'); if (a) a.checked = false;
      syncInputs(); draw();
    });
    ov.addEventListener('pointerup', () => { drag = null; });
    ov.addEventListener('keydown', e => {
      if (!M.circle || !e.key.startsWith('Arrow')) return;
      const s = e.altKey ? 1 : 5;
      if (e.shiftKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) M.circle.r_px = Math.max(10, M.circle.r_px + (e.key === 'ArrowUp' ? s : -s));
      else { M.circle.cx += { ArrowLeft: -s, ArrowRight: s }[e.key] || 0; M.circle.cy += { ArrowUp: -s, ArrowDown: s }[e.key] || 0; }
      M.auto = false; const a = $('[data-auto]'); if (a) a.checked = false;
      e.preventDefault(); syncInputs(); draw();
    });
  }

  const readForm = () => {
    M.contacts = $('#calm-contacts').value; M.hint = $('#calm-hint').value;
    M.rmm = +$('#calm-rmm').value || 200; M.n = +$('#calm-n').value || 2; M.bg = $('#calm-bg').value;
    M.beys = [$('#calm-b0').value, $('#calm-b1').value]; M.stadium = $('#calm-st').value;
    M.maxTime = +$('#calm-time').value || 20; M.budget = +$('#calm-budget').value || 16;
    M.params = [...el.querySelectorAll('[data-param]:checked')].map(i => i.dataset.param);
    el.querySelectorAll('[data-row]').forEach(i => { M.rows[+i.dataset.row][i.dataset.k] = i.value; });
    M.ma = $('#calm-ma').value; M.mb = $('#calm-mb').value; M.mst = $('#calm-mst').value;
    M.mn = +$('#calm-mn').value || 8; M.mbudget = +$('#calm-mbudget').value || 9;
    M.mparams = [...el.querySelectorAll('[data-mparam]:checked')].map(i => i.dataset.mparam);
    M.mw = { a: {}, b: {} }; el.querySelectorAll('[data-win]').forEach(i => { M.mw[i.dataset.side][i.dataset.win] = i.value; });
    M.mx = { md: $('#calm-md').value, mra: $('#calm-mra').value, mrb: $('#calm-mrb').value, mnote: $('#calm-mnote').value };
  };
  const upload = async f => (await ctx.call('POST', `uploads?media=1&name=${encodeURIComponent(f.name)}`, f)).path;
  const take = (kind, f) => {
    if (!f) return;
    readForm();
    if (kind === 'audio') { M.audioFile = f; M.audioName = f.name; M.audioPath = null; M.rpm = null; M.rpmJob = null; }
    else {
      if (M.video) URL.revokeObjectURL(M.video);
      M.videoFile = f; M.videoName = f.name; M.videoPath = null; M.video = URL.createObjectURL(f); M.track = null; M.trackJob = null; M.circle = null; M.seeds = []; M.auto = true; M.vw = M.vh = 0;
    }
    renderCalibrate(el, ctx);
  };

  el.querySelectorAll('[data-file]').forEach(i => i.addEventListener('change', () => take(i.dataset.file, i.files[0])));
  el.querySelectorAll('[data-drop]').forEach(z => {
    z.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); z.querySelector('input').click(); } });
    z.addEventListener('dragover', e => { e.preventDefault(); z.classList.add('over'); });
    z.addEventListener('dragleave', () => z.classList.remove('over'));
    z.addEventListener('drop', e => { e.preventDefault(); z.classList.remove('over'); take(z.dataset.drop, e.dataTransfer.files[0]); });
  });
  el.querySelectorAll('[data-circ]').forEach(i => i.addEventListener('change', () => {
    if (!M.circle || !(+i.value > 0 || i.dataset.circ !== 'r_px')) return;
    M.circle[i.dataset.circ] = +i.value; M.auto = false; const a = $('[data-auto]'); if (a) a.checked = false; draw();
  }));
  $('[data-auto]')?.addEventListener('change', e => { M.auto = e.target.checked; });

  root.addEventListener('click', async e => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    const act = b.dataset.act;
    readForm();
    if (act === 'seed-mode') { M.mode = M.mode === 'seed' ? 'circle' : 'seed'; if (M.mode === 'seed') M.seeds = []; renderCalibrate(el, ctx); el.querySelector('.calm-overlay')?.focus(); return; }
    if (act === 'seed-clear') { M.seeds = []; renderCalibrate(el, ctx); return; }
    if (act === 'row-add') { M.rows.push({ ...M.rows.at(-1), seconds: '' }); renderCalibrate(el, ctx); return; }
    if (act === 'row-rm') { M.rows.splice(+b.dataset.i, 1); if (!M.rows.length) M.rows = null; renderCalibrate(el, ctx); return; }
    if (act === 'm-rm') { await ctx.call('DELETE', 'matches/' + b.dataset.id); M.matches = M.matches.filter(m => m.id !== b.dataset.id); M.mcmp = M.mfit = null; renderCalibrate(el, ctx); return; }
    if (act === 'play') { const v = root.querySelector('.calm-video video'); v.paused ? v.play() : v.pause(); return; }
    b.disabled = true;
    try {
      if (act === 'cal-reset') {
        await ctx.call('POST', 'calibration/reset'); M.watch = null; ctx.status('Calibration reset to defaults');
      } else if (act === 'watch') {
        const measurements = M.rows.filter(r => r.bey && +r.seconds > 0).map(r => ({ bey: r.bey, rpm: +r.rpm || 7000, seconds: +r.seconds }));
        if (!measurements.length) { ctx.status('Enter at least one measured spin time'); return; }
        M.watch = await ctx.runJob('calibrate', { measurements, stadium: { preset: M.stadium || 'classic' }, n: 1 }, $('[data-prog=watch]'));
        ctx.status(`Saved: flat tip friction ×${M.watch.calibration.flat_scale}, point tip friction ×${M.watch.calibration.point_scale}`);
      } else if (act === 'rpm') {
        ctx.status('Uploading recording…');
        M.audioPath ??= await upload(M.audioFile);
        const p = { path: M.audioPath };
        if (+M.contacts) p.contacts = +M.contacts;
        if (+M.hint) p.rpm_hint = +M.hint;
        const r = await ctx.runJob('media_rpm', p, $('[data-prog=rpm]'));
        M.rpm = r; M.rpmJob = r.job; M.contacts = r.contacts;
        ctx.status(`Launch ${r.launch_rpm} rpm, spun ${fmt(r.spin_time)} s`);
      } else if (act === 'track') {
        ctx.status('Uploading video…');
        M.videoPath ??= await upload(M.videoFile);
        const p = { path: M.videoPath, n_beys: M.n, r_mm: M.rmm, background: M.bg };
        if (!M.auto && M.circle) p.circle = { ...M.circle, r_mm: M.rmm };
        if (M.seeds.length === M.n) p.seeds = M.seeds;
        const r = await ctx.runJob('media_track', p, $('[data-prog=track]'));
        M.track = r; M.trackJob = r.job; M.circle = { cx: r.circle.cx, cy: r.circle.cy, r_px: r.circle.r_px };
        ctx.status(`Tracked ${r.beys.length} bey${r.beys.length > 1 ? 's' : ''} over ${r.frames} frames`);
      } else if (act === 'fit') {
        const beys = M.beys.filter(Boolean);
        if (!beys.length) { ctx.status('No bey picked'); return; }
        if (!M.params.length) { ctx.status('No setting checked'); return; }
        const p = { beys, fit: M.params, stadium: M.stadium, max_time: M.maxTime, budget: M.budget };
        if (M.rpmJob) p.rpm_job = [M.rpmJob, ...beys.slice(1).map(() => null)];
        if (M.trackJob) p.track_job = M.trackJob;
        M.fit = await ctx.runJob('media_fit', p, $('[data-prog=fit]'));
        ctx.status(`Fit done, error ${M.fit.loss_before} to ${M.fit.loss_after}`);
      } else if (act === 'm-log') {
        const wins = { a: {}, b: {} };
        root.querySelectorAll('[data-win]').forEach(i => { if (+i.value) wins[i.dataset.side][i.dataset.win] = +i.value; });
        const m = { a: M.ma, b: M.mb, stadium: M.mst || 'classic', wins, draws: +$('#calm-md').value || 0, note: $('#calm-mnote').value };
        if ($('#calm-mra').value) m.rpm_a = +$('#calm-mra').value;
        if ($('#calm-mrb').value) m.rpm_b = +$('#calm-mrb').value;
        if (!m.a || !m.b) { ctx.status('Pick both beys'); return; }
        M.matches = [...(M.matches || []), await ctx.call('POST', 'matches', m)]; M.mcmp = M.mfit = null; M.mw = null; M.mx = null;
        ctx.status('Match logged');
      } else if (act === 'm-compare') {
        M.mfit = null;
        M.mcmp = await ctx.runJob('match_compare', { n: M.mn }, $('[data-prog=match]'));
        ctx.status(`${M.mcmp.inside} of ${M.mcmp.matchups} matchups inside the 95% interval`);
      } else if (act === 'm-fit') {
        if (!M.mparams.length) { ctx.status('No setting checked'); return; }
        M.mcmp = null; M.mapplied = null;
        M.mfit = await ctx.runJob('match_fit', { n: M.mn, fit: M.mparams, budget: M.mbudget }, $('[data-prog=match]'));
        ctx.status(`Fit done, loss ${M.mfit.loss_before} to ${M.mfit.loss_after}`);
      } else if (act === 'm-apply') {
        M.mapplied = await ctx.call('POST', 'media/apply', { apply: M.mfit.apply, stadium: M.mfit.stadium, name: M.mfit.save_as });
        ctx.status(M.mapplied.stadium ? `Saved, stadium "${M.mapplied.stadium.name}"` : 'Saved');
      } else if (act === 'apply') {
        const r = await ctx.call('POST', 'media/apply', { apply: M.fit.apply, stadium: M.fit.stadium });
        M.applied = r;
        ctx.status(r.stadium ? `Saved, stadium "${r.stadium.name}"` : 'Saved');
      }
      renderCalibrate(el, ctx);
    } catch (err) {
      ctx.status(err.message || String(err));
    } finally { b.disabled = false; }
  });
  draw();
}

const FIN = [['ring-out', 'Ring-out'], ['burst', 'Burst'], ['spin', 'Spin'], ['xtreme', 'Xtreme']];

function matchForm(ctx, beyOpts, stadiums) {
  const { esc, tip } = ctx, side = (k, l) => `<fieldset class="calm-params" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(84px,1fr));gap:8px"><legend>${l} wins</legend>${FIN.map(([f, n]) => `<label style="display:grid;gap:2px">${n}<input type="number" min="0" max="999" step="1" data-win="${f}" data-side="${k}" aria-label="${l} wins by ${n.toLowerCase()}" value="${esc(M.mw?.[k]?.[f] ?? 0)}"></label>`).join('')}</fieldset>`;
  return `<div class="calm-fields">
      <div class="field"><label for="calm-ma">Bey A</label><select id="calm-ma">${beyOpts(M.ma)}</select></div>
      <div class="field"><label for="calm-mb">Bey B</label><select id="calm-mb">${beyOpts(M.mb)}</select></div>
      <div class="field"><label for="calm-mst">Stadium</label><select id="calm-mst">${stadiums.map(([k, v]) => `<option value="${esc(k)}"${k === (M.mst || 'classic') ? ' selected' : ''}>${esc(v.label || k)}</option>`).join('')}</select></div>
    </div>
    ${side('a', 'A')}${side('b', 'B')}
    <div class="calm-fields">
      <div class="field"><label for="calm-md">Draws</label><input id="calm-md" type="number" min="0" max="999" step="1" value="${esc(M.mx?.md ?? 0)}"></div>
      <div class="field"><label for="calm-mra">A launch rpm${tip('Optional. Blank uses the launch set on the bey.')}</label><input id="calm-mra" type="number" min="500" max="20000" step="100" placeholder="optional" value="${esc(M.mx?.mra ?? '')}"></div>
      <div class="field"><label for="calm-mrb">B launch rpm</label><input id="calm-mrb" type="number" min="500" max="20000" step="100" placeholder="optional" value="${esc(M.mx?.mrb ?? '')}"></div>
      <div class="field"><label for="calm-mnote">Note</label><input id="calm-mnote" type="text" maxlength="200" placeholder="optional" value="${esc(M.mx?.mnote ?? '')}"></div>
    </div>
    <div class="actions"><button class="btn" data-act="m-log">Log match</button></div>`;
}

function matchList(ms, ctx) {
  const { esc } = ctx, nm = id => esc((ctx.beys || []).find(b => b.id === id)?.name || id), sum = o => Object.values(o).reduce((a, b) => a + b, 0);
  if (!ms.length) return '<p class="muted">No matches logged yet.</p>';
  return `<table><caption class="sr">Logged matches</caption><thead><tr><th>Date</th><th>Matchup</th><th><span class="sr">Delete</span></th></tr></thead><tbody>
    ${ms.slice().reverse().map(m => `<tr><td>${esc(m.date)}</td><td>${nm(m.a)} ${sum(m.wins.a)} : ${sum(m.wins.b)} ${nm(m.b)}${m.draws ? `, ${m.draws} draw${m.draws > 1 ? 's' : ''}` : ''}<div class="muted small">${esc(m.stadium)}${m.note ? ', ' + esc(m.note) : ''}</div></td>
      <td><button class="btn icon" data-act="m-rm" data-id="${esc(m.id)}" aria-label="Delete match ${esc(m.date)} ${nm(m.a)} against ${nm(m.b)}">✕</button></td></tr>`).join('')}</tbody></table>`;
}

function compareRows(rows, esc, fmt) {
  const mix = o => FIN.map(([f, n]) => o[f] ? `${o[f]} ${n.toLowerCase()}` : '').filter(Boolean).concat(o.draw ? [`${o.draw} draw`] : []).join(', ') || 'none';
  return `<div class="table-scroll"><table><caption class="sr">Real against simulated</caption><thead><tr><th>Matchup</th><th class="n">Rounds</th><th class="n">Real A win rate</th><th class="n">95% interval</th><th class="n">Sim A win rate</th><th class="n">Sim − real</th><th>Real finishes</th><th>Sim finishes</th></tr></thead><tbody>
    ${rows.map(r => `<tr><td>${esc(r.a_name)} vs ${esc(r.b_name)}<div class="muted small">${esc(r.stadium)}</div></td><td class="n">${r.rounds}</td><td class="n">${fmt(100 * r.real_win_rate, 0)}%</td><td class="n">${fmt(100 * r.interval[0], 0)} to ${fmt(100 * r.interval[1], 0)}%</td>
      <td class="n">${fmt(100 * r.sim_win_rate, 0)}%</td><td class="n"><span class="badge ${r.inside ? 'ok' : 'warn'}">${r.difference > 0 ? '+' : ''}${fmt(100 * r.difference, 0)} pts</span></td><td>${mix(r.real_finishes)}</td><td>${mix(r.sim_finishes)}</td></tr>`).join('')}</tbody></table></div>`;
}

function compareStats(C, esc, fmt) {
  return `<div class="stat-grid calm-stats">
    <div class="stat"><b>${C.inside} of ${C.matchups}</b><span>matchups inside the interval</span></div>
    <div class="stat"><b>${C.loss}</b><span>loss per round</span></div></div>${compareRows(C.rows, esc, fmt)}`;
}

function matchFitStats(F, esc, fmt) {
  const keys = Object.keys(F.fitted), L = { tip_scale: 'Tip friction ×', grip: 'Stadium grip', damping: 'Bounciness (damping ratio)' };
  return `<div class="stat-grid calm-stats">
    <div class="stat"><b>${F.loss_before}</b><span>loss before</span></div>
    <div class="stat"><b>${F.loss_after}</b><span>loss after</span></div>
    <div class="stat"><b>${F.evaluations}</b><span>tries</span></div></div>
    <table><caption class="sr">Every try, best highlighted</caption><thead><tr>${keys.map(k => `<th class="n">${esc(L[k] || k)}</th>`).join('')}<th class="n">Loss per round</th></tr></thead><tbody>
    ${F.table.map(t => `<tr${keys.every(k => t[k] === F.fitted[k]) ? ' class="sel"' : ''}>${keys.map(k => `<td class="n">${t[k]}</td>`).join('')}<td class="n">${t.loss}</td></tr>`).join('')}</tbody></table>
    <h4>After the fit</h4>${compareRows(F.rows_after, esc, fmt)}
    <button class="btn primary" data-act="m-apply" title="Saves these values for later simulations">Apply</button> <span class="muted small">${M.mapplied ? 'Applied' : ''}</span>`;
}

function rpmStats(r, fmt) {
  const d = r.decay;
  return `<div class="stat-grid calm-stats">
    <div class="stat"><b>${r.launch_rpm.toLocaleString()}</b><span>launch rpm</span></div>
    <div class="stat"><b>${fmt(r.spin_time)} s</b><span>spin time</span></div>
    <div class="stat"><b>${r.contacts}</b><span>contacts per turn</span></div></div>
    ${d ? `<table><caption class="sr">Spin decay fit</caption><thead><tr><th title="Decay model: dω/dt = a + b·ω + c·ω², rad/s²">Model</th><th class="n">a</th><th class="n">b</th><th class="n">c</th><th class="n">Stop s</th><th class="n">RMS rpm</th></tr></thead><tbody><tr><td>a + b·ω + c·ω²</td><td class="n">${fmt(d.a, 2)}</td><td class="n">${d.b.toPrecision(2)}</td><td class="n">${d.c.toPrecision(2)}</td><td class="n">${d.predicted_stop ?? '–'}</td><td class="n">${fmt(d.rms_rpm, 0)}</td></tr></tbody></table>` : ''}`;
}

function trackStats(T, fmt, esc) {
  return `<div class="stat-grid calm-stats">
    <div class="stat"><b>${T.frames}</b><span>frames at ${fmt(T.fps, 0)} fps</span></div>
    <div class="stat"><b>${T.collisions.length}</b><span>collisions</span></div>
    <div class="stat"><b>${T.beys.length}</b><span>beys</span></div></div>
    <table><caption class="sr">Tracked beys</caption><thead><tr><th>Bey</th><th class="n">Ring-out s</th><th class="n">Still from s</th></tr></thead><tbody>${T.beys.map((b, i) => `<tr><td>${i + 1}</td><td class="n">${b.ring_out != null ? fmt(b.ring_out) : '–'}</td><td class="n">${b.still_from != null ? fmt(b.still_from) : '–'}</td></tr>`).join('')}</tbody></table>
    <p class="muted small">Edge: ${T.circle.auto ? 'auto' : 'manual'}</p>`;
}

function watchStats(W, esc) {
  return `<div class="stat-grid calm-stats">
    <div class="stat"><b>×${W.calibration.flat_scale}</b><span>flat tip friction</span></div>
    <div class="stat"><b>×${W.calibration.point_scale}</b><span>point tip friction</span></div></div>
    <table><caption class="sr">Candidates tried</caption><thead><tr><th>Setting</th><th class="n">Value</th><th class="n">RMS log error</th></tr></thead><tbody>
    ${W.table.map(x => `<tr${x.value === W.calibration[x.setting] ? ' class="sel"' : ''}><td>${esc(x.setting)}</td><td class="n">${x.value}</td><td class="n">${x.rms_log_error}</td></tr>`).join('')}</tbody></table>
    <p class="muted small">Saved. Every later simulation uses these scales.</p>`;
}

const LABEL = { tip_scale: 'Tip friction ×', drag: 'Air drag ×', grip: 'Stadium grip', damping: 'Contact damping' };

function fitStats(F, esc) {
  const a = F.apply, rows = [];
  if (a.calibration?.flat_scale != null) rows.push(['Flat tip friction scale', a.calibration.flat_scale, 'saved calibration']);
  if (a.calibration?.point_scale != null) rows.push(['Point tip friction scale', a.calibration.point_scale, 'saved calibration']);
  if (a.stadium?.grip != null) rows.push(['Stadium grip', a.stadium.grip, 'saved stadium "calibrated"']);
  if (a.stadium?.dampratio != null) rows.push(['Contact damping ratio', a.stadium.dampratio, 'saved stadium "calibrated"']);
  Object.entries(a.beys || {}).forEach(([id, v]) => rows.push([`Air drag, ${id}`, v.drag, 'bey design']));
  const pct = F.loss_before ? Math.round(100 * (1 - F.loss_after / F.loss_before)) : 0;
  return `<div class="stat-grid calm-stats s4">
    <div class="stat"><b>${F.loss_before}</b><span>error before</span></div>
    <div class="stat"><b>${F.loss_after}</b><span>error after</span></div>
    <div class="stat"><b>${pct}%</b><span>error reduction</span></div>
    <div class="stat"><b>${F.evaluations}</b><span>simulations</span></div></div>
    <table><caption class="sr">Fitted values</caption><thead><tr><th>Setting</th><th class="n">Value</th><th>Goes into</th></tr></thead><tbody>
    ${Object.entries(F.fitted).map(([k, v]) => `<tr><td>${esc(LABEL[k] || k)} (fit)</td><td class="n">${v}</td><td class="muted">fit</td></tr>`).join('')}
    ${rows.map(([n, v, w]) => `<tr><td>${esc(n)}</td><td class="n">${v}</td><td>${esc(w)}</td></tr>`).join('')}</tbody></table>
    <button class="btn primary" data-act="apply" title="Saves these values for later simulations">Apply</button> <span class="muted small">${M.applied ? 'Applied' : ''}</span>`;
}
