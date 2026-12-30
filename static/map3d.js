/* Vue 3D : appareils déplaçables au sol et câbles de couleur, sauvegardés par /api/layout. */
(() => {
const T = window.THREE, box = $('map3d'), EXT = 'ext:fibre';
let plan = {pos: {}, cables: []}, ready = false, renderer, scene, camera, world, loaded = false;
let dragKey = null, orbit = null, from = null, linking = false;
const cam = {a: 0.6, e: 0.85, d: 22, x: 0, z: 0};
const meshes = new Map(), ray = window.THREE && new T.Raycaster();
const floor = window.THREE && new T.Plane(new T.Vector3(0, 1, 0), 0);
const COLORS = {'Routeur': 0x7aa2f7, 'Ordinateur': 0xc0c4cc, 'Téléphone': 0x4ade80, 'Caméra': 0xf87171,
  'Imprimante': 0xa78bfa, 'TV / Média': 0x444a55, 'NAS / Serveur': 0x2dd4bf, 'Objet connecté': 0xf5a524, 'Inconnu': 0x6b7280};
const SIZES = {'Routeur': [1.4, .35, .9], 'Ordinateur': [1.1, .8, .25], 'Téléphone': [.4, .8, .12], 'TV / Média': [1.8, 1.1, .15],
  'NAS / Serveur': [.8, 1.1, .9], 'Imprimante': [1.1, .7, .8]};

const devices = () => [{key: EXT, name: 'Arrivée fibre', kind: 'ext', online: true},
  ...data.devices.filter(d => d.online || plan.pos[d.key] || plan.cables.some(c => c.a === d.key || c.b === d.key))];

async function save() {
  try { await post('/api/layout', plan); } catch (e) { flash('Plan non enregistré'); }
}

function position(key, i, gateway) {
  if (!plan.pos[key]) {
    if (key === EXT) return [-9, 0];
    if (gateway) return [-4, 0];
    const a = i * 2.4, r = 2 + Math.sqrt(i) * 1.3;   // spirale : pas de chevauchement
    return [Math.cos(a) * r, Math.sin(a) * r];
  }
  return plan.pos[key];
}

function label(text) {
  const c = document.createElement('canvas'); c.width = 256; c.height = 48;
  const g = c.getContext('2d');
  g.font = '24px system-ui'; g.textAlign = 'center'; g.fillStyle = '#e7e8ea';
  g.fillText(text.length > 20 ? text.slice(0, 19) + '…' : text, 128, 32);
  const s = new T.Sprite(new T.SpriteMaterial({map: new T.CanvasTexture(c), depthTest: false}));
  s.scale.set(3, .56, 1);
  return s;
}

function clear() {
  world.traverse(o => { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); });
  world.clear(); meshes.clear();
}

function cable(c) {
  const a = meshes.get(c.a), b = meshes.get(c.b);
  if (!a || !b) return null;
  const p = a.position, q = b.position, y = .08;   // le câble descend puis court au sol
  const path = new T.CatmullRomCurve3([p.clone(), new T.Vector3(p.x, y, p.z),
    new T.Vector3((p.x + q.x) / 2, y, (p.z + q.z) / 2), new T.Vector3(q.x, y, q.z), q.clone()], false, 'catmullrom', .1);
  return new T.Mesh(new T.TubeGeometry(path, 64, .07, 8), new T.MeshBasicMaterial({color: c.color}));
}

function build() {
  if (!ready || box.hidden) return;
  clear();
  devices().forEach((d, i) => {
    const s = d.kind === 'ext' ? [.7, 1.4, .7] : SIZES[d.kind] || [.7, .7, .7];
    const m = new T.Mesh(new T.BoxGeometry(...s), new T.MeshLambertMaterial({
      color: d.kind === 'ext' ? 0xfacc15 : COLORS[d.kind], transparent: !d.online, opacity: d.online ? 1 : .35}));
    const [x, z] = position(d.key, i, d.is_gateway);
    m.position.set(x, s[1] / 2, z);
    m.userData.key = d.key;
    if (d.key === selected || d.key === from) m.material.emissive.set(0x555555);
    const l = label(d.name); l.position.y = s[1] / 2 + .45; m.add(l);
    world.add(m); meshes.set(d.key, m);
  });
  plan.cables.forEach(c => { const m = cable(c); if (m) world.add(m); });
  listCables();
  render();
}

function listCables() {
  const name = k => devices().find(d => d.key === k)?.name || 'Appareil oublié';
  const ul = $('cableList'); ul.innerHTML = '';
  plan.cables.forEach((c, i) => {
    const li = document.createElement('li');
    li.innerHTML = `<i></i><span>${esc(name(c.a))} ↔ ${esc(name(c.b))}</span><button type="button" class="linkbtn">Retirer</button>`;
    li.querySelector('i').style.background = c.color;
    li.querySelector('button').onclick = () => { plan.cables.splice(i, 1); save(); build(); };
    ul.appendChild(li);
  });
}

function render() {
  const h = Math.cos(cam.e) * cam.d;
  camera.position.set(cam.x + Math.sin(cam.a) * h, Math.sin(cam.e) * cam.d, cam.z + Math.cos(cam.a) * h);
  camera.lookAt(cam.x, 0, cam.z);
  renderer.render(scene, camera);
}

function resize() {
  if (!ready || box.hidden) return;
  const el = renderer.domElement.parentElement;
  renderer.setSize(el.clientWidth, el.clientHeight);
  camera.aspect = el.clientWidth / el.clientHeight;
  camera.updateProjectionMatrix();
  render();
}

function aim(e) {
  const r = renderer.domElement.getBoundingClientRect();
  ray.setFromCamera({x: (e.clientX - r.left) / r.width * 2 - 1, y: -(e.clientY - r.top) / r.height * 2 + 1}, camera);
}

function init() {
  renderer = new T.WebGLRenderer({antialias: true, alpha: true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  $('view3d').appendChild(renderer.domElement);
  scene = new T.Scene(); world = new T.Group();
  camera = new T.PerspectiveCamera(45, 1, .1, 200);
  const sun = new T.DirectionalLight(0xffffff, .7); sun.position.set(5, 10, 7);
  scene.add(new T.AmbientLight(0xffffff, .55), sun, new T.GridHelper(40, 40, 0x3a3d44, 0x26282d), world);
  const cv = renderer.domElement;

  cv.onpointerdown = e => {
    cv.setPointerCapture(e.pointerId);
    aim(e);
    const hit = ray.intersectObjects([...meshes.values()], false)[0];
    if (!hit) { orbit = {x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey}; return; }
    const key = hit.object.userData.key;
    if (linking) {
      if (!from) from = key;
      else if (from !== key) {
        plan.cables.push({a: from, b: key, color: $('cableColor').value});
        from = null; save();
      }
      $('cableHelp').textContent = from ? 'Clique sur le second appareil.' : 'Clique sur le premier appareil.';
      build(); return;
    }
    dragKey = key;
    if (key !== EXT) { select(key); }
  };
  cv.onpointermove = e => {
    if (dragKey) {
      aim(e);
      const p = ray.ray.intersectPlane(floor, new T.Vector3());
      if (!p) return;
      const clamp = v => Math.max(-20, Math.min(20, Math.round(v * 2) / 2));
      plan.pos[dragKey] = [clamp(p.x), clamp(p.z)];
      build();
    } else if (orbit) {
      const dx = e.clientX - orbit.x, dy = e.clientY - orbit.y;
      orbit.x = e.clientX; orbit.y = e.clientY;
      if (orbit.pan) {
        const k = cam.d / 600;
        cam.x -= (Math.cos(cam.a) * dx + Math.sin(cam.a) * dy) * k;
        cam.z -= (-Math.sin(cam.a) * dx + Math.cos(cam.a) * dy) * k;
      } else {
        cam.a -= dx * .008;
        cam.e = Math.max(.15, Math.min(1.5, cam.e + dy * .008));
      }
      render();
    }
  };
  cv.onpointerup = cv.onpointercancel = () => { if (dragKey && plan.pos[dragKey]) save(); dragKey = orbit = null; };
  cv.onwheel = e => { e.preventDefault(); cam.d = Math.max(6, Math.min(60, cam.d * (e.deltaY < 0 ? .9 : 1.1))); render(); };
  cv.oncontextmenu = e => e.preventDefault();
  new ResizeObserver(resize).observe($('view3d'));
  ready = true;
}

$('linkMode').onclick = () => {
  linking = !linking; from = null;
  $('linkMode').setAttribute('aria-pressed', linking);
  $('linkMode').textContent = linking ? 'Terminer le câblage' : 'Poser un câble';
  $('cableHelp').textContent = linking ? 'Clique sur le premier appareil.' : '';
  build();
};

$('toggle3d').onclick = async () => {
  const on = box.hidden;
  if (on && !T) return flash('three.js introuvable');
  try {
    if (on && !loaded) {
      const r = await fetch('/api/layout');
      if (!r.ok) throw new Error();
      plan = await r.json(); loaded = true;
    }
    if (on && !ready) init();
  } catch (e) { return flash('Vue 3D indisponible'); }
  box.hidden = !on; $('map').hidden = on;
  $('toggle3d').textContent = on ? 'Vue 2D' : 'Vue 3D';
  resize(); build();
};

// ne pas reconstruire pendant un glisser (actualisation automatique)
window.map3dUpdate = () => { if (!dragKey) build(); };
})();
