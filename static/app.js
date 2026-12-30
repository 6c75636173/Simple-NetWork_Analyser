const $ = id => document.getElementById(id);
const nodesEl = $('nodes'), edgesEl = $('edges'), listEl = $('deviceList'), detailsEl = $('details');
const mapEl = $('map'), stageEl = $('stage');
const statusEl = $('status'), scanBtn = $('scan'), autoEl = $('auto');

const ICONS = {
  'Routeur': '<rect x="2" y="14" width="20" height="8" rx="2"/><path d="M6 18h.01M10 18h.01M15 10v4M17.84 7.17a4 4 0 0 0-5.66 0M20.66 4.34a8 8 0 0 0-11.31 0"/>',
  'Ordinateur': '<path d="M20 16V7a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v9m16 0H4m16 0 1.28 2.55a1 1 0 0 1-.9 1.45H3.62a1 1 0 0 1-.9-1.45L4 16"/>',
  'Téléphone': '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M12 18h.01"/>',
  'Caméra': '<path d="m22 8-6 4 6 4V8Z"/><rect x="2" y="6" width="14" height="12" rx="2"/>',
  'Imprimante': '<path d="M6 9V2h12v7"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>',
  'TV / Média': '<rect x="2" y="7" width="20" height="15" rx="2"/><path d="m17 2-5 5-5-5"/>',
  'NAS / Serveur': '<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
  'Objet connecté': '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
  'Inconnu': '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3M12 17h.01"/>',
};
const icon = (kind, cls = '') =>
  `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[kind] || ICONS['Inconnu']}</svg>`;

const NAME_SOURCES = {dns: 'DNS (ta box)', mdns: 'mDNS', netbios: 'NetBIOS', ssdp: 'UPnP', local: 'cet ordinateur'};

let data = {devices: [], kinds: [], gateway: null};
let selected = null, scanning = false, autoTimer = null;
const filter = {q: '', kind: '', risk: false};
const view = {s: 1, tx: 0, ty: 0};

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
async function post(url, body) {
  const r = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}
const ipNum = ip => String(ip || '0.0.0.0').split('.').reduce((a, x) => a * 256 + (+x || 0), 0);
function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return isNaN(d) ? '—' : d.toLocaleString('fr-FR', {dateStyle: 'short', timeStyle: 'short'});
}
function ago(iso) {
  if (!iso) return 'hors ligne';
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (isNaN(s)) return 'hors ligne';
  if (s < 3600) return `vu il y a ${Math.max(1, Math.round(s / 60))} min`;
  if (s < 86400) return `vu il y a ${Math.round(s / 3600)} h`;
  return `vu il y a ${Math.round(s / 86400)} j`;
}

/* ---------- Recherche et filtres ---------- */
const filtering = () => !!(filter.kind || filter.q.trim() || filter.risk);
function matches(d) {
  if (filter.risk && !(d.risk_count > 0)) return false;
  if (filter.kind && d.kind !== filter.kind) return false;
  const q = filter.q.trim().toLowerCase();
  if (!q) return true;
  return [d.name, d.ip, d.mac, d.vendor, d.model, d.kind].some(x => String(x || '').toLowerCase().includes(q));
}
function renderFilters() {
  const counts = new Map();
  data.devices.forEach(d => counts.set(d.kind, (counts.get(d.kind) || 0) + 1));
  $('filters').innerHTML = '';
  const atRisk = data.devices.filter(d => d.online && d.risk_count > 0).length;
  if (atRisk) {
    const rb = document.createElement('button');
    rb.type = 'button';
    rb.className = 'chip fchip risk' + (filter.risk ? ' on' : '');
    rb.textContent = `À vérifier ${atRisk}`;
    rb.onclick = () => { filter.risk = !filter.risk; draw(false); };
    $('filters').appendChild(rb);
  }
  data.kinds.filter(k => counts.has(k)).forEach(k => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'chip fchip' + (filter.kind === k ? ' on' : '');
    b.innerHTML = `${icon(k)}${esc(k)} ${counts.get(k)}`;
    b.onclick = () => { filter.kind = filter.kind === k ? '' : k; draw(false); };
    $('filters').appendChild(b);
  });
}
$('q').oninput = e => { filter.q = e.target.value; draw(false); };

