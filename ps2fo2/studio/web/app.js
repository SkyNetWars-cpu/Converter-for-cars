import * as THREE from '../vendor/three.module.js';
import {OrbitControls} from '../vendor/OrbitControls.js';

const $ = s => document.querySelector(s);
const view = $('#view');
const renderer = new THREE.WebGLRenderer({antialias: true});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
view.appendChild(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0x14171c);
const camera = new THREE.PerspectiveCamera(40, 1, 0.05, 200);
const controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x26211f, 1.1));
const sun = new THREE.DirectionalLight(0xffffff, 1.4); sun.position.set(4, 8, 5); scene.add(sun);
const fill = new THREE.DirectionalLight(0x9fb4ff, 0.5); fill.position.set(-5, 3, -4); scene.add(fill);
const grid = new THREE.GridHelper(12, 24, 0x39414d, 0x23282f); scene.add(grid);
const root = new THREE.Group(); scene.add(root);          // FO2 -> three: x is mirrored (FO2 is left handed)

const COL = {body: 0xb83a34, glass: 0x6b8fb0, tyre: 0x232326, rim: 0xa9adb5, metal: 0x777a82, trim: 0x2a2a2e, light: 0xe8d9a8, other: 0x8d939c};
const catOf = (m, mat) => {
  if (m.kind === 'wheel') return /rotor|brake/.test(mat) ? 'metal' : 'tyre';
  if (/window/.test(mat)) return 'glass'; if (/light/.test(mat)) return 'light';
  if (/rotor|metal|shear|scale|common/.test(mat)) return 'metal'; if (/trim|engine|interior|misc/.test(mat)) return 'trim';
  if (/body|badging|brakelight/.test(mat)) return 'body'; return 'other';
};
const f32 = s => new Float32Array(Uint8Array.from(atob(s), c => c.charCodeAt(0)).buffer);
const u32 = s => new Uint32Array(Uint8Array.from(atob(s), c => c.charCodeAt(0)).buffer);

let tireSubs = {}, drvGrp = null, SEL = null, edited = new Set();
let S = null, meshes = [], texCache = {}, wheelGroups = {}, dummies = new THREE.Group(), base = {}, off = {};
const loader = new THREE.TextureLoader();
function tex(name) {
  if (!name) return null; if (texCache[name]) return texCache[name];
  const t = loader.load('/tex/' + encodeURIComponent(name) + '?' + Date.now(), () => render()); t.flipY = false;
  t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; return texCache[name] = t;
}
function skinFor(mat) { return mat === 'body' ? (S.textures.find(t => /^skin1\.dds$/i.test(t))) : null; }

function geometry(sf) {
  const g = new THREE.BufferGeometry(); const p = f32(sf.pos);
  for (let i = 0; i < p.length; i += 3) p[i] = -p[i];                        // mirror X
  g.setAttribute('position', new THREE.BufferAttribute(p, 3));
  if (sf.nrm) { const n = f32(sf.nrm); for (let i = 0; i < n.length; i += 3) n[i] = -n[i]; g.setAttribute('normal', new THREE.BufferAttribute(n, 3)); }
  if (sf.uv) g.setAttribute('uv', new THREE.BufferAttribute(f32(sf.uv), 2));
  const idx = u32(sf.idx); for (let i = 0; i < idx.length; i += 3) { const t = idx[i + 1]; idx[i + 1] = idx[i + 2]; idx[i + 2] = t; }   // keep winding after the mirror
  g.setIndex(new THREE.BufferAttribute(idx, 1)); if (!sf.nrm) g.computeVertexNormals(); return g;
}

