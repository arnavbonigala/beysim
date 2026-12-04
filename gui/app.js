import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { TransformControls } from 'three/addons/controls/TransformControls.js';
import { Timeline, CHANNELS, download } from './timeline.js';
import { openSketch } from './sketch.js';
import { mountMenuBar } from './menubar.js';
import { createDock } from './dock.js';
import { openPalette, flattenMenus } from './palette.js';
import { bindContextMenu } from './ctxmenu.js';
import { lineChart, heatmap, barChart, scatter } from './charts.js';
import * as CHARTS from './charts.js';

const TOKEN = document.querySelector('meta[name="beysim-token"]').content;
const PANES = [...document.querySelectorAll('#panels > .pane')];
const $ = (s, r = document) => r.querySelector(s) ?? (r === document ? PANES.reduce((f, p) => f || (p.matches(s) ? p : p.querySelector(s)), null) : null);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (x, d = 1) => x == null || Number.isNaN(+x) ? '–' : (+x).toFixed(d);
const dp = span => span >= 50 ? 0 : span >= 5 ? 1 : 2;
const clone = o => JSON.parse(JSON.stringify(o));

async function call(method, path, body, opts = {}) {
  const init = { method, headers: { 'X-Token': TOKEN } };
  if (body instanceof Blob || body instanceof ArrayBuffer) { init.body = body; }
  else if (body !== undefined) { init.body = JSON.stringify(body); init.headers['Content-Type'] = 'application/json'; }
  const r = await fetch('/api/' + path, init);
  if (opts.raw) { if (!r.ok) throw new Error((await r.json()).error); return r; }
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

const S = { lib: null, beys: [], id: null, bey: null, cfg: null, tab: 'design', open: new Set(), version: {}, lab: 'optimize', battle: null, labResult: null, saveTimer: null, saveError: null, discover: { q: 'beyblade', offset: 0, data: null } };
const LOG = [];
const status = (msg, kind) => {
  $('#status').textContent = msg || '';
  if (!msg || msg === LOG.at(-1)?.msg || /^(Saving…|Saved)$/.test(msg)) return;
  LOG.push({ t: new Date(), msg, kind: kind || (/error|failed|not saved|could not/i.test(msg) ? 'err' : '') }); if (LOG.length > 300) LOG.shift();
  const ol = $('#console-log'); if (!ol) return;
  const li = document.createElement('li'); if (LOG.at(-1).kind) li.className = LOG.at(-1).kind;
  li.innerHTML = `<time>${LOG.at(-1).t.toLocaleTimeString()}</time><span>${esc(msg)}</span>`; ol.append(li); ol.scrollTop = ol.scrollHeight;
};
const P = id => PANES.find(p => p.id === 'p-' + id);

/* ---------- 3D viewer ---------- */
const V = { ov: { com: false, collision: false, dims: false, trails: true, vectors: false, axes: false, hits: true }, display: 'shaded', secAxis: '', secOff: 0, explode: 0, hidden: new Set(), sel: null, moving: false, snap: .1, measure: false, mpts: [], speed: 1, cam: 'free', channels: ['rpm', 'tilt'] };
const VIEWS = { iso: [1, .8, 1], top: [0, 1, .0001], front: [0, 0, 1], side: [1, 0, 0] };
const SEC_N = { x: [-1, 0, 0], y: [0, 0, 1], z: [0, -1, 0] };
const typing = e => e.target.closest?.('input, textarea, select, [contenteditable="true"]') || $('#modal').open;
const MATCOL = { tungsten: 0x6f747a, steel: 0xc4cacf, maraging: 0xa3abb2, titanium: 0xb1aca3, aluminum: 0xd9dee3, zinc: 0xc2c8cc, brass: 0xd8b25c, dlc_steel: 0x2c3035, ceramic: 0xf1efe8, rubber: 0x1f2124 };
const MATROUGH = { tungsten: .42, steel: .3, maraging: .34, titanium: .38, aluminum: .33, zinc: .31, brass: .28, dlc_steel: .22, ceramic: .3, rubber: .85 };
const PLASTIC = new Set(['abs', 'pc', 'pom', 'nylon', 'resin', 'pla', 'petg']);

function initViewer() {
  const canvas = $('#gl');
  V.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  V.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  V.renderer.localClippingEnabled = true;
  V.renderer.shadowMap.enabled = true;
  V.renderer.shadowMap.type = THREE.VSMShadowMap;
  V.scene = new THREE.Scene();
  V.scene.environment = new THREE.PMREMGenerator(V.renderer).fromScene(new RoomEnvironment(), .02).texture;
  V.renderer.toneMapping = THREE.ACESFilmicToneMapping;
  V.renderer.toneMappingExposure = 1.05;
  V.camera = V.persp = new THREE.PerspectiveCamera(35, 1, 1, 5000);
  V.camera.position.set(80, 70, 90);
  V.controls = new OrbitControls(V.camera, canvas);
  V.controls.enableDamping = true;
  V.controls.addEventListener('change', () => { V.dirty = true; });
  V.scene.add(new THREE.HemisphereLight(0xeef3ff, 0x5b6170, .9));
  const d = new THREE.DirectionalLight(0xfff6ea, 2.6); d.position.set(70, 160, 60); d.castShadow = true;
  d.shadow.mapSize.set(2048, 2048); d.shadow.radius = 6; d.shadow.blurSamples = 16; d.shadow.bias = -.0004; d.shadow.normalBias = .02;
  V.scene.add(d, d.target); V.key = d;
  const d2 = new THREE.DirectionalLight(0xdfe8ff, .8); d2.position.set(-90, 50, -70); V.scene.add(d2);
  const rim = new THREE.DirectionalLight(0xffffff, 1.1); rim.position.set(-20, 60, -140); V.scene.add(rim);
  fitShadow(60);
  V.world = new THREE.Group(); V.world.rotation.x = -Math.PI / 2; V.scene.add(V.world);
  V.loader = new GLTFLoader();
  V.glb = new Map();
  V.clip = [new THREE.Plane(new THREE.Vector3(0, 0, -1), 0)];
  new ResizeObserver(resize).observe($('#viewport'));
  V.tc = new TransformControls(V.camera, canvas);
  V.tc.setSpace('local'); V.tc.setSize(.8);
  V.tc.addEventListener('change', () => { V.dirty = true; });
  V.tc.addEventListener('dragging-changed', e => { V.controls.enabled = !e.value; if (e.value) V.tcStart = V.tc.object?.position.clone(); else { V.tcJust = performance.now(); commitMove(); } });
  V.scene.add(V.tc);
  canvas.addEventListener('pointerdown', e => { V.down = [e.clientX, e.clientY]; });
  canvas.addEventListener('pointerup', e => { if (!V.down || Math.hypot(e.clientX - V.down[0], e.clientY - V.down[1]) > 4 || performance.now() - (V.tcJust || 0) < 200 || V.tc.dragging) return; pick(e); });
  $('#navgizmo').addEventListener('click', e => {
    const r = e.target.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const hit = gizmoPoints().reverse().find(p => Math.hypot(p.x - mx, p.y - my) < r.width / 5);
    if (!hit) return;
    V.cam = 'free';
    const d = hit.dir[1] === 1 ? [0, 1, .0001] : hit.dir[1] === -1 ? [0, -1, .0001] : hit.dir;
    if (V.beyGroup) frame(new THREE.Box3().setFromObject(V.beyGroup), 1.9, d);
    else { const t = V.controls.target, dist = V.camera.position.distanceTo(t); V.camera.position.copy(t).add(new THREE.Vector3(...d).normalize().multiplyScalar(dist)); V.dirty = true; }
  });
  V.tl = new Timeline({ lanes: $('#tl-lanes'), graphs: $('#tl-graphs'), colors: [], onSeek: t => { V.t = t; setPlaying(false); applyFrame(); } });
  resize();
  let last = performance.now();
  V.renderer.setAnimationLoop(now => {
    const dt = Math.min(.1, (now - last) / 1000); last = now;
    if (V.replay && V.playing) stepPlayback(dt);
    if (V.spinning && V.beyGroup) V.beyGroup.rotation.z += dt * 2;
    const moved = V.controls.update();
    if (!(moved || V.dirty || V.playing || V.spinning || V.turn)) return;
    V.dirty = false;
    if (V.turn) { const k = Math.min(1, (now - V.turn.t0) / (V.turn.dur * 1000)), a = V.turn.a0 + k * Math.PI * 2, t = V.controls.target; V.camera.position.set(t.x + V.turn.r * Math.cos(a), V.turn.y, t.z + V.turn.r * Math.sin(a)); V.camera.lookAt(t); if (k >= 1) { const r = V.turn.rec; V.turn = null; r.stop(); } }
    V.renderer.render(V.scene, V.camera);
    drawGizmo(); placeLabels();
  });
}

const GZ = [['X', [1, 0, 0], '#e5484d'], ['Y', [0, 0, -1], '#46a758'], ['Z', [0, 1, 0], '#3e7bfa']];
function gizmoPoints() {
  const cv = $('#navgizmo'), r = cv.clientWidth / 2, q = V.camera.quaternion.clone().invert(), out = [];
  for (const [n, d, c] of GZ) for (const sgn of [1, -1]) {
    const v = new THREE.Vector3(...d).multiplyScalar(sgn).applyQuaternion(q);
    out.push({ n: (sgn < 0 ? '-' : '') + n, dir: d.map(x => x * sgn), c, x: r + v.x * r * .66, y: r - v.y * r * .66, z: v.z, pos: sgn > 0 });
  }
  return out.sort((a, b) => a.z - b.z);
}
function drawGizmo() {
  const cv = $('#navgizmo'); if (!cv || !cv.clientWidth) return;
  const dpr = devicePixelRatio || 1, w = cv.clientWidth;
  if (cv.width !== w * dpr) { cv.width = cv.height = w * dpr; }
  const x = cv.getContext('2d'); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, w, w);
  x.font = `600 ${Math.round(w / 9)}px "Source Sans 3", system-ui`; x.textAlign = 'center'; x.textBaseline = 'middle';
  for (const p of gizmoPoints()) {
    if (p.pos) { x.strokeStyle = p.c; x.lineWidth = 2; x.beginPath(); x.moveTo(w / 2, w / 2); x.lineTo(p.x, p.y); x.stroke(); }
    x.fillStyle = p.pos ? p.c : p.c + '66'; x.beginPath(); x.arc(p.x, p.y, w / (p.pos ? 9 : 12), 0, 7); x.fill();
    if (p.pos) { x.fillStyle = '#0b0d10'; x.fillText(p.n, p.x, p.y + .5); }
  }
}

function resize() {
  const el = $('#viewport'); const w = el.clientWidth, h = el.clientHeight;
  if (!w || !h) return;
  V.renderer.setSize(w, h, false); V.persp.aspect = w / h; V.persp.updateProjectionMatrix();
  if (V.ortho) { const H = V.orthoH || 50; Object.assign(V.ortho, { left: -H * w / h, right: H * w / h, top: H, bottom: -H }); V.ortho.updateProjectionMatrix(); }
  V.dirty = true;
  drawChart();
}

function clearWorld() {
  V.dirty = true;
  V.tc.detach();
  V.world.clear(); V.replay = null; V.chart = null; V.beyGroup = null; V.partObjs = null; V.playing = false; V.recorder?.stop(); V.recorder = null;
  V.bovl = null; V.mobj = null; V.hasLook = false; clearLabels();
  $('#bt-panel').hidden = true; $('#tl-empty').hidden = false; $('#hud').innerHTML = '';
  renderViewBar(); renderSelBar(); syncTools?.();
}

async function loadGLB(id) {
  const key = id + ':' + (S.version[id] || 0);
  if (!V.glb.has(key)) {
    V.glb.set(key, (async () => {
      const r = await call('GET', `beys/${encodeURIComponent(id)}/model.glb`, undefined, { raw: true });
      const buf = await r.arrayBuffer();
      return await new Promise((res, rej) => V.loader.parse(buf, '', g => res(g.scene), rej));
    })());
  }
  return (await V.glb.get(key)).clone(true);
}

function fitShadow(r, cx = 0, cz = 0) {
  const c = V.key?.shadow.camera; if (!c) return;
  c.left = -r; c.right = r; c.top = r; c.bottom = -r; c.near = 1; c.far = 600; c.updateProjectionMatrix();
  V.key.target.position.set(cx, 0, cz); V.key.position.set(cx + 70, 160, cz + 60); V.dirty = true;
}
function groundCatcher(r) {
  const m = new THREE.Mesh(new THREE.CircleGeometry(r, 96), new THREE.ShadowMaterial({ color: 0x000000, opacity: .32 }));
  m.receiveShadow = true; m.position.z = .01; m.raycast = () => {}; m.userData.ground = true;
  return m;
}
function shade(o, cast = true, receive = true) { o.traverse(c => { if (c.isMesh) { c.castShadow = cast; c.receiveShadow = receive; } }); }

function creased(g, deg = 35) {
  g = g.index ? g.toNonIndexed() : g;
  const A = g.attributes.position, n = A.count, P = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { P[i * 3] = A.getX(i); P[i * 3 + 1] = A.getY(i); P[i * 3 + 2] = A.getZ(i); }
  const F = new Float32Array(n * 3), N = new Float32Array(n * 3), cos = Math.cos(deg * Math.PI / 180), at = new Map();
  const v = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3();
  for (let t = 0; t < n; t += 3) {
    a.fromArray(P, (t + 1) * 3).sub(v.fromArray(P, t * 3)); b.fromArray(P, (t + 2) * 3).sub(v); a.cross(b).normalize();
    for (let k = 0; k < 3; k++) { F[(t + k) * 3] = a.x; F[(t + k) * 3 + 1] = a.y; F[(t + k) * 3 + 2] = a.z; const key = `${P[(t + k) * 3].toFixed(4)},${P[(t + k) * 3 + 1].toFixed(4)},${P[(t + k) * 3 + 2].toFixed(4)}`; (at.get(key) || at.set(key, []).get(key)).push(t + k); }
  }
  for (const list of at.values()) for (const i of list) {
    let x = 0, y = 0, z = 0;
    for (const j of list) if (F[i * 3] * F[j * 3] + F[i * 3 + 1] * F[j * 3 + 1] + F[i * 3 + 2] * F[j * 3 + 2] > cos) { x += F[j * 3]; y += F[j * 3 + 1]; z += F[j * 3 + 2]; }
    const l = Math.hypot(x, y, z) || 1; N[i * 3] = x / l; N[i * 3 + 1] = y / l; N[i * 3 + 2] = z / l;
  }
  g.setAttribute('normal', new THREE.BufferAttribute(N, 3));
  return g;
}

function paint(group, cfg, beyColor, highlight) {
  V.dirty = true;
  const meshes = []; group.traverse(o => { if (o.isMesh && !o.userData.cap) meshes.push(o); });
  meshes.forEach(o => {
    if (!o.userData.creased) { o.userData.orig = o.material?.map || o.material?.vertexColors ? o.material : null; if (o.userData.orig) V.hasLook = true; o.geometry = creased(o.geometry); o.userData.creased = true; }
    let node = o; while (node.parent && node.parent !== group && !(cfg.parts || {})[node.name]) node = node.parent;
    const spec = (cfg.parts || {})[node.name] || {};
    const mat = typeof spec.material === 'string' ? spec.material : 'custom';
    const plastic = PLASTIC.has(mat) || mat === 'custom';
    const color = plastic ? new THREE.Color(beyColor) : new THREE.Color(MATCOL[mat] ?? 0x9aa0a6);
    if (mat === 'pom' || mat === 'nylon') color.lerp(new THREE.Color(0xffffff), .65);
    const xray = V.display === 'xray' && !V.replay;
    const metal = !plastic && mat !== 'ceramic' && mat !== 'rubber', clear = mat === 'pc' && !xray && V.display !== 'wire';
    if (clear) color.lerp(new THREE.Color(0xffffff), .45);
    if (V.display === 'original' && o.userData.orig && !V.replay) {
      o.material = o.userData.orig.clone();
      Object.assign(o.material, { side: V.section ? THREE.FrontSide : THREE.DoubleSide, clippingPlanes: V.section ? V.clip : null, emissive: new THREE.Color(highlight && node.name === highlight ? 0x6a5cff : 0), emissiveIntensity: highlight && node.name === highlight ? .45 : 0 });
    } else o.material = new THREE.MeshPhysicalMaterial({
      color, metalness: metal ? 1 : 0, roughness: plastic ? (clear ? .08 : .36) : MATROUGH[mat] ?? .3,
      clearcoat: plastic && !clear ? .55 : mat === 'ceramic' ? .4 : 0, clearcoatRoughness: .18, envMapIntensity: metal ? 1.35 : 1,
      transmission: clear ? .9 : 0, thickness: clear ? 1.6 : 0, ior: 1.585, attenuationColor: clear ? color : new THREE.Color(1, 1, 1), attenuationDistance: clear ? 14 : Infinity,
      specularIntensity: plastic ? .6 : 1, sheen: mat === 'rubber' ? .3 : 0,
      transparent: xray, opacity: xray ? .22 : 1, depthWrite: !xray, side: V.section ? THREE.FrontSide : THREE.DoubleSide,
      wireframe: V.display === 'wire' && !V.replay,
      emissive: highlight && node.name === highlight ? new THREE.Color(0x6a5cff) : new THREE.Color(0), emissiveIntensity: highlight && node.name === highlight ? .45 : .18,
      clippingPlanes: V.section ? V.clip : null,
    });
    o.userData.part = node.name;
    o.castShadow = !xray; o.receiveShadow = !xray;
    for (const c of [...o.children]) if (c.userData.cap) o.remove(c);
    if (V.section && !V.replay) {
      const cap = new THREE.Mesh(o.geometry, new THREE.MeshBasicMaterial({ color: color.clone().multiplyScalar(.55), side: THREE.BackSide, clippingPlanes: V.clip }));
      cap.userData.cap = true; cap.raycast = () => {}; o.add(cap);
    }
  });
}

async function showBey(id, cfg) {
  clearWorld();
  try {
    const g = await loadGLB(id);
    if (S.id !== id || S.tab === 'battle' && S.battle?.replayOn) return;
    clearWorld(); updateClip();
    paint(g, cfg, S.lib.colors[0], S.highlight);
    if (V.display === 'original' && !V.hasLook) V.display = 'shaded';
    V.beyGroup = new THREE.Group(); V.beyGroup.add(g); V.world.add(V.beyGroup);
    const grid = new THREE.GridHelper(120, 24, 0x6b7280, 0x40454c); grid.rotation.x = Math.PI / 2; grid.material.transparent = true; grid.material.opacity = .32; grid.material.depthWrite = false; V.world.add(grid); V.grid = grid;
    V.world.add(groundCatcher(90)); fitShadow(45);
    const ring = new THREE.Mesh(new THREE.RingGeometry(22.3, 22.5, 128), new THREE.MeshBasicMaterial({ color: 0x5b8cff, transparent: true, opacity: .55, side: THREE.DoubleSide }));
    V.world.add(ring);
    V.nodes = {};
    for (const n of Object.keys(cfg.parts || {})) { const o = g.getObjectByName(n); if (o) { o.userData.base = o.position.clone(); V.nodes[n] = o; o.visible = !V.hidden.has(n); } }
    if (V.sel && !V.nodes[V.sel]) V.sel = null;
    applyExplode(); updateClip();
    if (!V.framedId || V.framedId !== id) { frame(new THREE.Box3().setFromObject(g)); V.framedId = id; }
    await designOverlays(id);
    if (V.moving && V.sel) V.tc.attach(V.nodes[V.sel]);
    renderViewBar(); renderSelBar(); drawMeasure(); syncTools(); renderStatusBar();
  } catch (e) { $('#hud').innerHTML = `<div class="row error-box">${esc(e.message)}</div>`; }
}

function frame(box, k = 1.9, dir) {
  const c = box.getCenter(new THREE.Vector3()), s = box.getSize(new THREE.Vector3()).length() || 50;
  const d = dir ? new THREE.Vector3(...dir) : V.camera.position.clone().sub(V.controls.target);
  if (d.lengthSq() < 1e-9) d.set(.8, .65, .9);
  V.controls.target.copy(c);
  V.camera.position.copy(c).add(d.normalize().multiplyScalar(s * k));
  V.dirty = true;
  V.persp.near = s / 100; V.persp.far = s * 50; V.persp.updateProjectionMatrix();
  if (V.ortho) { V.orthoH = s * k * .33; V.ortho.zoom = 1; V.ortho.near = -s * 50; V.ortho.far = s * 50; resize(); }
}

function fitView() {
  if (V.replay) { const s = V.stadiumS; frame(new THREE.Box3(new THREE.Vector3(-s.radius, -s.radius, 0), new THREE.Vector3(s.radius, s.radius, s.depth + s.wall)).applyMatrix4(V.world.matrixWorld), 1.15); }
  else if (V.beyGroup) frame(new THREE.Box3().setFromObject(V.beyGroup));
}

function setView(v) { V.cam = 'free'; const box = V.beyGroup ? new THREE.Box3().setFromObject(V.beyGroup) : null; if (box) frame(box, 1.9, VIEWS[v]); else if (V.replay) { const t = V.controls.target, d = V.camera.position.distanceTo(t); V.camera.position.copy(t).add(new THREE.Vector3(...VIEWS[v]).normalize().multiplyScalar(d)); V.dirty = true; } }

function setOrtho(on) {
  const t = V.controls.target, dist = V.camera.position.distanceTo(t), el = $('#viewport');
  V.orthoOn = on;
  if (on) {
    V.orthoH = dist * Math.tan(THREE.MathUtils.degToRad(V.persp.fov / 2));
    V.ortho = V.ortho || new THREE.OrthographicCamera();
    V.ortho.near = -dist * 50; V.ortho.far = dist * 50; V.ortho.zoom = 1;
    V.ortho.position.copy(V.camera.position); V.ortho.quaternion.copy(V.camera.quaternion);
    V.camera = V.ortho;
  } else { V.persp.position.copy(V.camera.position); V.camera = V.persp; }
  V.controls.object = V.camera; V.tc.camera = V.camera; V.controls.update(); resize(); renderViewBar();
  if (el) V.dirty = true;
}

function updateClip() {
  V.section = !!V.secAxis && !V.replay;
  if (V.secAxis) V.clip[0].set(new THREE.Vector3(...SEC_N[V.secAxis]), V.secOff);
  V.dirty = true;
}

function setSection(axis) {
  V.secAxis = axis;
  const sm = S.bey?.summary;
  V.secOff = axis === 'z' ? +(sm?.height / 2 || 5).toFixed(1) : 0;
  updateClip(); repaint(); renderViewBar(); syncTools();
}

function setDisplay(d) { V.display = d; repaint(); renderViewBar(); }

function repaint() { if (V.beyGroup) paint(V.beyGroup.children[0], S.cfg, S.lib.colors[0], S.highlight); V.dirty = true; }

function applyExplode() {
  if (!V.nodes) return;
  const order = Object.entries(V.nodes).map(([n, o]) => { o.position.copy(o.userData.base); return [n, new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3()).y]; }).sort((a, b) => a[1] - b[1]);
  order.forEach(([n], i) => { V.nodes[n].position.z = V.nodes[n].userData.base.z + i * V.explode * 14; });
  V.dirty = true;
}

async function designOverlays(id) {
  if (!V.beyGroup) return;
  for (const o of [...V.beyGroup.children]) if (o.userData.overlay) V.beyGroup.remove(o);
  if (V.ov.com && S.props?.id === id) {
    const T = S.props.data.total, g = new THREE.Group(); g.userData.overlay = true;
    const c = new THREE.Vector3(...T.com);
    const ball = new THREE.Mesh(new THREE.SphereGeometry(1.3, 20, 14), new THREE.MeshBasicMaterial({ color: 0xff3b6b, depthTest: false }));
    ball.position.copy(c); ball.renderOrder = 10; g.add(ball);
    const L = (T.radius || 20) * 1.1, cols = [0xe5484d, 0x30a46c, 0x3e63dd];
    T.axes.forEach((a, i) => {
      const v = new THREE.Vector3(...a).normalize().multiplyScalar(L);
      const geo = new THREE.BufferGeometry().setFromPoints([c.clone().sub(v), c.clone().add(v)]);
      const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: cols[i], depthTest: false })); line.renderOrder = 10; g.add(line);
    });
    V.beyGroup.add(g);
  }
  dimsOverlay();
  if (V.ov.collision) {
    try {
      const key = 'col:' + id + ':' + (S.version[id] || 0);
      if (!V.glb.has(key)) V.glb.set(key, (async () => { const r = await call('GET', `beys/${encodeURIComponent(id)}/collision.glb`, undefined, { raw: true }); const buf = await r.arrayBuffer(); return await new Promise((res, rej) => V.loader.parse(buf, '', x => res(x.scene), rej)); })());
      const g = (await V.glb.get(key)).clone(true);
      if (!V.beyGroup) return;
      g.userData.overlay = true;
      g.traverse(o => { if (o.isMesh) { o.raycast = () => {}; o.material = new THREE.MeshBasicMaterial({ color: /contact/.test(o.name + o.parent?.name) ? 0x00b37e : 0xff8a00, wireframe: true, transparent: true, opacity: .75, depthTest: false }); o.renderOrder = 9; } });
      V.beyGroup.add(g);
    } catch (e) { status('Collision view: ' + e.message); }
  }
  V.dirty = true;
}

function placeLabels() {
  for (const l of V.labels || []) {
    if (!V.beyGroup) { l.el.hidden = true; continue; }
    const v = V.beyGroup.localToWorld(l.pos.clone()).project(V.camera), el = $('#viewport');
    l.el.hidden = v.z > 1;
    l.el.style.transform = `translate(${(v.x + 1) / 2 * el.clientWidth}px, ${(1 - v.y) / 2 * el.clientHeight}px) translate(-50%, -50%)`;
  }
}
function clearLabels() { for (const l of V.labels || []) l.el.remove(); V.labels = []; }
function addLabel(pos, text) { const el = document.createElement('div'); el.className = 'dim-label'; el.textContent = text; $('#viewport').append(el); (V.labels ||= []).push({ pos, el }); }

function dimsOverlay() {
  clearLabels();
  const sm = S.bey?.summary; if (!V.ov.dims || !sm || !V.beyGroup) return;
  const g = new THREE.Group(); g.userData.overlay = true;
  const R = sm.diameter / 2, H = sm.height, mat = new THREE.LineBasicMaterial({ color: 0xffb000, depthTest: false });
  const seg = pts => { const l = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts.map(p => new THREE.Vector3(...p))), mat); l.renderOrder = 12; g.add(l); };
  const zt = H + 4, xr = R + 5;
  seg([[-R, 0, zt], [R, 0, zt], [-R, 0, zt - 2], [-R, 0, zt + 2], [R, 0, zt - 2], [R, 0, zt + 2], [-R, 0, H], [-R, 0, zt + 2], [R, 0, H], [R, 0, zt + 2]]);
  seg([[xr, 0, 0], [xr, 0, H], [xr - 2, 0, 0], [xr + 2, 0, 0], [xr - 2, 0, H], [xr + 2, 0, H], [R, 0, H], [xr + 2, 0, H], [R * .6, 0, 0], [xr + 2, 0, 0]]);
  const cz = sm.com?.[2];
  if (cz != null) { seg([[-R * .5, 0, cz], [R * .5, 0, cz]]); addLabel(new THREE.Vector3(-R * .5 - 6, 0, cz), `CoM ${fmt(cz, 1)}`); }
  addLabel(new THREE.Vector3(0, 0, zt + 3), `Ø ${fmt(sm.diameter, 2)} mm`);
  addLabel(new THREE.Vector3(xr + 9, 0, H / 2), `${fmt(H, 2)} mm`);
  V.beyGroup.add(g); V.dirty = true;
}

function viewportPNG() {
  if (!V.beyGroup && !V.replay) return null;
  V.renderer.render(V.scene, V.camera);
  try { return $('#gl').toDataURL('image/png'); } catch { return null; }
}

async function exportReport() {
  if (!S.id) { status('Open a bey first'); return; }
  status('Building report…');
  const jobs = [S.battle?.result?.job, S.labResult?.job].filter(Boolean), img = viewportPNG();
  const r = await call('POST', `beys/${encodeURIComponent(S.id)}/report`, { jobs, images: img ? { '3D view': img } : undefined }, { raw: true });
  download(`${S.id}-report.html`, await r.blob());
  status(`Report saved${jobs.length ? `, ${jobs.length} result section${jobs.length > 1 ? 's' : ''}` : ''}`);
}

async function shareBey() {
  if (!S.id) { status('Open a bey first'); return; }
  const img = viewportPNG();
  const r = await call('POST', `beys/${encodeURIComponent(S.id)}/pack`, img ? { thumbnail: img } : {}, { raw: true });
  download(`${S.id}.bey`, await r.blob());
  status(`Saved ${S.id}.bey`);
}

function exportImage() {
  V.renderer.render(V.scene, V.camera);
  $('#gl').toBlob(b => { download(`${S.id || 'beysim'}-${V.replay ? 'battle' : 'view'}.png`, b); status('Image saved'); });
}

function exportTurntable() {
  if (!V.beyGroup || V.replay) { status('Open a bey in the 3D view first'); return; }
  const types = ['video/mp4;codecs=avc1', 'video/webm;codecs=vp9', 'video/webm', 'video/mp4'].filter(t => window.MediaRecorder?.isTypeSupported?.(t));
  if (!types.length) { status('This browser cannot record video.'); return; }
  const mr = new MediaRecorder($('#gl').captureStream(60), { mimeType: types[0], videoBitsPerSecond: 12e6 }), chunks = [];
  mr.ondataavailable = e => e.data.size && chunks.push(e.data);
  mr.onstop = () => { download(`${S.id}-turntable.${types[0].includes('mp4') ? 'mp4' : 'webm'}`, new Blob(chunks, { type: types[0] })); status('Turntable video saved'); V.controls.enabled = true; };
  const t = V.controls.target, p = V.camera.position;
  V.turn = { t0: performance.now(), dur: 6, r: Math.hypot(p.x - t.x, p.z - t.z), y: p.y, a0: Math.atan2(p.z - t.z, p.x - t.x), rec: mr };
  V.controls.enabled = false; mr.start(); status('Recording a 6 second turntable…');
}

function setTheme(t) { if (t === 'light') document.documentElement.dataset.theme = 'light'; else delete document.documentElement.dataset.theme; lsSet('beysim.theme', t); V.tl?.draw(); drawChart(); renderViewBar(); V.dirty = true; }

async function loadProps() {
  if (!S.id) return;
  const id = S.id, v = S.version[id] || 0;
  if (S.props?.id === id && S.props.v === v) return S.props.data;
  const data = await call('GET', `beys/${encodeURIComponent(id)}/properties`);
  S.props = { id, v, data };
  return data;
}

function partAt(e) {
  const r = $('#gl').getBoundingClientRect();
  const ndc = new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1);
  const rc = new THREE.Raycaster(); rc.setFromCamera(ndc, V.camera);
  const hits = rc.intersectObject(V.beyGroup, true).filter(h => h.object.visible && h.object.userData.part && !h.object.userData.cap && (!V.section || V.clip[0].distanceToPoint(h.point) >= 0));
  return hits[0] || null;
}

function pick(e) {
  if (!V.beyGroup || V.replay) return;
  const h = partAt(e);
  if (V.measure) {
    if (!h) return;
    if (V.mpts.length >= 2) V.mpts = [];
    V.mpts.push(V.beyGroup.worldToLocal(h.point.clone()));
    drawMeasure(); return;
  }
  selectPart(h ? h.object.userData.part : null);
}

function selectPart(name) {
  V.sel = name; S.highlight = name;
  if (name) { S.open.add(name); S.propTab = 'part'; }
  if (!name || !V.moving) V.tc.detach();
  if (name && V.moving && V.nodes?.[name]) V.tc.attach(V.nodes[name]);
  repaint(); renderSelBar(); renderRail(); renderProps(); renderStatusBar();
  if (name && DOCK && !DOCK.isOpen('props') && S.tab === 'design') DOCK.show('props');
  if (panelOpen('library')) renderLibrary(P('library'));
  if (panelOpen('features')) renderMod('features');
}

function drawMeasure() {
  if (!V.beyGroup) return;
  if (V.mobj) { V.beyGroup.remove(V.mobj); V.mobj = null; }
  const hud = $('#hud'); $$('.measure', hud).forEach(x => x.remove());
  if (!V.measure || !V.mpts.length) { V.dirty = true; return; }
  const g = new THREE.Group(); g.userData.overlay = true;
  for (const p of V.mpts) { const m = new THREE.Mesh(new THREE.SphereGeometry(.7, 12, 8), new THREE.MeshBasicMaterial({ color: 0xffb000, depthTest: false })); m.position.copy(p); m.renderOrder = 11; g.add(m); }
  if (V.mpts.length === 2) {
    const [a, b] = V.mpts, d = b.clone().sub(a);
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, b]), new THREE.LineBasicMaterial({ color: 0xffb000, depthTest: false })); l.renderOrder = 11; g.add(l);
    hud.insertAdjacentHTML('beforeend', `<div class="row measure"><b>${fmt(d.length(), 2)} mm</b><span class="muted">Δx ${fmt(d.x, 2)} · Δy ${fmt(d.y, 2)} · Δz ${fmt(d.z, 2)}</span></div>`);
  } else hud.insertAdjacentHTML('beforeend', `<div class="row measure"><span class="muted">Click a second point</span></div>`);
  V.mobj = g; V.beyGroup.add(g); V.dirty = true;
}