/* ---------- Disposition de la carte ---------- */
function computeLayout(list) {
  const keys = new Set(list.map(d => d.key));
  const kids = new Map(), top = [];
  list.forEach(d => {
    if (d.parent && keys.has(d.parent)) {
      if (!kids.has(d.parent)) kids.set(d.parent, []);
      kids.get(d.parent).push(d);
    } else top.push(d);
  });
  // appareils du même type côte à côte
  const order = k => { const i = data.kinds.indexOf(k); return i < 0 ? 99 : i; };
  top.sort((a, b) => order(a.kind) - order(b.kind) || ipNum(a.ip) - ipNum(b.ip));

  const r1 = kids.size ? {x: 26, y: 24} : {x: 37, y: 33};
  const r2 = {x: 41, y: 38};
  const pos = new Map();
  const place = (d, angle, sector, level, scale) => {
    const r = level === 0 ? r1 : r2;
    pos.set(d.key, {x: 50 + r.x * scale * Math.cos(angle), y: 50 + r.y * scale * Math.sin(angle)});
    const c = kids.get(d.key) || [];
    if (!c.length) return;
    const step = Math.min(0.5, sector * 0.9 / c.length);
    c.forEach((k, j) => place(k, angle + (j - (c.length - 1) / 2) * step, step, 1, 1));
  };
  const crowded = top.length > 14;   // deux anneaux en alternance pour éviter les chevauchements
  top.forEach((d, i) => place(d, -Math.PI / 2 + 2 * Math.PI * i / top.length, 2 * Math.PI / top.length, 0,
                              crowded && i % 2 && !kids.has(d.key) ? 0.72 : 1));
  return pos;
}

