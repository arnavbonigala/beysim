const CH = {
  rpm: { label: 'Spin', unit: 'rpm', fmt: v => Math.round(v).toLocaleString() },
  tilt: { label: 'Tilt', unit: '°', fmt: v => v.toFixed(1) },
  z: { label: 'Height', unit: 'mm', fmt: v => v.toFixed(1) },
  speed: { label: 'Speed', unit: 'm/s', fmt: v => v.toFixed(2) },
  r: { label: 'Distance from center', unit: 'mm', fmt: v => v.toFixed(0) },
  energy: { label: 'Energy', unit: 'J', fmt: v => v.toFixed(3) },
};

const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export class Timeline {
  constructor({ lanes, graphs, onSeek, colors }) {
    this.lanes = lanes; this.graphs = graphs; this.onSeek = onSeek; this.colors = colors;
    this.channels = ['rpm', 'tilt'];
    this.view = [0, 1]; this.t = 0; this.loop = null; this.hover = null;
    const drag = (cv, fn) => {
      let down = false;
      cv.addEventListener('pointerdown', e => { down = true; cv.setPointerCapture(e.pointerId); fn(e, 'down'); });
      cv.addEventListener('pointermove', e => { if (down) fn(e, 'move'); else this.hoverAt(e, cv); });
      cv.addEventListener('pointerup', () => { down = false; });
      cv.addEventListener('pointerleave', () => { this.hover = null; this.draw(); });
      cv.addEventListener('wheel', e => { e.preventDefault(); this.zoomAt(e, cv); }, { passive: false });
    };
    drag(lanes, (e, ph) => this.seekFromX(e, lanes, ph));
    drag(graphs, (e, ph) => this.seekFromX(e, graphs, ph));
    new ResizeObserver(() => this.draw()).observe(lanes);
    new ResizeObserver(() => this.draw()).observe(graphs);
  }

  setData(result, replay) {
    this.r = result; this.rep = replay; this.dur = replay ? replay.t.at(-1) : result.series.t.at(-1);
    this.view = [0, this.dur]; this.loop = null; this.t = 0; this.draw();
  }

  margin() { return 128; }
  x2t(x, w) { const m = this.margin(); return this.view[0] + (x - m) / (w - m - 8) * (this.view[1] - this.view[0]); }
  t2x(t, w) { const m = this.margin(); return m + (t - this.view[0]) / (this.view[1] - this.view[0]) * (w - m - 8); }

  seekFromX(e, cv, ph) {
    if (!this.r) return;
    const rect = cv.getBoundingClientRect(), x = e.clientX - rect.left;
    if (x < this.margin() - 4) return;
    const t = Math.max(0, Math.min(this.dur, this.x2t(x, rect.width)));
    if (ph === 'down' && e.shiftKey && cv === this.lanes) { this.loop = this.loop ? null : [t, Math.min(this.dur, t + 1)]; }
    this.onSeek(t);
  }

  hoverAt(e, cv) {
    if (!this.r) return;
    const rect = cv.getBoundingClientRect(), x = e.clientX - rect.left;
    this.hover = x > this.margin() ? { t: this.x2t(x, rect.width), cv } : null;
    this.draw();
  }

  zoomAt(e, cv) {
    if (!this.r) return;
    const rect = cv.getBoundingClientRect();
    const tc = this.x2t(e.clientX - rect.left, rect.width);
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      const d = (e.deltaX || e.deltaY) / rect.width * (this.view[1] - this.view[0]);
      this.panTo(this.view[0] + d);
    } else {
      const k = Math.exp(e.deltaY * .002), span = Math.min(this.dur, Math.max(.05, (this.view[1] - this.view[0]) * k));
      const f = (tc - this.view[0]) / (this.view[1] - this.view[0]);
      this.view = [tc - f * span, tc - f * span + span]; this.panTo(this.view[0]);
    }
  }

  panTo(t0) {
    const span = this.view[1] - this.view[0];
    t0 = Math.max(0, Math.min(this.dur - span, t0));
    this.view = [t0, t0 + span]; this.draw();
  }

  zoom(f) { const c = this.t, span = Math.min(this.dur, Math.max(.05, (this.view[1] - this.view[0]) * f)); this.view = [c - span / 2, c + span / 2]; this.panTo(this.view[0]); }
  fit() { this.view = [0, this.dur]; this.draw(); }

  setTime(t) {
    this.t = t;
    const span = this.view[1] - this.view[0];
    if (t > this.view[1] || t < this.view[0]) this.panTo(t - span * .1); else this.draw();
  }

  sample(ch, i, t) {
    const s = this.r.series, k = Math.min(s.t.length - 1, Math.max(0, Math.round(t / .05)));
    return s[ch]?.[i]?.[k];
  }

  canvas(cv) {
    const dpr = devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    const x = cv.getContext('2d'); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, w, h);
    x.font = '12px "Source Sans 3", system-ui, sans-serif';
    return [x, w, h];
  }

  draw() {
    if (!this.r || !this.lanes.clientWidth) return;
    this.drawLanes(); this.drawGraphs();
  }

  ruler(x, w, y, h) {
    const span = this.view[1] - this.view[0];
    const steps = [.01, .02, .05, .1, .2, .5, 1, 2, 5, 10, 20, 30, 60];
    const step = steps.find(s => span / s < (w - this.margin()) / 70) || 60;
    x.fillStyle = css('--muted'); x.strokeStyle = css('--rule');
    for (let t = Math.ceil(this.view[0] / step) * step; t <= this.view[1] + 1e-9; t += step) {
      const px = this.t2x(t, w);
      x.beginPath(); x.moveTo(px, y); x.lineTo(px, y + h); x.stroke();
      x.fillText(step < 1 ? t.toFixed(step < .1 ? 2 : 1) + ' s' : t.toFixed(0) + ' s', px + 3, y + 12);
    }
  }

  drawLanes() {
    const [x, w, h] = this.canvas(this.lanes);
    const r = this.r, n = r.beys.length, top = 20, laneH = Math.max(22, (h - top - 6) / n);
    this.ruler(x, w, 0, h);
    if (this.loop) { x.fillStyle = css('--accent-soft'); x.fillRect(this.t2x(this.loop[0], w), 0, this.t2x(this.loop[1], w) - this.t2x(this.loop[0], w), h); }
    const peak = Math.max(1, ...r.impacts.map(i => i.peak));
    r.beys.forEach((name, i) => {
      const y = top + i * laneH;
      x.fillStyle = css('--sunk'); x.fillRect(this.margin(), y + 2, w - this.margin() - 8, laneH - 4);
      x.fillStyle = this.colors[i % this.colors.length]; x.fillRect(8, y + laneH / 2 - 5, 10, 10);
      x.fillStyle = css('--ink'); x.fillText(name.length > 15 ? name.slice(0, 14) + '…' : name, 24, y + laneH / 2 + 4);
      const s = r.series, rpm0 = Math.max(1, ...s.rpm[i]);
      x.strokeStyle = this.colors[i % this.colors.length]; x.globalAlpha = .45; x.lineWidth = 1.5; x.beginPath();
      s.t.forEach((t, k) => { if (t < this.view[0] - 1 || t > this.view[1] + 1) return; const px = this.t2x(t, w), py = y + laneH - 4 - (laneH - 8) * s.rpm[i][k] / rpm0; x.lineTo(px, py); });
      x.stroke(); x.globalAlpha = 1;
      for (const hit of r.impacts) {
        if (hit.a !== i && hit.b !== i) continue;
        const px = this.t2x(hit.t, w), hh = 4 + (laneH - 8) * hit.peak / peak;
        x.fillStyle = css('--err'); x.fillRect(px - 1, y + laneH / 2 - hh / 2, 3, hh);
      }
      for (const m of r.moves || []) {
        if (m.bey !== name) continue;
        const px = this.t2x(m.t, w), cy = y + 8;
        x.fillStyle = m.cause === 'trigger' ? css('--warn') : css('--accent');
        x.beginPath(); x.moveTo(px, cy - 5); x.lineTo(px + 5, cy); x.lineTo(px, cy + 5); x.lineTo(px - 5, cy); x.fill();
      }
      for (const e of r.eliminations) {
        if (e.bey !== i) continue;
        const px = this.t2x(e.t, w);
        x.strokeStyle = css('--ink'); x.lineWidth = 2; x.beginPath(); x.moveTo(px, y + 3); x.lineTo(px, y + laneH - 3); x.stroke();
        x.fillStyle = css('--ink'); x.fillRect(px, y + 3, 9, 7); x.lineWidth = 1;
      }
    });
    this.cursor(x, w, h);
  }

  drawGraphs() {
    const [x, w, h] = this.canvas(this.graphs);
    const chs = this.channels.filter(c => this.r.series[c]);
    if (!chs.length) return;
    const gh = h / chs.length, s = this.r.series;
    chs.forEach((ch, gi) => {
      const y0 = gi * gh, top = y0 + 6, bot = y0 + gh - 6;
      const all = s[ch].flat(), lo = Math.min(0, ...all), hi = Math.max(...all) * 1.05 || 1;
      x.strokeStyle = css('--rule'); x.beginPath(); x.moveTo(0, y0 + gh - .5); x.lineTo(w, y0 + gh - .5); x.stroke();
      x.fillStyle = css('--muted');
      x.fillText(`${CH[ch].label} (${CH[ch].unit})`, 8, top + 12);
      x.fillText(CH[ch].fmt(hi), 8, top + 26); x.fillText(CH[ch].fmt(lo), 8, bot - 2);
      s[ch].forEach((ys, i) => {
        x.strokeStyle = this.colors[i % this.colors.length]; x.lineWidth = 1.6; x.beginPath(); let started = false;
        s.t.forEach((t, k) => {
          if (t < this.view[0] - .1 || t > this.view[1] + .1) return;
          const px = this.t2x(t, w), py = bot - (bot - top) * (ys[k] - lo) / (hi - lo);
          started ? x.lineTo(px, py) : (x.moveTo(px, py), started = true);
        });
        x.stroke();
      });
      if (this.hover && this.hover.cv === this.graphs) {
        const vals = this.r.beys.map((n, i) => CH[ch].fmt(this.sample(ch, i, this.hover.t) ?? 0)).join('  /  ');
        x.fillStyle = css('--ink'); x.fillText(vals, Math.min(w - 160, this.t2x(this.hover.t, w) + 6), top + 12);
      }
    });
    this.cursor(x, w, h);
  }

  cursor(x, w, h) {
    const px = this.t2x(this.t, w);
    x.strokeStyle = css('--accent'); x.lineWidth = 2; x.beginPath(); x.moveTo(px, 0); x.lineTo(px, h); x.stroke(); x.lineWidth = 1;
    if (this.hover) { const hx = this.t2x(this.hover.t, w); x.strokeStyle = css('--muted'); x.setLineDash([3, 3]); x.beginPath(); x.moveTo(hx, 0); x.lineTo(hx, h); x.stroke(); x.setLineDash([]); }
  }

  csv() {
    const s = this.r.series, keys = Object.keys(CH).filter(k => s[k]);
    const head = ['t', ...this.r.beys.flatMap(n => keys.map(k => `${n} ${CH[k].label} (${CH[k].unit})`))];
    const rows = s.t.map((t, j) => [t, ...this.r.beys.flatMap((n, i) => keys.map(k => s[k][i][j]))]);
    return [head, ...rows].map(r => r.map(v => typeof v === 'string' && v.includes(',') ? `"${v}"` : v).join(',')).join('\n');
  }
}

export const CHANNELS = CH;

export function download(name, data, type) {
  const url = URL.createObjectURL(data instanceof Blob ? data : new Blob([data], { type }));
  const a = document.createElement('a'); a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