function build() {
  root.clear(); meshes = []; wheelGroups = {}; tireSubs = {}; texCache = {}; off = {};
  const matInfo = Object.fromEntries(S.materials.map(m => [m.name, m]));
  for (const w of ['fl', 'fr', 'rl', 'rr']) { const g = new THREE.Group(); g.name = w; root.add(g); wheelGroups[w] = g; }
  const wheelOf = n => { const m = /_(fl|fr|rl|rr)(_shadow)?$/.exec(n); return m ? m[1] : null; };
  for (const m of S.models) {
    const w = (m.kind === 'wheel' || /^(wheelhub|susp|shock)_/.test(m.name)) ? wheelOf(m.name) : null;
    const wheelPart = m.kind === 'wheel' || /^wheelhub_/.test(m.name);
    const holder = w && wheelPart ? wheelGroups[w] : root;
    const sub = new THREE.Group(); sub.name = m.name; sub.visible = !/shadow$/.test(m.name); holder.add(sub);
    if (m.kind === 'wheel') { const d = S.objects['placeholder_tire_' + w]; sub.position.set(-d[0], d[1], d[2]); (tireSubs[w] = tireSubs[w] || []).push(sub); }
    for (const sf of m.surfaces) {
      const info = matInfo[sf.material] || {}; const cat = catOf(m, sf.material);
      const mat = new THREE.MeshStandardMaterial({color: COL[cat], roughness: cat === 'tyre' ? 0.9 : 0.45, metalness: cat === 'metal' || cat === 'rim' ? 0.7 : 0.1, side: THREE.DoubleSide});
      if (cat === 'glass') { mat.transparent = true; mat.opacity = 0.45; }
      if (info.alpha && cat !== 'glass') { mat.alphaTest = 0.4; }
      const mesh = new THREE.Mesh(geometry(sf), mat); mesh.userData = {model: m.name, mat: sf.material, cat, info, base: mat.color.getHex()};
      sub.add(mesh); meshes.push(mesh);
    }
  }
  // dummies
  dummies = new THREE.Group(); root.add(dummies); dummies.visible = $('#oDum').checked;
  const sg = new THREE.SphereGeometry(0.03, 10, 10), sm = new THREE.MeshBasicMaterial({color: 0xffd23f, depthTest: false});
  for (const [n, p] of Object.entries(S.objects)) { const s = new THREE.Mesh(sg, sm); s.position.set(-p[0], p[1], p[2]); s.name = n; s.renderOrder = 10; dummies.add(s); }
  buildDriver(); buildDummyList();
  // parts list
  const L = $('#parts'); L.innerHTML = '';
  const names = S.models.map(m => m.name);
  for (const n of names) { const l = document.createElement('label'); l.className = 'row'; l.innerHTML = `<input type="checkbox" ${/shadow$/.test(n) ? "" : "checked"} data-p="${n}"> ${n}${/shadow$/.test(n) ? " (тень)" : ""}`; L.appendChild(l); }
  L.onchange = e => { const o = root.getObjectByName(e.target.dataset.p); if (o) o.visible = e.target.checked; render(); };
  applyView(); applyOffsets(); sliders(); render();
}

function applyView() {
  const useTex = $('#oTex').checked, wire = $('#oWire').checked, xr = $('#oXray').checked;
  for (const mesh of meshes) {
    mesh.visible = !$('#oHide').checked;
    const m = mesh.material, u = mesh.userData; m.wireframe = wire;
    const skin = skinFor(u.mat); const tn = skin || (u.info.tex && u.info.tex[0]);
    const t = useTex && tn && S.textures.some(x => x.toLowerCase() === String(tn).toLowerCase()) ? tex(tn) : null;
    if (t) { m.map = t; m.color.set(0xffffff); } else { m.map = null; m.color.setHex(u.base); }
    if (u.info.alpha && t && u.cat !== 'glass') m.alphaTest = 0.4;
    if (xr && u.cat === 'body') { m.transparent = true; m.opacity = 0.25; m.depthWrite = false; } else if (u.cat !== 'glass') { m.transparent = false; m.opacity = 1; m.depthWrite = true; }
    m.needsUpdate = true;
  }
  dummies.visible = $('#oDum').checked; render();
}

// ---------- wheel sliders (deltas relative to the loaded car) ----------
const SL = [
  ['dzf', 'передняя ось, вперёд/назад', -0.3, 0.3], ['dzr', 'задняя ось, вперёд/назад', -0.3, 0.3],
  ['dxf', 'колея спереди (на сторону)', -0.15, 0.15], ['dxr', 'колея сзади (на сторону)', -0.15, 0.15],
  ['dy', 'высота колёс (вверх/вниз)', -0.15, 0.15]];