/* ---------- Zoom et déplacement ---------- */
function applyView() {
  stageEl.style.transform = `translate(${view.tx}px,${view.ty}px) scale(${view.s})`;
  mapEl.classList.toggle('zoomed', view.s > 1.35);
}
function zoomAt(px, py, factor) {
  const ns = Math.min(3.5, Math.max(0.6, view.s * factor));
  view.tx = px - (px - view.tx) * (ns / view.s);
  view.ty = py - (py - view.ty) * (ns / view.s);
  view.s = ns;
  applyView();
}
const mapPoint = e => { const r = mapEl.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
mapEl.addEventListener('wheel', e => {
  e.preventDefault();
  const [px, py] = mapPoint(e);
  zoomAt(px, py, e.deltaY < 0 ? 1.15 : 1 / 1.15);
}, {passive: false});
$('zin').onclick = () => zoomAt(mapEl.clientWidth / 2, mapEl.clientHeight / 2, 1.3);
$('zout').onclick = () => zoomAt(mapEl.clientWidth / 2, mapEl.clientHeight / 2, 1 / 1.3);
$('zreset').onclick = () => { view.s = 1; view.tx = 0; view.ty = 0; applyView(); };
let drag = null;
mapEl.addEventListener('pointerdown', e => {
  if (e.target.closest('.node, .zoomctl')) return;
  drag = {x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty};
  mapEl.classList.add('panning');
  if (mapEl.setPointerCapture) try { mapEl.setPointerCapture(e.pointerId); } catch (_) {}
});
mapEl.addEventListener('pointermove', e => {
  if (!drag) return;
  view.tx = drag.tx + e.clientX - drag.x;
  view.ty = drag.ty + e.clientY - drag.y;
  applyView();
});
const endDrag = () => { drag = null; mapEl.classList.remove('panning'); };
mapEl.addEventListener('pointerup', endDrag);
mapEl.addEventListener('pointercancel', endDrag);

/* ---------- Affichage ---------- */
function draw(forceDetails = false) {
  const devices = data.devices;
  const online = devices.filter(d => d.online);
  const offline = devices.filter(d => !d.online);
  const root = online.find(d => d.is_gateway);
  const others = online.filter(d => !d.is_gateway);
  const fl = filtering();

  nodesEl.innerHTML = ''; edgesEl.innerHTML = ''; listEl.innerHTML = '';
  $('count').textContent = `${online.length} en ligne` + (offline.length ? ` · ${offline.length} hors ligne` : '');
  $('empty').style.display = online.length ? 'none' : 'block';
  mapEl.classList.toggle('dense', online.length > 12);
  renderFilters();
  renderAlerts();

  const rootBtn = document.createElement(root ? 'button' : 'div');
  rootBtn.className = 'node root' + (root && root.key === selected ? ' selected' : '') + (root && fl && !matches(root) ? ' dim' : '');
  rootBtn.style.left = '50%'; rootBtn.style.top = '50%';
  rootBtn.innerHTML = icon('Routeur') + `<span class="label">${esc(root ? root.name : 'Routeur')}</span>`;
  if (root) { rootBtn.type = 'button'; rootBtn.title = `${root.name} · ${root.ip}`; rootBtn.onclick = () => select(root.key); }
  nodesEl.appendChild(rootBtn);

  const pos = computeLayout(others);
  others.forEach(d => {
    const p = pos.get(d.key);
    const from = d.parent && pos.get(d.parent) ? pos.get(d.parent) : {x: 50, y: 50};
    const dim = fl && !matches(d);
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('x1', from.x + '%'); line.setAttribute('y1', from.y + '%');
    line.setAttribute('x2', p.x + '%'); line.setAttribute('y2', p.y + '%');
    line.setAttribute('class', 'edge' + (d.key === selected ? ' on' : '') + (dim ? ' dim' : ''));
    edgesEl.appendChild(line);

    const node = document.createElement('button');
    node.type = 'button';
    node.className = 'node' + (d.key === selected ? ' selected' : '') + (d.is_local ? ' local' : '') + (d.new ? ' new' : '') + (d.online && d.risk_count > 0 ? ' risk' : '') + (dim ? ' dim' : '');
    node.style.left = p.x + '%'; node.style.top = p.y + '%';
    node.title = `${d.name} · ${d.ip}`;
    node.innerHTML = icon(d.kind) + `<span class="label">${esc(d.name)}</span>`;
    node.onclick = () => select(d.key);
    nodesEl.appendChild(node);
  });

  const shown = devices.filter(matches);
  shown.forEach(d => {
    const row = document.createElement('button');
    row.type = 'button';
    row.className = 'row' + (d.key === selected ? ' active' : '') + (d.online ? '' : ' off');
    const label = d.is_local ? d.name + ' (cet ordinateur)' : d.name;
    row.innerHTML = `<span class="name"><span class="dot"></span>${icon(d.kind, 'ico')}<span class="t">${esc(label)}</span>${d.new ? '<span class="badge">Nouveau</span>' : ''}${d.online && d.risk_count > 0 ? '<span class="badge risk">À vérifier</span>' : ''}</span>` +
                    `<span class="meta">${d.online ? esc(d.ip) : esc(ago(d.last_seen))}</span>`;
    row.onclick = () => select(d.key);
    listEl.appendChild(row);
  });
  if (devices.length && !shown.length) listEl.innerHTML = '<p class="nomatch">Aucun appareil ne correspond.</p>';

  const fresh = online.filter(d => d.new);
  $('alert').hidden = !fresh.length;
  if (fresh.length) {
    $('alertText').textContent = (fresh.length === 1 ? 'Nouvel appareil détecté : ' : `${fresh.length} nouveaux appareils détectés : `) +
      fresh.slice(0, 4).map(d => d.name).join(', ') + (fresh.length > 4 ? '…' : '');
  }

  const a = document.activeElement;
  const editing = !forceDetails && detailsEl.contains(a) && ['INPUT', 'SELECT'].includes(a.tagName);
  if (!editing) renderDetails();
  window.map3dUpdate?.();
}

function spark(values) {
  const v = values.filter(x => typeof x === 'number');
  if (v.length < 2) return '';
  const w = 220, h = 36, max = Math.max(...v, 1);
  const pts = v.map((x, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(h - 3 - (x / max) * (h - 6)).toFixed(1)}`).join(' ');
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-label="Historique de latence"><polyline points="${pts}"/></svg>` +
         `<span class="muted">min ${Math.min(...v)} ms · max ${Math.max(...v)} ms</span>`;
}

function renderDetails() {
  const d = data.devices.find(x => x.key === selected);
  if (!d) { detailsEl.innerHTML = '<p class="muted">Choisis un appareil pour voir ses détails.</p>'; return; }

  const kindOpts = `<option value="">Automatique (${esc(d.kind_auto)})</option>` +
    data.kinds.map(k => `<option value="${esc(k)}"${d.kind_custom && d.kind === k ? ' selected' : ''}>${esc(k)}</option>`).join('');
  const pc = d.parent_choice || '';
  const parentOpts = `<option value="">Automatique</option><option value="root"${pc === 'root' ? ' selected' : ''}>Directement à la box</option>` +
    data.devices.filter(x => x.online && x.key !== d.key && !x.is_gateway)
      .map(x => `<option value="${esc(x.key)}"${pc === x.key ? ' selected' : ''}>${esc(x.name)} (${esc(x.ip)})</option>`).join('');
  const chips = arr => arr.length ? `<div class="chips">${arr.map(c => `<span class="chip">${esc(c)}</span>`).join('')}</div>` : '<span class="muted">Aucun</span>';
  const latency = d.online ? (d.latency_ms == null ? 'Indisponible' : d.latency_ms + ' ms') : '—';
  const nameNote = d.name_source ? `<span class="note">Nom trouvé via ${esc(NAME_SOURCES[d.name_source] || d.name_source)}</span>` : '';
  const kindNote = d.kind_reason ? `<span class="note">Type : ${esc(d.kind_reason)}</span>` : '';
  const viaNote = d.online && d.seen_via === 'arp' ? '<span class="note">Détecté via ARP : ne répond pas au ping</span>' : '';

  const riskHtml = d.risks && d.risks.length ? `<div class="risks"><h3>À vérifier</h3>${d.risks.map(r =>
    `<div class="risk${r.ignored ? ' ign' : ''}"><div><b>${esc(r.text)}</b><span class="lvl ${esc(r.level)}">${r.level === 'high' ? 'Élevé' : 'Moyen'}</span><p>${esc(r.advice)}</p></div>` +
    `<button type="button" class="linkbtn" data-risk="${esc(r.id)}">${r.ignored ? 'Réactiver' : 'Ignorer'}</button></div>`).join('')}</div>` : '';

  detailsEl.innerHTML = `
    ${riskHtml}
    <div class="field"><label for="f-name">Nom</label>
      <div class="inline"><input type="text" id="f-name" maxlength="60" value="${esc(d.custom_name ? d.name : '')}" placeholder="${esc(d.auto_name || 'Appareil inconnu')}">
      <button class="btn small" id="f-save" type="button">Enregistrer</button></div>${d.custom_name ? '' : nameNote}</div>
    <div class="field"><label for="f-kind">Type</label><select id="f-kind">${kindOpts}</select>${kindNote}</div>
    ${d.is_gateway ? '' : `<div class="field"><label for="f-parent">Connecté via</label><select id="f-parent">${parentOpts}</select></div>`}
    <dl class="grid">
      <dt>Adresse IP</dt><dd>${esc(d.ip)}${viaNote}</dd>
      <dt>Adresse MAC</dt><dd>${esc(d.mac || 'Inconnue')}</dd>
      <dt>Fabricant</dt><dd>${esc(d.vendor || 'Inconnu')}</dd>
      ${d.model ? `<dt>Modèle</dt><dd>${esc(d.model)}</dd>` : ''}
      ${d.web_title ? `<dt>Page web</dt><dd>${esc(d.web_title)}</dd>` : ''}
      <dt>État</dt><dd>${d.online ? 'En ligne' : esc(ago(d.last_seen))}</dd>
      <dt>Latence</dt><dd>${esc(latency)}${d.online ? '<br>' + spark(d.latencies) : ''}</dd>
      <dt>Ports ouverts</dt><dd>${chips(d.ports.map(p => `${p.port} ${p.label}`))}</dd>
      <dt>Services</dt><dd>${chips(d.services)}</dd>
      <dt>Premier vu</dt><dd>${esc(fmtDate(d.first_seen))}</dd>
      <dt>Dernier vu</dt><dd>${esc(fmtDate(d.last_seen))}</dd>
    </dl>
    <div class="btnrow">
      ${d.new ? '<button class="btn small ghost" id="f-known" type="button">Marquer comme connu</button>' : ''}
      ${d.online ? '' : '<button class="btn small ghost" id="f-forget" type="button">Oublier cet appareil</button>'}
    </div>`;

  const key = d.key;
  const save = patch => update(key, patch);
  $('f-save').onclick = () => save({name: $('f-name').value});
  $('f-name').onkeydown = e => { if (e.key === 'Enter') save({name: $('f-name').value}); };
  $('f-kind').onchange = e => save({kind: e.target.value});
  if ($('f-parent')) $('f-parent').onchange = e => save({parent: e.target.value});
  detailsEl.querySelectorAll('[data-risk]').forEach(b => b.onclick = () => {
    const ign = new Set(d.risks.filter(r => r.ignored).map(r => r.id));
    ign.has(b.dataset.risk) ? ign.delete(b.dataset.risk) : ign.add(b.dataset.risk);
    update(key, {ignored_risks: [...ign]});
  });
  if ($('f-known')) $('f-known').onclick = () => act('/api/device/known', {key});
  if ($('f-forget')) $('f-forget').onclick = () => { selected = null; act('/api/device/forget', {key}); };
}

function renderAlerts() {
  const list = data.alerts || [];
  $('netAlerts').hidden = !list.length;
  const el = $('netAlertList');
  el.innerHTML = '';
  list.forEach(a => {
    const row = document.createElement('div');
    row.className = 'alertrow ' + esc(a.level);
    row.innerHTML = `<div><b>${esc(a.title)}</b><span class="muted"> · ${esc(a.ip)} · ${esc(fmtDate(a.time))}</span><p>${esc(a.text)}</p></div>` +
                    '<button type="button" class="btn small ghost">Ignorer</button>';
    row.querySelector('button').onclick = () => act('/api/alert/ack', {id: a.id});
    el.appendChild(row);
  });
}
$('ackAlerts').onclick = () => act('/api/alert/ack', {id: 'all'});

function select(key) { selected = key; draw(true); }

function applyData(d, forceDetails = false) {
  data = d;
  if (!data.devices.some(x => x.key === selected)) {
    const first = data.devices.find(x => x.online);
    selected = first ? first.key : null;
    forceDetails = true;
  }
  if (filter.kind && !data.devices.some(x => x.kind === filter.kind)) filter.kind = '';
  if (filter.risk && !data.devices.some(x => x.online && x.risk_count > 0)) filter.risk = false;
  $('lastscan').textContent = d.scanned_at ? 'Dernier scan : ' + d.scanned_at : 'Aucun scan pour le moment';
  draw(forceDetails);
}

async function update(key, patch) {
  try { applyData(await post('/api/device/update', {key, ...patch}), true); flash('Enregistré'); }
  catch (e) { flash('Enregistrement impossible'); }
}
async function act(url, body) {
  try { applyData(await post(url, body), true); }
  catch (e) { flash('Action impossible'); }
}

let flashTimer = null;
function flash(msg) {
  statusEl.textContent = msg;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { statusEl.textContent = ''; }, 3500);
}

/* ---------- Scan manuel / automatique ---------- */
async function doScan(deep, silent) {
  if (scanning) return;
  scanning = true;
  scanBtn.disabled = true;
  if (!silent) { scanBtn.textContent = 'Scan en cours…'; statusEl.textContent = ''; }
  try {
    applyData(await post('/api/scan', {deep}));
    flash(silent ? 'Actualisé à ' + new Date().toLocaleTimeString('fr-FR') : 'Scan terminé');
  } catch (e) {
    flash('Le scan a échoué, réessaie');
  } finally {
    scanning = false;
    scanBtn.disabled = false;
    scanBtn.textContent = 'Scanner le réseau';
    scheduleAuto();
  }
}
function scheduleAuto() {
  clearTimeout(autoTimer);
  if (autoEl.checked) autoTimer = setTimeout(() => doScan(false, true), 60000);
}
scanBtn.onclick = () => doScan(true, false);
$('ackAll').onclick = () => act('/api/device/known', {key: 'all'});
autoEl.onchange = () => {
  try { localStorage.setItem('netscope-auto', autoEl.checked ? '1' : '0'); } catch (e) {}
  scheduleAuto();
};

async function load() {
  statusEl.textContent = 'Chargement…';
  try {
    const r = await fetch('/api/devices');
    applyData(await r.json());
    statusEl.textContent = '';
  } catch (e) {
    flash('Impossible de charger les appareils');
  }
  try { autoEl.checked = localStorage.getItem('netscope-auto') === '1'; } catch (e) {}
  scheduleAuto();
}
/* ---------- Mise à jour (uniquement sur clic) ---------- */
$('checkUpdate').onclick = async () => {
  const msg = $('updateMsg');
  msg.textContent = ' Recherche…';
  try {
    const r = await fetch('/api/update');
    const u = await r.json();
    if (u.status === 'not_configured') msg.textContent = ' Dépôt GitHub non configuré dans app.py.';
    else if (u.status === 'no_release') msg.textContent = ' Aucune release publiée pour le moment.';
    else if (u.status !== 'ok') msg.textContent = ' Impossible de contacter GitHub.';
    else if (!u.newer) msg.textContent = ` Tu as la dernière version (${u.current}).`;
    else {
      msg.textContent = ` Version ${u.latest} disponible : `;
      if (/^https:\/\/github\.com\//.test(u.url)) {
        const a = document.createElement('a');
        a.href = u.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = 'télécharger';
        a.className = 'linkbtn';
        msg.appendChild(a);
      }
    }
  } catch (e) { msg.textContent = ' Recherche impossible.'; }
};

load();
