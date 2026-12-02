const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

export function parseProfile(s) {
  return String(s || '').trim().split(/\s+/).filter(Boolean).map(p => p.split(',').map(Number)).filter(p => p.length === 2 && p.every(Number.isFinite));
}
export const profileString = pts => pts.map(([r, z]) => `${+r.toFixed(3)},${+z.toFixed(3)}`).join(' ');

export function openSketch(host, { points, title, onApply }) {
  let pts = points.map(p => [...p]);
  let sel = -1, drag = false, snap = .1, view = null, undo = [];
  host.innerHTML = `<div class="sketch">
    <div class="sec-head"><h2>${title}</h2><div class="actions" style="margin:0">
      <label class="muted" for="sk-snap">Snap</label><select id="sk-snap" class="mini">${[0, .05, .1, .25, .5, 1].map(v => `<option value="${v}" ${v === snap ? 'selected' : ''}>${v ? v + ' mm' : 'off'}</option>`).join('')}</select>
      <button type="button" class="btn" id="sk-fit">Fit</button><button type="button" class="btn" id="sk-undo">Undo</button></div></div>
    <p class="muted">Right half of the cross-section: r is distance from the spin axis, z is height. Drag points. Click a line to add a point. Select a point and press Delete to remove it. The faint left half is the mirror.</p>
    <canvas id="sk-cv" class="sketch-cv" tabindex="0" aria-label="Profile sketch canvas"></canvas>
    <div class="row-3" style="grid-template-columns:auto 1fr 1fr auto;align-items:center;margin-top:8px"><span class="muted" id="sk-lbl">No point selected</span>
      <input type="number" step="any" id="sk-r" aria-label="Selected point r (mm)" placeholder="r mm" disabled><input type="number" step="any" id="sk-z" aria-label="Selected point z (mm)" placeholder="z mm" disabled>
      <button type="button" class="btn" id="sk-del" disabled>Delete point</button></div>
    <p class="mono-num" id="sk-dim"></p>
    <details><summary class="muted" style="cursor:pointer">Edit as numbers</summary><textarea id="sk-text" aria-label="Profile points as r,z pairs" style="margin-top:6px"></textarea></details>
    <div id="sk-msg"></div>
    <div class="actions"><button type="button" class="btn primary" id="sk-apply">Apply to part</button><button class="btn" value="cancel">Cancel</button></div></div>`;
  const cv = host.querySelector('#sk-cv'), $ = s => host.querySelector(s);
  const push = () => { undo.push(pts.map(p => [...p])); if (undo.length > 100) undo.shift(); };
  const fit = () => {
    const rs = pts.map(p => p[0]), zs = pts.map(p => p[1]);
    const rmax = Math.max(5, ...rs), zmin = Math.min(0, ...zs), zmax = Math.max(5, ...zs);
    const w = cv.clientWidth, h = cv.clientHeight, pad = 30;
    const s = Math.min((w - 2 * pad) / (2 * rmax * 1.1), (h - 2 * pad) / ((zmax - zmin) * 1.15));
    view = { s, cx: w / 2, cy: h - pad - (-zmin) * s - (h - 2 * pad - (zmax - zmin) * s) / 2 };
  };
  const toPx = ([r, z]) => [view.cx + r * view.s, view.cy - z * view.s];
  const toMm = (x, y) => [(x - view.cx) / view.s, (view.cy - y) / view.s];
  const sn = v => snap ? Math.round(v / snap) * snap : v;
  const draw = () => {
    const dpr = devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    const x = cv.getContext('2d'); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, w, h);
    if (!view) fit();
    const g = [.5, 1, 2, 5, 10].find(v => v * view.s > 18) || 10;
    x.strokeStyle = css('--rule'); x.lineWidth = 1; x.font = '11px "Source Sans 3", system-ui';
    for (let r = -Math.ceil(view.cx / view.s / g) * g; view.cx + r * view.s < w; r += g) { const px = view.cx + r * view.s; x.beginPath(); x.moveTo(px, 0); x.lineTo(px, h); x.stroke(); }
    for (let z = -Math.ceil((h - view.cy) / view.s / g) * g; view.cy - z * view.s > 0; z += g) { const py = view.cy - z * view.s; x.beginPath(); x.moveTo(0, py); x.lineTo(w, py); x.stroke(); }
    x.strokeStyle = css('--muted'); x.setLineDash([6, 4]); x.beginPath(); x.moveTo(view.cx, 0); x.lineTo(view.cx, h); x.stroke(); x.setLineDash([]);
    x.fillStyle = css('--muted'); x.fillText(`grid ${g} mm`, 8, h - 8); x.fillText('spin axis', view.cx + 4, 12);
    const closed = pts.length > 2 && pts[0][0] > 1e-9;
    const poly = (mirror, fill) => { x.beginPath(); pts.forEach((p, i) => { const [px, py] = toPx([mirror ? -p[0] : p[0], p[1]]); i ? x.lineTo(px, py) : x.moveTo(px, py); }); if (closed || fill) x.closePath(); };
    x.fillStyle = css('--accent-soft'); poly(true, true); x.globalAlpha = .5; x.fill(); x.globalAlpha = 1;
    poly(false, true); x.fill();
    x.strokeStyle = css('--accent'); x.lineWidth = 2; poly(false, false); x.stroke();
    pts.forEach((p, i) => { const [px, py] = toPx(p); x.fillStyle = i === sel ? css('--accent') : css('--panel'); x.strokeStyle = css('--accent'); x.lineWidth = 2; x.beginPath(); x.arc(px, py, i === sel ? 6 : 4.5, 0, 7); x.fill(); x.stroke(); });
    const rs = pts.map(p => p[0]), zs = pts.map(p => p[1]);
    $('#sk-dim').textContent = pts.length ? `Diameter ${(2 * Math.max(...rs)).toFixed(2)} mm, height ${(Math.max(...zs) - Math.min(...zs)).toFixed(2)} mm, ${pts.length} points${closed ? ', ring (hole in the middle)' : ''}` : '';
    $('#sk-text').value = profileString(pts);
    const has = sel >= 0;
    ['#sk-r', '#sk-z', '#sk-del'].forEach(s => $(s).disabled = !has);
    $('#sk-lbl').textContent = has ? `Point ${sel + 1}` : 'No point selected';
    if (has && document.activeElement !== $('#sk-r') && document.activeElement !== $('#sk-z')) { $('#sk-r').value = +pts[sel][0].toFixed(3); $('#sk-z').value = +pts[sel][1].toFixed(3); }
  };
  const hit = (x, y) => pts.findIndex(p => { const [px, py] = toPx(p); return Math.hypot(px - x, py - y) < 9; });
  const segHit = (x, y) => {
    let best = -1, bd = 8;
    for (let i = 0; i < pts.length - 1 + (pts[0]?.[0] > 0 ? 1 : 0); i++) {
      const a = toPx(pts[i]), b = toPx(pts[(i + 1) % pts.length]);
      const dx = b[0] - a[0], dy = b[1] - a[1], L2 = dx * dx + dy * dy || 1;
      const u = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / L2));
      const d = Math.hypot(a[0] + u * dx - x, a[1] + u * dy - y);
      if (d < bd) { bd = d; best = i; }
    }
    return best;
  };
  const pos = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  cv.addEventListener('pointerdown', e => {
    const [x, y] = pos(e); let i = hit(x, y);
    if (i < 0) { const s = segHit(x, y); if (s >= 0) { push(); const [r, z] = toMm(x, y); pts.splice(s + 1, 0, [Math.max(0, sn(r)), sn(z)]); i = s + 1; } }
    sel = i; drag = i >= 0; if (drag) { push(); cv.setPointerCapture(e.pointerId); } draw(); cv.focus();
  });
  cv.addEventListener('pointermove', e => { if (!drag) return; const [x, y] = pos(e); const [r, z] = toMm(x, y); pts[sel] = [Math.max(0, sn(r)), sn(z)]; draw(); });
  cv.addEventListener('pointerup', () => { drag = false; });
  cv.addEventListener('wheel', e => { e.preventDefault(); const [x, y] = pos(e); const k = Math.exp(-e.deltaY * .0015); view.cx = x + (view.cx - x) * k; view.cy = y + (view.cy - y) * k; view.s *= k; draw(); }, { passive: false });
  cv.addEventListener('keydown', e => {
    if ((e.key === 'Delete' || e.key === 'Backspace') && sel >= 0 && pts.length > 3) { push(); pts.splice(sel, 1); sel = -1; draw(); e.preventDefault(); }
    const step = e.shiftKey ? 1 : (snap || .1);
    const mv = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[e.key];
    if (mv && sel >= 0) { push(); pts[sel] = [Math.max(0, pts[sel][0] + mv[0]), pts[sel][1] + mv[1]]; draw(); e.preventDefault(); }
    if ((e.metaKey || e.ctrlKey) && e.key === 'z' && undo.length) { pts = undo.pop(); draw(); e.preventDefault(); }
  });
  $('#sk-snap').addEventListener('change', e => { snap = +e.target.value; });
  $('#sk-fit').addEventListener('click', () => { fit(); draw(); });
  $('#sk-undo').addEventListener('click', () => { if (undo.length) { pts = undo.pop(); sel = -1; draw(); } });
  $('#sk-del').addEventListener('click', () => { if (sel >= 0 && pts.length > 3) { push(); pts.splice(sel, 1); sel = -1; draw(); } });
  const setXY = () => { if (sel < 0) return; const r = +$('#sk-r').value, z = +$('#sk-z').value; if (Number.isFinite(r) && Number.isFinite(z)) { pts[sel] = [Math.max(0, r), z]; draw(); } };
  $('#sk-r').addEventListener('change', () => { push(); setXY(); }); $('#sk-z').addEventListener('change', () => { push(); setXY(); });
  $('#sk-text').addEventListener('change', e => { const p = parseProfile(e.target.value); if (p.length >= 3) { push(); pts = p; sel = -1; fit(); draw(); } });
  $('#sk-apply').addEventListener('click', async e => {
    e.preventDefault();
    if (pts.length < 3) { $('#sk-msg').innerHTML = '<div class="error-box">A profile needs at least 3 points.</div>'; return; }
    try { await onApply(profileString(pts)); } catch (err) { $('#sk-msg').innerHTML = `<div class="error-box">${err.message}</div>`; }
  });
  requestAnimationFrame(() => { fit(); draw(); });
}