function sliders() {
  const box = $('#sliders'); box.innerHTML = '';
  for (const [k, t, lo, hi] of SL) {
    const d = document.createElement('div'); d.className = 'sl';
    d.innerHTML = `<div class="t"><span>${t}</span><span id="v_${k}">0.000 м</span></div><input type="range" id="s_${k}" min="${lo}" max="${hi}" step="0.001" value="${off[k] || 0}">`;
    box.appendChild(d); d.querySelector('input').oninput = e => { off[k] = parseFloat(e.target.value); applyOffsets(); render(); };
  }
}
function applyOffsets() {
  for (const k of ['dzf', 'dzr', 'dxf', 'dxr', 'dy']) { off[k] = off[k] || 0; const v = $('#v_' + k); if (v) v.textContent = off[k].toFixed(3) + ' м'; }
  for (const [w, g] of Object.entries(wheelGroups)) {
    const front = w[0] === 'f', left = w[1] === 'l';
    // FO2 left wheels have negative x, which is positive in three (mirrored); "outward" widens the track
    g.position.set((left ? 1 : -1) * (front ? off.dxf : off.dxr), off.dy, front ? off.dzf : off.dzr);
  }
  const F = S && S.frame;
  if (F) {
    const a = convertArgs(); $('#args').textContent = Object.entries(a).map(([k, v]) => `--${k.replace(/_/g, '-')} ${v.toFixed(3)}`).join('\n');
  }
}
function convertArgs() {
  const F = S.frame;
  return {front_axle_x: F.front_axle_x + off.dzf, rear_axle_x: F.rear_axle_x + off.dzr, track_front: F.track_front + 2 * off.dxf,
          track_rear: F.track_rear + 2 * off.dxr, ride_height: F.ride_height - off.dy};
}

// ---------- camera ----------
function fit(dir) {
  const box = new THREE.Box3().setFromObject(root), c = box.getCenter(new THREE.Vector3()), s = box.getSize(new THREE.Vector3());
  const r = Math.max(s.x, s.y, s.z) * 1.25; controls.target.copy(c);
  const d = {left: [1, 0.15, 0], side: [1, 0.15, 0], right: [-1, 0.15, 0], front: [0, 0.2, 1], rear: [0, 0.2, -1], top: [0, 1, 0.001], bottom: [0, -1, 0.001], q: [0.9, 0.5, 0.9]}[dir];
  camera.position.set(c.x + d[0] * r * 1.6, c.y + d[1] * r * 1.6, c.z + d[2] * r * 1.6); camera.updateProjectionMatrix(); controls.update(); render();
}
function resize() { const w = view.clientWidth, h = view.clientHeight; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); render(); }
function render() { renderer.render(scene, camera); }
controls.addEventListener('change', render); addEventListener('resize', resize);
document.querySelectorAll('[data-cam]').forEach(b => b.onclick = () => fit(b.dataset.cam));
['oTex', 'oWire', 'oXray', 'oDum', 'oHide'].forEach(i => $('#' + i).onchange = applyView);
$('#reset').onclick = () => { off = {}; sliders(); applyOffsets(); render(); };
$('#apply').onclick = async () => {
  if (!S.frame) return; $('#msg').textContent = 'Пересборка…';
  const r = await (await fetch('/api/reconvert', {method: 'POST', body: JSON.stringify(convertArgs())})).json();
  $('#msg').textContent = r.ok ? 'Готово, машина пересобрана.' : 'Ошибка:\n' + r.log;
  await refreshCars(); if (r.ok) { await load(); }
};