function commitMove() {
  const o = V.tc.object; if (!o || !V.tcStart || !V.sel) return;
  const d = o.position.clone().sub(V.tcStart);
  if (d.length() < 1e-6) return;
  const spec = S.cfg.parts[V.sel]; if (!spec) return;
  const cur = (spec.shift || [0, 0, 0]).map(x => typeof x === 'number' ? x : 0);
  spec.shift = [cur[0] + d.x, cur[1] + d.y, cur[2] + d.z].map(x => Math.round(x * 1000) / 1000);
  if (spec.shift.every(x => x === 0)) delete spec.shift;
  scheduleSave();
  if (S.tab === 'design') render();
  status(`Moved ${V.sel} by ${fmt(d.x, 2)}, ${fmt(d.y, 2)}, ${fmt(d.z, 2)} mm`);
}

const tog = (k, l, title = '') => `<button class="chip" data-ov="${k}" aria-pressed="${!!V.ov[k]}" ${title ? `title="${esc(title)}"` : ''}>${l}</button>`;

function renderViewBar() {
  const el = $('#vbar'); if (!el) return;
  if (S.tab && !['design', 'check', 'battle'].includes(S.tab)) { el.innerHTML = ''; return; }
  if (V.replay) {
    el.innerHTML = `<label class="sr" for="vb-cam">Camera</label><select id="vb-cam" class="mini">${opt('free', 'Free camera', V.cam)}${V.result.beys.map((n, i) => opt('follow' + i, 'Follow ' + n, V.cam)).join('')}${opt('top', 'Top down', V.cam)}${opt('side', 'Side on', V.cam)}</select>
    <span class="sep" aria-hidden="true"></span>${tog('trails', 'Trails', 'Path each bey has taken')}${tog('vectors', 'Velocity', 'Arrow for each bey\'s travel speed')}${tog('axes', 'Spin axes', 'Shows tilt and wobble')}${tog('hits', 'Hits', 'Contact point and direction of each hit')}
    <span class="sep" aria-hidden="true"></span><button class="chip" data-vb="fit" title="Fit (Z)">Fit</button><button class="chip" data-vb="keys" aria-label="Keyboard shortcuts" title="Keyboard shortcuts (?)">?</button>`;
    return;
  }
  if (!V.beyGroup) { el.innerHTML = ''; return; }
  const sm = S.bey?.summary || {}, R = (sm.diameter || 50) / 2 + 2, H = (sm.height || 20) + 1;
  const [lo, hi] = V.secAxis === 'z' ? [0, H] : [-R, R];
  el.innerHTML = `<div class="seg" role="group" aria-label="View direction">${[['iso', 'Iso', 'I'], ['top', 'Top', 'T'], ['front', 'Front', 'F'], ['side', 'Side', 'S']].map(([k, l, key]) => `<button class="chip" data-view="${k}" title="${l} view (${key})">${l}</button>`).join('')}</div>
  <button class="chip" data-vb="ortho" aria-pressed="${!!V.orthoOn}" title="Orthographic: no perspective, true proportions (P)">Ortho</button>
  <label class="sr" for="vb-display">Display style</label><select id="vb-display" class="mini" title="Display style (W)">${opt('shaded', 'Shaded', V.display)}${opt('wire', 'Wireframe', V.display)}${opt('xray', 'X-ray', V.display)}${V.hasLook ? opt('original', 'Original look', V.display) : ''}</select>
  <label class="sr" for="vb-section">Section cut</label><select id="vb-section" class="mini" title="Section cut (X)">${opt('', 'No section', V.secAxis)}${opt('x', 'Cut on X', V.secAxis)}${opt('y', 'Cut on Y', V.secAxis)}${opt('z', 'Cut at height', V.secAxis)}</select>
  ${V.secAxis ? `<label class="sr" for="vb-secoff">Section position in mm</label><input id="vb-secoff" type="range" class="mini-range" min="${lo.toFixed(1)}" max="${hi.toFixed(1)}" step="0.1" value="${V.secOff}"><span class="mono-num vb-l" id="vb-secval">${fmt(V.secOff, 1)} mm</span>` : ''}
  <span class="sep" aria-hidden="true"></span>
  <label class="vb-l" for="vb-explode">Explode</label><input id="vb-explode" type="range" class="mini-range" min="0" max="1" step="0.01" value="${V.explode}">
  <span class="sep" aria-hidden="true"></span>
  ${tog('dims', 'Dimensions', 'Diameter, height and center of mass height (D)')}${tog('com', 'Mass axes', 'Center of mass and principal axes of inertia (C)')}${tog('collision', 'Collision', 'The convex shapes the physics engine uses, and the tip contact (K)')}
  <button class="chip" data-vb="measure" aria-pressed="${V.measure}" title="Click two points to measure (M)">Measure</button>
  <button class="chip" data-vb="spin" aria-pressed="${!!V.spinning}">Spin</button>
  <button class="chip" data-vb="fit" title="Fit to view (Z)">Fit</button>
  <button class="chip" data-vb="keys" aria-label="Keyboard shortcuts" title="Keyboard shortcuts (?)">?</button>`;
}

function renderSelBar() {
  const el = $('#sel-bar'); if (!el) return;
  const n = V.sel;
  if (V.replay || !V.beyGroup || (!n && !V.hidden.size)) { el.hidden = true; el.innerHTML = ''; return; }
  const p = S.bey?.parts?.find(x => x.name === n);
  el.hidden = false;
  el.innerHTML = (n ? `<b>${esc(n)}</b>${p ? `<span class="muted">${fmt(p.mass, 2)} g</span>` : ''}
    <button class="chip" data-sel="move" aria-pressed="${V.moving}" title="Drag the arrows to move this part (G)">Move</button>
    ${V.moving ? `<label class="sr" for="sel-snap">Move snap</label><select id="sel-snap" class="mini">${[0, .01, .1, .5, 1].map(v => opt(v, v ? `Snap ${v} mm` : 'No snap', V.snap)).join('')}</select>` : ''}
    <button class="chip" data-sel="hide" title="Hide (H)">Hide</button><button class="chip" data-sel="isolate" title="Show only this part">Isolate</button>` : '')
    + (V.hidden.size ? `<button class="chip" data-sel="showall" title="Show all parts (Shift+H)">Show all (${V.hidden.size} hidden)</button>` : '')
    + (n ? `<button class="chip" data-sel="clear" aria-label="Clear the selection" title="Clear (Esc)">✕</button>` : '');
}

function setHidden() { for (const [n, o] of Object.entries(V.nodes || {})) o.visible = !V.hidden.has(n); if (V.sel && V.hidden.has(V.sel)) { V.tc.detach(); } V.dirty = true; renderSelBar(); renderRail(); }

function onSelBar(k) {
  const n = V.sel;
  if (k === 'move') { V.moving = !V.moving; selectPart(n); syncTools(); }
  if (k === 'hide' && n) { V.hidden.add(n); setHidden(); selectPart(null); }
  if (k === 'isolate' && n) { V.hidden = new Set(Object.keys(V.nodes).filter(x => x !== n)); setHidden(); }
  if (k === 'showall') { V.hidden.clear(); setHidden(); }
  if (k === 'clear') selectPart(null);
}

async function onViewBar(k, el) {
  if (k === 'ortho') setOrtho(!V.orthoOn);
  if (k === 'fit') fitView();
  if (k === 'spin') { V.spinning = !V.spinning; renderViewBar(); }
  if (k === 'measure') { V.measure = !V.measure; V.mpts = []; if (V.measure) { V.moving = false; V.tc.detach(); } drawMeasure(); renderViewBar(); renderSelBar(); syncTools(); renderStatusBar(); }
  if (k === 'keys') shortcutsDialog();
}

async function toggleOverlay(k) {
  V.ov[k] = !V.ov[k];
  if (V.replay) { renderViewBar(); applyFrame(); return; }
  if (k === 'com' && V.ov.com) { try { await loadProps(); } catch (e) { status(e.message); } }
  await designOverlays(S.id); renderViewBar();
}

function floorZ(s, r) {
  const R = s.radius, d = s.depth, x = Math.min(Math.max(r / R, 0), 1);
  if (s.shape === 'cone') { const c = .08; return d * (Math.sqrt(x * x + c * c) - c) / (Math.sqrt(1 + c * c) - c); }
  if (s.shape === 'flat') { const e = .25; return x < 1 - e ? 0 : d * (1 - Math.sqrt(Math.max(0, 1 - ((x - 1 + e) / e) ** 2))); }
  return d * x * x;
}

function stadiumMesh(st) {
  const s = Object.assign({}, S.lib.stadiums.classic, typeof st === 'string' ? S.lib.stadiums[st] : (S.lib.stadiums[st?.preset] || {}), typeof st === 'object' ? st : {});
  const g = new THREE.Group();
  const pts = []; for (let i = 0; i <= 64; i++) { const r = s.radius * i / 64; pts.push(new THREE.Vector2(r, floorZ(s, r))); }
  const mat = new THREE.MeshPhysicalMaterial({ color: 0x5f6875, roughness: .42, metalness: 0, clearcoat: .7, clearcoatRoughness: .12, side: THREE.DoubleSide });
  const bowl = new THREE.Mesh(new THREE.LatheGeometry(pts, 128), mat); bowl.rotation.x = Math.PI / 2; g.add(bowl);
  const top = s.depth + s.wall, R2 = s.radius * 1.12;
  const wallPts = [new THREE.Vector2(s.radius, s.depth), new THREE.Vector2(s.radius, top), new THREE.Vector2(R2, top)];
  const wmat = new THREE.MeshPhysicalMaterial({ color: 0x8fa3bd, roughness: .1, metalness: 0, transmission: .7, thickness: 2, ior: 1.5, side: THREE.DoubleSide, transparent: true, opacity: .8 });
  const n = s.pockets || 0, pw = (s.pocket_width || 40) * Math.PI / 180;
  const segs = n ? [...Array(n)].map((_, k) => [2 * Math.PI * k / n + pw / 2, 2 * Math.PI / n - pw]) : [[0, 2 * Math.PI]];
  for (const [a0, len] of segs) { const w = new THREE.Mesh(new THREE.LatheGeometry(wallPts, 48, a0 + Math.PI / 2, len), wmat); w.rotation.x = Math.PI / 2; g.add(w); }
  return { group: g, s };
}

async function stadiumModel(spec) {
  const pr = await call('POST', 'stadium/preview', { spec: spec || 'classic', grid: 160, samples: 241 });
  const g = new THREE.Group(), n = pr.grid.n, ext = pr.grid.extent, R = pr.radius, top = pr.depth + pr.wall, Z = pr.grid.z;
  const sec = pr.section, secZ = r => { let k = 1; while (k < sec.length - 1 && sec[k][0] < r) k++; const [r0, z0] = sec[k - 1], [r1, z1] = sec[k]; return z0 + (z1 - z0) * ((r - r0) / ((r1 - r0) || 1)); };
  const gridZ = (x, y) => { const fx = (x + ext) / (2 * ext) * (n - 1), fy = (y + ext) / (2 * ext) * (n - 1), i = Math.max(0, Math.min(n - 2, Math.floor(fx))), j = Math.max(0, Math.min(n - 2, Math.floor(fy))), u = fx - i, v = fy - j; return (Z[j][i] * (1 - u) + Z[j][i + 1] * u) * (1 - v) + (Z[j + 1][i] * (1 - u) + Z[j + 1][i + 1] * u) * v; };
  const bumpy = (pr.features || []).some(f => f.type === 'bumps');
  const NR = 96, NA = 192, pos = [], idx = [];
  for (let i = 0; i <= NR; i++) for (let k = 0; k <= NA; k++) {
    const r = R * i / NR, a = 2 * Math.PI * k / NA, x = r * Math.cos(a), y = r * Math.sin(a);
    pos.push(x, y, bumpy && r < R * .97 ? Math.max(secZ(r), gridZ(x, y)) : secZ(r));
  }
  for (let i = 0; i < NR; i++) for (let k = 0; k < NA; k++) { const q = i * (NA + 1) + k, w = q + NA + 1; idx.push(q, w, q + 1, q + 1, w, w + 1); }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setIndex(idx); geo.computeVertexNormals();
  const floor = new THREE.Mesh(geo, new THREE.MeshPhysicalMaterial({ color: 0x334055, roughness: .3, metalness: 0, clearcoat: .9, clearcoatRoughness: .1, envMapIntensity: .8, side: THREE.DoubleSide }));
  g.add(floor);
  const pk = (pr.features || []).find(f => f.type === 'pockets'), np = pk?.n || 0;
  const arcs = np ? (pk.centers || [...Array(np)].map((_, k) => 360 * k / np)).map((c, k) => [c, pk.widths?.[k] ?? pk.width ?? 40]) : [];
  const between = gaps => { const g = gaps.map(([c, w]) => [c * Math.PI / 180, w * Math.PI / 180]).sort((a, b) => a[0] - b[0]); return g.length ? g.map(([c, w], k) => { const [c2, w2] = g[(k + 1) % g.length], nx = c2 + (k + 1 === g.length ? 2 * Math.PI : 0); return [c + w / 2, nx - w2 / 2 - c - w / 2]; }) : [[0, 2 * Math.PI]]; };
  const segs = between(arcs);
  const R2 = R * 1.12, edge = secZ(R);
  const wallPts = [new THREE.Vector2(R, edge), new THREE.Vector2(R, top), new THREE.Vector2(R + 2.5, top + 1.2), new THREE.Vector2(R2, top + 1.2), new THREE.Vector2(R2, edge - 4)];
  const wmat = new THREE.MeshPhysicalMaterial({ color: 0x8fb4e8, roughness: .06, metalness: 0, transmission: .82, thickness: 3, ior: 1.49, side: THREE.DoubleSide });
  for (const [a0, len] of segs) { const w = new THREE.Mesh(new THREE.LatheGeometry(wallPts, Math.max(12, Math.round(96 * len / (2 * Math.PI))), a0 - Math.PI / 2, len), wmat); w.rotation.x = Math.PI / 2; g.add(w); }
  const lip = new THREE.Mesh(new THREE.TorusGeometry(R, .6, 10, 192), new THREE.MeshPhysicalMaterial({ color: 0x2b3442, roughness: .4, clearcoat: .6 })); lip.position.z = edge; g.add(lip);
  for (const f of pr.features || []) if (f.type === 'rail') for (const [a0, len] of between(f.gaps || [])) { const t = new THREE.Mesh(new THREE.TorusGeometry(f.r, 1.6, 8, Math.max(12, Math.round(192 * len / (2 * Math.PI))), len), new THREE.MeshPhysicalMaterial({ color: 0x3fbf6a, roughness: .35, clearcoat: .5 })); t.rotation.z = a0; t.position.z = secZ(f.r) + 1.6; g.add(t); }
  for (const f of pr.features || []) if (f.type === 'ridge' && f.r) { const ring = new THREE.Mesh(new THREE.TorusGeometry(f.r, .35, 8, 192), new THREE.MeshBasicMaterial({ color: 0x5b8cff, transparent: true, opacity: .55 })); ring.position.z = secZ(f.r) + .2; g.add(ring); }
  const base = new THREE.Mesh(new THREE.CylinderGeometry(R2 + 6, R2 + 10, 4, 96), new THREE.MeshPhysicalMaterial({ color: 0x1d232c, roughness: .55, clearcoat: .3 })); base.rotation.x = Math.PI / 2; base.position.z = Math.min(0, ...sec.map(p => p[1])) - 3; g.add(base);
  return { group: g, s: { radius: pr.radius, depth: pr.depth, wall: pr.wall }, pr };
}

async function showBattle(result, replay, beyIds, cfgs, stadium) {
  clearWorld();
  let sm; try { sm = await stadiumModel(stadium); } catch { sm = stadiumMesh(stadium); }
  const { group, s } = sm;
  shade(group, false, true); fitShadow(s.radius * 1.15);
  V.world.add(group); V.stadiumS = s; V.replay = replay; updateClip();
  V.partObjs = []; V.beyStart = [];
  for (let i = 0; i < beyIds.length; i++) {
    V.beyStart.push(V.partObjs.length);
    const g = await loadGLB(beyIds[i]);
    paint(g, cfgs[i], S.lib.colors[i % S.lib.colors.length]);
    V.world.add(g);
    for (const name of replay.parts[i]) {
      const o = g.getObjectByName(name);
      if (o) { o.matrixAutoUpdate = true; V.partObjs.push(o); } else V.partObjs.push(null);
    }
    g.position.set(0, 0, 0);
  }
  V.replay = replay; V.result = result; V.t = 0; V.speed = +$('#tp-speed').value; V.cam = 'free';
  $('#bt-panel').hidden = false; $('#tl-empty').hidden = true;
  if (DOCK && !DOCK.isOpen('timeline')) DOCK.show('timeline');
  buildBattleOverlays();
  V.tl.colors = S.lib.colors;
  renderChannels();
  V.tl.setData(result, replay);
  renderViewBar(); renderSelBar(); syncTools?.();
  resize();
  frame(new THREE.Box3(new THREE.Vector3(-s.radius, -s.radius, 0), new THREE.Vector3(s.radius, s.radius, s.depth + s.wall)).applyMatrix4(V.world.matrixWorld), 1.15, [.8, .65, .9]);
  setPlaying(true);
  applyFrame();
}

function renderChannels() {
  const n = V.result?.beys.length || 2;
  $('#tl-graphs').hidden = !V.channels.length;
  $('#chan-bar').innerHTML = '<span class="vb-l">Graphs</span>' + Object.entries(CHANNELS).map(([k, c]) => `<button class="chip" data-chan="${k}" aria-pressed="${V.channels.includes(k)}">${esc(c.label)}</button>`).join('');
  V.tl.channels = V.channels; V.tl.draw();
}

function setPlaying(on) {
  V.playing = on;
  const b = $('#tp-play'); if (!b) return;
  b.setAttribute('aria-label', on ? 'Pause' : 'Play');
  b.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true" width="14" height="14"><path d="${on ? 'M3 2h4v12H3zM9 2h4v12H9z' : 'M4 2v12l10-6z'}" fill="currentColor"/></svg>`;
}

function stepPlayback(dt) {
  const end = V.replay.t.at(-1), lp = V.tl.loop;
  V.t += dt * V.speed;
  if (lp && V.speed > 0 && V.t > lp[1]) { if (V.recorder) { V.t = lp[1]; stopRecording(); } else V.t = lp[0]; }
  if (lp && V.speed < 0 && V.t < lp[0]) V.t = lp[1];
  if (V.t >= end) { V.t = end; setPlaying(false); if (V.recorder) stopRecording(); }
  if (V.t <= 0) { V.t = 0; if (V.speed < 0) setPlaying(false); }
  applyFrame();
}

function seek(t, play = false) { if (!V.replay) return; V.t = Math.max(0, Math.min(V.replay.t.at(-1), t)); setPlaying(play); applyFrame(); }
function stepFrame(n) { if (V.replay) seek(Math.round(V.t * V.replay.fps + n) / V.replay.fps); }
function shuttle(dir) {
  if (!V.replay) return;
  if (dir === 0) { setPlaying(false); return; }
  const mag = Math.abs(V.speed);
  V.speed = V.playing && Math.sign(V.speed) === dir ? dir * Math.min(8, mag * 2) : dir * 1;
  setPlaying(true); status(`Playback ${V.speed}×`);
}

function setLoop(which) {
  if (!V.replay) return;
  const L = V.tl.loop ? [...V.tl.loop] : [0, V.replay.t.at(-1)];
  if (which === 'in') L[0] = V.t; if (which === 'out') L[1] = V.t;
  if (L[1] - L[0] < 1 / V.replay.fps) L[1] = Math.min(V.replay.t.at(-1), L[0] + .5);
  V.tl.loop = which === 'clear' ? null : L;
  const b = $('#tp-loop'); b.setAttribute('aria-pressed', !!V.tl.loop); b.textContent = V.tl.loop ? `Loop ${fmt(V.tl.loop[0], 2)} to ${fmt(V.tl.loop[1], 2)} s` : 'Loop off';
  V.tl.draw();
}

function seriesAt(i, t) {
  const s = V.result.series, f = Math.max(0, Math.min(s.t.length - 1, t / .05)), k = Math.floor(f), k2 = Math.min(s.t.length - 1, k + 1), a = f - k;
  const g = key => s[key][i][k] * (1 - a) + s[key][i][k2] * a;
  return { x: g('x'), y: g('y'), z: g('z'), k };
}

function buildBattleOverlays() {
  const R = V.result, g = new THREE.Group(); V.bovl = g; V.world.add(g);
  const peak = Math.max(1, ...R.impacts.map(h => h.peak));
  V.trails = R.beys.map((_, i) => {
    const s = R.series, pts = new Float32Array(s.t.length * 3);
    s.t.forEach((_, k) => { pts[3 * k] = s.x[i][k]; pts[3 * k + 1] = s.y[i][k]; pts[3 * k + 2] = s.z[i][k] + .5; });
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pts, 3));
    const l = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: S.lib.colors[i % 6], transparent: true, opacity: .8 })); g.add(l); return l;
  });
  const arrow = c => { const a = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(), 10, c, 3, 2); a.traverse(o => { if (o.material) { o.material.depthTest = false; o.renderOrder = 12; } }); g.add(a); return a; };
  V.vel = R.beys.map((_, i) => arrow(S.lib.colors[i % 6]));
  V.axesA = R.beys.map(() => arrow(0x16202b));
  V.hitObjs = R.impacts.map(h => {
    const hg = new THREE.Group(), sz = .35 + .65 * h.peak / peak;
    const m = new THREE.Mesh(new THREE.SphereGeometry(1.6 + 2.4 * sz, 16, 10), new THREE.MeshBasicMaterial({ color: 0xff3b30, transparent: true, depthTest: false })); m.renderOrder = 13; hg.add(m);
    if (h.normal) { const a = new THREE.ArrowHelper(new THREE.Vector3(...h.normal).normalize(), new THREE.Vector3(), 8 + 18 * sz, 0xff3b30, 3, 2); a.traverse(o => { if (o.material) { o.material.depthTest = false; o.material.transparent = true; o.renderOrder = 13; } }); hg.add(a); }
    if (h.pos) hg.position.set(...h.pos);
    hg.userData = { t: h.t_peak ?? h.t, mats: [] }; hg.traverse(o => o.material && hg.userData.mats.push(o.material));
    g.add(hg); return hg;
  });
}

function updateBattleOverlays(f) {
  const R = V.result, t = V.t;
  R.beys.forEach((_, i) => {
    const p = seriesAt(i, t), k = p.k;
    V.trails[i].visible = V.ov.trails; V.trails[i].geometry.setDrawRange(0, k + 1);
    const pos = new THREE.Vector3(p.x, p.y, p.z + 6);
    const q = seriesAt(i, Math.max(0, t - .05)), q2 = seriesAt(i, t + .05), v = new THREE.Vector3(q2.x - q.x, q2.y - q.y, 0);
    const sp = R.series.speed?.[i]?.[k] ?? v.length() / 100;
    V.vel[i].visible = V.ov.vectors && v.lengthSq() > 1e-6;
    if (V.vel[i].visible) { V.vel[i].position.copy(pos); V.vel[i].setDirection(v.normalize()); V.vel[i].setLength(6 + 40 * sp, 3, 2); }
    const fi = f?.[V.beyStart[i]];
    V.axesA[i].visible = V.ov.axes && !!fi;
    if (V.axesA[i].visible) { const qq = new THREE.Quaternion(fi[4], fi[5], fi[6], fi[3]); V.axesA[i].position.set(p.x, p.y, p.z); V.axesA[i].setDirection(new THREE.Vector3(0, 0, 1).applyQuaternion(qq)); V.axesA[i].setLength(34, 4, 2.5); }
  });
  for (const h of V.hitObjs) {
    const d = Math.abs(t - h.userData.t), on = V.ov.hits && d < .3;
    h.visible = on; if (on) h.userData.mats.forEach(m => { m.opacity = 1 - d / .3; });
  }
}

function followCamera() {
  if (V.cam === 'free') return;
  const s = V.stadiumS, c = V.controls, toW = v => V.world.localToWorld(v);
  if (V.cam.startsWith('follow')) {
    const p = seriesAt(+V.cam.slice(6), V.t), tgt = toW(new THREE.Vector3(p.x, p.y, p.z));
    const d = tgt.clone().sub(c.target); c.target.add(d); V.camera.position.add(d);
  } else if (V.cam === 'top') { c.target.set(0, 0, 0); V.camera.position.set(0, s.radius * 3, .01); }
  else if (V.cam === 'side') { c.target.copy(toW(new THREE.Vector3(0, 0, s.depth * .4))); V.camera.position.copy(toW(new THREE.Vector3(0, -s.radius * 2.2, s.depth + s.wall + 8))); }
}

function stopRecording() { const r = V.recorder; V.recorder = null; r?.stop(); $('#tp-video').setAttribute('aria-pressed', 'false'); $('#tp-video').textContent = 'Record video'; }

function recordVideo() {
  if (!V.replay) return;
  if (V.recorder) return stopRecording();
  const types = ['video/mp4;codecs=avc1', 'video/webm;codecs=vp9', 'video/webm', 'video/mp4'].filter(t => window.MediaRecorder?.isTypeSupported?.(t));
  if (!types.length) { status('This browser cannot record video.'); return; }
  const stream = $('#gl').captureStream(60), mr = new MediaRecorder(stream, { mimeType: types[0], videoBitsPerSecond: 12e6 }), chunks = [];
  mr.ondataavailable = e => e.data.size && chunks.push(e.data);
  mr.onstop = () => { const ext = types[0].includes('mp4') ? 'mp4' : 'webm'; download(`battle.${ext}`, new Blob(chunks, { type: types[0] })); status('Video saved'); };
  V.recorder = mr; mr.start();
  $('#tp-video').setAttribute('aria-pressed', 'true'); $('#tp-video').textContent = 'Stop recording';
  if (V.speed < 0) V.speed = 1;
  seek(V.tl.loop ? V.tl.loop[0] : 0, true);
  status('Recording');
}

function exportBattle(kind) {
  if (!V.result) return;
  const k = (S.battle?.watch ?? 0) + 1;
  if (kind === 'csv') download(`battle-${k}.csv`, V.tl.csv(), 'text/csv');
  else download(`battle-${k}.json`, JSON.stringify(V.result, null, 1), 'application/json');
}

function applyFrame() {
  const R = V.replay; if (!R) return;
  V.dirty = true;
  const k = Math.min(R.frames.length - 1, Math.max(0, Math.round(V.t * R.fps)));
  if (V.recorder || V.playing) V.dirty = true;
  const f = R.frames[k];
  V.partObjs.forEach((o, i) => { if (!o || !f[i]) return; const v = f[i]; o.position.set(v[0] * 1000, v[1] * 1000, v[2] * 1000); o.quaternion.set(v[4], v[5], v[6], v[3]); });
  updateBattleOverlays(f); followCamera();
  $('#tp-time').textContent = V.t.toFixed(3) + ' s';
  $('#tp-frame').textContent = `frame ${k + 1} of ${R.frames.length}`;
  V.tl.setTime(V.t);
  const res = V.result, si = Math.min(res.series.t.length - 1, Math.round(V.t / .05));
  $('#hud').innerHTML = res.beys.map((n, i) => {
    const el = res.eliminations.find(e => e.bey === i && e.t <= V.t + .05);
    return `<div class="row"><span class="sw" style="background:${S.lib.colors[i % 6]}"></span><span>${esc(n)}</span><span class="big">${(res.series.rpm[i][si] ?? 0).toLocaleString()}</span><span class="muted">rpm</span>${el ? `<span class="badge fail">${esc(el.how)}</span>` : ''}</div>`;
  }).join('') + (V.t >= R.t.at(-1) - .02 ? `<div class="row"><b>${res.winner == null ? 'Draw' : esc(res.beys[res.winner]) + ' wins'}</b><span class="muted">${esc(res.finish)} at ${res.time} s</span></div>` : '');
}

function drawChart() {
  const c = $('#chart'); $('#chart-empty').hidden = !!V.chart || !!LC.charts.length; c.hidden = !V.chart; if (!V.chart) return;
  if (DOCK && !DOCK.isOpen('chart') && S.tab === 'lab') DOCK.show('chart');
  const dpr = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
  c.width = w * dpr; c.height = h * dpr;
  const x = c.getContext('2d'); x.scale(dpr, dpr); x.clearRect(0, 0, w, h);
  const css = getComputedStyle(document.documentElement);
  const ink = css.getPropertyValue('--muted').trim(), rule = css.getPropertyValue('--rule').trim();
  const { t, ys, names, label } = V.chart;
  const L = 52, Rm = 12, T = 12, B = 24, tmax = Math.max(...t.map(a => Array.isArray(a) ? a.at(-1) : a)) || 1;
  const ymax = Math.max(1, ...ys.flat()) * 1.05;
  x.font = '12px "Source Sans 3", system-ui'; x.fillStyle = ink; x.strokeStyle = rule; x.lineWidth = 1;
  for (let i = 0; i <= 4; i++) { const yy = T + (h - T - B) * i / 4; x.beginPath(); x.moveTo(L, yy); x.lineTo(w - Rm, yy); x.stroke(); x.fillText(Math.round(ymax * (1 - i / 4)).toLocaleString(), 4, yy + 4); }
  x.fillText(label, 4, h - 6); x.fillText(fmt(tmax, 0) + ' s', w - Rm - 30, h - 6); x.fillText('0', L, h - 6);
  ys.forEach((y, i) => {
    const tt = Array.isArray(t[0]) ? t[i] : t;
    x.strokeStyle = S.lib.colors[i % 6]; x.lineWidth = 2; x.beginPath();
    y.forEach((v, j) => { const px = L + (w - L - Rm) * tt[j] / tmax, py = T + (h - T - B) * (1 - v / ymax); j ? x.lineTo(px, py) : x.moveTo(px, py); });
    x.stroke();
  });
}

/* ---------- data ---------- */
async function refreshBeys() { S.beys = await call('GET', 'beys'); renderRail(); }

const EYE = on => `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M1 8s2.6-5 7-5 7 5 7 5-2.6 5-7 5-7-5-7-5z" fill="none" stroke="currentColor" stroke-width="1.4"/>${on ? '<circle cx="8" cy="8" r="2.3" fill="currentColor"/>' : '<path d="M2 14L14 2" stroke="currentColor" stroke-width="1.4"/>'}</svg>`;
function partSwatch(spec) { const mat = typeof spec.material === 'string' ? spec.material : 'custom'; return PLASTIC.has(mat) || mat === 'custom' ? S.lib.colors[0] : '#' + (MATCOL[mat] ?? 0x9aa0a6).toString(16).padStart(6, '0'); }
function renderRail() {
  const f = $('#bey-filter').value.toLowerCase();
  $('#bey-list').innerHTML = S.beys.filter(b => !f || b.name.toLowerCase().includes(f) || b.id.includes(f)).map(b => {
    const cur = b.id === S.id && S.cfg;
    const parts = cur ? Object.entries(S.cfg.parts || {}).map(([n, spec]) => {
      const pm = S.bey?.parts?.find(x => x.name === n), mech = mechOf(spec), tip = spec.role === 'tip' || (S.lib.templates[spec.template]?.role === 'tip' && spec.role !== 'none');
      return `<li><div class="node ${V.hidden.has(n) ? 'hidden-part' : ''}" data-pnode="${esc(n)}" role="treeitem" tabindex="0" aria-selected="${V.sel === n}"><span class="sw" style="background:${partSwatch(spec)}"></span><span class="nm">${esc(n)}</span>${tip ? '<span class="badge ok" title="Tip: touches the floor">tip</span>' : ''}${mech !== 'fixed' ? `<span class="badge warn" title="Mechanism: ${mech}">${mech}</span>` : ''}${spec.file ? '<span class="badge" title="Imported CAD file">CAD</span>' : ''}<span class="pm" data-mass-of="${esc(n)}">${pm ? fmt(pm.mass, 2) + ' g' : ''}</span><button class="eye" data-eye="${esc(n)}" aria-pressed="${!V.hidden.has(n)}" aria-label="${V.hidden.has(n) ? 'Show' : 'Hide'} ${esc(n)}" title="${V.hidden.has(n) ? 'Show' : 'Hide'}">${EYE(!V.hidden.has(n))}</button></div></li>`;
    }).join('') : '';
    return `<li><button class="bey-row" data-bey="${esc(b.id)}" aria-current="${b.id === S.id}" aria-expanded="${!!cur}"><span class="caret" aria-hidden="true">${cur ? '▼' : '▶'}</span><span class="nm">${esc(b.name)}</span><span class="meta">${b.error ? 'error' : b.parts + ' parts'}</span></button>${cur ? `<ul role="group">${parts}</ul><div class="tree-actions"><button class="chip" data-act="add-part">Add part</button><button class="chip" data-act="upload">Add CAD</button><button class="chip" data-act="swap">Swap stock</button></div>` : ''}</li>`;
  }).join('') || `<li class="muted" style="padding:10px">No beys match.</li>`;
}