const ST = {auto_ok: 'авто-ок', review: 'проверить', error: 'ошибка', approved: 'принята', exported: 'экспортирована', rejected: 'отклонена', new: 'новая'};
const SPECF = [['class', 'класс', ['Beginner', 'Amateur', 'Professional', 'Bonus']], ['drive', 'привод', ['FWD', 'RWD', 'AWD']], ['hp', 'л.с.'], ['torque_nm', 'момент Н·м'], ['mass_kg', 'масса кг'], ['vmax_kmh', 'макс. км/ч'], ['gears', 'передачи'], ['price', 'цена']];
let CARS = {cur: null, cars: [], batch: false};
const post = (u, b) => fetch(u, {method: 'POST', body: JSON.stringify(b || {})}).then(r => r.json());
async function refreshCars() {
  CARS = await (await fetch('/api/cars')).json(); if (!CARS.batch) return;
  $('#carbox').style.display = ''; $('#decide').style.display = '';
  $('#cnt').textContent = `(${CARS.cars.filter(c => c.status === 'approved').length} принято из ${CARS.cars.length})`;
  $('#cars').innerHTML = CARS.cars.map(c => `<div class="car ${c.id === CARS.cur ? 'cur' : ''}" data-id="${c.id}"><span class="badge b-${c.status}">${ST[c.status] || c.status}</span>${c.name || c.id}<div class="note">уверенность ${Math.round((c.confidence || 0) * 100)}%</div></div>`).join('');
  document.querySelectorAll('.car').forEach(e => e.onclick = async () => { await post('/api/select', {id: e.dataset.id}); await refreshCars(); await load(); });
  const c = CARS.cars.find(c => c.id === CARS.cur); if (!c) return;
  $('#cinfo').innerHTML = `<b>${c.name || c.id}</b> — уверенность ${Math.round((c.confidence || 0) * 100)}%<br>` + (c.reasons || []).map(r => '• ' + r).join('<br>') + (c.slot ? `<br>слот: ${c.slot}` : '');
  $('#spec').innerHTML = `<label>название<input data-k="name" value="${c.name || c.id}"></label>` + SPECF.map(([k, l, opts]) => `<label>${l}${opts ? `<select data-k="${k}">${opts.map(o => `<option ${c.spec[k] === o ? 'selected' : ''}>${o}</option>`).join('')}</select>` : `<input data-k="${k}" value="${c.spec[k] ?? ''}">`}</label>`).join('');
  document.querySelectorAll('#spec [data-k]').forEach(e => e.onchange = async () => {
    const k = e.dataset.k, v = e.value; if (k === 'name') await post('/api/set', {id: c.id, name: v});
    else await post('/api/set', {id: c.id, spec: {[k]: isNaN(v) || v === '' ? v : Number(v)}}); await refreshCars();
  });
}
const setStatus = async s => { await post('/api/set', {id: CARS.cur, status: s}); await refreshCars(); };
$('#ok').onclick = () => setStatus('approved'); $('#rev').onclick = () => setStatus('review'); $('#rej').onclick = () => setStatus('rejected');
$('#scan').onclick = async () => {
  const p = prompt('Папка с машинами NFS (на компьютере, где запущена студия):'); if (!p) return;
  $('#bmsg').textContent = 'Конвертация…'; const r = await post('/api/scan', {in: p}); $('#bmsg').textContent = r.ok ? 'Готово.' : r.log; await refreshCars();
};
$('#export').onclick = async () => {
  const n = CARS.cars.filter(c => c.status === 'approved').length; if (!n) { $('#bmsg').textContent = 'Нет принятых машин.'; return; }
  const db = prompt('Путь к flatout2.db (оригинал):', ''); if (!db) return;
  $('#bmsg').textContent = 'Экспорт…'; const r = await post('/api/export', {db}); $('#bmsg').textContent = (r.ok ? 'Готово:\n' : 'Ошибка:\n') + r.log; await refreshCars();
};
async function load() {
  S = await (await fetch('/api/scene')).json(); off = {}; CR = null; edited.clear(); build(); if (dmgMode) await dmgLoad();
  const F = S.frame; $('#hud').textContent = `моделей: ${S.models.length}` + (F ? `\nколёсная база: ${(F.front_axle_x - F.rear_axle_x).toFixed(3)} м\nколея: ${F.track_front.toFixed(3)} / ${F.track_rear.toFixed(3)} м\nрадиус шины: ${F.wheel_radius.toFixed(3)} м` : '');
  resize(); fit('q');
}
refreshCars().then(load); resize();