async function selectBey(id) {
  if (S.id !== id) { S.undo = []; S.redo = []; V.sel = null; S.highlight = null; V.hidden.clear(); V.mpts = []; V.moving = false; }
  S.id = id; S.saveError = null; renderRail();
  if (V.replay && S.tab !== 'battle') clearWorld();
  S.link = await call('GET', `beys/${encodeURIComponent(id)}/link`).then(x => ({ ...x, id })).catch(() => null); LK.seq[id] = S.link?.events.at(-1)?.seq ?? 0;
  try { S.bey = await call('GET', `beys/${encodeURIComponent(id)}`); S.cfg = clone(S.bey.cfg); S.snap = JSON.stringify(S.cfg); }
  catch (e) { S.bey = null; S.cfg = null; status(e.message); }
  if (S.tab !== 'battle' || !V.replay) { if (S.cfg) showBey(id, S.cfg); }
  render(S.tab === 'check' || S.tab === 'battle');
}

function scheduleSave(now = false) {
  clearTimeout(S.saveTimer);
  status('Saving…');
  S.saveTimer = setTimeout(async () => {
    const cur = JSON.stringify(S.cfg);
    if (!now && S.snap && cur !== S.snap) { S.undo.push(S.snap); if (S.undo.length > 200) S.undo.shift(); S.redo = []; }
    S.snap = cur;
    try {
      S.bey = await call('PUT', `beys/${encodeURIComponent(S.id)}`, { cfg: S.cfg });
      S.saveError = null; S.version[S.id] = (S.version[S.id] || 0) + 1;
      status('Saved'); showBey(S.id, S.cfg); renderSummary(); refreshBeys(); renderStatusBar(); if (S.propTab === 'mass') renderMassProps();
    } catch (e) { S.saveError = e.message; status('Not saved'); renderSaveError(); }
  }, now ? 0 : 450);
}

function undoRedo(dir) {
  const from = dir < 0 ? S.undo : S.redo, to = dir < 0 ? S.redo : S.undo;
  if (!S.cfg || !from?.length) { status(dir < 0 ? 'Nothing to undo' : 'Nothing to redo'); return; }
  to.push(JSON.stringify(S.cfg));
  S.cfg = JSON.parse(from.pop()); S.snap = JSON.stringify(S.cfg);
  scheduleSave(true); render();
  status(dir < 0 ? `Undone (${S.undo.length} more)` : `Redone (${S.redo.length} more)`);
}

const parseNum = s => { s = String(s ?? '').trim(); if (s === '') return undefined; if (s.startsWith('=')) return s; const n = +s; return Number.isFinite(n) ? n : null; };

function setPath(obj, path, val) {
  const ks = path.split('.'); let o = obj;
  for (const k of ks.slice(0, -1)) { if (o[k] == null || typeof o[k] !== 'object') o[k] = {}; o = o[k]; }
  const last = ks.at(-1);
  if (val === undefined || val === '' || val === null) delete o[last]; else o[last] = val;
}
const getPath = (obj, path) => path.split('.').reduce((o, k) => o?.[k], obj);

/* ---------- workspaces ---------- */
const T = (...panels) => ({ type: 'tabs', panels, active: panels[0] });
const WS = {
  design: { type: 'row', sizes: [.18, .56, .26], children: [T('outliner', 'features', 'library'), { type: 'col', sizes: [.78, .22], children: [T('viewport'), T('console', 'pyconsole', 'graphs')] }, T('props')] },
  battle: { type: 'row', sizes: [.22, .56, .22], children: [T('battle', 'stadium', 'outliner'), { type: 'col', sizes: [.6, .17, .23], children: [T('viewport'), T('timeline'), T('graphs')] }, T('hits', 'console')] },
  lab: { type: 'row', sizes: [.32, .68], children: [T('lab', 'calibrate'), { type: 'col', sizes: [.6, .4], children: [T('chart', 'compare'), T('viewport', 'console', 'pyconsole')] }] },
  check: { type: 'row', sizes: [.18, .5, .32], children: [T('outliner'), T('viewport'), T('check', 'fab', 'wear', 'props')] },
  compete: { type: 'row', sizes: [.64, .36], children: [T('compete'), T('library', 'pyconsole')] },
  discover: { type: 'row', sizes: [.7, .3], children: [T('discover'), T('library', 'agents')] },
};
const MODS = {
  features: { file: 'features', fn: 'renderFeatureTree', css: 'cad', title: 'Feature Tree' },
  calibrate: { file: 'calibrate', fn: 'renderCalibrate', css: 'calibrate', title: 'Calibration' },
  wear: { file: 'wear', fn: 'renderWear', css: 'wear', title: 'Tip Wear' },
  fab: { file: 'manufacture', fn: 'renderManufacture', css: 'manufacture', title: 'Manufacturing' },
  compete: { file: 'compete', fn: 'renderCompete', css: 'compete', title: 'Competitive' },
  pyconsole: { file: 'console', fn: 'renderConsole', css: 'basics', title: 'Script Console' },
};
const MODCACHE = {};
async function loadMod(file, css) {
  if (css && !document.querySelector(`link[data-mod="${css}"]`)) document.head.insertAdjacentHTML('beforeend', `<link rel="stylesheet" href="${css}.css" data-mod="${css}">`);
  return MODCACHE[file] ||= import(`./${file}.js`);
}
function modCtx() {
  return {
    call, runJob, status, esc, fmt, modal, closeModal, THREE, clone, tip, hlp, th, stat,
    charts: CHARTS,
    get beys() { return S.beys; }, get lib() { return S.lib; }, get bey() { return S.id; }, get id() { return S.id; }, get cfg() { return S.cfg; }, get part() { return curPart(); }, get battle() { return S.battle?.result; },
    run: id => runCommand(id), selectBey: id => selectBey(id), refresh: async () => { await refreshBeys?.(); if (S.id) await selectBey(S.id); },
    showOverlayMesh, clearOverlayMesh, panel: id => P(id),
  };
}
const compOpts = list => ['starter', 'saved'].map(k => { const xs = list.filter(c => c.kind === k); return xs.length ? `<optgroup label="${k === 'starter' ? 'Starters' : 'Saved components'}">${xs.map(c => `<option value="${esc(c.id)}">${esc(c.name)} (${c.features} features${Object.keys(c.variables).length ? ', ' + Object.keys(c.variables).length + ' variables' : ''})</option>`).join('')}</optgroup>` : ''; }).join('');
async function insertComponent(part, id) {
  const c = await call('GET', `components/${encodeURIComponent(id)}`), spec = S.cfg.parts[part] || (S.cfg.parts[part] = { material: 'zinc' });
  const feats = spec.features || (spec.features = []), taken = new Set(feats.map(f => f.name)), ren = {};
  for (const f of c.features) { const n = f.name || f.type; let m = n, k = 2; while (taken.has(m)) m = `${n} ${k++}`; ren[n] = m; taken.add(m); }
  for (const f of c.features) { f.name = ren[f.name || f.type]; for (const r of ['sketch', 'of']) if (ren[f[r]]) f[r] = ren[f[r]]; feats.push(f); }
  S.cfg.variables = S.cfg.variables || {}; const added = Object.entries(c.variables || {}).filter(([k]) => !(k in S.cfg.variables));
  for (const [k, v] of added) S.cfg.variables[k] = v;
  scheduleSave(true); status(`Inserted ${c.name}${added.length ? `, added variables ${added.map(([k]) => k).join(', ')}` : ''}`);
}
async function renderFeatures(el) {
  const part = curPart(), key = `${S.id}|${part}|${S.cfg?.parts?.[part]?.features ? 'f' : 'n'}`;
  if (!S.id || !S.cfg) { el.innerHTML = '<p class="empty">No bey open.</p>'; el.dataset.fkey = ''; return; }
  if (!part) {
    el.dataset.fkey = '';
    const comps = await call('GET', 'components');
    el.innerHTML = `<div class="pad"><p class="muted">No part selected.</p>${field('New modeled part from', `<select id="comp-start">${compOpts(comps)}</select>`, 'Starters and saved components. Their variables are added to the bey.', 'comp-start')}<div class="actions"><button class="btn primary" data-act="feat-new">Create part</button></div></div>`;
    return;
  }
  if (el.dataset.fkey === key && el.childElementCount) return;
  el.dataset.fkey = key;
  const spec = S.cfg.parts[part];
  if (!spec.features) {
    el.innerHTML = `<div class="pad"><dl class="kv"><dt>Part</dt><dd>${esc(part)}</dd><dt>Source</dt><dd>${spec.file ? 'CAD file' : spec.profile ? 'Drawn profile' : 'Template'}</dd><dt>Features</dt><dd>0</dd></dl><div class="actions"><button class="btn primary" data-act="feat-start" title="Features apply on top of the current shape">Add features</button></div></div>`;
    return;
  }
  await loadMod('features', 'cad');
  const m = await loadMod('features');
  const comps = await call('GET', 'components');
  el.innerHTML = `<div class="sec-head pad"><h2>${esc(part)}</h2><span class="muted">feature history</span></div>
    <div class="comp-bar pad"><label class="sr" for="comp-ins">Insert component</label><select id="comp-ins" class="mini"><option value="">Insert component…</option>${compOpts(comps)}</select>
    <label class="sr" for="comp-name">Component name</label><input id="comp-name" class="mini" type="text" placeholder="Component name"><button class="btn" data-act="comp-save">Save features</button></div><div class="ft-host"></div>`;
  m.renderFeatureTree(el.querySelector('.ft-host'), {
    bid: S.id, part, features: spec.features, rollback: spec.rollback, variables: S.cfg.variables || {}, call,
    onPreview: r => { if (r.error && r.mesh) showOverlayMesh(r.mesh); else clearOverlayMesh(); },
    onChange: (features, rollback, { ok }) => {
      if (!ok) { status('Feature failed, last good shape kept'); return; }
      S.cfg.parts[part].features = features;
      if (rollback == null) delete S.cfg.parts[part].rollback; else S.cfg.parts[part].rollback = rollback;
      el.dataset.fkey = `${S.id}|${part}|f`;
      scheduleSave();
    },
  });
}
async function renderMod(id) {
  const el = P(id), m = MODS[id]; if (!el || !m) return;
  if (id === 'features') return renderFeatures(el).catch(e => { el.innerHTML = `<div class="error-box">${esc(e.message)}</div>`; });
  try { const mod = await loadMod(m.file, m.css); await mod[m.fn](el, modCtx()); }
  catch (e) { el.innerHTML = `<div class="error-box">${esc(m.title)} could not load: ${esc(e.message)}</div>`; console.error(e); }
}
function showOverlayMesh(mesh, colors) {
  const had = !!V.overlayMesh;
  clearOverlayMesh();
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(mesh.vertices.flat(), 3));
  g.setIndex(mesh.faces.flat());
  if (colors) g.setAttribute('color', new THREE.Float32BufferAttribute(Array.from(colors.flat ? colors.flat() : colors, c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4), 3));
  g.computeVertexNormals();
  V.overlayMesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: !!colors, color: colors ? 0xffffff : 0x5b8cff, roughness: .8, metalness: 0, envMapIntensity: .35, side: THREE.DoubleSide }));
  V.world.add(V.overlayMesh);
  if (V.beyGroup) V.beyGroup.visible = false;
  V.overlayMesh.castShadow = V.overlayMesh.receiveShadow = true; V.dirty = true;
  V.overlayMesh.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(V.overlayMesh), size = box.getSize(new THREE.Vector3()).length(), last = V.overlaySize;
  V.overlaySize = size;
  if (!V.replay && (!had || !last || Math.abs(Math.log(size / last)) > .2)) frame(box);
  return V.overlayMesh;
}
function clearOverlayMesh() { if (V.overlayMesh) { V.world.remove(V.overlayMesh); V.overlayMesh.geometry.dispose(); V.overlayMesh = null; } if (V.beyGroup) V.beyGroup.visible = true; V.dirty = true; }
const PANELS = { ...Object.fromEntries(Object.entries(MODS).map(([k, v]) => [k, v.title])), stadium: 'Stadium Designer', compare: 'Compare', outliner: 'Outliner', library: 'Library', viewport: '3D View', props: 'Properties', timeline: 'Timeline', graphs: 'Graphs', battle: 'Battle Setup', hits: 'Results', check: 'Make', lab: 'Analyze', chart: 'Chart', discover: 'Discover', agents: 'Agents', console: 'Console' };
let DOCK = null;
const panelsOf = l => l.type === 'tabs' ? l.panels : l.children.flatMap(panelsOf);
const wsKey = ws => 'beysim.ws4.' + ws;
function wsLayout(ws) { return WS[ws]; }
function lsGet(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { } }
function initDock() {
  const panels = Object.fromEntries(Object.entries(PANELS).map(([id, title]) => [id, { title, el: P(id), closable: id !== 'viewport' }]));
  DOCK = createDock($('#dock'), {
    panels, layout: lsGet(wsKey(S.tab)) || wsLayout(S.tab),
    onChange: l => lsSet(wsKey(S.tab), l),
    onActivate: id => { renderPanel(id); requestAnimationFrame(resize); },
  });
}
function setWorkspace(ws) {
  const prev = S.tab; S.tab = ws; lsSet('beysim.workspace', ws);
  if (ws !== 'battle' && S.battle) S.battle.replayOn = false;
  if (DOCK) DOCK.setLayout(lsGet(wsKey(ws)) || wsLayout(ws));
  if (ws !== 'battle' && V.replay) clearWorld();
  if (ws !== 'battle' && S.id && S.cfg && (!V.beyGroup || prev === 'battle')) showBey(S.id, S.cfg);
  if (ws === 'battle' && S.battle?.watch != null && !V.replay && S.battle.result) watch(S.battle.watch);
  render(true);
}
function panelOpen(id) { return !DOCK || DOCK.isOpen(id); }
function renderPanel(id) {
  const el = P(id); if (!el) return;
  if (id === 'outliner') renderRail();
  if (id === 'props') renderProps();
  if (id === 'library') renderLibrary(el);
  if (id === 'battle') renderBattle(el);
  if (id === 'hits') renderBattleResults();
  if (id === 'check' && S.tab === 'check') renderCheck(el);
  if (id === 'lab') renderLab(el);
  if (id === 'discover') renderDiscover(el);
  if (id === 'agents' && !el.childElementCount) renderAgents(el);
  if (id === 'compare') renderCompare(el);
  if (id === 'stadium') renderStadiumEditor(el);
  if (MODS[id] && (id !== 'pyconsole' || !el.childElementCount)) renderMod(id);
}

/* ---------- render ---------- */
function render(full = false) {
  $$('.tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === S.tab));
  renderRail(); renderProps();
  if (full) for (const id of ['library', 'battle', 'hits', 'check', 'lab', 'discover', 'agents', 'compare', 'stadium', ...Object.keys(MODS).filter(k => k !== 'pyconsole')]) if (panelOpen(id)) renderPanel(id);
  if (S.tab !== 'lab' && V.chart && !V.replay) V.chart = null;
  requestAnimationFrame(resize);
  renderViewBar(); renderStatusBar(); syncTools();
}

function renderStatusBar() {
  const sm = S.bey?.summary, sel = V.sel && S.bey?.parts?.find(x => x.name === V.sel);
  $('#sb-sel').textContent = sel ? `${V.sel}: ${fmt(sel.mass, 2)} g` : '';
  $('#sb-bey').textContent = sm ? `${S.cfg?.name}: ${fmt(sm.mass, 1)} g, Ø ${fmt(sm.diameter, 1)} mm, ${fmt(sm.height, 1)} mm tall` : '';
  $('#sb-hint').textContent = V.replay ? 'Space play · J K L shuttle · ← → frame · I O loop · ? keys' : V.measure ? 'Click two points to measure · Esc to stop' : V.moving ? 'Drag an arrow to move · Esc to stop' : 'Click to select · G move · M measure · X section · ? keys';
}

function setTool(t) {
  if (t === 'fit') return fitView();
  if (t === 'section') return setSection(V.secAxis ? '' : 'y');
  if (t === 'measure') { if (!V.measure) onViewBar('measure'); V.moving = false; V.tc.detach(); }
  if (t === 'move') { if (V.measure) onViewBar('measure'); V.moving = true; if (V.sel && V.nodes?.[V.sel]) V.tc.attach(V.nodes[V.sel]); else status('Select a part to move it'); }
  if (t === 'select') { if (V.measure) onViewBar('measure'); V.moving = false; V.tc.detach(); }
  renderSelBar(); syncTools(); renderStatusBar();
}
function syncTools() {
  const tool = V.measure ? 'measure' : V.moving ? 'move' : 'select', design = !V.replay && !!V.beyGroup;
  $$('.toolshelf .tool').forEach(b => { const k = b.dataset.tool; b.disabled = !design && k !== 'fit'; if (k === 'section') b.setAttribute('aria-pressed', !!V.secAxis); else if (k !== 'fit') b.setAttribute('aria-pressed', k === tool); });
}

const LIB = { open: new Set(['templates', 'materials']), kind: 'tip', q: '' };
const STOCK_KINDS = { metal: [['tip', 'Tips'], ['track', 'Tracks'], ['wheel', 'Wheels'], ['ring', 'Rings']],
  burst: [['layer', 'Layers'], ['disc', 'Discs'], ['frame', 'Frames'], ['driver', 'Drivers'], ['ring', 'Rings'], ['chassis', 'Chassis'], ['chip', 'Chips and cores'], ['weight', 'Layer weights'], ['blade', 'Blades'], ['armor', 'Armor'], ['gravity_ring', 'Gravity rings'], ['armor_tip', 'Armor tips']],
  x: [['blade', 'Blades'], ['main_blade', 'Main blades'], ['metal_blade', 'Metal blades'], ['assist_blade', 'Assist blades'], ['over_blade', 'Over blades'], ['lock_chip', 'Lock chips'], ['ratchet', 'Ratchets'], ['bit', 'Bits']] };
const SYSNAME = { metal: 'Metal Saga', burst: 'Burst', x: 'Beyblade X' };
const sysOf = () => SYSNAME[S.cfg?.system] ? S.cfg.system : 'metal';
const libKind = () => STOCK_KINDS[sysOf()].some(([k]) => k === LIB.kind) ? LIB.kind : STOCK_KINDS[sysOf()][0][0];
async function renderLibrary(el) {
  const sec = (k, title, body) => `<details class="box" data-lib="${k}" ${LIB.open.has(k) ? 'open' : ''}><summary>${title}</summary><div class="in">${body}</div></details>`;
  const sel = curPart();
  const tpl = Object.entries(S.lib.templates).map(([k, v]) => `<li><span class="nm" title="${esc(v.label)}">${esc(v.label)}</span><button class="chip" data-act="lib-add" data-t="${esc(k)}" ${S.cfg ? '' : 'disabled'} aria-label="Add ${esc(v.label)}">Add</button></li>`).join('');
  const mats = Object.entries(S.lib.materials).map(([k, v]) => `<li><span class="sw" style="width:10px;height:10px;border-radius:2px;background:${PLASTIC.has(k) ? S.lib.colors[0] : '#' + (MATCOL[k] ?? 0x9aa0a6).toString(16).padStart(6, '0')}"></span><span class="nm">${esc(v.label)}</span><span class="meta">${fmt(v.density, 2)} g/cm³ · μ ${fmt(v.friction, 2)}</span><button class="chip" data-act="lib-mat" data-m="${esc(k)}" ${sel ? '' : 'disabled'} title="${sel ? 'Use on ' + esc(sel) : 'Select a part first'}">Use</button></li>`).join('');
  const presets = Object.entries(S.lib.presets).map(([k, v]) => `<li><span class="nm">${esc(v)}</span><button class="chip" data-act="lib-preset" data-k="${esc(k)}">New bey</button></li>`).join('');
  el.innerHTML = sec('templates', 'Part templates', `<ul class="lib-list">${tpl}</ul>`)
    + sec('stock', `Stock parts (${SYSNAME[sysOf()]})`, `<div class="row-2" style="margin-bottom:6px"><label class="sr" for="lib-kind">Part type</label><select id="lib-kind">${STOCK_KINDS[sysOf()].map(([k, l]) => opt(k, l, libKind())).join('')}</select><label class="sr" for="lib-q">Search stock parts</label><input id="lib-q" type="search" placeholder="Search" value="${esc(LIB.q)}"></div><ul class="lib-list" id="lib-stock"><li class="muted">Loading…</li></ul>`)
    + sec('materials', 'Materials', `<ul class="lib-list">${mats}</ul>`)
    + sec('presets', 'Starting points', `<ul class="lib-list">${presets}</ul>`);
  if (LIB.open.has('stock')) fillStock();
}
async function fillStock() {
  const ul = $('#lib-stock'); if (!ul) return;
  const sy = sysOf(), list = (await stockParts(libKind())).filter(p => (p.system || 'metal') === sy && (!LIB.q || p.name.toLowerCase().includes(LIB.q.toLowerCase()))).slice(0, 120);
  ul.innerHTML = list.map(p => `<li><span class="nm" title="${esc(p.name)}">${esc(p.name)}</span><span class="meta">${p.weight ?? '?'} g${p.gimmick && p.gimmick !== 'none' ? ' · ' + esc(p.gimmick) : ''}</span><button class="chip" data-act="lib-swap" data-k="${esc(libKind())}" data-n="${esc(p.name)}" ${S.cfg ? '' : 'disabled'}>Swap in</button></li>`).join('') || '<li class="muted">No parts match.</li>';
}

const opt = (v, label, sel) => `<option value="${esc(v)}" ${String(sel) === String(v) ? 'selected' : ''}>${esc(label)}</option>`;
const tip = t => t ? `<span class="tip" aria-hidden="true" data-tip="${esc(t)}"></span><span class="sr">. ${esc(t)}</span>` : '';
const field = (label, input, hint, id) => `<div class="field"><label for="${id}">${esc(label)}${tip(hint)}</label>${input}</div>`;
const hlp = (topic, label = 'this section') => `<button type="button" class="hlp" data-help="${esc(topic)}" aria-label="Help on ${esc(label)}" title="Help">?</button>`;
const th = (label, def, n = true) => `<th${n ? ' class="n"' : ''} scope="col" tabindex="0">${esc(label)}${tip(def)}</th>`;
const stat = (v, label, def) => `<div class="stat"><b>${v}</b><span>${esc(label)}${tip(def)}</span></div>`;
function sortTable(h) {
  const t = h.closest('table'), i = [...h.parentNode.children].indexOf(h), up = h.getAttribute('aria-sort') !== 'ascending';
  t.querySelectorAll('thead th').forEach(x => x.removeAttribute('aria-sort'));
  h.setAttribute('aria-sort', up ? 'ascending' : 'descending');
  const key = r => { const s = (r.children[i]?.textContent || '').trim(), v = parseFloat(s.replace(/^[×Ø]/, '').replace(/,/g, '')); return Number.isNaN(v) ? s.toLowerCase() : v; };
  const tb = t.tBodies[0], rows = [...tb.rows].filter(r => !r.classList.contains('total')), tail = [...tb.rows].filter(r => r.classList.contains('total'));
  rows.sort((a, b) => { const x = key(a), y = key(b), c = typeof x === typeof y ? (x < y ? -1 : x > y ? 1 : 0) : typeof x === 'number' ? -1 : 1; return up ? c : -c; });
  tb.append(...rows, ...tail);
}
document.addEventListener('click', e => { const h = e.target.closest?.('table.sortable thead th'); if (h && !e.target.closest('.tip')) sortTable(h); const q = e.target.closest?.('[data-help]'); if (q) openHelpFor(q.dataset.help); });
document.addEventListener('keydown', e => { const h = e.target.closest?.('table.sortable thead th'); if (h && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); sortTable(h); } });
let uid = 0; const nid = () => 'f' + (++uid);

function input(path, val, type = 'text', attrs = '') {
  const id = nid();
  return [id, `<input id="${id}" type="text" ${type === 'num' ? 'inputmode="decimal" spellcheck="false"' : ''} data-path="${esc(path)}" data-type="${type}" value="${esc(val ?? '')}" ${attrs}>`];
}
function select(path, val, options, type = 'str') {
  const id = nid();
  return [id, `<select id="${id}" data-path="${esc(path)}" data-type="${type}">${options.map(([v, l]) => opt(v, l, val ?? '')).join('')}</select>`];
}
const F = (label, [id, html], hint) => field(label, html, hint, id);

const PROP_TABS = [
  ['part', 'Part', '<path d="M8 1l6 3.5v7L8 15l-6-3.5v-7z" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M2 4.5L8 8l6-3.5M8 8v7" fill="none" stroke="currentColor" stroke-width="1.4"/>'],
  ['bey', 'Bey', '<circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M8 2a6 6 0 0 1 5 3L8 8z" fill="currentColor"/><circle cx="8" cy="8" r="1.6" fill="currentColor"/>'],
  ['vars', 'Variables', '<text x="8" y="12" text-anchor="middle" font-size="11" font-style="italic" font-family="Georgia,serif" fill="currentColor">fx</text>'],
  ['history', 'History', '<circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M8 4.5V8l2.5 1.5" fill="none" stroke="currentColor" stroke-width="1.4"/>'],
  ['mass', 'Mass properties', '<path d="M4 6h8l2 8H2z" fill="none" stroke="currentColor" stroke-width="1.4"/><circle cx="8" cy="4" r="2" fill="none" stroke="currentColor" stroke-width="1.4"/>'],
];

function renderDesign() { renderProps(); renderRail(); }

function renderProps() {
  const root = P('props'); if (!root) return;
  const tab = S.propTab || 'part';
  if (!root.querySelector('.props')) root.innerHTML = `<div class="props"><div class="prop-tabs" role="tablist" aria-orientation="vertical" aria-label="Properties"></div><div class="prop-body" role="tabpanel" id="prop-body"></div></div>`;
  root.querySelector('.prop-tabs').innerHTML = PROP_TABS.map(([k, l, svg]) => `<button role="tab" data-ptab="${k}" aria-selected="${k === tab}" aria-label="${l}" title="${l}"><svg viewBox="0 0 16 16" aria-hidden="true">${svg}</svg></button>`).join('');
  const el = $('#prop-body');
  const keep = el.scrollTop, sig = `${tab}|${S.id}|${curPart() || ''}`, same = el.dataset.sig === sig;
  el.dataset.sig = sig;
  if (!S.cfg) { el.innerHTML = `<p class="empty">No bey open.</p><div class="actions" style="padding:0 14px"><button class="btn primary" data-act="new">New bey</button></div>`; return; }
  const c = S.cfg, lib = S.lib;
  const parts = Object.keys(c.parts || {});
  const rules = typeof c.rules === 'string' || !c.rules ? (c.rules || 'open') : 'custom';
  if (tab === 'part') {
    const name = curPart();
    el.innerHTML = `<div id="save-error"></div>` + (name && c.parts[name]
      ? `<div class="prop-title"><span class="sw" style="width:12px;height:12px;border-radius:2px;background:${partSwatch(c.parts[name])}"></span><h2>${esc(name)}</h2><span class="muted mono-num" data-mass-of="${esc(name)}"></span></div>${partHTML(name, c.parts[name])}`
      : `<p class="empty">No part selected.</p><ul class="lib-list">${parts.map(p => `<li class="click" data-pnode="${esc(p)}" tabindex="0"><span class="nm">${esc(p)}</span></li>`).join('')}</ul>`);
  } else if (tab === 'vars') {
    el.innerHTML = `<div id="save-error"></div>` + VARS_HTML(c);
  } else if (tab === 'history') {
    el.innerHTML = `<div class="prop-title"><h2>History${hlp('history', 'history')}</h2><button class="btn" data-act="ver-battle">Battle previous</button><button class="btn" data-act="ver-snap">Save version</button></div><div id="ver-bat" aria-live="polite"></div><div id="ver-link"></div><div id="ver-body"><p class="muted">Loading…</p></div>`;
    renderVersions(); renderLink();
  } else if (tab === 'mass') {
    el.innerHTML = `<div class="prop-title"><h2>Mass properties</h2></div><div id="mp-body"><p class="muted">Loading…</p></div>`;
    renderMassProps();
  } else {
    el.innerHTML = `<div class="prop-title"><h2>${esc(c.name)}</h2><button class="btn" data-act="dup">Duplicate</button><button class="btn danger" data-act="del">Delete</button></div>
  <div id="save-error"></div>
  <div id="summary"></div>
  <section>
    <h3>Bey settings</h3>
    ${F('Name', input('name', c.name))}
    ${F('Spin', select('spin', c.spin || 'right', [['right', 'Right'], ['left', 'Left']]))}
    ${F('Class rules', select('_rules', rules, [...Object.entries(lib.rulesets).map(([k, v]) => [k, v.label]), ['custom', 'Custom limits']]))}
    ${rules === 'custom' ? `<div class="row-3">${['max_diameter', 'max_mass', 'max_height'].map(k => { const [id, h] = input('rules.' + k, c.rules?.[k], 'num', `aria-label="${k.replace('_', ' ')}" placeholder="${k.replace('max_', 'max ')}"`); return h; }).join('')}</div>` : ''}
    ${F('Launch style', select('launch.style', (typeof c.launch === 'string' ? c.launch : c.launch?.style) || 'stamina', [['stamina', 'Stamina (flat launch)'], ['attack', 'Attack (aggressive angle)'], ['defense', 'Defense (still)'], ['random', 'Random']]))}
    ${F('Air drag factor', input('drag', c.drag, 'num', 'placeholder="1.6"'), 'Higher for spiky shapes')}
    ${F('Spin-out rpm', input('spinout_rpm', c.spinout_rpm, 'num', 'placeholder="auto"'), 'Blank: computed from the wobble speed')}
    ${F('File units', select('units', c.units || '', [['', 'Auto (mm, cm or m)'], ['mm', 'mm'], ['cm', 'cm'], ['m', 'm'], ['in', 'inches']]))}
    ${F('File up axis', select('up', c.up || 'z', [['z', 'Z up'], ['y', 'Y up (SolidWorks default)'], ['x', 'X up']]))}
  </section>
  <section>
    <div class="sec-head"><h3>Burst lock${tip('Layer held to the driver by teeth and a spring. Hits against the spin direction ratchet it back one click at a time; past the last click it bursts.')}</h3>${c.burst ? '<button class="btn" data-act="burst-off">Remove</button>' : '<button class="btn" data-act="burst-on">Add</button>'}</div>
    ${c.burst ? `${F('Clicks to burst', input('burst.clicks', c.burst.clicks, 'num', 'placeholder="3"'))}
    ${F('Click angle (°)', input('burst.click_deg', c.burst.click_deg, 'num', 'placeholder="12"'), 'Layer rotation per tooth click')}
    ${F('Lock torque (N·mm)', input('burst.torque', c.burst.torque, 'num', 'placeholder="100"'), 'Torque at the layer to driver interface that each click must overcome')}
    ${field('Layer parts', `<div class="burst-parts">${Object.keys(c.parts).map(n => `<label class="check-row"><input type="checkbox" data-burst-layer="${esc(n)}" ${(c.burst.layer || []).includes(n) ? 'checked' : ''}> ${esc(n)}</label>`).join('')}</div>`, 'Parts that rotate with the layer', '')}` : ''}
  </section>
  <section>
    <div class="sec-head"><h3>Xtreme Dash${tip('Gear on the bit meshes with the stadium rail and drives the bey along it. Works in stadiums with a rail.')}</h3>${c.xdash ? '<button class="btn" data-act="xdash-off">Remove</button>' : '<button class="btn" data-act="xdash-on">Add</button>'}</div>
    ${c.xdash ? `${F('Gear radius (mm)', input('xdash.gear_r', c.xdash.gear_r, 'num', 'placeholder="6.5"'), 'Pitch radius of the bit gear')}
    ${F('Grip', input('xdash.grip', c.xdash.grip, 'num', 'placeholder="0.6"'), 'Peak drive force as a multiple of 1.5 × bey weight')}
    ${F('Mesh efficiency', input('xdash.eff', c.xdash.eff, 'num', 'placeholder="0.4"'), 'Fraction of the gear pitch speed the rail can drive the bey to')}` : ''}
  </section>
  <section>
    <div class="sec-head"><h3>Stack order${tip(c.stack ? 'Bottom to top. Listed parts sit on top of each other.' : 'Library parts stack by type: tip, track, wheel, ring, face. CAD parts keep their positions.')}</h3><button class="btn" data-act="stack-auto">${c.stack ? 'Automatic' : 'Manual'}</button></div>
    ${c.stack ? `<ul class="list">${c.stack.map((p, i) => `<li><span style="flex:1">${esc(p)}</span><button class="btn icon" data-act="stack-up" data-i="${i}" aria-label="Move ${esc(p)} down the stack">↓</button><button class="btn icon" data-act="stack-down" data-i="${i}" aria-label="Move ${esc(p)} up the stack">↑</button><button class="btn icon" data-act="stack-rm" data-i="${i}" aria-label="Take ${esc(p)} out of the stack">✕</button></li>`).join('')}</ul>
      ${parts.filter(p => !c.stack.includes(p)).length ? `<div class="actions">${parts.filter(p => !c.stack.includes(p)).map(p => `<button class="chip" data-act="stack-add" data-part="${esc(p)}">+ ${esc(p)}</button>`).join('')}</div>` : ''}`
      : `<p class="muted">Automatic</p>`}
  </section>
  <section>
    <div class="sec-head"><h3>Moves${tip('Steps as seconds:channel, comma separated. Fired in battle by name.')}</h3><button class="btn" data-act="move-add">Add move</button></div>
    ${Object.entries(c.moves || {}).map(([n, steps]) => `<div class="row-2" style="grid-template-columns:1fr 2fr auto;margin:6px 0"><input type="text" aria-label="Move name" value="${esc(n)}" data-move-name="${esc(n)}"><input type="text" aria-label="Steps for ${esc(n)}" value="${esc(steps.map(s => s.join(':')).join(', '))}" data-move-steps="${esc(n)}"><button class="btn icon" data-act="move-rm" data-move="${esc(n)}" aria-label="Delete move ${esc(n)}">✕</button></div>`).join('') || '<p class="muted">None</p>'}
  </section>
  <section>
    <div class="sec-head"><h3>Modes${tip('Part changes applied before launch, as JSON')}</h3><button class="btn" data-act="mode-add">Add mode</button></div>
    ${Object.entries(c.modes || {}).map(([n, m]) => `<div style="margin:8px 0"><div class="row-2" style="grid-template-columns:1fr auto"><input type="text" aria-label="Mode name" value="${esc(n)}" data-mode-name="${esc(n)}"><button class="btn icon" data-act="mode-rm" data-mode="${esc(n)}" aria-label="Delete mode ${esc(n)}">✕</button></div><textarea aria-label="Part changes for mode ${esc(n)}" data-mode-json="${esc(n)}">${esc(JSON.stringify(m, null, 1))}</textarea></div>`).join('') || '<p class="muted">None</p>'}
  </section>
  ${c.source ? `<section><h3>Source</h3><dl class="kv"><dt>Title</dt><dd>${esc(c.source.title || '–')}</dd><dt>Author</dt><dd>${esc(c.source.author || '–')}</dd><dt>License</dt><dd>${esc(c.source.license || '–')}</dd>${c.source.url ? `<dt>Link</dt><dd><a href="${esc(c.source.url)}" target="_blank" rel="noopener">Original page</a></dd>` : ''}</dl></section>` : ''}
  ${c.notes?.length ? `<section><h3>Model notes</h3><ul class="list">${c.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></section>` : ''}`;
  }
  if (same) el.scrollTop = keep;
  renderSummary(); renderSaveError();
}

const VARS_HTML = c => `  <section>
    <div class="sec-head" id="vars"><h3>Variables${tip('Use in any number field as =R+1. Functions: sqrt, sin, cos, tan (degrees), min, max, abs, round, pi.')}${hlp('design-variables', 'variables')}</h3><button class="btn" data-act="var-add">Add variable</button></div>
    ${Object.entries(c.variables || {}).map(([n, v]) => { const [lo, hi] = varRange(c, n); return `<div class="var-row"><input type="text" aria-label="Variable name" value="${esc(n)}" data-var-name="${esc(n)}" spellcheck="false"><input type="text" inputmode="decimal" aria-label="Value of ${esc(n)}" value="${esc(v)}" data-var-val="${esc(n)}" spellcheck="false"><button class="btn icon" data-act="var-rm" data-var="${esc(n)}" aria-label="Delete variable ${esc(n)}">✕</button></div>
    ${typeof v === 'number' ? `<div class="var-slide"><input type="text" inputmode="decimal" class="mini" aria-label="Slider minimum for ${esc(n)}" value="${fmt(lo, 3)}" data-var-lo="${esc(n)}"><input type="range" aria-label="${esc(n)} slider" min="${lo}" max="${hi}" step="${(hi - lo) / 200}" value="${v}" data-var-slide="${esc(n)}"><input type="text" inputmode="decimal" class="mini" aria-label="Slider maximum for ${esc(n)}" value="${fmt(hi, 3)}" data-var-hi="${esc(n)}"></div>` : ''}`; }).join('') || '<p class="muted">None</p>'}
    ${Object.values(c.variables || {}).some(v => typeof v === 'number') ? `<div class="solve-box"><h4>Solve${tip('Finds the variable value between the slider bounds that gives the target, by bisection. Samples show every value tried.')}</h4>
      <div class="solve-grid">${field('Variable', `<select id="sv-var">${Object.entries(c.variables).filter(([, v]) => typeof v === 'number').map(([n]) => `<option>${esc(n)}</option>`).join('')}</select>`, '', 'sv-var')}
      ${field('Measure', `<select id="sv-m">${SOLVE_M.map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select>`, '', 'sv-m')}
      ${field('Target', '<input id="sv-t" type="text" inputmode="decimal">', '', 'sv-t')}</div>
      <button class="btn" data-act="solve">Solve</button><div id="sv-out" role="status" aria-live="polite"></div></div>` : ''}
  </section>
`;
const SOLVE_M = [['diameter', 'Diameter (mm)'], ['mass', 'Mass (g)'], ['height', 'Height (mm)'], ['com_height', 'CoM height (mm)'], ['Iz', 'Iz (g·mm²)'], ['Iperp', 'I⊥ (g·mm²)'], ['ratio', 'Iz / I⊥'], ['wobble_rpm', 'Wobble-out (rpm)']];
const varRange = (c, n) => { const r = c.var_ranges?.[n], v = +c.variables[n]; return r || (v ? [Math.min(v * .5, v * 1.5), Math.max(v * .5, v * 1.5)] : [-10, 10]); };
async function runSolve() {
  const c = S.cfg, var_ = $('#sv-var').value, measure = $('#sv-m').value, target = parseNum($('#sv-t').value), out = $('#sv-out');
  if (typeof target !== 'number') { $('#sv-t').setAttribute('aria-invalid', 'true'); return; }
  $('#sv-t').removeAttribute('aria-invalid');
  const [lo, hi] = varRange(c, var_); out.innerHTML = '<p class="muted">Solving…</p>';
  try {
    const r = await call('POST', `beys/${encodeURIComponent(S.id)}/solve`, { var: var_, measure, target, lo, hi, cfg: c });
    const u = r.unit ? ' ' + r.unit : '';
    out.innerHTML = `<table><tbody><tr><th>${esc(r.var)}</th><td class="n">${fmt(r.value, 4)}</td></tr><tr><th>${esc(measure)} reached</th><td class="n">${r.achieved == null ? '–' : fmt(r.achieved, 3) + u}</td></tr><tr><th>Target</th><td class="n">${fmt(r.target, 3)}${u}</td></tr><tr><th>Target inside range</th><td class="n">${r.bracketed ? 'yes' : 'no'}</td></tr></tbody></table>
      <button class="btn primary" data-act="solve-apply" data-var="${esc(r.var)}" data-v="${r.value}">Set ${esc(r.var)} = ${fmt(r.value, 4)}</button>
      <details><summary>Samples (${r.samples.length})</summary><table><thead><tr><th class="n">${esc(r.var)}</th><th class="n">${esc(measure)}${esc(u)}</th></tr></thead><tbody>${r.samples.map(x => `<tr><td class="n">${fmt(x.value, 4)}</td><td class="n">${x.error ? esc(x.error) : fmt(x.measure, 3)}</td></tr>`).join('')}</tbody></table></details>`;
  } catch (e) { out.innerHTML = `<p class="err" role="alert">${esc(e.message)}</p>`; }
}

async function renderVersions(diff) {
  const el = $('#ver-body'); if (!el || !S.id) return;
  try {
    const vs = await call('GET', `beys/${encodeURIComponent(S.id)}/versions`);
    const d = diff ? await call('GET', `beys/${encodeURIComponent(S.id)}/diff?a=${encodeURIComponent(diff)}&b=current`) : null;
    if (!$('#ver-body')) return;
    el.innerHTML = `${d ? `<div class="note"><b>Since ${esc(vs.find(v => v.id === diff)?.time || diff)}</b>
      <div style="margin-top:4px">${Object.entries(d.stats || {}).map(([k, v]) => `${esc(k)} ${fmt(v.a, 2)} → ${fmt(v.b, 2)} (${v.delta > 0 ? '+' : ''}${fmt(v.delta, 2)})`).join(' · ')}</div>
      <ul class="list" style="margin-top:6px">${(d.changes || []).slice(0, 60).map(c => `<li><span class="badge ${c.kind === 'added' ? 'ok' : c.kind === 'removed' ? 'fail' : 'warn'}">${esc(c.kind)}</span><code>${esc(c.path)}</code><span class="muted">${esc(JSON.stringify(c.old ?? ''))} → ${esc(JSON.stringify(c.new ?? ''))}</span></li>`).join('') || '<li class="muted">No changes</li>'}</ul></div>` : ''}
    <table><thead><tr><th>When${tip('Click a row to diff it against the current design. Up to 200 kept.')}</th><th>Name</th><th class="n">Mass g</th><th class="n">Ø mm</th><th><span class="sr">Actions</span></th></tr></thead><tbody>
    ${vs.map(v => `<tr class="click ${v.id === diff ? 'sel' : ''}" tabindex="0" data-act="ver-diff" data-v="${esc(v.id)}"><td>${esc(v.time)}</td><td>${esc(v.note || '')}</td><td class="n">${fmt(v.summary?.mass, 1)}</td><td class="n">${fmt(v.summary?.diameter, 1)}</td><td class="nowrap"><button class="chip" data-act="ver-battle" data-v="${esc(v.id)}" aria-label="Battle the current design against ${esc(v.time)}">Battle</button><button class="chip" data-act="ver-restore" data-v="${esc(v.id)}">Restore</button></td></tr>`).join('') || '<tr><td colspan="5" class="muted">No versions</td></tr>'}</tbody></table>`;
  } catch (e) { el.innerHTML = `<div class="error-box">${esc(e.message)}</div>`; }
}

function revisionHTML(r) {
  const sm = r.summary, [nw, od] = sm.beys.map(x => ({ ...x, name: x.name.match(/\(([^()]*)\)$/)?.[1] || x.name })), fin = x => Object.entries(x.finishes).map(([k, v]) => `${v} ${esc(k)}`).join(', ') || 'none';
  return `<div class="note"><b>${esc(nw.name)} vs ${esc(od.name)}</b>, ${sm.battles} battles
    <div class="table-scroll"><table style="margin-top:6px"><thead><tr><th>Design</th><th class="n">Wins</th><th class="n">Win rate</th><th>Finishes</th><th class="n">Final rpm${tip('Average spin at the end of each battle')}</th></tr></thead><tbody>
    ${[nw, od].map(x => `<tr><td>${esc(x.name)}</td><td class="n">${x.wins}</td><td class="n">${fmt(100 * x.win_rate, 0)}%</td><td>${fin(x)}</td><td class="n">${fmt(x.avg_final_rpm, 0)}</td></tr>`).join('')}</tbody></table></div>
    <p class="muted">Draws ${sm.draws}, average length ${fmt(sm.avg_time, 1)} s, peak hit ${fmt(sm.peak_impact, 0)} N</p></div>`;
}

async function battleVersion(v) {
  const el = $('#ver-bat'); if (!el) return;
  try { const r = await runJob('revisions', { bey: S.id, a: v || null, n: 8, time: 60, quality: 'fast' }, el); if ($('#ver-bat')) el.innerHTML = revisionHTML(r); }
  catch (e) { if ($('#ver-bat')) el.innerHTML = `<div class="error-box">${esc(e.message)}</div>`; }
}

const LK = { seq: {}, jobs: {} };
function linkEventHTML(ev) {
  const files = esc(ev.files.join(', '));
  if (ev.error) return `<li style="display:block"><span class="badge fail">Error</span>${ev.time} ${files}: ${esc(ev.error)}</li>`;
  if (!ev.parts.length) return `<li style="display:block"><span class="badge">Same</span>${ev.time} ${files}: ${esc(ev.note || 'no change')}</li>`;
  const c = ev.check || {}, f = ev.fit || {}, j = ev.job && LK.jobs[ev.job];
  const bat = !ev.job ? '' : !j || j.state === 'running' ? '<div class="muted">Battling the previous version…</div>' : j.state === 'error' ? `<div class="error-box">${esc(j.error)}</div>` : revisionHTML(j.result);
  return `<li style="display:block"><div><span class="badge ${c.ok ? 'ok' : 'fail'}">${c.ok ? 'Rules pass' : 'Rules fail'}</span><span class="badge ${f.flagged ? 'warn' : 'ok'}">${f.flagged ? f.flagged + ' fit issue' + (f.flagged > 1 ? 's' : '') : 'Fit OK'}</span>${ev.time} ${esc(ev.parts.map(p => p.part).join(', '))}${ev.added.length ? ` (new: ${esc(ev.added.join(', '))})` : ''}</div>
    <div class="muted">${fmt(c.mass, 2)} g, Ø ${fmt(c.diameter, 1)} mm, ${fmt(c.height, 1)} mm high</div>
    ${(c.failed || []).map(m => `<div class="muted">${esc(m)}</div>`).join('')}${(f.pairs || []).map(p => `<div class="muted">${esc(p.a)} and ${esc(p.b)}: ${esc(p.status)}${p.overlap_volume ? ', ' + fmt(p.overlap_volume, 2) + ' mm³' : ''}</div>`).join('')}${ev.check_error ? `<div class="error-box">${esc(ev.check_error)}</div>` : ''}${bat}</li>`;
}

async function renderLink() {
  const el = $('#ver-link'); if (!el || !S.id) return;
  const r = S.link?.id === S.id ? S.link : await call('GET', `beys/${encodeURIComponent(S.id)}/link`).then(x => (S.link = { ...x, id: S.id })).catch(() => null);
  if (!r || !$('#ver-link')) return;
  el.innerHTML = r.link
    ? `<h3>Live link${tip('Every file saved into this folder replaces the part with the same name, makes a version, runs the rule and fit checks and battles the previous version.')}</h3>
      <p><code>${esc(r.link.dir)}</code></p><p class="muted">${r.link.n ? r.link.n + ' battles per change' : 'No battles'}</p>
      <div class="row"><button class="btn" data-act="link-sync">Import all now</button><button class="btn" data-act="link-off">Unlink</button></div>
      <ul class="list" style="margin-top:6px">${r.events.slice().reverse().map(linkEventHTML).join('') || '<li class="muted">Waiting for a file to change</li>'}</ul>`
    : `<h3>Live link${tip('Watch the folder your CAD tool exports to. Every save re-imports that part.')}</h3>
      ${field('Export folder', '<input id="lk-dir" type="text" placeholder="/Users/me/CAD/exports" spellcheck="false">', 'In Finder, select the folder and press Option-Command-C to copy its path.', 'lk-dir')}
      ${field('Battles per change', '<input id="lk-n" type="number" min="0" max="64" value="4">', 'Against the previous version. 0 skips battles.', 'lk-n')}
      <button class="btn" data-act="link-on">Link folder</button>`;
}

async function pollLink() {
  if (!S.id || !S.link?.link || S.link.id !== S.id) return;
  const id = S.id, r = await call('GET', `beys/${encodeURIComponent(id)}/link`).catch(() => null);
  if (!r || S.id !== id) return;
  S.link = { ...r, id };
  const last = LK.seq[id] ?? null, fresh = r.events.filter(e => last !== null && e.seq > last);
  LK.seq[id] = r.events.at(-1)?.seq ?? 0;
  let changed = false;
  for (const ev of fresh) for (const p of ev.parts || []) {
    const spec = S.cfg.parts[p.part] || (S.cfg.parts[p.part] = { material: 'pla' });
    for (const k of ['template', 'params', 'profile', 'profile_base', 'features']) delete spec[k];
    spec.file = p.file; changed = true;
  }
  for (const ev of r.events) if (ev.job && LK.jobs[ev.job]?.state !== 'done' && LK.jobs[ev.job]?.state !== 'error') LK.jobs[ev.job] = await call('GET', 'jobs/' + ev.job).catch(() => ({ state: 'running' }));
  if (changed) { scheduleSave(); render(); status(`Live link: re-imported ${fresh.flatMap(e => e.parts.map(p => p.part)).join(', ')}`); }
  if (S.propTab === 'history') renderLink();
}
setInterval(() => { pollLink().catch(() => {}); }, 2000);

const SD = { spec: null, name: '' };
function renderStadiumEditor(el) {
  el = el || P('stadium'); if (!el || !S.stadiums) return;
  SD.spec = SD.spec || clone(stadiumBase('classic'));
  const sp = SD.spec, num = (k, l, v, hint) => field(l, `<input id="sd-${k}" type="text" inputmode="decimal" data-sd="${k}" value="${v ?? ''}">`, hint || '', 'sd-' + k);
  const rg = [].concat(sp.ridge || [])[0] || {}, dm = sp.dimple || {}, bp = [].concat(sp.bumps || [])[0] || {}, tl = sp.slope_tilt || {};
  el.innerHTML = `<div class="sec-head"><h2>Stadium Designer${hlp('sim-stadium', 'stadium designer')}</h2><button class="btn" data-act="sd-preview">Preview</button></div>
  ${field('Start from', `<select id="sd-base">${S.stadiums.map(x => opt(x.name, (x.label || x.name) + (x.builtin ? '' : ' (yours)'), '')).join('')}</select>`, '', 'sd-base')}
  ${S.stadiums.find(x => x.name === SD.from)?.source ? `<p class="muted" style="font-size:12px">${esc(S.stadiums.find(x => x.name === SD.from).source)}</p>` : ''}
  <details class="box" open><summary>Bowl</summary><div class="in">
    ${field('Shape', `<select id="sd-shape" data-sd="shape">${[['bowl', 'Bowl'], ['cone', 'Cone'], ['flat', 'Flat with curved edge'], ['profile', 'Drawn profile']].map(([k, l]) => opt(k, l, sp.shape || 'bowl')).join('')}</select>`, '', 'sd-shape')}
    ${sp.shape === 'profile' ? `<div class="actions" style="margin:4px 0 6px"><button class="btn" data-act="sd-draw">Edit profile</button></div>` : `<div class="actions" style="margin:4px 0 6px"><button class="btn" data-act="sd-draw">Draw cross-section</button></div>`}
    ${num('radius', 'Radius (mm)', sp.radius)}${num('depth', 'Depth (mm)', sp.depth)}${num('wall', 'Wall height (mm)', sp.wall)}${num('pockets', 'Exit pockets', sp.pockets ?? 0)}${num('pocket_width', 'Pocket width (°)', sp.pocket_width)}${num('grip', 'Floor grip (×)', sp.grip ?? 1)}
  </div></details>
  <details class="box" ${sp.ridge ? 'open' : ''}><summary>Tornado ridge</summary><div class="in">${num('ridge.r', 'Radius (mm)', rg.r, 'Blank for none')}${num('ridge.height', 'Height (mm)', rg.height)}${num('ridge.width', 'Width (mm)', rg.width)}</div></details>
  <details class="box" ${sp.dimple ? 'open' : ''}><summary>Center dimple</summary><div class="in">${num('dimple.r', 'Radius (mm)', dm.r, 'Blank for none')}${num('dimple.depth', 'Depth (mm)', dm.depth)}</div></details>
  <details class="box" ${sp.bumps ? 'open' : ''}><summary>Bumps</summary><div class="in">${num('bumps.n', 'Count', bp.n, 'Blank for none')}${num('bumps.r', 'At radius (mm)', bp.r)}${num('bumps.height', 'Height (mm)', bp.height)}${num('bumps.width', 'Width (mm)', bp.width)}</div></details>
  <details class="box" ${sp.slope_tilt ? 'open' : ''}><summary>Uneven table</summary><div class="in">${num('slope_tilt.deg', 'Tilt (°)', tl.deg, 'Blank for level')}${num('slope_tilt.dir', 'Toward (°)', tl.dir, '0 is +X, 90 is +Y')}</div></details>
  <div id="sd-msg"></div><div id="sd-chart"><canvas class="xch" style="height:180px"></canvas></div>
  <h3 style="margin-top:10px">Save</h3>
  <div class="row-2" style="grid-template-columns:1fr auto auto"><label class="sr" for="sd-name">Stadium name</label><input id="sd-name" type="text" placeholder="my-arena" value="${esc(SD.name)}"><button class="btn primary" data-act="sd-save">Save</button><button class="btn" data-act="sd-use">Use in battles</button></div>`;
  sdPreview(false);
}
function sdRead() {
  const sp = SD.spec;
  for (const i of $$('[data-sd]')) {
    const k = i.dataset.sd, v = i.value.trim();
    if (k === 'shape') { sp.shape = v; continue; }
    const [a, b] = k.split('.');
    if (!b) { if (v === '') delete sp[a]; else sp[a] = +v; continue; }
    const cur = Array.isArray(sp[a]) ? sp[a][0] : sp[a];
    const o = Object.assign({}, cur || {});
    if (v === '') delete o[b]; else o[b] = +v;
    const req = { ridge: 'r', dimple: 'r', bumps: 'n', slope_tilt: 'deg' }[a];
    const R = sp.radius || 170, dflt = { ridge: { r: R * .7, height: 2.5, width: 8 }, dimple: { r: 15, depth: 2 }, bumps: { n: 6, r: R * .45, height: 2, width: 10 }, slope_tilt: { deg: 1, dir: 0 } }[a];
    if (o[req] == null || o[req] === 0) delete sp[a]; else sp[a] = Object.assign({}, dflt, o);
  }
  if (sp.shape !== 'profile') delete sp.profile;
  for (const i of $$('[data-sd*="."]')) { const [k, f] = i.dataset.sd.split('.'), v = [].concat(sp[k] || [])[0]?.[f]; if (v != null && i.value.trim() === '') i.value = +(+v).toFixed(2); }
  return sp;
}
async function sdPreview(show = true) {
  sdRead();
  try {
    const pr = await call('POST', 'stadium/preview', { spec: SD.spec, grid: 48 });
    $('#sd-msg').innerHTML = `<div class="stat-grid">${stat(fmt(2 * pr.radius, 0) + ' mm', 'Diameter')}${stat(fmt(pr.depth, 1) + ' mm', 'Depth')}${stat(esc((pr.features || []).map(f => f.type.replace('_', ' ')).join(', ') || 'none'), 'Features')}</div>`;
    if (SD.chart) SD.chart.destroy();
    SD.chart = lineChart($('#sd-chart canvas'), { series: [{ name: 'Floor', x: pr.section.map(p => p[0]), y: pr.section.map(p => p[1]) }], xLabel: 'Distance from center', xUnit: 'mm', yLabel: 'Height', yUnit: 'mm' });
    if (show) { clearWorld(); const m = await stadiumModel(SD.spec); shade(m.group, false, true); fitShadow(m.s.radius * 1.15); V.world.add(m.group); V.stadiumS = m.s; frame(new THREE.Box3(new THREE.Vector3(-m.s.radius, -m.s.radius, 0), new THREE.Vector3(m.s.radius, m.s.radius, m.s.depth + m.s.wall)).applyMatrix4(V.world.matrixWorld), 1.1, [.8, .9, .9]); V.stadiumPreview = true; }
  } catch (e) { $('#sd-msg').innerHTML = `<div class="error-box">${esc(e.message)}</div>`; }
}
async function refreshStadiums() { try { S.stadiums = await call('GET', 'stadiums'); } catch { } }

async function renderCompare(el) {
  el = el || P('compare'); if (!el) return;
  S.cmp = S.cmp || [S.id, S.beys.find(b => b.id !== S.id)?.id].filter(Boolean);
  el.innerHTML = `<div class="sec-head"><h2>Compare${hlp('analyze-compare', 'compare')}</h2><button class="btn primary" data-act="cmp-run">Compare</button></div>
    <div class="cmp-picks">${S.beys.map(b => `<label class="check-row"><input type="checkbox" data-cmp value="${esc(b.id)}" ${S.cmp.includes(b.id) ? 'checked' : ''}> ${esc(b.name)}</label>`).join('')}</div><div id="cmp-body"></div>`;
  if (S.cmp.length >= 2) runCompare();
}
async function runCompare() {
  const el = $('#cmp-body'); if (!el) return;
  if (S.cmp.length < 2) { el.innerHTML = '<p class="empty">Pick two or more beys.</p>'; return; }
  try {
    const r = await call('GET', `compare?ids=${S.cmp.map(encodeURIComponent).join(',')}`);
    el.innerHTML = `<div class="table-scroll"><table><thead><tr><th>Metric</th>${r.beys.map((b, i) => `<th class="n"><span class="sw" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${S.lib.colors[i % 6]};margin-right:4px"></span>${esc(b.name)}</th>`).join('')}</tr></thead><tbody>
      ${r.metrics.map(m => `<tr><td>${esc(m.label)}${m.unit ? ` <span class="muted">${esc(m.unit)}</span>` : ''}${tip(m.note)}</td>${r.beys.map(b => { const v = m.values[b.id]; return `<td class="n">${typeof v === 'number' ? fmt(v, Math.abs(v) < 10 ? 3 : 1) : esc(v ?? '–')}</td>`; }).join('')}</tr>`).join('')}
      <tr><td>Tip</td>${r.beys.map(b => `<td class="n">${esc(b.tip?.type || '')} ${b.tip?.size_mm != null ? fmt(b.tip.size_mm, 1) + ' mm' : ''}</td>`).join('')}</tr>
      <tr><td>Tip material</td>${r.beys.map(b => `<td class="n">${esc(b.tip?.material || '–')}</td>`).join('')}</tr></tbody></table></div>`;
  } catch (e) { el.innerHTML = `<div class="error-box">${esc(e.message)}</div>`; }
}

async function renderMassProps() {
  const el = $('#mp-body'); if (!el) return;
  try {
    const d = await loadProps(), T = d.total, m3 = a => `<div class="matrix">${a.flat().map(x => `<span>${fmt(x, 1)}</span>`).join('')}</div>`;
    if (!$('#mp-body')) return;
    el.innerHTML = `<div class="table-scroll"><table class="sortable"><thead><tr>${th('Part', '', false)}${th('Mass g')}${th('Volume mm³')}${th('Density g/cm³')}${th('CoM x, y, z mm', 'Center of mass')}${th('Principal I g·mm²', 'Principal moments of inertia')}</tr></thead><tbody>
      ${d.parts.map(p => `<tr class="click" tabindex="0" data-act="sel-part" data-part="${esc(p.name)}"><td>${esc(p.name)}${p.watertight ? '' : ' <span class="badge warn">open mesh</span>'}</td><td class="n">${fmt(p.mass, 3)}</td><td class="n">${fmt(p.volume, 0)}</td><td class="n">${fmt(p.density, 2)}</td><td class="n">${p.com.map(x => fmt(x, 2)).join(', ')}</td><td class="n">${p.principal.map(x => fmt(x, 0)).join(', ')}</td></tr>`).join('')}
      <tr class="total"><td><b>Total</b></td><td class="n"><b>${fmt(T.mass, 3)}</b></td><td></td><td></td><td class="n">${T.com.map(x => fmt(x, 3)).join(', ')}</td><td class="n">${T.principal.map(x => fmt(x, 0)).join(', ')}</td></tr></tbody></table></div>
      <div class="row-2" style="margin-top:10px;align-items:start"><div><div class="muted" style="font-size:13px">Inertia tensor about the center of mass (g·mm²)</div>${m3(T.inertia)}</div>
      <div><div class="muted" style="font-size:13px">Principal axes (rows)</div><div class="matrix">${T.axes.flat().map(x => `<span>${fmt(x, 3)}</span>`).join('')}</div></div></div>
      <div class="stat-grid s4" style="margin-top:8px">${T.gyration.map((x, i) => stat(fmt(x, 2), `Gyration k${i + 1} mm`, 'Radius of gyration about principal axis ' + (i + 1))).join('')}${stat(T.wcrit_rpm.toLocaleString(), 'Gyroscopic limit rpm', 'Spin above which the bey is gyroscopically stable')}${stat(T.wobble_rpm.toLocaleString(), 'Wobble-out rpm', 'Spin below which the bey cannot stay upright')}</div>
      <div class="actions"><button class="btn" data-act="mp-csv">CSV</button><button class="btn" data-act="mp-show" aria-pressed="${V.ov.com}">${V.ov.com ? 'Hide' : 'Show'} axes in 3D</button></div>`;
    for (const p of S.bey?.parts || []) { const m = $(`#prop-body [data-mass-of="${CSS.escape(p.name)}"]`); if (m) m.textContent = fmt(p.mass, 2) + ' g'; }
  } catch (e) { el.innerHTML = `<div class="error-box">${esc(e.message)}</div>`; }
}

function renderSaveError() { const e = $('#save-error'); if (e) e.innerHTML = S.saveError ? `<div class="error-box" role="alert">Not saved: ${esc(S.saveError)}</div>` : ''; }

function renderSummary() {
  const el = $('#summary'); if (!el || !S.bey) return;
  const s = S.bey.summary;
  el.innerHTML = s ? `<div class="stat-grid"><div class="stat"><b>${fmt(s.mass, 1)} g</b><span>mass</span></div><div class="stat"><b>${fmt(s.diameter, 1)} mm</b><span>diameter</span></div><div class="stat"><b>${fmt(s.height, 1)} mm</b><span>height</span></div><div class="stat"><b>${fmt(s.com[2], 1)} mm</b><span>center of mass height</span></div><div class="stat"><b>${s.wobble_rpm}</b><span>wobble-out rpm</span></div><div class="stat"><b>${S.bey.parts.length}</b><span>parts</span></div></div>`
    : (S.bey.error ? `<div class="error-box">${esc(S.bey.error)}</div>` : '');
  for (const p of S.bey.parts || []) $$(`[data-mass-of="${CSS.escape(p.name)}"]`).forEach(m => { m.textContent = fmt(p.mass, 2) + ' g' + (p.watertight ? '' : ' · open mesh'); });
}

document.addEventListener('change', e => { const b = e.target.closest?.('input[data-burst-layer]'); if (!b || !S.cfg?.burst) return; const n = b.dataset.burstLayer, L = new Set(S.cfg.burst.layer || []); b.checked ? L.add(n) : L.delete(n); S.cfg.burst.layer = Object.keys(S.cfg.parts).filter(x => L.has(x)); scheduleSave(); });

function mechOf(spec) {
  if (spec.action === 'toggle') return 'toggle';
  if (spec.action === 'lock') return 'lock';
  if (spec.action === 'impulse') return 'impulse';
  if (spec.joint) return 'free';
  return 'fixed';
}

function partHTML(name, spec) {
  const lib = S.lib, P = `parts.${name}`;
  const t = spec.template && lib.templates[spec.template];
  const mat = typeof spec.material === 'string' ? spec.material : 'custom';
  const mech = mechOf(spec), j = spec.joint || {};
  const trig = spec.trigger ? Object.keys(spec.trigger).find(k => k !== 'cooldown') : '';
  const others = Object.keys(S.cfg.parts).filter(p => p !== name);
  const swatch = PLASTIC.has(mat) ? S.lib.colors[0] : '#' + (MATCOL[mat] ?? 0x9aa0a6).toString(16).padStart(6, '0');
  return `<details class="part" data-part="${esc(name)}" ${S.open.has(name) ? 'open' : ''}>
  <summary><span class="sw" style="background:${swatch}"></span><span class="pn">${esc(name)}${spec.role === 'tip' || (t && t.role === 'tip' && spec.role !== 'none') ? ' <span class="badge ok">tip</span>' : ''}${mech !== 'fixed' ? ` <span class="badge warn">${mech}</span>` : ''}</span><span class="pm" data-mass-of="${esc(name)}"></span></summary>
  <div class="body">
    <div class="muted" style="font-size:13px">${spec.file ? 'CAD file: ' + esc(spec.file) : spec.features ? 'Modeled with features' : 'Library: ' + esc(t?.label || spec.template)}</div>
    ${F('Material', select(`${P}.material`, mat, [...Object.entries(lib.materials).map(([k, v]) => [k, v.label]), ...(mat === 'custom' ? [['custom', 'Custom']] : [])]))}
    ${F('Mass override', input(`${P}.mass`, spec.mass, 'num', 'placeholder="from material" '), 'Weigh the real part and enter grams. The density is fitted to match.')}
    ${F('Friction', input(`${P}.friction`, spec.friction, 'num', `placeholder="${lib.materials[mat]?.friction ?? ''}"`))}
    ${F('Floor contact', select(`${P}.role`, spec.role || (t?.role === 'tip' ? 'tip' : 'none'), [['none', 'Not the tip'], ['tip', 'Tip: touches the floor']]))}
    ${spec.profile ? `<div class="sec-head"><span class="muted">Shape: drawn profile</span><button class="btn" data-act="profile-revert" data-part="${esc(name)}">Revert shape</button></div>` : ''}
    ${t && !spec.profile ? `<div class="group"><h4>Shape</h4>${t.params.map(p => p.options
      ? F(p.name.replace(/_/g, ' '), select(`${P}.params.${p.name}`, spec.params?.[p.name] ?? p.default, p.options.map(o => [o, o.replace(/_/g, ' ')])), p.help)
      : F(p.name.replace(/_/g, ' ') + (p.unit ? ` (${p.unit})` : ''), input(`${P}.params.${p.name}`, spec.params?.[p.name], typeof p.default === 'string' ? 'str' : 'num', `placeholder="${esc(p.default ?? 'auto')}"`), p.help)).join('')}</div>` : ''}
    <div class="group"><h4>Placement</h4>
      ${F('Attach to', select(`${P}.attach`, spec.attach || '', [['', 'Nothing'], ...others.map(o => [o, o])]), 'Sit at the bottom of another part, then shift by the offset')}
      ${field('Offset (mm)', `<div class="row-3">${[0, 1, 2].map(i => `<input type="text" inputmode="decimal" spellcheck="false" aria-label="Offset ${'xyz'[i]}" data-vec="${esc(P)}.offset" data-i="${i}" value="${spec.offset?.[i] ?? ''}" placeholder="${'xyz'[i]}">`).join('')}</div>`, '', '')}
      ${field('Rotate (°)', `<div class="row-3">${[0, 1, 2].map(i => `<input type="text" inputmode="decimal" spellcheck="false" aria-label="Rotate ${'xyz'[i]}" data-vec="${esc(P)}.rotate" data-i="${i}" value="${spec.rotate?.[i] ?? ''}" placeholder="${'xyz'[i]}">`).join('')}</div>`, 'Use 180 on x to flip a part printed upside down', '')}
      ${field('Fine adjust (mm)', `<div class="row-3">${[0, 1, 2].map(i => `<input type="text" inputmode="decimal" spellcheck="false" aria-label="Fine adjust ${'xyz'[i]}" data-vec="${esc(P)}.shift" data-i="${i}" value="${spec.shift?.[i] ?? ''}" placeholder="${'xyz'[i]}">`).join('')}</div>`, 'Applied after stacking. The Move tool in the 3D view writes here.', '')}
      ${F('Center on axis', select(`${P}.center`, spec.center ? 'true' : '', [['', 'No'], ['true', 'Yes']], 'bool'))}
    </div>
    <div class="group"><h4>Mechanism</h4>
      ${F('Type', select(`_mech.${name}`, mech, [['fixed', 'Fixed'], ['free', 'Free to spin or slide'], ['toggle', 'Moves on command'], ['lock', 'Free, lockable on command'], ['impulse', 'Kicks the bey (jump)']]))}
      ${mech === 'free' || mech === 'toggle' || mech === 'lock' ? `
        ${F('Motion', select(`${P}.joint.type`, j.type || 'hinge', [['hinge', 'Rotate'], ['slide', 'Slide']]))}
        ${field('Axis', `<div class="row-3">${[0, 1, 2].map(i => `<input type="text" inputmode="decimal" spellcheck="false" aria-label="Axis ${'xyz'[i]}" data-vec="${esc(P)}.joint.axis" data-i="${i}" value="${(j.axis || [0, 0, 1])[i]}">`).join('')}</div>`, '', '')}
        ${field('Pivot (mm)', `<div class="row-3">${[0, 1, 2].map(i => `<input type="text" inputmode="decimal" spellcheck="false" aria-label="Pivot ${'xyz'[i]}" data-vec="${esc(P)}.joint.pivot" data-i="${i}" value="${(j.pivot || [0, 0, 0])[i]}">`).join('')}</div>`, '', '')}
        ${mech === 'toggle' ? F(`Travel (${j.type === 'slide' ? 'mm' : '°'})`, input(`${P}.joint.throw`, j.throw, 'num')) : ''}
        ${mech !== 'toggle' ? F('Bearing drag', input(`${P}.joint.damping`, j.damping, 'num', 'placeholder="0.000001"'), 'N·m·s per radian. Higher is stickier.') : ''}
        ${mech === 'free' ? field(`Limits (${j.type === 'slide' ? 'mm' : '°'})`, `<div class="row-2">${[0, 1].map(i => `<input type="text" inputmode="decimal" spellcheck="false" aria-label="Limit ${i ? 'max' : 'min'}" data-vec="${esc(P)}.joint.range" data-i="${i}" value="${j.range?.[i] ?? ''}" placeholder="${i ? 'max' : 'min'}">`).join('')}</div>`, 'Blank for no limit', '') : ''}` : ''}
      ${mech === 'impulse' ? F('Impulse (N·s)', input(`${P}.impulse`, spec.impulse, 'num', 'placeholder="0.14"')) : ''}
      ${WEARMOD ? WEARMOD.jointsUI({ name, spec, cfg: S.cfg }) : ''}
      ${['toggle', 'lock', 'impulse'].includes(mech) ? `
        ${F('Core channel', input(`${P}.channel`, spec.channel, 'num', 'min="1" max="16" placeholder="none"'), 'For timed moves')}
        ${F('Trigger', select(`_trig.${name}`, trig || '', [['', 'Only by channel'], ['below_rpm', 'Once spin drops below'], ['while_above_rpm', 'Out while spin is above (centrifugal)'], ['above_rpm', 'Once spin is above'], ['above_tilt', 'Once tilt passes (°)'], ['on_hit', 'On every hit over (N)']]))}
        ${trig ? F('Trigger value', input(`${P}.trigger.${trig}`, spec.trigger[trig], 'num')) : ''}` : ''}
    </div>
    <div class="actions">${spec.features ? '' : `<button class="btn" data-act="profile-edit" data-part="${esc(name)}" title="Turns the part into a sketch and a revolve in the Feature Tree">Reshape as a profile</button>`}<button class="btn" data-act="rename-part" data-part="${esc(name)}">Rename</button><button class="btn" data-act="dup-part" data-part="${esc(name)}">Duplicate</button><button class="btn danger" data-act="rm-part" data-part="${esc(name)}">Remove</button></div>
  </div></details>`;
}

function onDesignInput(e) {
  const t = e.target, c = S.cfg;
  if (t.dataset.path) {
    const path = t.dataset.path, type = t.dataset.type;
    let v = t.value;
    if (type === 'num') { v = parseNum(v); if (v === null) { t.setAttribute('aria-invalid', 'true'); return; } t.removeAttribute('aria-invalid'); }
    if (type === 'bool') v = v === 'true' ? true : undefined;
    if (path === '_rules') { c.rules = v === 'custom' ? { max_diameter: 45, max_mass: 100 } : v; scheduleSave(); return render(); }
    if (path.startsWith('_mech.')) return setMech(path.slice(6), v);
    if (path.startsWith('_trig.')) { const p = c.parts[path.slice(6)]; p.trigger = v ? { [v]: v === 'on_hit' ? 40 : v === 'above_tilt' ? 15 : 3000 } : undefined; if (!v) delete p.trigger; scheduleSave(); return render(); }
    if (path.endsWith('.role') && v === 'none') { const pn = path.split('.')[1]; const tpl = S.lib.templates[c.parts[pn].template]; v = tpl?.role === 'tip' ? 'none' : undefined; }
    if (path === 'launch.style' && typeof c.launch === 'string') c.launch = {};
    setPath(c, path, v);
    scheduleSave();
    if (e.type === 'change' && (path.endsWith('.joint.type') || path === 'name' || path.endsWith('.attach'))) render();
    return;
  }
  if (t.dataset.vec) {
    const arr = clone(getPath(c, t.dataset.vec) || (t.dataset.vec.endsWith('axis') ? [0, 0, 1] : t.dataset.vec.endsWith('range') ? ['', ''] : [0, 0, 0]));
    const pv = parseNum(t.value);
    if (pv === null) { t.setAttribute('aria-invalid', 'true'); return; } t.removeAttribute('aria-invalid');
    arr[+t.dataset.i] = pv === undefined ? (t.dataset.vec.endsWith('range') ? '' : 0) : pv;
    const empty = arr.every(x => x === 0 || x === '') && !t.dataset.vec.endsWith('axis');
    setPath(c, t.dataset.vec, empty ? undefined : t.dataset.vec.endsWith('range') && arr.some(x => x === '') ? undefined : arr);
    return scheduleSave();
  }
  if (t.dataset.moveSteps !== undefined) {
    const steps = t.value.split(',').map(s => s.trim()).filter(Boolean).map(s => s.split(':').map(Number));
    if (steps.every(s => s.length === 2 && s.every(Number.isFinite))) { c.moves[t.dataset.moveSteps] = steps; scheduleSave(); }
    return;
  }
  if (t.dataset.moveName !== undefined && e.type === 'change') { renameKey(c.moves, t.dataset.moveName, t.value.trim()); scheduleSave(); return render(); }
  if (t.dataset.modeName !== undefined && e.type === 'change') { renameKey(c.modes, t.dataset.modeName, t.value.trim()); scheduleSave(); return render(); }
  if (t.dataset.varSlide !== undefined) { const n = t.dataset.varSlide, v = +(+t.value).toPrecision(6); c.variables[n] = v; const box = $(`[data-var-val="${CSS.escape(n)}"]`); if (box) box.value = v; return scheduleSave(); }
  if ((t.dataset.varLo !== undefined || t.dataset.varHi !== undefined) && e.type === 'change') { const n = t.dataset.varLo ?? t.dataset.varHi, v = parseNum(t.value); if (typeof v !== 'number') { t.setAttribute('aria-invalid', 'true'); return; } const r = [...varRange(c, n)]; r[t.dataset.varLo !== undefined ? 0 : 1] = v; if (r[0] >= r[1]) { t.setAttribute('aria-invalid', 'true'); return; } c.var_ranges = { ...(c.var_ranges || {}), [n]: r }; scheduleSave(); return render(); }
  if (t.dataset.varVal !== undefined) { const v = parseNum(t.value); if (v == null) { t.setAttribute('aria-invalid', 'true'); return; } t.removeAttribute('aria-invalid'); c.variables[t.dataset.varVal] = v; return scheduleSave(); }
  if (t.dataset.varName !== undefined && e.type === 'change') { const n = t.value.trim(); if (!/^[A-Za-z_]\w*$/.test(n)) { t.setAttribute('aria-invalid', 'true'); return; } renameKey(c.variables, t.dataset.varName, n); scheduleSave(); return render(); }
  if (t.dataset.modeJson !== undefined) { try { c.modes[t.dataset.modeJson] = JSON.parse(t.value); t.style.borderColor = ''; scheduleSave(); } catch { t.style.borderColor = 'var(--err)'; } }
}

function renameKey(obj, a, b) { if (!b || a === b || obj[b]) return; const out = {}; for (const [k, v] of Object.entries(obj)) out[k === a ? b : k] = v; Object.keys(obj).forEach(k => delete obj[k]); Object.assign(obj, out); }

function setMech(name, mech) {
  const p = S.cfg.parts[name];
  delete p.action; delete p.impulse; delete p.trigger;
  if (mech === 'fixed') { delete p.joint; delete p.channel; }
  else if (mech === 'impulse') { delete p.joint; p.action = 'impulse'; p.impulse = .14; }
  else {
    p.joint = Object.assign({ type: 'hinge', axis: [0, 0, 1] }, p.joint || {});
    if (mech === 'toggle') { p.action = 'toggle'; p.joint.throw ??= p.joint.type === 'slide' ? 2 : 30; }
    if (mech === 'lock') { p.action = 'lock'; p.joint.type = 'hinge'; }
    if (mech !== 'toggle') delete p.joint.throw;
  }
  scheduleSave(); render();
}

/* ---------- check ---------- */
function durabilityHTML(d) {
  if (!d) return '';
  const v = (x, k = 0) => x == null ? '–' : fmt(x, k);
  return `<section id="dur-sec"><div class="sec-head"><h3>Durability${hlp('make-durability', 'durability')}</h3></div>
    <div class="row-2" style="grid-template-columns:auto auto 1fr;align-items:center;margin-bottom:6px"><label class="vb-l" for="dur-force">Hit force (N)</label><div style="display:flex;gap:6px"><input id="dur-force" type="text" inputmode="decimal" value="${fmt(d.force, 0)}" style="width:80px"><button class="btn" data-act="dur-run">Recheck</button></div><span class="muted">${esc(d.force_source || '')}</span></div>
    ${(d.parts || []).length ? `<div class="table-scroll"><table class="sortable"><thead><tr>${th('Part', '', false)}${th('Material', '', false)}${th('Contact MPa', 'Hertz line-contact pressure at the outermost edge against steel')}${th('Dent MPa', 'Pressure where the material starts to dent: 1.6 × yield')}${th('Bending MPa', 'Cantilever bending stress at the blade root')}${th('Yield MPa', 'Material yield strength')}${th('SF contact', 'Dent pressure / contact pressure')}${th('SF bending', 'Yield / bending stress')}${th('SF', 'Lower of the two safety factors')}${th('Edge r mm', 'Fitted radius of the hitting edge')}${th('Root w×h mm', 'Blade root cross-section')}</tr></thead><tbody>
    ${d.parts.map(p => p.verdict === 'unknown' ? `<tr><td>${esc(p.name)}</td><td>${esc(p.material)}</td><td colspan="9" class="muted">open mesh, not computed</td></tr>`
      : `<tr><td>${esc(p.name)}</td><td>${esc(p.material)}</td><td class="n">${v(p.contact_mpa)}</td><td class="n">${v(p.dent_mpa)}</td><td class="n">${v(p.bending_mpa)}</td><td class="n">${v(p.yield_mpa)}</td><td class="n">${v(p.sf_contact, 2)}</td><td class="n">${v(p.sf_bending, 2)}</td><td class="n"><b>${v(p.safety_factor, 2)}</b></td><td class="n">${v(p.edge_radius, 2)}</td><td class="n">${p.root_width != null ? `${fmt(p.root_width, 2)}×${fmt(p.root_height, 2)}` : '–'}</td></tr>`).join('')}</tbody></table></div>`
    : '<p class="empty">No part reaches the outer edge.</p>'}</section>`;
}

async function renderBalance() {
  const el = $('#bal-body'); if (!el || !S.id) return;
  try {
    const b = await call('GET', `beys/${encodeURIComponent(S.id)}/balance`);
    if (!$('#bal-body')) return;
    const sg = b.suggestions || [];
    const rows = sg.map(x => x.items.map((it, j) => `<tr${j ? '' : ' class="grp"'}>${j ? '' : `<td rowspan="${x.items.length}">${x.kind === 'add' ? 'Add' : 'Drill'}</td><td rowspan="${x.items.length}" class="n">${x.planes}</td>`}<td>${esc(x.host)}</td><td class="n">${fmt(it.mass_g, 3)}</td><td class="n">${fmt(it.r, 1)}</td><td class="n">${fmt(it.angle, 0)}</td><td class="n">${fmt(it.z, 2)}</td><td>${esc(it.side)}</td><td class="n">${fmt(it.dia, 1)}</td><td class="n">${fmt(it.height ?? it.depth, 2)}</td>${j ? '' : `<td rowspan="${x.items.length}" class="n">${fmt(x.residual?.imbalance_gmm, 4)}</td><td rowspan="${x.items.length}" class="n">${fmt(x.residual?.axis_tilt, 3)}</td><td rowspan="${x.items.length}">${x.kind === 'add' ? `<button class="chip" data-act="bal-apply" data-i="${x.index}">Apply</button>` : ''}</td>`}</tr>`).join('')).join('');
    el.innerHTML = `<div class="stat-grid">${stat(fmt(b.imbalance_gmm, 4), 'Imbalance g·mm', 'Total mass × center of mass offset from the spin axis')}${stat(fmt(b.com_offset_um, 1), 'CoM offset µm', 'Center of mass distance from the spin axis')}${stat(fmt(b.axis_tilt, 3), 'Axis tilt °', 'Angle between the principal axis and the spin axis')}</div>
      ${sg.length ? `<div class="table-scroll" style="margin-top:8px"><table><thead><tr>${th('Op', '', false)}${th('Planes', 'One plane moves the center of mass. Two planes also cancel axis tilt.')}${th('Host', 'Part that takes the weight or hole', false)}${th('Mass g', 'Added or removed mass')}${th('r mm', 'Distance from the spin axis')}${th('Angle °', 'Counterclockwise from +X, seen from above')}${th('z mm', 'Height above the tip')}${th('Side', '', false)}${th('Ø mm', 'Counterweight or hole diameter')}${th('h mm', 'Counterweight height or hole depth')}${th('Resid. g·mm', 'Predicted imbalance after this operation')}${th('Resid. tilt °', 'Predicted axis tilt after this operation')}<th><span class="sr">Apply</span></th></tr></thead><tbody>${rows}</tbody></table></div>`
        : `<p class="empty">${b.imbalance_gmm < .005 && b.axis_tilt < .05 ? 'No operation computed: under 0.005 g·mm and 0.05°.' : 'No rigid closed host part.'}</p>`}`;
  } catch (e) { el.innerHTML = `<div class="error-box">${esc(e.message)}</div>`; }
}

function limitRows(c) {
  const ch = c.rules.find(r => /^Channels used/.test(r.msg));
  return c.limits.map(l => `<tr><td>${esc(l.label)} ${l.kind}</td><td class="n">${fmt(l.value, 2)} ${esc(l.unit)}</td><td class="n">${fmt(l.limit, 2)} ${esc(l.unit)}</td><td><span class="badge ${l.ok ? 'ok' : 'fail'}">${l.ok ? 'Pass' : 'Fail'}</span></td></tr>`).join('')
    + (ch ? `<tr><td>Channels</td><td class="n">${esc(ch.msg.replace(/^Channels used: /, '').replace(/ \(.*$/, ''))}</td><td class="n">1 to 16</td><td><span class="badge ${ch.ok ? 'ok' : 'fail'}">${ch.ok ? 'Pass' : 'Fail'}</span></td></tr>` : '');
}

function printRows(c) {
  const v = (x, k = 2) => x == null ? '–' : fmt(x, k);
  return c.parts.map(p => { const q = p.dfm_data || {}; return `<tr><td>${esc(p.name)}</td><td>${esc(p.material)}</td><td title="${esc(p.process_label)}">${esc(p.process_label.match(/\(([^)]+)\)/)?.[1] || p.process_label)}</td><td class="n">${fmt(p.mass, 2)}</td><td class="n">${v(q.wall_mm)}</td><td class="n">${v(q.min_wall_mm)}</td><td class="n">${v(q.good_wall_mm)}</td><td class="n">${v(q.support_mm2, 0)}</td><td>${esc(q.orient || '–')}</td><td class="n">${q.voids ?? 0}</td><td>${q.watertight === false ? 'No' : 'Yes'}</td></tr>`; }).join('');
}

async function renderCheck(el) {
  if (!S.id) { el.innerHTML = '<h2>Check</h2><p class="empty">No bey open.</p>'; return; }
  el.innerHTML = `<h2>Check</h2><p class="muted">Checking ${esc(S.cfg?.name || S.id)}…</p>`;
  const rules = $('#check-rules')?.value;
  try {
    const c = await call('GET', `beys/${encodeURIComponent(S.id)}/check${rules ? '?rules=' + rules : ''}`);
    if (S.tab !== 'check') return;
    setTimeout(renderBalance, 0);
    const rs = rules || (typeof S.cfg.rules === 'string' ? S.cfg.rules : 'open');
    el.innerHTML = `
    <div class="sec-head"><h2>${esc(c.name)}</h2><button class="btn primary" data-act="export" title="One STL per part in print orientation, REPORT.md and bey.toml">Print files</button><p hidden id="chk-done"></p></div>
    <div class="stat-grid s4">${stat(fmt(c.mass, 2) + ' g', 'Mass')}${stat(fmt(c.diameter, 2) + ' mm', 'Diameter', 'Moving parts at full travel')}${stat(fmt(c.height, 2) + ' mm', 'Height')}${stat(fmt(c.com_height, 2) + ' mm', 'CoM height', 'Center of mass above the tip')}
    ${stat(Number(c.wobble_rpm).toLocaleString(), 'Wobble-out rpm', 'Spin below which the bey cannot stay upright')}${stat(fmt(c.ratio, 3), 'Iz / I⊥', 'Spin inertia over tilt inertia')}${stat(fmt(c.imbalance_gmm, 3), 'Imbalance g·mm', 'Total mass × center of mass offset')}${stat(fmt(c.axis_tilt, 3) + '°', 'Axis tilt', 'Principal axis against the spin axis')}</div>
    <section><div class="sec-head"><h3>Rules${hlp('make-rules', 'rules')}</h3><label class="sr" for="check-rules">Ruleset</label><select id="check-rules" style="width:auto">${Object.entries(S.lib.rulesets).map(([k, v]) => opt(k, v.label, rs)).join('')}</select></div>
      ${c.limits.length || c.rules.some(r => /^Channels used/.test(r.msg)) ? `<table><thead><tr>${th('Limit', '', false)}${th('Value')}${th('Limit value')}${th('Result', '', false)}</tr></thead><tbody>${limitRows(c)}</tbody></table>` : '<p class="empty">No limits in this ruleset.</p>'}</section>
    ${durabilityHTML(c.durability)}
    <section><div class="sec-head"><h3>Balance${hlp('make-balance', 'balance')}</h3></div><div id="bal-body"><p class="muted">Computing…</p></div></section>
    <section><div class="sec-head"><h3>Printability${hlp('make-print', 'printability')}</h3></div><div class="table-scroll"><table class="sortable"><thead><tr>${th('Part', '', false)}${th('Material', '', false)}${th('Process', '', false)}${th('Mass g')}${th('Wall mm', 'Thinnest wall away from edges (1st percentile)')}${th('Min mm', 'Process minimum wall')}${th('Rec. mm', 'Process recommended wall')}${th('Overhang mm²', 'Overhang area needing support in the better of the two orientations')}${th('Orient', 'Orientation with less overhang', false)}${th('Voids', 'Sealed internal voids')}${th('Closed', 'Watertight mesh', false)}</tr></thead><tbody>${printRows(c)}</tbody></table></div></section>`;
  } catch (e) { el.innerHTML = `<h2>Check</h2><div class="error-box">${esc(e.message)}</div>`; }
}

/* ---------- battle ---------- */
const stadiumBase = n => S.stadiums?.find(x => x.name === n)?.spec || S.lib.stadiums[n] || {};
function stadiumHTML(prefix, st) {
  const s = Object.assign({}, stadiumBase(st.preset || 'classic'), st);
  const o = S.stadiums ? S.stadiums.map(x => [x.name, (x.label || x.name) + (x.builtin ? '' : ' (yours)')]) : Object.entries(S.lib.stadiums).map(([k, v]) => [k, v.label]);
  return `${field('Stadium', `<select id="${prefix}-st" data-st="preset">${o.map(([k, l]) => opt(k, l, st.preset || 'classic')).join('')}</select>`, '', prefix + '-st')}
  <details><summary class="muted" style="cursor:pointer;margin:4px 0">Adjust the stadium</summary>
    ${field('Shape', `<select id="${prefix}-sh" data-st="shape">${[['bowl', 'Bowl'], ['cone', 'Cone'], ['flat', 'Flat with curved edge']].map(([k, l]) => opt(k, l, s.shape)).join('')}</select>`, '', prefix + '-sh')}
    ${[['radius', 'Radius (mm)'], ['depth', 'Depth (mm)'], ['wall', 'Wall height (mm)'], ['pockets', 'Exit pockets'], ['pocket_width', 'Pocket width (°)'], ['grip', 'Floor grip (×)'], ['floor_E', 'Floor stiffness (GPa)']].map(([k, l]) =>
      field(l, `<input id="${prefix}-${k}" type="number" step="any" data-st="${k}" value="${s[k] ?? (k === 'floor_E' ? 2.3 : '')}">`, '', `${prefix}-${k}`)).join('')}
  </details>`;
}

function readStadium(root) {
  const st = {};
  $$('[data-st]', root).forEach(i => { if (i.value !== '') st[i.dataset.st] = i.dataset.st === 'preset' || i.dataset.st === 'shape' ? i.value : +i.value; });
  const base = stadiumBase(st.preset);
  for (const k of Object.keys(st)) if (k !== 'preset' && base && base[k] === st[k]) delete st[k];
  if (st.floor_E === 2.3) delete st.floor_E;
  return st;
}

function battleDefaults() {
  if (!S.battle) S.battle = { slots: [{ id: S.id || S.beys[0]?.id, rpm: 6500 }, { id: S.beys.find(b => b.id !== S.id)?.id || S.beys[0]?.id, rpm: 7500 }], n: 8, time: 60, quality: 'normal', judge: 'spin', stadium: { preset: 'classic' } };
  return S.battle;
}

const beySpin = id => S.beys.find(b => b.id === id)?.spin || 'right';
const fitLaunchers = spin => Object.entries(S.launchers?.launchers || {}).filter(([, v]) => !v.spins || v.spins.includes(spin));
function launchOpts(cur, kind, spin = 'right') {
  const L = S.launchers; if (!L) return '';
  if (kind === 'launcher') return opt('', 'Exact rpm, no launcher', cur || '') + fitLaunchers(spin).map(([k, v]) => opt(k, v.label, cur || '')).join('');
  if (kind === 'pull') return Object.keys(L.pulls).map(k => opt(k, k[0].toUpperCase() + k.slice(1) + ' pull', cur || 'normal')).join('');
  if (kind === 'technique') return Object.entries(L.techniques).map(([k, v]) => opt(k, v.label, cur || 'flat')).join('');
  if (kind === 'grip') return Object.entries(L.grips).map(([k, v]) => opt(k, v.label, cur || 'launcher_grip')).join('');
  return '';
}
function rbLaunchers(id) { const fit = fitLaunchers(beySpin(id)), def = fit.some(([k]) => k === S.launchers?.profile.launcher) ? S.launchers.profile.launcher : fit[0]?.[0]; return fit.map(([k, v]) => opt(k, v.label, def)).join(''); }
function launchRow(s, i) {
  if (!S.launchers) return '';
  return `<div class="row-3" style="margin-top:6px"><select aria-label="Launcher for bey ${i + 1}" data-slot="${i}" data-k="launcher">${launchOpts(s.launcher, 'launcher', s.spin || beySpin(s.id))}</select><select aria-label="Pull strength for bey ${i + 1}" data-slot="${i}" data-k="pull" ${s.launcher ? '' : 'disabled'}>${launchOpts(s.pull, 'pull')}</select><select aria-label="Launch technique for bey ${i + 1}" data-slot="${i}" data-k="technique" ${s.launcher ? '' : 'disabled'}>${launchOpts(s.technique, 'technique')}</select></div>`;
}

function slotHTML(s, i) {
  const b = S.beys.find(x => x.id === s.id);
  return `<div class="slot" style="border-left-color:${S.lib.colors[i % 6]}"><div class="slot-head"><label class="sr" for="slot-${i}">Bey ${i + 1}</label><select id="slot-${i}" data-slot="${i}" data-k="id">${S.beys.map(x => opt(x.id, x.name, s.id)).join('')}</select>${i > 1 ? `<button class="btn icon" data-act="slot-rm" data-i="${i}" aria-label="Remove bey ${i + 1}">✕</button>` : ''}</div>
  <div class="row-3" style="margin-top:6px"><input type="number" aria-label="Launch rpm" data-slot="${i}" data-k="rpm" value="${s.launcher ? '' : s.rpm ?? 6500}" placeholder="${s.launcher ? 'from launcher' : 'rpm'}" ${s.launcher ? 'disabled' : ''}><select aria-label="Launch style" data-slot="${i}" data-k="style">${[['', 'Its own style'], ['attack', 'Attack'], ['stamina', 'Stamina'], ['defense', 'Defense'], ['random', 'Random']].map(([k, l]) => opt(k, l, s.style || '')).join('')}</select><input type="number" aria-label="Launch tilt degrees" data-slot="${i}" data-k="tilt" value="${s.tilt ?? ''}" placeholder="tilt °"></div>
  <div class="row-2" style="margin-top:6px"><select aria-label="Spin direction" data-slot="${i}" data-k="spin">${[['', 'Its own spin'], ['right', 'Right spin'], ['left', 'Left spin']].map(([k, l]) => opt(k, l, s.spin || '')).join('')}</select><input type="text" aria-label="Mode" data-slot="${i}" data-k="mode" value="${esc(s.mode || '')}" placeholder="mode (optional)"></div>
  ${launchRow(s, i)}
  <input type="text" style="margin-top:6px" aria-label="Moves" data-slot="${i}" data-k="moves" value="${esc(s.moves || '')}" placeholder="moves, e.g. phantom_step@2.5, anvil@8">
  ${b ? '' : '<div class="error-box">Pick a bey</div>'}</div>`;
}

function renderBattle(el) {
  const B = battleDefaults();
  el.innerHTML = `<h2>Battle</h2>
  <section><div class="sec-head"><h3>Beys</h3>${B.slots.length < 6 ? '<button class="btn" data-act="slot-add">Add a bey</button>' : ''}</div>${B.slots.map(slotHTML).join('')}</section>
  <section id="battle-st">${stadiumHTML('bt', B.stadium)}</section>
  <section><h3>Rules</h3>
    ${field('Battles', `<input id="bt-n" type="number" min="1" max="200" value="${B.n}">`, '', 'bt-n')}
    ${field('Time limit (s)', `<input id="bt-time" type="number" min="1" value="${B.time}">`, '', 'bt-time')}
    ${field('At the time limit', `<select id="bt-judge">${opt('spin', 'Most spin left wins', B.judge)}${opt('draw', 'Draw', B.judge)}</select>`, '', 'bt-judge')}
    ${field('Accuracy', `<select id="bt-q">${opt('fast', 'Fast', B.quality)}${opt('normal', 'Normal', B.quality)}${opt('fine', 'Fine (slow)', B.quality)}</select>`, '', 'bt-q')}
    <div class="actions"><button class="btn primary" data-act="run-battle">Run battles</button></div>
    <div id="battle-progress"></div>
  </section>
  `;
  if (B.result) renderBattleResults();
}

function hitsHTML() {
  const B = S.battle, x = B?.watch != null ? B.result.results[B.watch] : null;
  if (!x?.impacts?.length) return '';
  const name = i => esc(x.beys[i]);
  return `<h3 style="margin-top:14px">Hits, battle ${B.watch + 1}</h3><div class="table-scroll"><table class="sortable fit"><thead><tr>${th('Time s')}${th('Between', '', false)}${th('Peak N', 'Peak contact force')}${th('r mm', 'Distance from the stadium center')}${th('z mm', 'Height above the floor')}</tr></thead><tbody>
  ${x.impacts.slice(0, 300).map(h => `<tr class="click" tabindex="0" data-act="hit" data-t="${h.t_peak ?? h.t}" title="Jump to this hit"><td class="n">${(h.t_peak ?? h.t).toFixed(3)}</td><td>${name(h.a)} / ${name(h.b)}</td><td class="n">${fmt(h.peak, 1)}</td><td class="n">${h.pos ? fmt(Math.hypot(h.pos[0], h.pos[1]), 1) : '–'}</td><td class="n">${h.pos ? fmt(h.pos[2], 1) : '–'}</td></tr>`).join('')}</tbody></table></div>`;
}

function readBattle() {
  const B = S.battle;
  B.stadium = readStadium($('#battle-st'));
  B.n = +$('#bt-n').value; B.time = +$('#bt-time').value; B.judge = $('#bt-judge').value; B.quality = $('#bt-q').value;
  return { beys: B.slots.map(s => { const o = Object.fromEntries(Object.entries(s).filter(([k, v]) => v !== '' && v != null && !['launcher', 'pull', 'technique'].includes(k))); if (s.launcher) { o.profile = { launcher: s.launcher, pull: s.pull || 'normal', technique: s.technique || 'flat' }; delete o.rpm; } return o; }), n: B.n, time: B.time, judge: B.judge, quality: B.quality, stadium: B.stadium, replays: Math.min(B.n, 12) };
}

const JOBN = { fea: 'FEA', revisions: 'Version battle', media_rpm: 'Spin read', media_track: 'Tracking', media_fit: 'Fit', deck: 'Deck build', robustness: 'Robustness', optimize: 'Optimize', battle: 'Battle', stamina: 'Stamina', tournament: 'Tournament', sweep: 'Sweep', combos: 'Combos', calibrate: 'Calibration', wear: 'Wear', meta: 'Meta', match: 'Match' };
async function runJob(kind, params, progEl) {
  const j = await call('POST', 'jobs', { kind, params }), t0 = performance.now();
  progEl.innerHTML = `<div class="progress" role="progressbar" aria-label="Simulation progress" aria-valuemin="0" aria-valuemax="100"><i></i></div><p class="muted" id="prog-txt">Starting…</p>`;
  let fails = 0;
  for (;;) {
    await new Promise(r => setTimeout(r, 600));
    let s;
    try { s = await call('GET', 'jobs/' + j.id); fails = 0; }
    catch (err) { if (++fails > 20) throw err; continue; }
    const pct = s.total ? Math.round(100 * s.done / s.total) : 0;
    const bar = $('.progress', progEl); if (bar) { bar.firstChild.style.width = pct + '%'; bar.setAttribute('aria-valuenow', pct); }
    const txt = $('#prog-txt', progEl); if (txt) txt.textContent = s.total ? `${s.done} of ${s.total} simulations` : 'Starting…';
    status(`${JOBN[kind] || kind} ${s.done}/${s.total || '?'}`);
    if (s.state === 'done') { progEl.innerHTML = ''; status(`${JOBN[kind] || kind} done, ${Math.round((performance.now() - t0) / 1000)} s`); return { ...s.result, job: j.id }; }
    if (s.state === 'error') { progEl.innerHTML = `<div class="error-box">${esc(s.error)}</div>`; status(''); throw new Error(s.error); }
  }
}

function renderBattleResults() {
  const el = P('hits'); if (!el) return;
  if (!S.battle?.result) { el.innerHTML = '<p class="empty">No battles run yet.</p>'; return; }
  const r = S.battle.result, s = r.summary;
  el.innerHTML = `<div class="sec-head"><h3>Results${hlp('sim-hits', 'results')}</h3></div>
  <div class="stat-grid s4">${stat(r.results.length, 'Battles')}${stat(s.draws, 'Draws')}${stat(s.avg_time + ' s', 'Mean time')}${stat(s.avg_hits, 'Mean hits')}${stat(s.peak_impact + ' N', 'Peak hit')}${stat(s.median_impact + ' N', 'Median hit')}</div>
  <table style="margin-top:8px"><thead><tr><th>Bey</th><th class="n">Wins</th><th class="n">Points</th><th>Finishes</th></tr></thead><tbody>
  ${s.beys.map((b, i) => `<tr><td><span class="sw" style="display:inline-block;width:10px;height:10px;border-radius:50%;background:${S.lib.colors[i % 6]};margin-right:6px"></span>${esc(b.name)}<div class="bar" style="margin-top:4px"><i style="width:${100 * b.win_rate}%;background:${S.lib.colors[i % 6]}"></i></div></td><td class="n">${b.wins} (${Math.round(100 * b.win_rate)}%)</td><td class="n">${b.points}</td><td>${Object.entries(b.finishes).map(([k, v]) => `${esc(k)} ${v}`).join(', ') || '–'}</td></tr>`).join('')}
  </tbody></table>
  <h3 style="margin-top:14px">Battles</h3>
  <div class="table-scroll"><table class="sortable fit"><thead><tr>${th('#')}${th('Winner', '', false)}${th('Finish', '', false)}${th('Time s')}${th('Hits')}</tr></thead><tbody>
  ${r.results.map((x, k) => `<tr class="click ${S.battle.watch === k ? 'sel' : ''}" tabindex="0" data-act="watch" data-k="${k}" title="Watch battle ${k + 1}"><td class="n">${k + 1}</td><td>${x.winner == null ? 'Draw' : esc(x.beys[x.winner])}</td><td>${x.finish.startsWith('time') || x.winner == null ? esc(x.finish) : x.eliminations.map(e => esc(e.name) + ' ' + esc(e.how)).join(', ')}</td><td class="n">${x.time}</td><td class="n">${x.hits}</td></tr>`).join('')}
  </tbody></table></div>${burstHTML(r)}${xdashHTML(r)}${modeEventsHTML()}<div id="hits-table">${hitsHTML()}</div>`;
}
function burstHTML(r) {
  const rows = r.summary.beys.map((b, i) => { const xs = r.results.map(x => (x.burst || []).find(y => y.bey === i)).filter(Boolean); return xs.length ? { name: b.name, n: xs.length, burst: xs.filter(x => x.burst_t != null).length, clicks: xs.reduce((a, x) => a + x.clicks, 0) / xs.length, of: xs[0].of, peak: Math.max(...xs.map(x => x.peak_deg)), deg: xs[0].click_deg, tq: xs[0].torque_nmm, t: xs.filter(x => x.burst_t != null).map(x => x.burst_t) } : null; }).filter(Boolean);
  if (!rows.length) return '';
  return `<h3 style="margin-top:14px">Burst lock${tip('Layer clicks reached per battle. Each click is one tooth of rotation against the spin; the layer bursts at the last click.')}</h3><table><thead><tr><th>Bey</th><th class="n">Bursts</th><th class="n">Clicks${tip('Mean clicks reached per battle, out of the clicks it takes to burst')}</th><th class="n">Peak °</th><th class="n">Burst time s</th></tr></thead><tbody>${rows.map(x => `<tr><td>${esc(x.name)}</td><td class="n">${x.burst} of ${x.n}</td><td class="n">${fmt(x.clicks, 2)} of ${x.of}</td><td class="n">${fmt(x.peak, 1)}</td><td class="n">${x.t.length ? fmt(x.t.reduce((a, b) => a + b, 0) / x.t.length, 2) : '–'}</td></tr>`).join('')}</tbody></table>`;
}
function xdashHTML(r) {
  const rows = r.summary.beys.map((b, i) => { const xs = r.results.map(x => (x.xdash || []).find(y => y.bey === i)).filter(Boolean); return xs.length ? { name: b.name, n: xs.length, t: xs.reduce((a, x) => a + x.rail_s, 0) / xs.length, on: xs.filter(x => x.rail_s > 0).length, peak: Math.max(...xs.map(x => x.peak_speed)) } : null; }).filter(Boolean);
  if (!rows.length) return '';
  return `<h3 style="margin-top:14px">Xtreme Dash${tip('Time the bit gear spent driven by the rail, and the fastest speed reached while on it')}</h3><table><thead><tr><th>Bey</th><th class="n">Battles on rail</th><th class="n">Rail time s${tip('Mean per battle')}</th><th class="n">Peak m/s</th></tr></thead><tbody>${rows.map(x => `<tr><td>${esc(x.name)}</td><td class="n">${x.on} / ${x.n}</td><td class="n">${fmt(x.t, 2)}</td><td class="n">${fmt(x.peak, 2)}</td></tr>`).join('')}</tbody></table>`;
}
function modeEventsHTML() {
  const ev = WEARMOD && V.result ? WEARMOD.gimmickEventsForTimeline(V.result) : [];
  if (!ev.length) return '';
  return `<h3 style="margin-top:14px">Gimmicks</h3><table><thead><tr><th class="n">Time</th><th>Bey</th><th>Event</th></tr></thead><tbody>${ev.map(x => `<tr class="click" tabindex="0" data-act="seek-t" data-t="${x.t}"><td class="n">${fmt(x.t, 2)} s</td><td>${esc(S.battle?.result?.summary?.beys?.[x.bey]?.name ?? 'Bey ' + (x.bey + 1))}</td><td>${esc(x.label)}</td></tr>`).join('')}</tbody></table>`;
}

async function watch(k) {
  const B = S.battle, r = B.result;
  if (k >= (r.params.replays ?? 0)) { status(`No replay for battle ${k + 1}, first 12 kept`); return; }
  B.watch = k; B.replayOn = true; renderBattleResults();
  status('Loading replay…');
  const rep = await call('GET', `jobs/${r.job}/replay/${k}`);
  const ids = r.params.beys.map(b => b.id);
  const cfgs = await Promise.all(ids.map(async id => (await call('GET', `beys/${encodeURIComponent(id)}`)).cfg));
  await showBattle(r.results[k], rep, ids, cfgs, r.params.stadium);
  status('');
}

/* ---------- lab ---------- */
function beyChecks(sel) { return `<div>${S.beys.map(b => `<label class="check-row"><input type="checkbox" data-pick value="${esc(b.id)}" ${sel.includes(b.id) ? 'checked' : ''}> ${esc(b.name)}</label>`).join('')}</div>`; }

function renderLab(el) {
  const sub = S.lab || 'optimize';
  const tabs = [['optimize', 'Optimize'], ['robust', 'Robustness'], ['stamina', 'Stamina test'], ['sweep', 'Sweep a setting'], ['combos', 'Combo finder']];
  let body = '';
  const sel = S.labSel || (S.id ? [S.id] : []);
  if (sub === 'stamina') body = `<h3>Beys</h3>${beyChecks(sel)}
    ${field('Launch rpm', '<input id="lab-rpm" type="number" value="6500">', '', 'lab-rpm')}${field('Runs each', '<input id="lab-n" type="number" value="3" min="1">', '', 'lab-n')}${field('Time limit (s)', '<input id="lab-time" type="number" value="600">', '', 'lab-time')}
    <div id="lab-st">${stadiumHTML('lab', { preset: 'classic' })}</div>${field('Accuracy', `<select id="lab-q">${opt('fast', 'Fast', 'fast')}${opt('normal', 'Normal', '')}</select>`, '', 'lab-q')}`;
  if (sub === 'sweep') body = `    ${field('Bey A', `<select id="sw-a">${S.beys.map(b => opt(b.id, b.name, S.id)).join('')}</select>`, '', 'sw-a')}${field('Bey B', `<select id="sw-b">${S.beys.map(b => opt(b.id, b.name, S.beys.find(x => x.id !== S.id)?.id)).join('')}</select>`, '', 'sw-b')}
    ${field('Change', `<select id="sw-path">${[['beys.0.rpm', 'Bey A launch rpm'], ['beys.1.rpm', 'Bey B launch rpm'], ['beys.0.tilt', 'Bey A launch tilt'], ['beys.0.style', 'Bey A launch style'], ['stadium.grip', 'Floor grip'], ['stadium.depth', 'Stadium depth'], ['stadium.radius', 'Stadium radius'], ['time', 'Time limit']].map(([k, l]) => opt(k, l, '')).join('')}</select>`, '', 'sw-path')}
    ${field('Values', '<input id="sw-values" type="text" value="5000, 6000, 7000, 8000, 9000">', 'Comma separated', 'sw-values')}${field('Battles each', '<input id="lab-n" type="number" value="6">', '', 'lab-n')}
    ${field('Launch rpm', '<input id="lab-rpm" type="number" value="7000">', 'For beys the sweep does not change', 'lab-rpm')}${field('Time limit (s)', '<input id="lab-time" type="number" value="60">', '', 'lab-time')}
    <div id="lab-st">${stadiumHTML('lab', { preset: 'classic' })}</div>${field('Accuracy', `<select id="lab-q">${opt('fast', 'Fast', 'fast')}${opt('normal', 'Normal', '')}</select>`, '', 'lab-q')}`;
  if (sub === 'combos') {
    const base = S.labBase || S.id;
    const partsOf = S.beys.flatMap(b => b.partNames?.map(p => [b, p]) || []);
    body = `    ${field('Base bey', `<select id="cb-base">${S.beys.map(b => opt(b.id, b.name, base)).join('')}</select>`, '', 'cb-base')}
    <div id="cb-slots"><p class="muted">Loading parts…</p></div>
    <h3 style="margin-top:12px">Stock parts${tip('Each pick swaps in whole, mechanism included')}</h3>
    <div id="cb-stock">${STOCK_KINDS[beySys(base)].map(([k, l]) => field(l, `<select id="cbs-${k}" multiple size="4" data-stock="${k}"></select>`, '', 'cbs-' + k)).join('')}</div>
    ${field('Opponent', `<select id="cb-opp"><option value="">None, stamina only</option>${S.beys.map(b => opt(b.id, b.name, '')).join('')}</select>`, '', 'cb-opp')}
    ${field('Runs each', '<input id="lab-n" type="number" value="3">', '', 'lab-n')}${field('Launch rpm', '<input id="lab-rpm" type="number" value="7000">', '', 'lab-rpm')}
    <div id="lab-st">${stadiumHTML('lab', { preset: 'classic' })}</div>`;
  }
  if (sub === 'robust') {
    const L = S.launchers;
    body = `    ${field('Bey', `<select id="rb-bey">${S.beys.map(b => opt(b.id, b.name, S.id)).join('')}</select>`, '', 'rb-bey')}
    ${field('Opponent', `<select id="rb-opp"><option value="">None, stamina only</option>${S.beys.map(b => opt(b.id, b.name, S.beys.find(x => x.id !== S.id)?.id)).join('')}</select>`, '', 'rb-opp')}
    ${field('Launcher', `<select id="rb-launcher">${rbLaunchers(S.id)}</select>`, 'Only launchers that fit the bey\'s spin direction', 'rb-launcher')}
    ${field('Pull', `<select id="rb-pull">${launchOpts(L?.profile.pull, 'pull')}</select>`, '', 'rb-pull')}
    ${field('Technique', `<select id="rb-tech">${launchOpts(L?.profile.technique, 'technique')}</select>`, '', 'rb-tech')}
    ${field('Grip', `<select id="rb-grip">${launchOpts(L?.profile.grip, 'grip')}</select>`, '', 'rb-grip')}
    ${field('Consistency', `<input id="rb-cons" type="range" min="0" max="1" step="0.05" value="${L?.profile.consistency ?? .7}" style="accent-color:var(--accent)">`, '0: widest launch spread. 1: tightest.', 'rb-cons')}
    ${field('Launches', '<input id="lab-n" type="number" value="40" min="8">', '', 'lab-n')}${field('Time limit (s)', '<input id="lab-time" type="number" value="30">', '', 'lab-time')}
    <input id="lab-rpm" type="hidden" value="0">
    <div id="lab-st">${stadiumHTML('lab', { preset: 'classic' })}</div>${field('Accuracy', `<select id="lab-q">${opt('fast', 'Fast', 'fast')}${opt('normal', 'Normal', '')}</select>`, '', 'lab-q')}`;
  }
  if (sub === 'optimize') {
    const c = S.cfg || {}, paths = knobPaths(c);
    S.opKnobs = S.opKnobs || defaultKnobs(c, paths);
    body = `    ${field('Bey', `<select id="op-bey">${S.beys.map(b => opt(b.id, b.name, S.id)).join('')}</select>`, 'Knob paths come from the bey open in Design', 'op-bey')}
    <div class="sec-head" style="margin-top:8px"><h3>Knobs</h3><button class="btn" data-act="op-add">Add knob</button></div>
    <datalist id="op-paths">${paths.map(([p, v]) => `<option value="${esc(p)}">${esc(p)} = ${esc(v)}</option>`).join('')}</datalist>
    <div id="op-knobs">${S.opKnobs.map((k, i) => `<div class="var-row" style="grid-template-columns:2.2fr 1fr 1fr .8fr auto"><input type="text" list="op-paths" aria-label="Knob ${i + 1} setting" data-op="${i}" data-k="path" value="${esc(k.path)}" spellcheck="false"><input type="text" inputmode="decimal" aria-label="Knob ${i + 1} min" data-op="${i}" data-k="min" value="${esc(k.min)}" placeholder="min"><input type="text" inputmode="decimal" aria-label="Knob ${i + 1} max" data-op="${i}" data-k="max" value="${esc(k.max)}" placeholder="max"><input type="text" inputmode="decimal" aria-label="Knob ${i + 1} step" data-op="${i}" data-k="step" value="${esc(k.step ?? '')}" placeholder="step"><button class="btn icon" data-act="op-del" data-i="${i}" aria-label="Remove knob ${i + 1}">✕</button></div>`).join('') || '<p class="empty">No knobs.</p>'}</div>
    <h3 style="margin-top:10px">Goal</h3>
    ${field('Maximize', `<select id="op-goal">${opt('stamina', 'Stamina (spin time)', S.opGoal)}${opt('win_rate', 'Win rate against opponents', S.opGoal)}${opt('weighted', 'Both, weighted', S.opGoal)}</select>`, '', 'op-goal')}
    ${field('Opponents', `<select id="op-opp" multiple size="4">${S.beys.filter(b => b.id !== S.id).map(b => opt(b.id, b.name, '')).join('')}</select>`, 'For win rate. Hold Cmd or Ctrl to pick several.', 'op-opp')}
    ${field('Stamina share', '<input id="op-weight" type="text" inputmode="decimal" value="0.5">', 'For the weighted goal, 0 to 1', 'op-weight')}
    <h3 style="margin-top:10px">Limits</h3>
    ${field('Max mass (g)', '<input id="op-maxm" type="text" inputmode="decimal" placeholder="from the class rules">', '', 'op-maxm')}${field('Max diameter (mm)', '<input id="op-maxd" type="text" inputmode="decimal" placeholder="from the class rules">', '', 'op-maxd')}
    <h3 style="margin-top:10px">Budget</h3>
    ${field('Designs to simulate', '<input id="op-budget" type="number" value="24" min="4">', 'Designs outside the limits are skipped and not counted', 'op-budget')}${field('Runs per design', '<input id="lab-n" type="number" value="2" min="1">', '', 'lab-n')}
    ${field('Launch rpm', '<input id="lab-rpm" type="number" value="7000">', '', 'lab-rpm')}${field('Time limit (s)', '<input id="lab-time" type="number" value="40">', 'Spin left at the limit is extrapolated', 'lab-time')}
    <div id="lab-st">${stadiumHTML('lab', { preset: 'classic' })}</div>${field('Accuracy', `<select id="lab-q">${opt('fast', 'Fast', 'fast')}${opt('normal', 'Normal', '')}</select>`, '', 'lab-q')}`;
  }
  el.innerHTML = `<h2>Lab${hlp({ optimize: 'analyze-optimizer', robust: 'analyze-robustness', stamina: 'analyze-stamina', sweep: 'analyze-sweep', combos: 'analyze-combos' }[sub], 'this analysis')}</h2><div class="subtabs" role="tablist">${tabs.map(([k, l]) => `<button class="chip" role="tab" aria-pressed="${k === sub}" aria-selected="${k === sub}" data-act="lab" data-k="${k}">${l}</button>`).join('')}</div>
  ${body}<div class="actions"><button class="btn primary" data-act="run-lab">Run</button></div><div id="lab-progress"></div><section id="lab-results"></section>`;
  if (sub === 'combos') loadComboSlots();
  if (S.labResult?.kind === sub || (S.labResult && sub === 'combos' && S.labResult.kind === 'combos')) renderLabResults();
}

function knobPaths(c) {
  const out = [];
  for (const [k, v] of Object.entries(c.variables || {})) out.push(['variables.' + k, v]);
  for (const [pn, p] of Object.entries(c.parts || {})) {
    for (const [k, v] of Object.entries(p.params || {})) if (typeof v === 'number') out.push([`parts.${pn}.params.${k}`, v]);
    const t = S.lib.templates[p.template];
    for (const prm of t?.params || []) if (typeof prm.default === 'number' && !(prm.name in (p.params || {}))) out.push([`parts.${pn}.params.${prm.name}`, prm.default]);
    if (typeof p.mass === 'number') out.push([`parts.${pn}.mass`, p.mass]);
  }
  return out;
}
function defaultKnobs(c, paths) {
  const exprs = JSON.stringify(c.parts || {}) + JSON.stringify(c.variables || {});
  const used = ([p]) => p.startsWith('variables.') && new RegExp(`=[^"]*\\b${p.slice(10)}\\b`).test(exprs);
  const pick = paths.find(used) || paths.find(([p]) => /wheel.*(r_out|blade_len)/.test(p)) || paths.find(([p]) => /r_out|blade_len|height/.test(p)) || paths[0];
  if (!pick) return [];
  const v = +pick[1] || 1;
  return [{ path: pick[0], min: +(v * .85).toFixed(2), max: +(v * 1.15).toFixed(2) }];
}
function readKnobs() { $$('[data-op]').forEach(i => { S.opKnobs[+i.dataset.op][i.dataset.k] = i.value; }); }

async function loadStockSlots() { const sy = beySys($('#cb-base')?.value); for (const [k] of STOCK_KINDS[sy]) { const el = $('#cbs-' + k); if (el) el.innerHTML = (await stockParts(k)).filter(p => (p.system || 'metal') === sy).map(p => opt(p.name, `${p.name}, ${p.weight ?? '?'} g${p.generation ? ', ' + p.generation : ''}`, '')).join(''); } }
const beySys = id => { const b = S.beys.find(x => x.id === id); return SYSNAME[b?.system] ? b.system : 'metal'; };
async function loadComboSlots() {
  loadStockSlots();
  const base = $('#cb-base').value; S.labBase = base;
  const all = await Promise.all(S.beys.map(async b => ({ b, cfg: (await call('GET', `beys/${encodeURIComponent(b.id)}?light=1`)).cfg })));
  S.comboSrc = all;
  const baseCfg = all.find(x => x.b.id === base).cfg;
  const sy = beySys(base), slots = sy === 'metal' ? null : STOCK_KINDS[sy].map(([k]) => k);
  const isSub = n => slots && slots.some(k => n.startsWith(k + '_'));
  const same = all.filter(({ b }) => beySys(b.id) === sy);
  $('#cb-slots').innerHTML = Object.keys(baseCfg.parts).filter(pn => !isSub(pn)).map(pn => `<div class="slot"><div class="slot-head"><b style="flex:1">${esc(pn)}${tip(slots ? 'Alternatives carry their sub-parts. Ctrl or Cmd picks several.' : 'Ctrl or Cmd picks several')}</b></div>
    <label class="sr" for="cb-${esc(pn)}">Alternatives for ${esc(pn)}. Ctrl or Cmd picks several.</label>
    <select id="cb-${esc(pn)}" multiple size="4" data-combo="${esc(pn)}" style="margin-top:6px">${same.flatMap(({ b, cfg }) => Object.keys(cfg.parts).filter(p => !isSub(p) && (!slots || p === pn)).map(p => opt(`${b.id}|${p}`, `${b.name} › ${cfg.parts[p].label || p}`, b.id === base && p === pn ? `${b.id}|${p}` : ''))).join('')}<option value="__none">Leave it off</option></select></div>`).join('');
  $$('#cb-slots select').forEach(s => { [...s.options].forEach(o => { if (o.value === `${base}|${s.dataset.combo}`) o.selected = true; }); });
}

async function runLab() {
  const sub = S.lab, prog = $('#lab-progress');
  const st = readStadium($('#lab-st')), n = +$('#lab-n').value, rpm = +$('#lab-rpm').value, time = +($('#lab-time')?.value || 60), quality = $('#lab-q')?.value || 'fast';
  try {
    if (sub === 'robust') {
      const prof = { launcher: $('#rb-launcher').value, pull: $('#rb-pull').value, technique: $('#rb-tech').value, grip: $('#rb-grip').value, consistency: +$('#rb-cons').value }, opp = $('#rb-opp').value || undefined;
      const oppFit = opp ? fitLaunchers(beySpin(opp)).map(([k]) => k) : [];
      S.labResult = await runJob('robustness', { bey: $('#rb-bey').value, opponent: opp, ...prof, opponent_profile: opp ? { ...prof, launcher: oppFit.includes(prof.launcher) ? prof.launcher : oppFit[0] } : undefined, n, bins: 5, time, quality, stadium: st }, prog);
    } else if (sub === 'optimize') {
      readKnobs();
      const knobs = S.opKnobs.filter(k => k.path && k.min !== '' && k.max !== '').map(k => ({ path: k.path.trim(), min: +k.min, max: +k.max, ...(k.step !== '' && k.step != null ? { step: +k.step } : {}) }));
      if (!knobs.length) throw new Error('Add a knob with a min and max.');
      S.opGoal = $('#op-goal').value;
      const opponents = [...$('#op-opp').selectedOptions].map(o => o.value);
      if (S.opGoal !== 'stamina' && !opponents.length) throw new Error('Pick at least one opponent for a win rate goal.');
      const limits = {}; if ($('#op-maxm').value) limits.max_mass = +$('#op-maxm').value; if ($('#op-maxd').value) limits.max_diameter = +$('#op-maxd').value;
      S.labResult = await runJob('optimize', { bey: $('#op-bey').value, knobs, goal: S.opGoal, opponents, weight: +$('#op-weight').value || .5, budget: +$('#op-budget').value, n, time, launch: { rpm }, stadium: st, quality, limits }, prog);
    } else if (sub === 'stamina') {
      const ids = $$('[data-pick]:checked').map(i => i.value); S.labSel = ids;
      if (!ids.length) throw new Error('Pick at least 1 bey.');
      const beys = ids.map(id => ({ id, rpm }));
      S.labResult = await runJob(sub, { beys, n, time, stadium: st, quality, replays: 0 }, prog);
    } else if (sub === 'sweep') {
      const path = $('#sw-path').value;
      const values = $('#sw-values').value.split(',').map(v => v.trim()).filter(Boolean).map(v => isNaN(+v) ? v : +v);
      S.labResult = await runJob('sweep', { base: { beys: [{ id: $('#sw-a').value, rpm }, { id: $('#sw-b').value, rpm }], n, time, stadium: st, quality }, path, values }, prog);
    } else {
      const base = $('#cb-base').value, alternatives = {};
      for (const s of $$('#cb-slots select')) {
        const picks = [...s.selectedOptions].map(o => o.value);
        if (picks.length === 1 && picks[0] === `${base}|${s.dataset.combo}`) continue;
        alternatives[s.dataset.combo] = picks.map(v => {
          if (v === '__none') return null;
          const [bid, pn] = v.split('|'); const src = S.comboSrc.find(x => x.b.id === bid);
          const spec = clone(src.cfg.parts[pn]);
          if (spec.file) spec.file = `${src.b.folder || ''}${spec.file}`;
          const out = Object.assign({ replace: true, label: `${src.b.name} › ${spec.label || pn}`, _from: bid }, spec);
          if (beySys(base) !== 'metal') out.with = Object.fromEntries(Object.entries(src.cfg.parts).filter(([n]) => n.startsWith(pn + '_')).map(([n, v]) => [n, clone(v)]));
          return out;
        });
      }
      for (const s of $$('#cb-stock select')) { const picks = [...s.selectedOptions].map(o => ({ catalog: o.value })); if (picks.length) alternatives[s.dataset.stock] = picks; }
      if (!Object.keys(alternatives).length) throw new Error('Pick at least one alternative part.');
      S.labResult = await runJob('combos', { bey: base, alternatives, opponent: $('#cb-opp').value || undefined, n, launch: { rpm }, stadium: st, quality: 'fast' }, prog);
    }
    renderLabResults();
  } catch (e) { prog.innerHTML = `<div class="error-box">${esc(e.message)}</div>`; }
}

const LC = { charts: [] };
function labCharts(specs) {
  for (const c of LC.charts) c.destroy();
  LC.charts = [];
  const host = $('#lab-charts'); host.innerHTML = '';
  for (const [kind, title, opts, h] of specs) {
    const box = document.createElement('div'); box.className = 'lab-chart';
    box.innerHTML = `<h3>${esc(title)}</h3><canvas class="xch" style="height:${h || 260}px"></canvas>`;
    host.append(box);
    LC.charts.push({ line: lineChart, heat: heatmap, bar: barChart, scatter }[kind](box.querySelector('canvas'), opts));
  }
  V.chart = null; drawChart();
  if (DOCK && S.tab === 'lab' && !DOCK.isOpen('chart')) DOCK.show('chart');
}

function renderLabResults() {
  const r = S.labResult, el = $('#lab-results'); if (!el || !r) return;
  if (r.kind === 'stamina') labCharts([
    ['line', 'Spin over time', { series: r.rows.map((x, i) => ({ name: x.name, x: x.series.t, y: x.series.rpm })), xLabel: 'Time', xUnit: 's', yLabel: 'Spin', yUnit: 'rpm' }, 300],
    ['bar', 'Average spin time', { bars: r.rows.map(x => ({ label: x.name, value: x.avg_time, err: x.max_time != null && x.min_time != null ? (x.max_time - x.min_time) / 2 : undefined })), unit: 's', sort: true }, 40 + 34 * r.rows.length],
  ]);
  if (r.kind === 'sweep') {
    const names = r.rows[0]?.summary.beys?.map(b => b.name) || [], xs = r.rows.map((row, k) => typeof row.value === 'number' ? row.value : k);
    labCharts([['line', `Win rate as ${r.path} changes`, { series: names.map((n, i) => ({ name: n, x: xs, y: r.rows.map(row => 100 * (row.summary.beys?.[i]?.win_rate ?? 0)) })), xLabel: r.path, yLabel: 'Win rate', yUnit: '%' }, 300]]);
  }
  if (r.kind === 'combos') labCharts([['scatter', 'Combos: stamina against mass', { points: r.rows.map(x => ({ x: x.mass, y: x.stamina_time, label: x.label })), xLabel: 'Mass', xUnit: 'g', yLabel: 'Stamina', yUnit: 's', frontier: true }, 320]]);
  if (r.kind === 'stamina') {
    el.innerHTML = `<h3>Spin times</h3><table class="sortable"><thead><tr>${th('Bey', '', false)}${th('Mean s')}${th('Min s')}${th('Max s')}${th('Drift mm', 'Mean distance from the stadium center')}</tr></thead><tbody>${r.rows.map(x => `<tr><td>${esc(x.name)}</td><td class="n">${x.avg_time}</td><td class="n">${fmt(x.min_time)}</td><td class="n">${fmt(x.max_time)}</td><td class="n">${x.avg_drift}</td></tr>`).join('')}</tbody></table>`;
    resize();
    $('#hud').innerHTML = r.rows.map((x, i) => `<div class="row"><span class="sw" style="background:${S.lib.colors[i % 6]}"></span>${esc(x.name)}<span class="big">${x.avg_time} s</span></div>`).join('');
  }
  if (r.kind === 'sweep') {
    const names = r.rows[0].summary.beys?.map(b => b.name) || [];
    el.innerHTML = `<h3>${esc(r.path)}</h3><table><thead><tr><th>Value</th>${names.map(n => `<th>${esc(n)} win %</th>`).join('')}<th class="n">Draws</th></tr></thead><tbody>${r.rows.map(row => `<tr><td>${esc(row.value)}</td>${(row.summary.beys || []).map((b, i) => `<td><div class="bar"><i style="width:${100 * b.win_rate}%;background:${S.lib.colors[i % 6]}"></i></div>${Math.round(100 * b.win_rate)}%</td>`).join('')}<td class="n">${row.summary.draws ?? ''}</td></tr>`).join('')}</tbody></table>`;
  }
  if (r.kind === 'robustness') {
    const pc = o => o ? `${fmt(o.p5, 1)} / ${fmt(o.p50, 1)} / ${fmt(o.p95, 1)}` : '–';
    const battle = r.mode === 'battle';
    const nb = Math.max(0, ...(r.sensitivity || []).map(x => x.bins.length)), sp = x => dp(x.bins.at(-1).hi - x.bins[0].lo);
    const t3 = (o, u, k = 1) => [['p5', 'p5'], ['p50', 'median'], ['p95', 'p95']].map(([q, l]) => stat(o ? fmt(o[q], k) : '–', `${u} ${l}`)).join('');
    el.innerHTML = `<h3>${r.n} launches</h3><div class="stat-grid">${battle
      ? `${stat(Math.round(100 * r.win_rate) + '%', 'Win rate')}${stat(`${Math.round(100 * r.ci[0])} to ${Math.round(100 * r.ci[1])}%`, '95% CI')}${stat(`${r.wins}-${r.losses}-${r.draws}`, 'W-L-D')}${t3(r.final_rpm, 'Final rpm', 0)}`
      : t3(r.spin_time, 'Spin s')}</div>
      <h3 style="margin-top:10px">Sensitivity${tip('Effect: correlation of each launch variable with the outcome. Q columns: outcome per quartile of that variable.')}</h3><div class="table-scroll"><table class="sortable"><thead><tr>${th('Variable', '', false)}${th('Effect r')}${Array.from({ length: nb }, (_, i) => th('Q' + (i + 1))).join('')}</tr></thead><tbody>${(r.sensitivity || []).map(x => `<tr><td>${esc(x.variable)}</td><td class="n">${fmt(x.effect, 2)}</td>${x.bins.map(b => `<td class="n" title="${fmt(b.lo, sp(x))} to ${fmt(b.hi, sp(x))}">${battle ? Math.round(100 * b.value) + '%' : fmt(b.value, 1)}<div class="muted" style="font-size:10.5px">${fmt(b.lo, sp(x))} to ${fmt(b.hi, sp(x))}</div></td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
    const w = r.window, mid = e => e.slice(0, -1).map((v, k) => fmt((v + e[k + 1]) / 2, dp(e.at(-1) - e[0])));
    labCharts([
      ['heat', battle ? 'Launch window: win rate by launch rpm and tilt' : 'Launch window: spin time by launch rpm and tilt', { rows: mid(w.tilt_edges).map(t => t + '° tilt'), cols: mid(w.rpm_edges).map(v => v + ' rpm'), values: battle ? w.value : w.value.map(row => row.map(v => v == null ? null : Math.max(0, Math.min(1, v / (2 * w.threshold))))), format: battle ? v => Math.round(100 * v) + '%' : v => fmt(v * 2 * w.threshold, 1) + ' s', valueLabel: battle ? 'win rate' : 'spin time' }, 320],
      ['bar', 'Effect of each launch variable', { bars: (r.sensitivity || []).map(x => ({ label: x.variable, value: x.effect })) }, 40 + 34 * (r.sensitivity || []).length],
      ['scatter', 'Every launch', { points: (r.samples || []).map(x => ({ x: x.rpm, y: x.tilt, label: battle ? (x.outcome > .5 ? 'win' : x.outcome < .5 ? 'loss' : 'draw') : fmt(x.outcome, 1) + ' s', color: battle ? (x.outcome > .5 ? '#4cc38a' : x.outcome < .5 ? '#ff7a86' : '#9ba2ab') : undefined })), xLabel: 'Launch rpm', yLabel: 'Tilt', yUnit: '°' }, 280],
    ]);
  }
  if (r.kind === 'optimize') {
    const kp = r.knobs.map(k => k.path), short = p => p.replace(/^parts\./, '').replace('.params.', '.');
    const best = r.best;
    el.innerHTML = `<h3>Top score</h3><div class="stat-grid s4">${stat(best ? `${fmt(best.score, 3)} ± ${fmt(best.stderr ?? best.std, 3)}` : '–', 'Score', 'Goal value, ± standard error')}${stat(r.baseline?.score != null ? fmt(r.baseline.score, 3) : '–', 'Baseline', 'Score of the unchanged bey')}${stat(r.evaluated, 'Simulated')}${stat(r.rejected, 'Outside limits')}</div>
      ${best ? `<dl class="kv">${kp.map(p => `<dt>${esc(short(p))}</dt><dd>${fmt(best.knobs[p], 3)}</dd>`).join('')}</dl><div class="actions"><button class="btn primary" data-act="op-save" data-i="0">Save as bey</button></div>` : '<p class="empty">No design inside the limits.</p>'}
      <h3 style="margin-top:12px">Designs</h3><div class="table-scroll"><table class="sortable"><thead><tr>${th('#')}${kp.map(p => th(short(p))).join('')}${th('Score')}${th('Stamina s')}${th('Win %')}${th('Mass g')}${th('Ø mm')}<th><span class="sr">Save</span></th></tr></thead><tbody>
      ${r.rows.slice(0, 80).map((x, i) => `<tr ${x.legal ? '' : 'class="muted"'}><td class="n">${x.legal ? x.rank ?? i + 1 : '<span class="badge fail" title="' + esc((x.reasons || []).join('; ')) + '">Fail</span>'}</td>${kp.map(p => `<td class="n">${fmt(x.knobs[p], 3)}</td>`).join('')}<td class="n">${x.score != null ? fmt(x.score, 3) : '–'}</td><td class="n">${x.projected_time != null ? fmt(x.projected_time, 1) : x.stamina_time != null ? fmt(x.stamina_time, 1) : '–'}</td><td class="n">${x.win_rate != null ? Math.round(100 * x.win_rate) : '–'}</td><td class="n">${fmt(x.mass, 1)}</td><td class="n">${fmt(x.diameter, 1)}</td><td>${x.legal && x.score != null ? `<button class="chip" data-act="op-save" data-i="${i}">Save</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`;
    const legal = r.rows.filter(x => x.score != null);
    labCharts([
      ['line', 'Convergence', { series: [{ name: 'Best so far', x: r.history.map(h => h.eval), y: r.history.map(h => h.best) }, { name: 'Each design', x: r.history.map(h => h.eval), y: r.history.map(h => h.score) }], xLabel: 'Designs simulated', yLabel: 'Score' }, 260],
      ...(kp.length ? [['scatter', `${short(kp[0])} against score`, { points: legal.map(x => ({ x: x.knobs[kp[0]], y: x.score, label: kp.map(p => `${short(p)} ${fmt(x.knobs[p], 2)}`).join(', ') })), xLabel: short(kp[0]), yLabel: 'Score' }, 280]] : []),
      ['bar', 'Sensitivity (rank correlation with score)', { bars: Object.entries(r.sensitivity || {}).filter(([, v]) => v != null).map(([k, v]) => ({ label: short(k), value: v })) }, 40 + 34 * Math.max(1, Object.keys(r.sensitivity || {}).length)],
    ]);
  }
  if (r.kind === 'combos') {
    el.innerHTML = `<h3>Combos</h3><table class="sortable"><thead><tr>${th('Combo', '', false)}${th('Stamina s')}${r.rows[0]?.win_rate != null ? th('Win %') : ''}${th('Mass g')}${th('Rules', 'Against the bey\'s class limits', false)}<th><span class="sr">Save</span></th></tr></thead><tbody>${r.rows.map((x, i) => `<tr><td>${esc(x.label)}</td><td class="n">${x.stamina_time}</td>${x.win_rate != null ? `<td class="n">${Math.round(100 * x.win_rate)}</td>` : ''}<td class="n">${x.mass}</td><td><span class="badge ${x.legal ? 'ok' : 'fail'}">${x.legal ? 'Pass' : 'Fail'}</span></td><td><button class="chip" data-act="save-combo" data-i="${i}">Save</button></td></tr>`).join('')}</tbody></table>`;
  }
}

/* ---------- discover ---------- */
async function renderDiscover(el) {
  const D = S.discover;
  el.innerHTML = `<div class="sec-head"><h2>Discover designs${tip('Searches Printables. For other sites, download the files and use Import files.')}${hlp('library', 'discover')}</h2></div>
  <form id="disc-form" class="actions" style="margin:0 0 12px"><label class="sr" for="disc-q">Search Printables</label><input id="disc-q" type="search" value="${esc(D.q)}" style="flex:1;min-width:180px"><button class="btn primary">Search</button><button type="button" class="btn" data-act="import-files">Import files</button><button type="button" class="btn" data-act="import-link">Import link</button></form>
  <div id="disc-grid"><p class="muted">Searching…</p></div>`;
  $('#disc-form').addEventListener('submit', e => { e.preventDefault(); D.q = $('#disc-q').value; D.offset = 0; D.data = null; renderDiscover(el); });
  try {
    if (!D.data) D.data = await call('GET', `search?q=${encodeURIComponent(D.q)}&offset=${D.offset}&limit=24`);
    if (S.tab !== 'discover') return;
    const d = D.data;
    $('#disc-grid').innerHTML = `<p class="muted">${d.total} designs</p><div class="designs">${d.items.map((x, i) => `<article class="design">${x.image ? `<img src="${esc(x.image)}" alt="" loading="lazy">` : '<div style="aspect-ratio:4/3;background:var(--sunk)"></div>'}<div class="dbody"><span class="dname">${esc(x.name)}</span><span class="dmeta">by ${esc(x.author || 'unknown')} · ${(x.downloads || 0).toLocaleString()} downloads</span><span class="dmeta">${esc(x.license || '')}</span></div><button class="btn" data-act="disc-import" data-i="${i}">Import</button></article>`).join('')}</div>
    <div class="actions">${D.offset ? '<button class="btn" data-act="disc-prev">Previous</button>' : ''}${D.offset + 24 < d.total ? '<button class="btn" data-act="disc-next">Next</button>' : ''}</div>`;
  } catch (e) { $('#disc-grid').innerHTML = `<div class="error-box">Printables unreachable: ${esc(e.message)}</div>`; }
}

async function importDesign(item) {
  modal(`<h2>${esc(item.name)}</h2><p class="muted">Loading files…</p>`);
  try {
    const m = await call('GET', `design?url=${encodeURIComponent(item.url)}`);
    modal(`<h2>${esc(m.name)}</h2><dl class="kv"><dt>Author</dt><dd>${esc(m.author || '–')}</dd><dt>License</dt><dd>${esc(m.license || '–')}</dd></dl>
      <h3>Files${tip('Each solid becomes a part')}</h3>
      <div>${m.files.map(f => `<label class="check-row"><input type="checkbox" name="f" value="${esc(f.id)}" ${f.default ? 'checked' : ''} ${f.importable ? '' : 'disabled'}> ${esc(f.name)} <span class="muted">${(f.size / 1e6).toFixed(1)} MB${f.importable ? '' : ', unsupported format'}</span></label>`).join('')}</div>
      ${field('Name', `<input id="imp-name" type="text" value="${esc(m.name)}">`, '', 'imp-name')}
      <div class="actions"><button class="btn primary" value="go" id="imp-go">Import</button><button class="btn" value="cancel">Cancel</button></div><div id="imp-msg"></div>`);
    $('#imp-go').addEventListener('click', async e => {
      e.preventDefault();
      const files = $$('#modal input[name=f]:checked').map(i => i.value);
      $('#imp-msg').innerHTML = '<p class="muted">Importing…</p>';
      try {
        const b = await call('POST', 'import/url', { url: m.url, name: $('#imp-name').value, files });
        closeModal(); await afterImport(b);
      } catch (err) { $('#imp-msg').innerHTML = `<div class="error-box">${esc(err.message)}</div>`; }
    });
  } catch (e) { modal(`<h2>Import</h2><div class="error-box">${esc(e.message)}</div><div class="actions"><button class="btn" value="cancel">Close</button></div>`); }
}

async function afterImport(b) {
  await refreshBeys();
  if (S.tab !== 'design') setWorkspace('design'); await selectBey(b.id);
  if (b.import_info?.laid_out) status('Imported flat-laid parts: centered, stacked in file order');
}

/* ---------- agents ---------- */
function renderAgents(el) {
  const py = 'python3 beysim.py';
  el.innerHTML = `<h2>Connect an agent${hlp('agents', 'agents')}</h2>
  <section><h3>MCP server${tip('Run in the beysim folder, or add the JSON to an MCP config file')}</h3>
  <pre class="code">claude mcp add beysim -- ${py} mcp</pre>
  <pre class="code">{"mcpServers": {"beysim": {"command": "python3", "args": ["/path/to/beysim/beysim.py", "mcp"]}}}</pre>
  <dl class="kv"><dt>Tools</dt><dd>list_beys, get_bey, library, check_bey, create_bey, save_bey, delete_bey, search_designs, design_files, import_design, export_bey, run_battle, run_stamina, run_tournament, run_sweep, run_combos, get_job</dd></dl></section>
  <section><h3>Command line${tip('Every command prints JSON with --json')}</h3>
  <pre class="code">${py} --json list
${py} --json check striker
${py} --json battle striker stock-attack -n 8 --rpm 6500,7900
${py} --json stamina striker stock-stamina --quality fast
${py} --json sweep striker stock-balance --path beys.0.rpm --values 5000,7000,9000
${py} api create_bey '{"name": "Test", "preset": "stock-attack"}'</pre></section>
  <section><h3>HTTP API and files</h3><dl class="kv"><dt>Endpoint</dt><dd><code>/api/…</code> on this address</dd><dt>Auth</dt><dd>X-Token header from this session</dd><dt>Bey folder</dt><dd>${esc(S.home || '~/beysim')}/beys/&lt;id&gt;/bey.toml + STL files</dd><dt>Part fields</dt><dd>file or template + params, material, mass, offset, rotate, center, attach, role, joint, action, channel, trigger, impulse</dd></dl></section>`;
}


let CATALOG = null;
async function catalogList() { if (!CATALOG) CATALOG = await call('GET', 'catalog/beys'); return CATALOG; }
function catalogPicker() {
  return `${field('System', '<select id="cat-sys"><option value="">All</option><option value="metal">Metal Saga</option><option value="burst">Burst</option><option value="x">Beyblade X</option></select>', '', 'cat-sys')}${field('Search', '<input id="cat-q" type="search" placeholder="Storm Pegasus, Valkyrie, DranSword">', '', 'cat-q')}${field('Stock bey', '<select id="cat-pick" size="10"><option>Loading</option></select>', 'Published part weights, approximated shapes, modeled gimmicks', 'cat-pick')}`;
}
async function bindCatalogPicker() {
  const all = await catalogList();
  const fill = () => { const q = $('#cat-q').value.toLowerCase(), sy = $('#cat-sys').value; $('#cat-pick').innerHTML = all.filter(b => (!sy || b.system === sy) && (!q || JSON.stringify(b).toLowerCase().includes(q))).slice(0, 400).map(b => opt(b.id, `${b.name}${b.code ? ' (' + b.code.replace(/\)(?=\S)/g, '), ') + ')' : ''}, ${b.generation || b.series || ''}${b.maker === 'Hasbro' ? ' Hasbro' : ''}, ${b.type || ''}`, '')).join(''); };
  $('#cat-q').addEventListener('input', fill); $('#cat-sys').addEventListener('change', fill); fill();
}
const PARTS_CACHE = {};
async function stockParts(kind) { if (!PARTS_CACHE[kind]) PARTS_CACHE[kind] = await call('GET', `catalog/parts?kind=${kind}`); return PARTS_CACHE[kind]; }
async function swapDialog() {
  const kinds = STOCK_KINDS[sysOf()];
  modal(`<h2>Swap in a stock part${tip(sysOf() === 'metal' ? 'Metal Saga part, mechanism included' : `${SYSNAME[sysOf()]} part, published weight`)}</h2>
  ${field('Part type', `<select id="sw-kind">${kinds.map(([k, l]) => opt(k, l, libKind())).join('')}</select>`, '', 'sw-kind')}
  ${field('Search', '<input id="sw-q" type="search">', '', 'sw-q')}
  ${field('Part', '<select id="sw-pick" size="9"></select>', '', 'sw-pick')}
  <div id="sw-info" class="note" hidden></div>
  <div class="actions"><button class="btn primary" id="sw-go">Swap in</button><button class="btn" value="cancel">Cancel</button></div><div id="sw-msg"></div>`);
  const sys = sysOf(); const fill = async () => { const list = await stockParts($('#sw-kind').value); const q = $('#sw-q').value.toLowerCase(); $('#sw-pick').innerHTML = list.filter(p => (p.system || 'metal') === sys && (!q || p.name.toLowerCase().includes(q))).map(p => opt(p.name, `${p.name}, ${p.weight ?? '?'} g${p.generation ? ', ' + p.generation : ''}${p.gimmick !== 'none' ? ', ' + p.gimmick.replace(/_/g, ' ') : ''}`, '')).join(''); };
  $('#sw-kind').addEventListener('change', fill); $('#sw-q').addEventListener('input', fill);
  $('#sw-pick').addEventListener('change', async () => { const p = (await stockParts($('#sw-kind').value)).find(x => x.name === $('#sw-pick').value); const i = $('#sw-info'); i.hidden = !p || (!p.notes.length && !p.modes.length); i.innerHTML = p ? [...p.notes.map(esc), ...(p.modes.length ? ['Modes: ' + p.modes.map(esc).join(', ')] : [])].join('<br>') : ''; });
  $('#sw-go').addEventListener('click', async e => { e.preventDefault(); try { if (!$('#sw-pick').value) throw new Error('Pick a part.'); S.bey = await call('POST', `beys/${encodeURIComponent(S.id)}/swap`, { kind: $('#sw-kind').value, name: $('#sw-pick').value }); S.cfg = clone(S.bey.cfg); S.version[S.id] = (S.version[S.id] || 0) + 1; closeModal(); showBey(S.id, S.cfg); render(); status('Swapped'); } catch (err) { $('#sw-msg').innerHTML = `<div class="error-box">${esc(err.message)}</div>`; } });
  fill();
}

/* ---------- dialogs ---------- */
function modal(html, wide = false) { $('#modal-body').innerHTML = html; const d = $('#modal'); d.classList.toggle('wide', wide); if (!d.open) d.showModal(); }

async function profileDialog(name) {
  try {
    status('Tracing the cross-section…');
    const r = await call('POST', `beys/${encodeURIComponent(S.id)}/reshape/${encodeURIComponent(name)}`, { cfg: S.cfg });
    S.cfg = r.cfg; scheduleSave(); render();
    status(`${name} is now a sketch and a revolve in the Feature Tree. Undo restores the old shape.`);
    DOCK.show('features'); P('features').dataset.fkey = ''; setTimeout(() => { selectPart(name); renderPanel('features'); }, 300);
  } catch (e) { status(e.message); }
}

function shortcutsDialog() {
  const mod = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl';
  const rows = (title, list) => `<h3 style="margin-top:12px">${title}</h3><table class="kbd-table"><tbody>${list.map(([k, d]) => `<tr><td>${k.split(' ').map(x => `<kbd>${x}</kbd>`).join(' ')}</td><td>${d}</td></tr>`).join('')}</tbody></table>`;
  modal(`<h2>Keyboard shortcuts</h2>
  ${rows('Design view', [['I', 'Iso view'], ['T', 'Top view'], ['F', 'Front view'], ['S', 'Side view'], ['P', 'Orthographic on or off'], ['W', 'Shaded, wireframe, X-ray'], ['X', 'Cycle the section cut'], ['E', 'Explode or collapse'], ['C', 'Mass axes'], ['K', 'Collision shapes'], ['M', 'Measure'], ['G', 'Move the selected part'], ['H', 'Hide the selected part'], ['Shift H', 'Show all parts'], ['Esc', 'Clear the selection'], ['Z', 'Fit to view'], [mod + ' Z', 'Undo'], [mod + ' Shift Z', 'Redo']])}
  ${rows('Battle replay', [['Space', 'Play or pause'], ['J', 'Play backward, press again for faster'], ['K', 'Pause'], ['L', 'Play forward, press again for faster'], ['←', 'Previous frame'], ['→', 'Next frame'], ['Shift ←', 'Back 1 second'], ['Shift →', 'Forward 1 second'], ['Home', 'Start'], ['End', 'End'], ['I', 'Loop start'], ['O', 'Loop end'], ['X', 'Clear the loop'], ['= -', 'Zoom the timeline'], ['Z', 'Whole battle on the timeline']])}
  ${rows('Stadium profile sketch', [['Click a line', 'Add a point'], ['Delete', 'Remove the point'], ['Arrows', 'Nudge by the snap size'], ['Shift arrows', 'Nudge 1 mm'], [mod + ' Z', 'Undo']])}
  <div class="actions"><button class="btn primary" value="close">Close</button></div>`);
}
function closeModal() { $('#modal').close(); }

function newBeyDialog() {
  modal(`<h2>New bey</h2>
  ${field('Name', '<input id="nb-name" type="text" value="My bey" required>', '', 'nb-name')}
  ${field('Start from', `<select id="nb-from"><option value="blank">A simple tip and wheel</option>${Object.entries(S.lib.presets).map(([k, v]) => opt('preset:' + k, 'Preset: ' + v, '')).join('')}${S.beys.map(b => opt('copy:' + b.id, 'Copy of ' + b.name, '')).join('')}<option value="catalog">A stock bey from the catalog</option><option value="files">My CAD files</option><option value="link">A Printables or file link</option></select>`, '', 'nb-from')}
  <div id="nb-extra"></div>
  <div class="actions"><button class="btn primary" id="nb-go">Create</button><button class="btn" value="cancel">Cancel</button></div><div id="nb-msg"></div>`);
  const extra = () => { const v = $('#nb-from').value; $('#nb-extra').innerHTML = v === 'files' ? field('Files', '<input id="nb-files" type="file" multiple accept=".stl,.3mf,.step,.stp,.obj,.glb,.gltf,.ply,.off,.zip">', 'STL, 3MF, STEP, OBJ, GLB or a ZIP. A whole assembly is split into parts.', 'nb-files') : v === 'link' ? field('Link', '<input id="nb-url" type="url" placeholder="https://www.printables.com/model/…">', '', 'nb-url') : v === 'catalog' ? catalogPicker() : ''; if (v === 'catalog') bindCatalogPicker(); };
  $('#nb-from').addEventListener('change', extra);
  $('#nb-name').addEventListener('input', e => { e.target.dataset.touched = '1'; });
  $('#nb-go').addEventListener('click', async e => {
    e.preventDefault();
    const name = $('#nb-name').value.trim() || 'My bey', from = $('#nb-from').value;
    $('#nb-msg').innerHTML = '<p class="muted">Working…</p>';
    try {
      let b;
      if (from === 'files') b = await importFiles([...$('#nb-files').files], name);
      else if (from === 'link') b = await call('POST', 'import/url', { url: $('#nb-url').value, name });
      else if (from === 'catalog') { const id = $('#cat-pick').value; if (!id) throw new Error('Pick a stock bey.'); b = await call('POST', 'catalog/beys', { id, name: $('#nb-name').dataset.touched ? name : undefined }); }
      else b = await call('POST', 'beys', { name, preset: from.startsWith('preset:') ? from.slice(7) : undefined, copy_from: from.startsWith('copy:') ? from.slice(5) : undefined });
      closeModal(); await afterImport(b);
    } catch (err) { $('#nb-msg').innerHTML = `<div class="error-box">${esc(err.message)}</div>`; }
  });
}

async function importFiles(files, name) {
  if (!files.length) throw new Error('Choose at least one file.');
  const paths = [];
  for (const f of files) paths.push((await call('POST', `uploads?name=${encodeURIComponent(f.name)}`, await f.arrayBuffer())).path);
  return call('POST', 'import/files', { paths, name });
}

/* ---------- events ---------- */
document.addEventListener('click', async e => {
  const wa = e.target.closest('[data-wear-act]');
  if (wa && WEARMOD && S.cfg) { if (WEARMOD.jointsAction(wa, S.cfg)) { scheduleSave(); renderProps(); } return; }
  const st = e.target.closest('[data-act="seek-t"]');
  if (st && V.replay) { seek(+st.dataset.t); return; }
  const tab = e.target.closest('.tabs [data-tab]');
  if (tab) { setWorkspace(tab.dataset.tab); return; }
  const eye = e.target.closest('[data-eye]');
  if (eye) { const n = eye.dataset.eye; V.hidden.has(n) ? V.hidden.delete(n) : V.hidden.add(n); setHidden(); return; }
  const pn = e.target.closest('[data-pnode]');
  if (pn) { selectPart(pn.dataset.pnode); return; }
  const pt = e.target.closest('[data-ptab]');
  if (pt) { S.propTab = pt.dataset.ptab; renderProps(); return; }
  const tool = e.target.closest('[data-tool]');
  if (tool) { setTool(tool.dataset.tool); return; }
  const bb = e.target.closest('[data-bey]');
  if (bb) { if (S.tab === 'discover') setWorkspace('design'); selectBey(bb.dataset.bey); return; }
  const a = e.target.closest('[data-act]'); if (!a) return;
  const act = a.dataset.act, c = S.cfg;
  try {
    if (act === 'new') newBeyDialog();
    if (act === 'dup') { const b = await call('POST', 'beys', { name: c.name + ' copy', copy_from: S.id }); await afterImport(b); }
    if (act === 'del' && confirm(`Delete ${c.name} and its files?`)) { await call('DELETE', `beys/${encodeURIComponent(S.id)}`); S.id = null; S.cfg = null; clearWorld(); await refreshBeys(); render(); }
    if (act === 'add-part') {
      modal(`<h2>Add a part</h2>${field('Part type', `<select id="ap-t">${Object.entries(S.lib.templates).map(([k, v]) => opt(k, v.label, 'tip')).join('')}</select>`, '', 'ap-t')}${field('Name', '<input id="ap-n" type="text" value="">', 'Blank: named after the type', 'ap-n')}<div class="actions"><button class="btn primary" id="ap-go">Add</button><button class="btn" value="cancel">Cancel</button></div>`);
      $('#ap-go').addEventListener('click', ev => { ev.preventDefault(); const t = $('#ap-t').value; let n = ($('#ap-n').value.trim() || t).replace(/[^A-Za-z0-9_-]+/g, '_'); while (c.parts[n]) n += '_2'; c.parts[n] = { template: t, material: S.lib.templates[t].material }; S.open.add(n); closeModal(); scheduleSave(); render(); });
    }
    if (act === 'burst-on') { c.burst = { clicks: 3, click_deg: 12, torque: 100, layer: Object.keys(c.parts).filter(n => !/tip|driver|disc|track|frame/.test(n)) }; scheduleSave(); render(); }
    if (act === 'burst-off') { delete c.burst; scheduleSave(); render(); }
    if (act === 'xdash-on') { c.xdash = { gear_r: 6.5, grip: 0.6, eff: 0.4 }; scheduleSave(); render(); }
    if (act === 'xdash-off') { delete c.xdash; scheduleSave(); render(); }
    if (act === 'upload') { S.uploadTarget = S.id; $('#file-pick').click(); }
    if (act === 'swap') await swapDialog();
    if (act === 'rm-part' && confirm(`Remove ${a.dataset.part}?`)) { delete c.parts[a.dataset.part]; if (c.stack) c.stack = c.stack.filter(p => p !== a.dataset.part); scheduleSave(); render(); }
    if (act === 'dup-part') { let n = a.dataset.part + '_2'; while (c.parts[n]) n += '_2'; c.parts[n] = clone(c.parts[a.dataset.part]); S.open.add(n); scheduleSave(); render(); }
    if (act === 'rename-part') { const n = prompt('New name', a.dataset.part)?.trim().replace(/[^A-Za-z0-9_-]+/g, '_'); if (n && !c.parts[n]) { renameKey(c.parts, a.dataset.part, n); if (c.stack) c.stack = c.stack.map(p => p === a.dataset.part ? n : p); for (const p of Object.values(c.parts)) if (p.attach === a.dataset.part) p.attach = n; scheduleSave(); render(); } }
    if (act === 'stack-auto') { c.stack = c.stack ? undefined : Object.keys(c.parts); if (!c.stack) delete c.stack; scheduleSave(); render(); }
    if (act === 'stack-up' || act === 'stack-down') { const i = +a.dataset.i, j = act === 'stack-up' ? i - 1 : i + 1; if (j >= 0 && j < c.stack.length) { [c.stack[i], c.stack[j]] = [c.stack[j], c.stack[i]]; scheduleSave(); render(); } }
    if (act === 'stack-rm') { c.stack.splice(+a.dataset.i, 1); scheduleSave(); render(); }
    if (act === 'stack-add') { c.stack.push(a.dataset.part); scheduleSave(); render(); }
    if (act === 'move-add') { c.moves = c.moves || {}; let n = 'move'; while (c.moves[n]) n += '_2'; c.moves[n] = [[0, 1]]; scheduleSave(); render(); }
    if (act === 'move-rm') { delete c.moves[a.dataset.move]; scheduleSave(); render(); }
    if (act === 'mode-add') { c.modes = c.modes || {}; let n = 'mode'; while (c.modes[n]) n += '_2'; c.modes[n] = {}; scheduleSave(); render(); }
    if (act === 'mode-rm') { delete c.modes[a.dataset.mode]; scheduleSave(); render(); }
    if (act === 'export') { const r = await call('GET', `beys/${encodeURIComponent(S.id)}/export.zip`, undefined, { raw: true }); const url = URL.createObjectURL(await r.blob()); const l = document.createElement('a'); l.href = url; l.download = `${S.id}-print.zip`; l.click(); URL.revokeObjectURL(url); }
    if (act === 'slot-add') { readSlots(); S.battle.slots.push({ id: S.beys[0]?.id, rpm: 6500 }); renderBattle(P('battle')); }
    if (act === 'slot-rm') { readSlots(); S.battle.slots.splice(+a.dataset.i, 1); renderBattle(P('battle')); }
    if (act === 'run-battle') { readSlots(); const p = readBattle(); a.disabled = true; try { S.battle.result = await runJob('battle', p, $('#battle-progress')); S.battle.watch = null; renderBattleResults(); await watch(0); } finally { a.disabled = false; } }
    if (act === 'watch') await watch(+a.dataset.k);
    if (act === 'lib-add') { const t = a.dataset.t; let n = t; while (c.parts[n]) n += '_2'; c.parts[n] = { template: t, material: S.lib.templates[t].material }; scheduleSave(); selectPart(n); }
    if (act === 'lib-mat') { const n = curPart(); if (n) { c.parts[n].material = a.dataset.m; scheduleSave(); render(); status(`${n} is now ${S.lib.materials[a.dataset.m].label}`); } }
    if (act === 'lib-preset') { const b = await call('POST', 'beys', { name: S.lib.presets[a.dataset.k], preset: a.dataset.k }); await afterImport(b); }
    if (act === 'lib-swap') { S.bey = await call('POST', `beys/${encodeURIComponent(S.id)}/swap`, { kind: a.dataset.k, name: a.dataset.n }); S.cfg = clone(S.bey.cfg); S.version[S.id] = (S.version[S.id] || 0) + 1; S.snap = JSON.stringify(S.cfg); showBey(S.id, S.cfg); render(); refreshBeys(); status(`Swapped in ${a.dataset.n}`); }
    if (act === 'hit') { seek(Math.max(0, +a.dataset.t - .15)); $$('#hits-table tr.sel').forEach(r => r.classList.remove('sel')); a.classList.add('sel'); }
    if (act === 'sel-part') { if (V.beyGroup) selectPart(a.dataset.part); }
    if (act === 'mp-show') { await toggleOverlay('com'); renderMassProps(); }
    if (act === 'mp-csv') { const d = await loadProps(); const rows = [['part', 'mass_g', 'volume_mm3', 'density_g_cm3', 'com_x', 'com_y', 'com_z', 'I1', 'I2', 'I3'], ...d.parts.map(p => [p.name, p.mass, p.volume, p.density, ...p.com, ...p.principal]), ['total', d.total.mass, '', '', ...d.total.com, ...d.total.principal]]; download(`${S.id}-mass.csv`, rows.map(r => r.join(',')).join('\n'), 'text/csv'); }
    if (act === 'var-add') { c.variables = c.variables || {}; let n = 'R', i = 1; while (c.variables[n]) n = 'R' + (++i); c.variables[n] = 20; scheduleSave(); render(); }
    if (act === 'solve') return runSolve();
    if (act === 'solve-apply') { c.variables[a.dataset.var] = +a.dataset.v; scheduleSave(); return render(); }
    if (act === 'var-rm') { delete c.variables[a.dataset.var]; if (!Object.keys(c.variables).length) delete c.variables; scheduleSave(); render(); }
    if (act === 'profile-edit') await profileDialog(a.dataset.part);
    if (act === 'profile-revert') { const p = c.parts[a.dataset.part]; delete p.profile; delete p.profile_base; scheduleSave(); render(); }
    if (act === 'dur-run') { const f = +$('#dur-force').value; const d = await call('GET', `beys/${encodeURIComponent(S.id)}/durability?force=${f}`); $('#dur-sec').outerHTML = durabilityHTML(d); }
    if (act === 'bal-apply') { const r = await call('POST', `beys/${encodeURIComponent(S.id)}/balance`, { index: +a.dataset.i }); status(`Counterweight added: imbalance ${fmt(r.before?.imbalance_gmm, 3)} → ${fmt(r.after?.imbalance_gmm, 4)} g·mm`); await selectBey(S.id); S.version[S.id] = (S.version[S.id] || 0) + 1; renderCheck(P('check')); }
    if (act === 'ver-snap') { const note = prompt('Name this version', ''); if (note !== null) { await call('POST', `beys/${encodeURIComponent(S.id)}/versions`, { note }); renderVersions(); status('Version saved'); } }
    if (act === 'ver-diff') { renderVersions(a.dataset.v); }
    if (act === 'ver-battle') { e.stopPropagation(); a.disabled = true; try { await battleVersion(a.dataset.v); } finally { a.disabled = false; } }
    if (act === 'link-on') { const dir = $('#lk-dir').value.trim(); if (!dir) throw new Error('Enter the export folder path.'); S.link = { ...(await call('POST', `beys/${encodeURIComponent(S.id)}/link`, { dir, n: +$('#lk-n').value || 0 })), id: S.id }; LK.seq[S.id] = S.link.events.at(-1)?.seq ?? 0; renderLink(); status('Linked'); }
    if (act === 'link-off') { S.link = { ...(await call('DELETE', `beys/${encodeURIComponent(S.id)}/link`)), id: S.id }; renderLink(); status('Unlinked'); }
    if (act === 'link-sync') { a.disabled = true; try { await call('POST', `beys/${encodeURIComponent(S.id)}/link/sync`); await pollLink(); } finally { a.disabled = false; } }
    if (act === 'ver-restore') { e.stopPropagation(); if (confirm('Restore this version? The current design is saved as a version first.')) { await call('POST', `beys/${encodeURIComponent(S.id)}/versions/${encodeURIComponent(a.dataset.v)}/restore`); S.version[S.id] = (S.version[S.id] || 0) + 1; await selectBey(S.id); S.propTab = 'history'; renderProps(); status('Version restored'); } }
    if (act === 'feat-start') { const n = curPart(); S.cfg.parts[n].features = [{ type: 'fillet', name: 'Round top edge', radius: 0.5, edges: 'top' }]; scheduleSave(true); P('features').dataset.fkey = ''; setTimeout(() => renderMod('features'), 600); }
    if (act === 'feat-new') { let k = 1; while (S.cfg.parts['body' + k]) k++; const n = 'body' + k; await insertComponent(n, $('#comp-start')?.value || 'starter:disc'); setTimeout(() => selectPart(n), 900); }
    if (act === 'comp-save') {
      const box = $('#comp-name'), name = box.value.trim(), part = curPart(), spec = S.cfg.parts[part];
      if (!name) { box.setAttribute('aria-invalid', 'true'); box.focus(); return; }
      const end = spec.rollback ?? (spec.features || []).length;
      try { const r = await call('POST', 'components', { name, features: (spec.features || []).slice(0, end), variables: S.cfg.variables }); box.value = ''; box.removeAttribute('aria-invalid'); status(`Saved component ${r.name}: ${r.features} features`); P('features').dataset.fkey = ''; renderMod('features'); }
      catch (e) { status(e.message); }
    }
    if (act === 'sd-preview') await sdPreview(true);
    if (act === 'sd-draw') { sdRead(); const pr = await call('POST', 'stadium/preview', { spec: SD.spec, samples: 41 }); modal('', true); openSketch($('#modal-body'), { points: pr.section.filter((p, k) => k % 2 === 0 || k === pr.section.length - 1).map(p => [p[0], p[1]]), title: 'Stadium cross-section', onApply: async str => { SD.spec.shape = 'profile'; SD.spec.profile = str.split(' ').map(p => p.split(',').map(Number)).sort((a, b) => a[0] - b[0]).filter((p, k, arr) => k === 0 || p[0] > arr[k - 1][0]); delete SD.spec.radius; delete SD.spec.depth; closeModal(); renderStadiumEditor(); sdPreview(true); } }); }
    if (act === 'sd-save') { sdRead(); const name = $('#sd-name').value.trim(); if (!name) throw new Error('Name the stadium first.'); SD.name = name; await call('POST', 'stadiums', { name, spec: SD.spec }); await refreshStadiums(); status(`Saved stadium ${name}`); renderStadiumEditor(); }
    if (act === 'sd-use') { sdRead(); const name = $('#sd-name').value.trim(); if (name && S.stadiums.some(x => x.name === name)) { battleDefaults().stadium = { preset: name }; } else { battleDefaults().stadium = clone(SD.spec); } renderBattle(P('battle')); DOCK?.show('battle'); status('The battle setup now uses this stadium'); }
    if (act === 'cmp-run') { S.cmp = $$('[data-cmp]:checked').map(i => i.value); runCompare(); }
    if (act === 'op-add') { readKnobs(); S.opKnobs.push({ path: '', min: '', max: '' }); renderLab(P('lab')); }
    if (act === 'op-del') { readKnobs(); S.opKnobs.splice(+a.dataset.i, 1); renderLab(P('lab')); }
    if (act === 'op-save') { const r = S.labResult, row = r.rows[+a.dataset.i], src = S.beys.find(x => x.id === r.bey); const b = await call('POST', 'beys', { name: `${src?.name || r.bey} optimized`, copy_from: r.bey }); await call('PUT', `beys/${encodeURIComponent(b.id)}`, { cfg: Object.assign(clone(row.cfg), { name: b.cfg.name }) }); status(`Saved ${b.cfg.name}`); await afterImport(b); }
    if (act === 'lab') { S.lab = a.dataset.k; renderLab(P('lab')); }
    if (act === 'run-lab') { a.disabled = true; try { await runLab(); } finally { a.disabled = false; } }
    if (act === 'save-combo') { const row = S.labResult.rows[+a.dataset.i]; const b = await call('POST', 'beys', { name: `${S.beys.find(x => x.id === S.labResult.params.bey)?.name} combo`, copy_from: S.labResult.params.bey }); await call('PUT', `beys/${encodeURIComponent(b.id)}`, { cfg: Object.assign(row.cfg, { name: b.cfg.name }) }); await afterImport(b); }
    if (act === 'disc-import') await importDesign(S.discover.data.items[+a.dataset.i]);
    if (act === 'disc-next' || act === 'disc-prev') { S.discover.offset += act === 'disc-next' ? 24 : -24; S.discover.data = null; renderDiscover(P('discover')); }
    if (act === 'import-files') { S.uploadTarget = null; $('#file-pick').click(); }
    if (act === 'import-link') { const u = prompt('Paste a Printables model link or a direct link to an STL, 3MF, STEP or ZIP'); if (u) { status('Importing…'); await afterImport(await call('POST', 'import/url', { url: u })); } }
  } catch (err) { status(err.message); alert(err.message); }
});

document.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('tr[data-act]')) { e.preventDefault(); e.target.click(); } });

function readSlots() { $$('[data-slot]').forEach(i => { const s = S.battle.slots[+i.dataset.slot]; const v = i.value; s[i.dataset.k] = i.dataset.k === 'rpm' || i.dataset.k === 'tilt' ? (v === '' ? undefined : +v) : v || undefined; }); }

P('props').addEventListener('input', e => { if (e.target.type !== 'select-one') onDesignInput(e); });
P('props').addEventListener('change', e => onDesignInput(e));
P('library').addEventListener('toggle', e => { const d = e.target; if (d.dataset?.lib) { d.open ? LIB.open.add(d.dataset.lib) : LIB.open.delete(d.dataset.lib); if (d.open && d.dataset.lib === 'stock') fillStock(); } }, true);
P('library').addEventListener('input', e => { if (e.target.id === 'lib-q') { LIB.q = e.target.value; fillStock(); } });
document.addEventListener('change', async e => { if (e.target.id !== 'comp-ins' || !e.target.value) return; const id = e.target.value; e.target.value = ''; await insertComponent(curPart(), id); P('features').dataset.fkey = ''; setTimeout(() => renderMod('features'), 600); render(); });
P('library').addEventListener('change', e => { if (e.target.id === 'lib-kind') { LIB.kind = e.target.value; fillStock(); } });
$('#ws-reset').addEventListener('click', () => { try { localStorage.removeItem(wsKey(S.tab)); } catch { } DOCK?.setLayout(wsLayout(S.tab)); render(true); status('Layout reset'); });
document.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('[data-pnode]')) { e.preventDefault(); selectPart(e.target.dataset.pnode); } });
document.addEventListener('change', e => {
  if (e.target.id === 'rb-bey') { $('#rb-launcher').innerHTML = rbLaunchers(e.target.value); return; }
  if (e.target.dataset?.k === 'id' && e.target.dataset.slot != null && S.launchers) { readSlots(); const sl = S.battle.slots[+e.target.dataset.slot]; if (sl.launcher && !fitLaunchers(sl.spin || beySpin(sl.id)).some(([k]) => k === sl.launcher)) sl.launcher = undefined; renderBattle(P('battle')); return; }
  if (e.target.id === 'sd-base') { SD.from = e.target.value; SD.spec = clone(stadiumBase(e.target.value)); delete SD.spec.label; delete SD.spec.source; renderStadiumEditor(); sdPreview(true); return; }
  if (e.target.dataset?.sd === 'shape') { sdRead(); renderStadiumEditor(); return; }
  if (e.target.dataset?.sd) { sdPreview(S.tab === 'battle' && !V.replay); return; }
  if (e.target.dataset?.k === 'launcher' && e.target.dataset.slot != null) { readSlots(); if (!e.target.value) S.battle.slots[+e.target.dataset.slot].rpm = 6500; renderBattle(P('battle')); return; } if (e.target.id === 'check-rules') renderCheck(P('check')); if (e.target.id === 'cb-base') { S.labBase = e.target.value; renderLab(P('lab')); } if (e.target.dataset.st === 'preset') { const root = e.target.closest('section, div'); const p = e.target.value; $$('[data-st]', root).forEach(i => { if (i.dataset.st !== 'preset') i.value = stadiumBase(p)[i.dataset.st] ?? (i.dataset.st === 'floor_E' ? 2.3 : ''); }); } });
document.addEventListener('toggle', e => { const d = e.target; if (d.classList?.contains('part')) { d.open ? S.open.add(d.dataset.part) : S.open.delete(d.dataset.part); S.highlight = d.open ? d.dataset.part : null; if (V.beyGroup) paint(V.beyGroup.children[0], S.cfg, S.lib.colors[0], S.highlight); } }, true);
$('#bey-filter').addEventListener('input', renderRail);
$('#new-bey').addEventListener('click', newBeyDialog);
$('#file-pick').addEventListener('change', async e => {
  const files = [...e.target.files]; e.target.value = '';
  if (!files.length) return;
  try {
    if (S.uploadTarget) { for (const f of files) S.bey = await call('POST', `beys/${encodeURIComponent(S.uploadTarget)}/files?name=${encodeURIComponent(f.name)}`, await f.arrayBuffer()); S.cfg = clone(S.bey.cfg); S.version[S.id] = (S.version[S.id] || 0) + 1; showBey(S.id, S.cfg); render(); status('Added'); }
    else { status('Importing…'); await afterImport(await importFiles(files)); }
  } catch (err) { status(err.message); alert(err.message); }
});
$('#modal').addEventListener('close', () => { if ($('#modal').open) return; $('#modal-body').innerHTML = ''; $('#modal').classList.remove('wide'); });
$('#vbar').addEventListener('click', e => {
  const v = e.target.closest('[data-view]'); if (v) return setView(v.dataset.view);
  const o = e.target.closest('[data-ov]'); if (o) return toggleOverlay(o.dataset.ov);
  const b = e.target.closest('[data-vb]'); if (b) return onViewBar(b.dataset.vb, b);
});
$('#vbar').addEventListener('input', e => {
  if (e.target.id === 'vb-explode') { V.explode = +e.target.value; applyExplode(); }
  if (e.target.id === 'vb-secoff') { V.secOff = +e.target.value; $('#vb-secval').textContent = fmt(V.secOff, 1) + ' mm'; updateClip(); }
});
$('#vbar').addEventListener('change', e => {
  if (e.target.id === 'vb-display') setDisplay(e.target.value);
  if (e.target.id === 'vb-section') setSection(e.target.value);
  if (e.target.id === 'vb-cam') { V.cam = e.target.value; if (V.cam !== 'free' && !V.cam.startsWith('follow')) followCamera(); applyFrame(); }
});
$('#sel-bar').addEventListener('click', e => { const b = e.target.closest('[data-sel]'); if (b) onSelBar(b.dataset.sel); });
$('#sel-bar').addEventListener('change', e => { if (e.target.id === 'sel-snap') { V.snap = +e.target.value; V.tc.setTranslationSnap(V.snap || null); } });
$('#tp-play').addEventListener('click', () => { if (!V.replay) return; if (!V.playing && V.t >= V.replay.t.at(-1) - .01) V.t = 0; if (V.speed < 0) V.speed = 1; setPlaying(!V.playing); });
$('#tp-start').addEventListener('click', () => seek(0));
$('#tp-end').addEventListener('click', () => seek(1e9));
$('#tp-prev').addEventListener('click', () => stepFrame(-1));
$('#tp-next').addEventListener('click', () => stepFrame(1));
$('#tp-speed').addEventListener('change', e => { V.speed = +e.target.value; });
$('#tp-in').addEventListener('click', () => setLoop('in'));
$('#tp-out').addEventListener('click', () => setLoop('out'));
$('#tp-loop').addEventListener('click', () => setLoop('clear'));
$('#tp-zin').addEventListener('click', () => V.tl.zoom(.5));
$('#tp-zout').addEventListener('click', () => V.tl.zoom(2));
$('#tp-zfit').addEventListener('click', () => V.tl.fit());
$('#tp-csv').addEventListener('click', () => exportBattle('csv'));
$('#tp-json').addEventListener('click', () => exportBattle('json'));
$('#tp-video').addEventListener('click', recordVideo);
$('#chan-bar').addEventListener('click', e => { const b = e.target.closest('[data-chan]'); if (!b) return; const k = b.dataset.chan; V.channels = V.channels.includes(k) ? V.channels.filter(x => x !== k) : [...V.channels, k]; renderChannels(); });
document.addEventListener('keydown', e => {
  const mod = e.metaKey || e.ctrlKey;
  if (mod && (e.key === 'z' || e.key === 'Z' || e.key === 'y')) {
    if (typing(e)) return;
    e.preventDefault(); undoRedo(e.key === 'y' || e.shiftKey ? 1 : -1); return;
  }
  if (mod || e.altKey || typing(e)) return;
  const k = e.key;
  if (k === '?') { shortcutsDialog(); return; }
  if (!V.replay && V.beyGroup && ['v', 'V'].includes(k)) { e.preventDefault(); setTool('select'); return; }
  if (V.replay) {
    const R = V.replay, act = {
      ' ': () => $('#tp-play').click(), j: () => shuttle(-1), k: () => shuttle(0), l: () => shuttle(1),
      ArrowLeft: () => e.shiftKey ? seek(V.t - 1) : stepFrame(-1), ArrowRight: () => e.shiftKey ? seek(V.t + 1) : stepFrame(1),
      Home: () => seek(0), End: () => seek(R.t.at(-1)), i: () => setLoop('in'), o: () => setLoop('out'), x: () => setLoop('clear'),
      '=': () => V.tl.zoom(.5), '+': () => V.tl.zoom(.5), '-': () => V.tl.zoom(2), z: () => V.tl.fit(),
    }[k.length === 1 ? k.toLowerCase() : k];
    if (act) { e.preventDefault(); act(); }
    return;
  }
  if (!V.beyGroup) return;
  const act = {
    i: () => setView('iso'), t: () => setView('top'), f: () => setView('front'), s: () => setView('side'), p: () => setOrtho(!V.orthoOn),
    w: () => setDisplay({ shaded: 'wire', wire: 'xray', xray: V.hasLook ? 'original' : 'shaded', original: 'shaded' }[V.display]), x: () => setSection({ '': 'x', x: 'y', y: 'z', z: '' }[V.secAxis]),
    d: () => toggleOverlay('dims'), e: () => { V.explode = V.explode > 0 ? 0 : .6; applyExplode(); renderViewBar(); }, c: () => toggleOverlay('com'), k: () => toggleOverlay('collision'),
    m: () => setTool(V.measure ? 'select' : 'measure'), z: () => fitView(), g: () => V.sel && setTool(V.moving ? 'select' : 'move'),
    h: () => e.shiftKey ? onSelBar('showall') : V.sel && onSelBar('hide'), Escape: () => { if (V.measure || V.moving) setTool('select'); else selectPart(null); },
  }[k.length === 1 ? k.toLowerCase() : k];
  if (act) { e.preventDefault(); act(); }
});
window.beysimState = { V, S };

function act(name, data = {}) {
  const b = document.createElement('button'); b.hidden = true; b.dataset.act = name;
  Object.assign(b.dataset, data); document.body.append(b); b.click(); b.remove();
}

function goTab(t) { $(`.tabs [data-tab="${t}"]`)?.click(); }

function curPart() { return V.sel || [...S.open].reverse().find(n => S.cfg?.parts?.[n]) || null; }

let PREFS = {}, WEARMOD = null;
loadMod('wear', 'wear').then(m => { WEARMOD = m; if (S.cfg) renderProps(); }).catch(() => {});
async function openPrefs() { await loadMod('prefs', 'basics'); const m = await loadMod('prefs'); m.openPreferences({ call, modal, closeModal, status, esc, applyPrefs }); }
async function openHelpFor(topic) { await loadMod('help', 'basics'); const m = await loadMod('help'); m.openHelp({ modal, closeModal, status, esc, run: id => runCommand(id) }, topic ?? m.helpFor(V.hoverPanel || '')); }
async function applyPrefs(p) {
  const old = PREFS; PREFS = p || {};
  const m = await loadMod('prefs');
  const th = m.resolveTheme(PREFS.theme);
  if (th !== (document.documentElement.dataset.theme || 'dark')) setTheme(th);
  if (MENUSPEC && (JSON.stringify(old.keymap || {}) !== JSON.stringify(PREFS.keymap || {}) || (old.menubar || 'auto') !== (PREFS.menubar || 'auto'))) {
    $('#menubar').replaceChildren();
    mountMenuBar($('#menubar'), { spec: m.applyKeymap(MENUSPEC, PREFS.keymap || {}), run: window.beysimRun, state: commandState, ...(PREFS.menubar && PREFS.menubar !== 'auto' ? { platform: PREFS.menubar === 'windows' ? 'win' : 'mac' } : {}) });
  }
  V.navPreset = PREFS['nav.preset'] || 'beysim';
  if (V.controls) V.controls.mouseButtons = m.navButtons(V.navPreset, {}, THREE.MOUSE);
  if (V.renderer && PREFS['viewport.pixel_ratio']) { V.renderer.setPixelRatio(Math.min(devicePixelRatio, +PREFS['viewport.pixel_ratio'])); resize(); }
  if (V.grid && PREFS['viewport.grid'] != null) { V.grid.visible = !!PREFS['viewport.grid']; V.dirty = true; }
  lsSet('beysim.welcomed', PREFS.welcome === false);
}
async function checkRecovery() {
  let r; try { r = await call('GET', 'recovery'); } catch { return; }
  r.items = (r?.items || []).filter(it => it.kind !== 'draft' || r.crashed);
  if (!r.items.length) return;
  const label = it => it.id.startsWith('journal:') ? `Unsaved changes to ${esc(it.bey || it.id.slice(8))}` : it.id.startsWith('draft:') ? `Draft: ${esc(it.id.slice(6))}` : `Interrupted ${esc(it.kind || 'job')}`;
  modal(`<h2>${r.crashed ? 'beysim closed unexpectedly' : 'Recovered work'}</h2><h3>Autosaved items</h3>
  <ul class="list">${r.items.map(it => `<li><label class="check-row"><input type="checkbox" data-rec="${esc(it.id)}" checked> ${label(it)}</label><span class="muted">${esc(new Date((it.time || 0) * 1000).toLocaleString())}</span></li>`).join('')}</ul>
  <div class="actions"><button class="btn" id="rec-discard">Discard all</button><button class="btn primary" id="rec-go">Restore selected</button></div>`);
  $('#rec-discard').onclick = async () => { await call('POST', 'recovery/discard', {}); closeModal(); status('Discarded recovered work'); };
  $('#rec-go').onclick = async () => {
    const items = $$('[data-rec]').filter(i => i.checked).map(i => i.dataset.rec);
    const out = await call('POST', 'recovery/recover', { items });
    await call('POST', 'recovery/discard', { items: $$('[data-rec]').filter(i => !i.checked).map(i => i.dataset.rec) }).catch(() => {});
    closeModal();
    const g = out.drafts?.gui; if (g) { if (g.battle && S.battle) Object.assign(S.battle, g.battle); if (g.stadium) SD.spec = g.stadium; if (g.lab) S.lab = g.lab; if (g.bey && S.beys.some(b => b.id === g.bey)) S.id = g.bey; }
    await refreshBeys(); if (out.restored?.length) await selectBey(out.restored[0]);
    status(`Restored ${items.length} item${items.length === 1 ? '' : 's'}`);
  };
}
function draftState() { return { tab: S.tab, battle: S.battle && { slots: S.battle.slots, stadium: S.battle.stadium }, stadium: SD.spec, lab: S.lab, bey: S.id }; }
function startDraftAutosave() {
  let last = '';
  const tick = () => { const d = JSON.stringify(draftState()); if (d !== last) { last = d; call('PUT', 'drafts/gui', { data: JSON.parse(d) }).catch(() => {}); } setTimeout(tick, 1000 * Math.max(5, +PREFS['autosave.interval'] || 30)); };
  setTimeout(tick, 5000);
}
function reportErrors() {
  const send = (message, extra = {}) => { try { call('POST', 'client-error', { message: String(message).slice(0, 2000), url: location.pathname, ...extra }).catch(() => {}); } catch { } };
  addEventListener('error', e => send(e.message, { source: e.filename, line: e.lineno, col: e.colno, stack: e.error?.stack }));
  addEventListener('unhandledrejection', e => send(e.reason?.message || e.reason, { stack: e.reason?.stack }));
}

function welcomeDialog() {
  const pick = ['striker', 'stock-attack', 'stock-stamina'].filter(id => S.beys.some(b => b.id === id));
  modal(`<h2>Welcome to beysim</h2>
  <p>Design a bey part by part, battle it in real physics, then export files ready for metal printing.</p>
  <div class="welcome-grid">
    <button type="button" class="welcome-card" data-wel="catalog"><b>Start from a stock bey</b><span>277 Metal Saga, 911 Burst and 296 Beyblade X beys, every part swappable</span></button>
    <button type="button" class="welcome-card" data-wel="new"><b>Design from scratch</b><span>Parametric tips, tracks, wheels and rings</span></button>
    <button type="button" class="welcome-card" data-wel="import"><b>Import your CAD</b><span>STEP, STL, 3MF, OBJ or a Printables link</span></button>
    <button type="button" class="welcome-card" data-wel="battle"><b>Run a battle</b><span>Watch a replay with a full timeline</span></button>
  </div>
  ${pick.length ? `<h3 style="margin-top:12px">Open a sample</h3><div class="actions">${pick.map(id => `<button type="button" class="btn" data-wel="open:${id}">${esc(S.beys.find(b => b.id === id).name)}</button>`).join('')}</div>` : ''}
  <h3 style="margin-top:12px">Find your way</h3>
  <ul class="list"><li><kbd>F3</kbd><span>Search every command, part and material</span></li><li><kbd>?</kbd><span>All keyboard shortcuts</span></li><li><span class="muted">Right-click</span><span>Part and view actions in the outliner and the 3D view</span></li><li><span class="muted">Workspaces</span><span>Design, Simulate, Analyze, Make and Library. Drag any panel tab to rearrange.</span></li></ul>
  <div class="actions"><label class="check-row" style="margin-right:auto"><input type="checkbox" id="wel-skip" ${lsGet('beysim.welcomed') ? 'checked' : ''}> Don't show this at startup</label><button class="btn primary" value="close">Get started</button></div>`, true);
  $('#wel-skip').addEventListener('change', e => lsSet('beysim.welcomed', e.target.checked));
  $('#modal-body').addEventListener('click', async e => {
    const w = e.target.closest('[data-wel]')?.dataset.wel; if (!w) return;
    e.preventDefault(); lsSet('beysim.welcomed', true); closeModal();
    if (w === 'catalog') { newBeyDialog(); const f = $('#nb-from'); if (f) { f.value = 'catalog'; f.dispatchEvent(new Event('change')); } }
    if (w === 'new') newBeyDialog();
    if (w === 'import') act('import-files');
    if (w === 'battle') goTab('battle');
    if (w.startsWith('open:')) { if (S.tab !== 'design') goTab('design'); selectBey(w.slice(5)); }
  });
}

function aboutDialog() {
  modal(`<h2>beysim</h2><p>Design, simulate and print metal Beyblades. Physics by MuJoCo, geometry by trimesh and manifold3d, 3D view by three.js.</p><p class="muted">Runs on this computer. Your designs stay in your workspace folder.</p><div class="actions"><button class="btn primary" value="close">Close</button></div>`);
}

async function runCommand(id) {
  const part = curPart(), view = { 'view-iso': 'iso', 'view-top': 'top', 'view-front': 'front', 'view-side': 'side' };
  if (view[id]) return setView(view[id]);
  if (id.startsWith('display-')) return setDisplay(id.slice(8));
  if (id.startsWith('section-')) return setSection(id === 'section-off' ? '' : id.slice(8));
  if (id === 'tab-agents') return runCommand('agents-help');
  if (id.startsWith('tab-')) return goTab(id.slice(4));
  if (id.startsWith('lab-')) { S.lab = id.slice(4); return S.tab === 'lab' ? renderLab(P('lab')) : goTab('lab'); }
  if (id.startsWith('panel-')) { const k = id.slice(6); return DOCK.isOpen(k) ? DOCK.close(k) : (DOCK.show(k), renderPanel(k)); }
  if (id.startsWith('theme-')) return setTheme(id.slice(6));
  if (id === 'palette') return paletteOpen();
  const fn = {
    'export-image': exportImage, 'export-report': exportReport, 'share-bey': shareBey, 'export-turntable': exportTurntable, 'overlay-dims': () => toggleOverlay('dims'),
    'maximize-panel': () => DOCK.maximize(V.hoverPanel || 'viewport'), 'reset-layout': () => $('#ws-reset').click(),
    new: () => newBeyDialog(), 'import-files': () => act('import-files'), 'import-link': () => act('import-link'),
    duplicate: () => act('dup'), delete: () => act('del'), 'export-print': () => act('export'),
    'export-csv': () => exportBattle('csv'), 'export-json': () => exportBattle('json'), 'export-video': () => recordVideo(), quit: () => window.close(),
    undo: () => undoRedo(-1), redo: () => undoRedo(1), 'add-part': () => act('add-part'),
    'rename-part': () => act('rename-part', { part }), 'dup-part': () => act('dup-part', { part }), 'rm-part': () => act('rm-part', { part }), 'edit-profile': () => profileDialog(part),
    variables: () => { S.propTab = 'vars'; DOCK?.show('props'); renderProps(); },
    ortho: () => setOrtho(!V.orthoOn), 'overlay-com': () => toggleOverlay('com'), 'overlay-collision': () => toggleOverlay('collision'),
    measure: () => onViewBar('measure'), spin: () => onViewBar('spin'), fit: () => fitView(),
    'toggle-rail': () => DOCK.isOpen('outliner') ? DOCK.close('outliner') : DOCK.show('outliner'), 'toggle-inspector': () => DOCK.isOpen('props') ? DOCK.close('props') : DOCK.show('props'),
    fullscreen: () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.(),
    'run-battle': async () => { if (S.tab !== 'battle') goTab('battle'); await new Promise(r => requestAnimationFrame(r)); $('[data-act="run-battle"]')?.click(); },
    check: () => goTab('check'), shortcuts: () => shortcutsDialog(), welcome: () => welcomeDialog(), preferences: () => openPrefs(), help: () => openHelpFor(), 'console-open': () => { DOCK.show('pyconsole'); renderPanel('pyconsole'); }, 'agents-help': () => { DOCK.show('agents'); renderPanel('agents'); }, about: () => aboutDialog(),
  }[id];
  if (fn) await fn(); else status(`Unknown command ${id}`);
}

function commandState(id) {
  const has = !!S.cfg, model = !!V.beyGroup && !V.replay, battle = !!V.replay, part = !!curPart();
  if (id.startsWith('panel-')) return { checked: !!DOCK?.isOpen(id.slice(6)) };
  if (id.startsWith('theme-')) return { checked: (document.documentElement.dataset.theme || 'dark') === id.slice(6) };
  if (id === 'overlay-dims') return { disabled: !model, checked: V.ov.dims };
  if (id === 'export-image') return {};
  if (id === 'export-report' || id === 'share-bey') return { disabled: !has };
  if (id === 'export-turntable') return { disabled: !model };
  if (id === 'quit') return { hidden: new URLSearchParams(location.search).get('native') !== 'mac' };
  if (['duplicate', 'delete', 'export-print', 'add-part', 'variables', 'check'].includes(id)) return { disabled: !has };
  if (['rename-part', 'dup-part', 'rm-part', 'edit-profile'].includes(id)) return { disabled: !part };
  if (['export-csv', 'export-json', 'export-video'].includes(id)) return { disabled: !battle };
  if (id === 'undo') return { disabled: !S.undo?.length };
  if (id === 'redo') return { disabled: !S.redo?.length };
  if (id.startsWith('view-') || id === 'fit') return { disabled: !model && !(battle && id === 'fit') };
  if (id === 'ortho') return { disabled: !model, checked: !!V.orthoOn };
  if (id.startsWith('display-')) return { disabled: !model, checked: V.display === id.slice(8) };
  if (id.startsWith('section-')) return { disabled: !model, checked: (V.secAxis || 'off') === id.slice(8) };
  if (id === 'overlay-com') return { disabled: !model, checked: V.ov.com };
  if (id === 'overlay-collision') return { disabled: !model, checked: V.ov.collision };
  if (id === 'measure') return { disabled: !model, checked: V.measure };
  if (id === 'spin') return { disabled: !model, checked: !!V.spinning };
  if (id === 'toggle-rail') return { checked: !!DOCK?.isOpen('outliner') };
  if (id === 'toggle-inspector') return { checked: !!DOCK?.isOpen('props') };
  if (id.startsWith('tab-')) return { checked: S.tab === id.slice(4) };
  return {};
}

document.addEventListener('pointerover', e => { const p = e.target.closest?.('[data-panel]'); if (p) V.hoverPanel = p.dataset.panel; });
document.addEventListener('keydown', e => { if (e.ctrlKey && e.code === 'Space' && !e.metaKey) { e.preventDefault(); DOCK?.maximize(V.hoverPanel || 'viewport'); } });
let MENUSPEC = null, LASTCTX = {};
function paletteOpen() {
  const extra = [
    ...S.beys.map(b => ({ id: 'bey:' + b.id, label: 'Open ' + b.name, group: 'Beys' })),
    ...Object.keys(S.cfg?.parts || {}).map(n => ({ id: 'part:' + n, label: 'Select part ' + n, group: 'Parts' })),
    ...Object.entries(S.lib.templates).map(([k, v]) => ({ id: 'add:' + k, label: 'Add part: ' + v.label, group: 'Add' })),
    ...Object.entries(S.lib.materials).map(([k, v]) => ({ id: 'mat:' + k, label: 'Material: ' + v.label, group: 'Materials' })),
  ];
  openPalette({
    commands: flattenMenus(MENUSPEC), extra,
    run: id => {
      if (id.startsWith('bey:')) return selectBey(id.slice(4));
      if (id.startsWith('part:')) return selectPart(id.slice(5));
      if (id.startsWith('add:')) return act('lib-add', { t: id.slice(4) });
      if (id.startsWith('mat:')) return act('lib-mat', { m: id.slice(4) });
      return window.beysimRun(id);
    },
    state: id => id.startsWith('mat:') ? { disabled: !curPart() } : id.startsWith('add:') ? { disabled: !S.cfg } : id.includes(':') ? {} : commandState(id),
  });
}

function partMenu(n) {
  return [
    { id: 'ctx-select', label: 'Select' }, { id: 'rename-part', label: 'Rename…', key: 'f2' }, { id: 'dup-part', label: 'Duplicate' },
    { id: 'edit-profile', label: 'Reshape as a Profile…' },
    { label: 'Material', items: Object.entries(S.lib.materials).map(([k, v]) => ({ id: 'ctxmat:' + k, label: v.label, type: 'radio' })) },
    { sep: true }, { id: 'ctx-hide', label: V.hidden.has(n) ? 'Show' : 'Hide' }, { id: 'ctx-isolate', label: 'Isolate' }, { id: 'ctx-move', label: 'Move', hint: 'G' },
    { sep: true }, { id: 'rm-part', label: 'Remove' },
  ];
}
function runPartCmd(n, id) {
  V.sel = n;
  if (id === 'ctx-select') return selectPart(n);
  if (id.startsWith('ctxmat:')) { S.cfg.parts[n].material = id.slice(7); scheduleSave(); return render(); }
  if (id === 'ctx-hide') { V.hidden.has(n) ? V.hidden.delete(n) : V.hidden.add(n); return setHidden(); }
  if (id === 'ctx-isolate') { selectPart(n); return onSelBar('isolate'); }
  if (id === 'ctx-move') { selectPart(n); return setTool('move'); }
  return window.beysimRun(id);
}
function partState(n) { return id => id.startsWith('ctxmat:') ? { checked: S.cfg?.parts[n]?.material === id.slice(7) } : id.startsWith('ctx') ? {} : commandState(id); }

window.beysimRun = id => runCommand(id).catch(e => status(e.message));

(async function boot() {
  if (lsGet('beysim.theme') === 'light') document.documentElement.dataset.theme = 'light';
  initViewer();
  try { MENUSPEC = await (await fetch('menus.json')).json(); mountMenuBar($('#menubar'), { spec: MENUSPEC, run: window.beysimRun, state: commandState }); } catch (e) { console.warn('menu bar', e); }
  document.addEventListener('keydown', e => { if (e.key === 'F3' && !typing(e)) { e.preventDefault(); paletteOpen(); } if (e.key === 'F1') { e.preventDefault(); openHelpFor(); } });
  $('#gl').addEventListener('pointerdown', e => { if (V.navPreset && V.navPreset !== 'beysim') loadMod('prefs').then(m => { V.controls.mouseButtons = m.navButtons(V.navPreset, e, THREE.MOUSE); }); }, true);
  bindContextMenu(P('outliner'), e => { const n = e.target.closest('[data-pnode]')?.dataset.pnode; const b = e.target.closest('[data-bey]')?.dataset.bey; if (n) return partMenu(n); if (b) return [{ id: 'ctxbey-open', label: 'Open' }, { id: 'duplicate', label: 'Duplicate' }, { id: 'export-print', label: 'Download Print Files' }, { sep: true }, { id: 'delete', label: 'Delete…' }]; return null; },
    { run: (id, e) => { const t = LASTCTX; if (t.n) return runPartCmd(t.n, id); if (id === 'ctxbey-open') return selectBey(t.b); return (S.id === t.b ? Promise.resolve() : selectBey(t.b)).then(() => window.beysimRun(id)); }, state: id => commandState(id) });
  bindContextMenu($('#gl'), e => {
    if (V.replay) return [{ id: 'fit', label: 'Frame' }, { id: 'export-image', label: 'Save Image' }, { id: 'export-video', label: 'Record Video' }];
    const h = V.beyGroup && e.clientX != null ? partAt(e) : null, n = h?.object.userData.part;
    LASTCTX = { n };
    const view = [{ label: 'View', items: [['view-iso', 'Iso'], ['view-top', 'Top'], ['view-front', 'Front'], ['view-side', 'Side']].map(([id, label]) => ({ id, label })).concat([{ id: 'ortho', label: 'Orthographic', type: 'check' }, { id: 'fit', label: 'Frame All' }]) },
      { label: 'Display', items: [{ id: 'display-shaded', label: 'Shaded', type: 'radio' }, { id: 'display-wire', label: 'Wireframe', type: 'radio' }, { id: 'display-xray', label: 'X-ray', type: 'radio' }] },
      { label: 'Overlays', items: [{ id: 'overlay-dims', label: 'Dimensions', type: 'check' }, { id: 'overlay-com', label: 'Mass Axes', type: 'check' }, { id: 'overlay-collision', label: 'Collision', type: 'check' }] },
      { id: 'export-image', label: 'Save Image' }];
    return n ? [...partMenu(n), { sep: true }, ...view] : [...view, { sep: true }, { id: 'add-part', label: 'Add Part…' }, { id: 'ctx-showall', label: 'Show All Parts' }];
  }, { run: id => { const n = LASTCTX.n; if (id === 'ctx-showall') return onSelBar('showall'); if (n && (id.startsWith('ctx') || ['rename-part', 'dup-part', 'rm-part', 'edit-profile'].includes(id))) return runPartCmd(n, id); return window.beysimRun(id); }, state: id => LASTCTX.n ? partState(LASTCTX.n)(id) : commandState(id) });
  P('outliner').addEventListener('contextmenu', e => { LASTCTX = { n: e.target.closest('[data-pnode]')?.dataset.pnode, b: e.target.closest('[data-bey]')?.dataset.bey }; }, true);
  try {
    S.lib = await call('GET', 'library');
    await refreshStadiums();
    call('GET', 'launchers').then(l => { S.launchers = l; if (S.tab === 'battle') renderBattle(P('battle')); }).catch(() => {});
    S.tab = lsGet('beysim.workspace') || 'design'; if (!WS[S.tab]) S.tab = 'design';
    initDock();
    await refreshBeys();
    if (S.beys.length) await selectBey(S.beys.find(b => b.id === 'striker')?.id || S.beys[0].id); else render(true);
    render(true);
    try { await applyPrefs(await call('GET', 'prefs')); } catch (e) { console.warn('prefs', e); }
    reportErrors(); startDraftAutosave();
    const q = new URLSearchParams(location.search);
    if (!q.has('nowelcome')) await checkRecovery();
    if (!lsGet('beysim.welcomed') && !q.has('nowelcome') && !$('#modal').open) welcomeDialog();
  } catch (e) { $('#dock').innerHTML = `<div class="error-box" style="margin:16px">Could not start: ${esc(e.message)}</div>`; console.error(e); }
})();