// ---------- damage brush ----------
let CR = null, dmgMode = false, painting = false, cur = null;
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
async function dmgLoad() {
  CR = await (await fetch('/api/crash')).json();
  const cnt = {}; for (const m of meshes) { const n = m.userData.model; if (!CR[n]) continue; const i = cnt[n] = (cnt[n] ?? -1) + 1, e = CR[n][i]; if (!e) continue;
    const mir = s => { const p = f32(s); for (let k = 0; k < p.length; k += 3) p[k] = -p[k]; return p; };
    m.userData.orig = mir(e.orig); m.userData.crash = mir(e.crash); m.userData.sidx = i; }
  showDmg();
}
function showDmg() {
  const v = document.querySelector('input[name=dv]:checked').value;
  for (const m of meshes) { if (!m.userData.crash) continue; const a = m.geometry.attributes.position; a.array.set(v === 'crash' ? m.userData.crash : m.userData.orig); a.needsUpdate = true; m.geometry.computeVertexNormals(); m.geometry.computeBoundingSphere(); }
  render();
}
function paint(ev, out) {
  const r = renderer.domElement.getBoundingClientRect(); mouse.set((ev.clientX - r.left) / r.width * 2 - 1, -(ev.clientY - r.top) / r.height * 2 + 1);
  ray.setFromCamera(mouse, camera); const hit = ray.intersectObjects(meshes.filter(m => m.userData.crash && m.visible && m.parent.visible), false)[0]; if (!hit) return false;
  const R = parseFloat($('#bR').value), K = parseFloat($('#bS').value) * (out ? -1 : 1), P = hit.point;
  const m = hit.object; cur = m.userData.model; const a = m.geometry.attributes.position, n = m.geometry.attributes.normal, c = m.userData.crash;
  for (let i = 0; i < a.count; i++) {
    const dx = a.getX(i) - P.x, dy = a.getY(i) - P.y, dz = a.getZ(i) - P.z, d2 = dx * dx + dy * dy + dz * dz; if (d2 > R * R) continue;
    const w = Math.pow(1 - Math.sqrt(d2) / R, 2) * K;
    for (let k = 0; k < 3; k++) { const nv = n.array[i * 3 + k]; a.array[i * 3 + k] -= nv * w; }
    c.set(a.array.subarray(i * 3, i * 3 + 3), i * 3);
  }
  a.needsUpdate = true; m.geometry.computeVertexNormals(); render(); return true;
}
const cv = renderer.domElement;
cv.addEventListener('pointerdown', e => { if (!dmgMode || e.button !== 0) return; if (document.querySelector('input[name=dv]:checked').value !== 'crash') return; if (paint(e, e.shiftKey)) { painting = true; controls.enabled = false; cv.setPointerCapture(e.pointerId); } });
cv.addEventListener('pointermove', e => { if (painting) paint(e, e.shiftKey); });
cv.addEventListener('pointerup', () => { painting = false; controls.enabled = true; });
$('#dmg').onchange = async e => { dmgMode = e.target.checked; if (dmgMode && !CR) await dmgLoad(); };
document.querySelectorAll('input[name=dv]').forEach(e => e.onchange = async () => { if (!CR) await dmgLoad(); showDmg(); });
$('#bR').oninput = e => $('#vR').textContent = (+e.target.value).toFixed(2) + ' м'; $('#bS').oninput = e => $('#vS').textContent = (+e.target.value).toFixed(3) + ' м';
const b64f = f => { const u = new Uint8Array(f.buffer); let s = ''; for (let i = 0; i < u.length; i += 30000) s += String.fromCharCode.apply(null, u.subarray(i, i + 30000)); return btoa(s); };
$('#dsave').onclick = async () => {
  if (!CR) return; const out = {};
  for (const m of meshes) { if (!m.userData.crash) continue; const n = m.userData.model; out[n] = out[n] || []; const p = new Float32Array(m.userData.crash); for (let k = 0; k < p.length; k += 3) p[k] = -p[k]; out[n][m.userData.sidx] = b64f(p); }
  const r = await post('/api/crash', out); $('#msg').textContent = r.ok ? 'Повреждения записаны в crash.dat.' : 'Ошибка записи';
};
$('#dreset').onclick = () => { if (!cur) return; for (const m of meshes) if (m.userData.model === cur && m.userData.crash) { m.userData.crash.set(m.userData.orig); } showDmg(); };

// ---------- dummies + driver mannequin ----------
const mirrorName = n => n.replace(/_(l|r)(?=$|_)/, (m, c) => '_' + (c === 'l' ? 'r' : 'l')).replace(/_(f|r)(l|r)$/, (m, a, c) => '_' + a + (c === 'l' ? 'r' : 'l'));
function buildDriver() {
  drvGrp = new THREE.Group(); drvGrp.name = '@driver'; const M = new THREE.MeshStandardMaterial({color: 0xff9a2e, transparent: true, opacity: 0.75, depthTest: false});
  const add = (g, x, y, z, rx = 0) => { const m = new THREE.Mesh(g, M); m.position.set(x, y, z); m.rotation.x = rx; m.renderOrder = 11; drvGrp.add(m); return m; };
  add(new THREE.SphereGeometry(0.09, 12, 12), 0, 0, 0);                                    // hip point = DriverLoc
  add(new THREE.CylinderGeometry(0.11, 0.13, 0.5, 12), 0, 0.27, -0.05, -0.17);             // torso
  add(new THREE.SphereGeometry(0.11, 12, 12), 0, 0.64, -0.1);                              // head
  add(new THREE.CylinderGeometry(0.07, 0.06, 0.45, 10), 0.1, 0.02, 0.24, Math.PI / 2 + 0.1); add(new THREE.CylinderGeometry(0.07, 0.06, 0.45, 10), -0.1, 0.02, 0.24, Math.PI / 2 + 0.1);   // thighs
  add(new THREE.CylinderGeometry(0.05, 0.04, 0.45, 10), 0.1, -0.2, 0.46); add(new THREE.CylinderGeometry(0.05, 0.04, 0.45, 10), -0.1, -0.2, 0.46);                                        // shins
  add(new THREE.CylinderGeometry(0.04, 0.035, 0.45, 8), 0.2, 0.38, 0.2, Math.PI / 2 - 0.5); add(new THREE.CylinderGeometry(0.04, 0.035, 0.45, 8), -0.2, 0.38, 0.2, Math.PI / 2 - 0.5);       // arms
  root.add(drvGrp); placeDriver(); drvGrp.visible = $('#oDrv').checked;
}
function placeDriver() { const d = S.driver || [-0.34, 0.28, -0.2]; drvGrp.position.set(-d[0], d[1], d[2]); }
const getPos = n => n === '@driver' ? S.driver : S.objects[n];
function buildDummyList() {
  const L = $('#dsel'); L.innerHTML = ''; const names = ['@driver', ...Object.keys(S.objects).sort()];
  for (const n of names) { const o = document.createElement('option'); o.value = n; o.textContent = n === '@driver' ? '★ водитель (DriverLoc)' : n; L.appendChild(o); }
  L.onchange = () => select(L.value); select(SEL && getPos(SEL) ? SEL : '@driver');
}
function select(n) {
  SEL = n; $('#dsel').value = n; const p = getPos(n); if (!p) return;
  $('#dxyz').innerHTML = ['X', 'Y', 'Z'].map((ax, i) => `<div class="sl"><div class="t"><span>${ax}</span><input type="number" step="0.005" id="n${i}" value="${p[i].toFixed(3)}" style="width:80px;background:#14171c;color:#e6e9ee;border:1px solid #2c323c"></div><input type="range" id="r${i}" min="${(p[i] - 0.6).toFixed(3)}" max="${(p[i] + 0.6).toFixed(3)}" step="0.001" value="${p[i]}"></div>`).join('');
  for (let i = 0; i < 3; i++) { $('#n' + i).oninput = e => moveSel(i, parseFloat(e.target.value), true); $('#r' + i).oninput = e => moveSel(i, parseFloat(e.target.value), false); }
  dummies.children.forEach(s => { s.material = s.name === n ? selMat : sm0; s.scale.setScalar(s.name === n ? 1.7 : 1); }); render();
}
const sm0 = new THREE.MeshBasicMaterial({color: 0xffd23f, depthTest: false}), selMat = new THREE.MeshBasicMaterial({color: 0xff3b3b, depthTest: false});
function applyPos(n) {
  const p = getPos(n); if (n === '@driver') { placeDriver(); return; }
  const s = dummies.getObjectByName(n); if (s) s.position.set(-p[0], p[1], p[2]);
  const m = /^placeholder_tire_(fl|fr|rl|rr)$/.exec(n); if (m) for (const sub of tireSubs[m[1]] || []) sub.position.set(-p[0], p[1], p[2]);
  edited.add(n);
}
function moveSel(i, v, fromNum) {
  if (isNaN(v)) return; const p = getPos(SEL); p[i] = v; applyPos(SEL);
  if ($('#oSym').checked && SEL !== '@driver') { const mn = mirrorName(SEL), q = S.objects[mn]; if (q && mn !== SEL) { q[0] = -p[0]; q[1] = p[1]; q[2] = p[2]; applyPos(mn); } }
  if (fromNum) $('#r' + i).value = v; else $('#n' + i).value = v.toFixed(3);
  render();
}
$('#oDrv').onchange = e => { if (drvGrp) { drvGrp.visible = e.target.checked; render(); } };
$('#dsave2').onclick = async () => {
  if (!edited.size) { $('#msg').textContent = 'Дамми не менялись.'; return; } const out = {}; for (const n of edited) out[n] = S.objects[n];
  const r = await post('/api/objects', out); $('#msg').textContent = r.ok ? `Дамми записаны в body.bgm: ${edited.size} шт.` : 'Ошибка записи'; if (r.ok) edited.clear();
};
$('#dsaved').onclick = async () => { const r = await post('/api/driver', {loc: S.driver}); $('#msg').textContent = r.ok ? 'Посадка водителя сохранена в профиль машины, при экспорте уйдёт в DriverLoc.' : 'Ошибка'; };
renderer.domElement.addEventListener('pointerdown', e => {
  if (e.button !== 0 || dmgMode || !dummies.visible) return;
  const r = renderer.domElement.getBoundingClientRect(); mouse.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1);
  ray.setFromCamera(mouse, camera); const h = ray.intersectObjects(dummies.children, false)[0]; if (h) select(h.object.name);
});
