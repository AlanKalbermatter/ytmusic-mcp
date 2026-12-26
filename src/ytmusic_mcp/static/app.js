'use strict';

const $ = id => document.getElementById(id);
const PRIVACY = { PRIVATE: 'Privada', UNLISTED: 'Con enlace', PUBLIC: 'Pública' };
const LIKED = 'LM';

let playlists = [];
const opened = new Map(); // playlist details already fetched
let view = null;          // 'search' or a playlist id
let current = null;       // details of the open playlist
let toastTimer;

/* ---------- Building blocks ---------- */

/* Everything from YouTube goes in as text, never as HTML. */
function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value == null) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter(child => child != null && child !== false));
  return node;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', '#i-' + name);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}
const spinner = () => h('span', { className: 'spinner', role: 'status', 'aria-label': 'Cargando' });
const cover = image => image
  ? h('img', { className: 'cover', src: image, alt: '', loading: 'lazy', draggable: false })
  : h('span', { className: 'cover' }, icon('note'));
const nameOf = p => (p.id === LIKED ? 'Me gusta' : p.title);
const plural = n => `${n} ${n === 1 ? 'tema' : 'temas'}`;
const path = id => '/playlists/' + encodeURIComponent(id);

function seconds(text) {
  return (text || '').split(':').reduce((total, part) => total * 60 + (Number(part) || 0), 0);
}
function clock(total) {
  if (total == null) return '';
  const s = String(total % 60).padStart(2, '0');
  const m = Math.floor(total / 60);
  return m < 60 ? `${m}:${s}` : `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}:${s}`;
}
function length(tracks) {
  const minutes = Math.round(tracks.reduce((sum, t) => sum + seconds(t.duration), 0) / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

async function api(url, method = 'GET', body) {
  let response;
  try {
    response = await fetch('/api' + url, {
      method,
      headers: { 'content-type': 'application/json', 'x-ytmusic-ui': '1' },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw Object.assign(new Error('La app no responde. Volvé a correr "ytmusic-mcp ui".'), { code: 'offline' });
  }
  const data = await response.json().catch(() => ({ error: 'Respuesta inesperada' }));
  if (!response.ok) {
    const message = data.code === 'auth'
      ? 'Conectá tu cuenta con "ytmusic-mcp auth" y recargá la página.' : data.error;
    throw Object.assign(new Error(message), { code: data.code });
  }
  return data;
}

function toast(message, action, run) {
  clearTimeout(toastTimer);
  $('toast').replaceChildren(h('span', {}, message));
  if (action) $('toast').append(h('button', { onclick: () => { $('toast').hidden = true; run(); } }, action));
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, action ? 7000 : 3000);
}

function empty(symbol, title, text, button) {
  return h('div', { className: 'empty' }, icon(symbol), h('strong', {}, title), text && h('span', {}, text), button);
}

/* ---------- Menu and sheet ---------- */

function openMenu(anchor, items) {
  const menu = $('menu');
  menu.replaceChildren(...items.filter(Boolean).map(item => item === '-' ? h('hr')
    : h('button', { role: 'menuitem', className: item.destructive ? 'destructive' : '',
      onclick: () => { menu.hidePopover(); item.run(); } }, item.label)));
  menu.showPopover();
  const at = anchor.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = menu;
  menu.style.left = Math.max(8, Math.min(at.right - width, innerWidth - width - 8)) + 'px';
  menu.style.top = (at.bottom + height + 8 > innerHeight ? at.top - height - 4 : at.bottom + 4) + 'px';
  anchor.setAttribute('aria-expanded', 'true');
  menu.addEventListener('toggle', event => {
    if (event.newState !== 'closed') return;
    anchor.setAttribute('aria-expanded', 'false');
    if (menu.contains(document.activeElement) || document.activeElement === document.body) anchor.focus({ preventScroll: true });
  }, { once: false, signal: menuSignal() });
  menu.querySelector('button').focus();
}
let menuAbort;
function menuSignal() { menuAbort?.abort(); menuAbort = new AbortController(); return menuAbort.signal; }
$('menu').addEventListener('keydown', event => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step) return;
  event.preventDefault();
  const buttons = [...$('menu').querySelectorAll('button')];
  buttons.at((buttons.indexOf(document.activeElement) + step) % buttons.length).focus();
});

/* options: body, done (label), action, destructive, wide, cancel, onclose */
function openSheet(title, options) {
  const problem = h('span', { className: 'problem', role: 'alert' });
  const submit = h('button', { type: 'submit', className: options.destructive ? 'button destructive' : 'button primary' }, options.done);
  const sheet = $('sheet');
  sheet.className = options.wide ? 'wide' : '';
  sheet.replaceChildren(h('form', { onsubmit: async event => {
    event.preventDefault();
    if (!options.action) return sheet.close();
    submit.disabled = true;
    problem.textContent = '';
    try { await options.action(); sheet.close(); } catch (error) { problem.textContent = error.message; }
    submit.disabled = false;
  } },
    h('div', { className: 'sheet-body' }, h('h2', { id: 'sheet-title' }, title), options.body),
    h('div', { className: 'sheet-foot' }, problem,
      options.cancel !== false && h('button', { type: 'button', className: 'button', onclick: () => sheet.close() }, 'Cancelar'), submit)));
  sheet.onclose = options.onclose || null;
  sheet.showModal();
  sheet.querySelector('input:not([type="radio"])')?.focus();
}
$('sheet').addEventListener('click', event => { if (event.target === $('sheet')) $('sheet').close(); });

/* ---------- Sidebar ---------- */

function sideRow(id, label, lead, count) {
  return h('button', { className: 'row', 'data-view': id, 'aria-current': view === id ? 'page' : null, onclick: () => show(id) },
    lead, h('span', { className: 'name clip' }, label), count != null && h('span', { className: 'count' }, count));
}
function drawSidebar() {
  const wanted = $('filter').value.trim().toLowerCase();
  const mine = playlists.filter(p => p.id !== LIKED && p.title.toLowerCase().includes(wanted));
  const focused = document.activeElement?.dataset?.view;
  $('sidebar').replaceChildren(
    ...(wanted ? [] : [sideRow('search', 'Buscar', icon('search')),
      playlists.some(p => p.id === LIKED) ? sideRow(LIKED, 'Me gusta', icon('heart')) : '']),
    h('div', { className: 'section' }, h('span', {}, 'Playlists'),
      h('button', { className: 'icon-button', 'aria-label': 'Crear playlist', title: 'Crear playlist', onclick: () => createSheet() }, icon('plus'))),
    ...mine.map(p => sideRow(p.id, p.title, cover(p.image), p.count)));
  if (!mine.length) {
    $('sidebar').append(h('p', { className: 'dim', style: 'padding:4px 8px' }, wanted ? 'Sin coincidencias' : 'Creá tu primera playlist con +'));
  }
  if (focused) document.querySelector(`.row[data-view="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
}
let arrowTimer;
$('sidebar').addEventListener('keydown', event => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step || !event.target.dataset.view) return;
  event.preventDefault();
  const rows = [...$('sidebar').querySelectorAll('.row')];
  const next = rows[rows.indexOf(event.target) + step];
  if (!next) return;
  next.focus();
  clearTimeout(arrowTimer);
  arrowTimer = setTimeout(() => show(next.dataset.view), 180);
});

async function loadPlaylists() {
  playlists = await api('/playlists');
  drawSidebar();
}

/* ---------- Track rows ---------- */

/* trailing: an element, usually the row's "…" or "+" button */
function trackRow(track, playlistId, trailing) {
  const off = !track.video_id || track.available === false;
  const row = h('li', { className: 'track' + (off ? ' off' : '') },
    h('span', { className: 'cover' }, track.image ? h('img', { src: track.image, alt: '', loading: 'lazy', draggable: false }) : icon('note'),
      !off && h('span', { className: 'over' }, icon('play'))),
    h('button', { className: 'main', type: 'button', disabled: off, title: off ? 'No disponible en YouTube Music' : null,
      onclick: () => play({ video_id: track.video_id, playlist_id: playlistId }, track) },
      h('span', { className: 'title clip' }, track.title || 'Sin título'),
      h('span', { className: 'artist clip' }, (track.artists || []).join(', '))),
    h('span', { className: 'album clip' }, track.album || ''),
    h('span', { className: 'time' }, track.duration || ''), trailing || h('span'));
  row.dataset.video = track.video_id || '';
  row.dataset.text = [track.title, track.album, ...(track.artists || [])].join(' ').toLowerCase();
  markRow(row);
  return row;
}
function markRow(row) {
  const isCurrent = !!player.video_id && row.dataset.video === player.video_id;
  const waiting = !!player.waiting && row.dataset.video === player.waiting;
  if (row.dataset.mark === `${isCurrent}${waiting}`) return;
  row.dataset.mark = `${isCurrent}${waiting}`;
  row.classList.toggle('current', isCurrent);
  row.classList.toggle('waiting', waiting);
  row.querySelector('.over')?.replaceChildren(waiting ? spinner()
    : isCurrent ? h('span', { className: 'meter' }, h('i'), h('i'), h('i')) : icon('play'));
}
function moreButton(label, items) {
  return h('button', { className: 'icon-button more', type: 'button', 'aria-label': `Opciones de ${label}`, 'aria-haspopup': 'menu',
    onclick: event => openMenu(event.currentTarget, items()) }, icon('more'));
}

/* ---------- Pages ---------- */

function show(id) {
  if (!id) return;
  view = id;
  document.body.classList.add('show-page');
  document.querySelectorAll('.row[data-view]').forEach(row =>
    row.dataset.view === id ? row.setAttribute('aria-current', 'page') : row.removeAttribute('aria-current'));
  $('page').scrollTop = 0;
  if (id === 'search') return drawSearch();
  return openPlaylist(id);
}

async function openPlaylist(id) {
  const known = opened.get(id);
  current = known || null;
  known ? drawPlaylist() : drawLoading(playlists.find(p => p.id === id));
  try {
    const found = await api(path(id));
    const changed = JSON.stringify(found) !== JSON.stringify(opened.get(id));
    opened.set(id, found);
    const entry = playlists.find(p => p.id === id);
    if (entry && !entry.image && found.image) { entry.image = found.image; drawSidebar(); }
    if (view !== id || (known && !changed)) return;
    const top = $('page').scrollTop;
    current = found;
    drawPlaylist();
    $('page').scrollTop = top;
  } catch (error) {
    if (view !== id || known) return;
    setBar('', false);
    $('page').replaceChildren(empty('note', 'No se pudo abrir la playlist', error.message,
      h('button', { className: 'button', onclick: () => openPlaylist(id) }, 'Reintentar')));
  }
}

function setBar(title, filter) {
  $('bar-title').textContent = title;
  $('track-filter').hidden = !filter;
  $('track-filter').querySelector('input').value = '';
}

function drawLoading(p) {
  setBar(p ? nameOf(p) : '', false);
  $('page').replaceChildren(
    h('header', { className: 'head' }, cover(p?.image), h('div', {}, h('h1', {}, p ? nameOf(p) : ''), h('p', { className: 'dim' }, 'Cargando'))),
    h('ul', { className: 'tracks', 'aria-hidden': 'true' }, Array.from({ length: 8 }, (_, i) =>
      h('li', { className: 'track' }, h('span', { className: 'cover' }), h('span', { className: 'bone', style: `width:${70 - (i * 17) % 40}%` })))));
}

function drawPlaylist() {
  const p = current;
  const facts = [plural(p.tracks.length), p.tracks.length && length(p.tracks), p.owned && PRIVACY[p.privacy]].filter(Boolean);
  setBar(nameOf(p), p.tracks.length > 15);
  $('page').replaceChildren(
    h('header', { className: 'head' }, cover(p.image), h('div', {},
      h('h1', {}, nameOf(p)), h('p', { className: 'dim' }, facts.join(' · ')),
      p.owned && p.description && h('p', { className: 'dim about' }, p.description),
      h('div', { className: 'actions' },
        h('button', { className: 'button primary', disabled: !p.tracks.length, onclick: () => play({ playlist_id: p.id }, p.tracks[0]) }, icon('play'), 'Reproducir'),
        p.owned && h('button', { className: 'button add', 'aria-label': 'Agregar temas', onclick: () => addSheet(p) }, icon('plus'), h('span', {}, 'Agregar temas')),
        p.owned && h('button', { className: 'icon-button', 'aria-label': 'Más opciones', 'aria-haspopup': 'menu', onclick: event => openMenu(event.currentTarget, [
          { label: 'Editar…', run: () => editSheet(p) }, '-',
          { label: 'Borrar playlist…', destructive: true, run: () => deleteSheet(p) }]) }, icon('more'))))),
    p.tracks.length ? h('ul', { className: 'tracks' }, p.tracks.map(track => {
      const row = trackRow(track, p.id, track.video_id && moreButton(track.title, () => [
        { label: 'Agregar a otra playlist…', run: () => pickSheet(track) },
        p.owned && track.set_video_id && '-',
        p.owned && track.set_video_id && { label: 'Quitar de la playlist', destructive: true, run: () => removeTrack(p, track, row) }]));
      return row;
    })) : empty('note', 'Todavía no hay temas', p.owned ? 'Agregá los primeros para empezar a escuchar.' : ''));
}

let lastSearch = '';
function drawSearch() {
  current = null;
  setBar('Buscar', false);
  const results = h('div');
  const input = h('input', { type: 'search', placeholder: 'Temas, artistas o álbumes', 'aria-label': 'Buscar en YouTube Music', value: lastSearch });
  $('page').replaceChildren(h('div', { className: 'search-head' }, h('h1', {}, 'Buscar'), h('label', { className: 'field' }, icon('search'), input)), results);
  const button = track => h('button', { className: 'icon-button', type: 'button', 'aria-label': `Agregar ${track.title} a una playlist`,
    title: 'Agregar a una playlist', onclick: () => pickSheet(track) }, icon('plus'));
  liveSearch(input, results, button, () => empty('search', 'Buscá en YouTube Music', 'Escuchá un tema o agregalo a una de tus playlists.'));
  input.focus();
}

/* Searches while typing. idle() draws what shows with no text. */
function liveSearch(input, results, button, idle) {
  let turn = 0;
  let timer;
  async function run() {
    const query = input.value.trim();
    const mine = ++turn;
    if (view === 'search' && !$('sheet').open) lastSearch = query;
    if (!query) return results.replaceChildren(idle());
    if (!results.querySelector('.track')) results.replaceChildren(h('div', { className: 'empty' }, spinner()));
    try {
      const found = await api('/search?q=' + encodeURIComponent(query));
      if (mine !== turn) return;
      results.replaceChildren(found.length ? h('ul', { className: 'tracks' }, found.map(t => trackRow(t, null, button(t))))
        : empty('search', `Sin resultados para “${query}”`, 'Revisá cómo está escrito o probá con el artista.'));
    } catch (error) { if (mine === turn) results.replaceChildren(empty('search', 'No se pudo buscar', error.message)); }
  }
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 350); });
  input.addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); clearTimeout(timer); run(); } });
  run();
}

/* ---------- Changes ---------- */

function setCount(id, change) {
  const entry = playlists.find(p => p.id === id);
  if (entry) entry.count = Math.max(0, (Number(entry.count) || 0) + change);
  drawSidebar();
}

async function addTo(playlist, track) {
  await api(path(playlist.id) + '/tracks', 'POST', { video_ids: [track.video_id] });
  setCount(playlist.id, 1);
}

function addSheet(playlist) {
  let added = 0;
  let suggested;
  const input = h('input', { type: 'search', placeholder: 'Buscar en YouTube Music', 'aria-label': 'Buscar temas para agregar' });
  const results = h('div', { className: 'sheet-list' });
  const button = track => h('button', { className: 'icon-button', type: 'button', 'aria-label': `Agregar ${track.title}`, onclick: async event => {
    const self = event.currentTarget;
    self.disabled = true;
    self.replaceChildren(spinner());
    try {
      await addTo(playlist, track);
      added++;
      self.classList.add('done');
      self.setAttribute('aria-label', `${track.title}, agregado`);
      self.replaceChildren(icon('check'));
    } catch (error) {
      self.disabled = false;
      self.replaceChildren(icon('plus'));
      toastInSheet(error.message);
    }
  } }, icon('plus'));
  const toastInSheet = text => { $('sheet').querySelector('.problem').textContent = text; };

  function idle() {
    if (!playlist.tracks.length) return empty('search', 'Buscá un tema', 'Con el primero ya vas a ver sugerencias parecidas.');
    const box = h('div', {}, h('div', { className: 'empty' }, spinner(), h('span', {}, 'Buscando temas parecidos')));
    suggested ||= api(path(playlist.id) + '/suggestions');
    suggested.then(found => box.replaceChildren(h('p', { className: 'group-label' }, 'Sugeridos para esta playlist'),
      h('ul', { className: 'tracks' }, found.map(t => trackRow(t, null, button(t))))),
    error => { suggested = null; box.replaceChildren(empty('search', 'No hay sugerencias ahora', error.message)); });
    return box;
  }
  openSheet(`Agregar a ${nameOf(playlist)}`, {
    wide: true, done: 'Listo', cancel: false,
    body: [h('label', { className: 'field' }, icon('search'), input), results],
    onclose: () => { if (added) { toast(`${plural(added)} en ${nameOf(playlist)}`); if (view === playlist.id) openPlaylist(playlist.id); } },
  });
  liveSearch(input, results, button, idle);
}

function pickSheet(track) {
  const input = h('input', { type: 'search', placeholder: 'Filtrar', 'aria-label': 'Filtrar playlists' });
  const list = h('div', { className: 'sheet-list' });
  const draw = () => {
    const wanted = input.value.trim().toLowerCase();
    const mine = playlists.filter(p => p.owned && p.title.toLowerCase().includes(wanted));
    list.replaceChildren(...mine.map(p => h('button', { className: 'row', type: 'button', onclick: async event => {
      const row = event.currentTarget;
      row.disabled = true;
      try {
        await addTo(p, track);
        opened.delete(p.id);
        $('sheet').close();
        toast(`Agregado a ${p.title}`);
        if (view === p.id) openPlaylist(p.id);
      } catch (error) { row.disabled = false; $('sheet').querySelector('.problem').textContent = error.message; }
    } }, cover(p.image), h('span', { className: 'name clip' }, p.title), h('span', { className: 'count' }, p.count ?? ''))));
    if (!mine.length) list.append(h('p', { className: 'dim', style: 'padding:8px' }, 'Sin coincidencias'));
  };
  input.addEventListener('input', draw);
  openSheet(`Agregar “${track.title}”`, {
    wide: true, done: 'Nueva playlist…', body: [h('label', { className: 'field' }, icon('search'), input), list],
    action: async () => { setTimeout(() => createSheet(track)); },
  });
  draw();
}

async function removeTrack(playlist, track, row) {
  row.remove(); // at once; it comes back if YouTube refuses
  const before = playlist.tracks;
  playlist.tracks = before.filter(t => t !== track);
  try {
    await api(path(playlist.id) + '/remove', 'POST', { video_id: track.video_id, set_video_id: track.set_video_id });
    setCount(playlist.id, -1);
    redraw(playlist);
    toast(`Quitaste “${track.title}”`, 'Volver a agregar', async () => {
      try {
        await addTo(playlist, track);
        toast('Agregado al final de la playlist');
        if (view === playlist.id) openPlaylist(playlist.id);
      } catch (error) { toast(error.message); }
    });
  } catch (error) {
    playlist.tracks = before;
    redraw(playlist);
    toast(error.message);
  }
}
/* Redraws the open playlist in place, keeping the scroll and the filter. */
function redraw(playlist) {
  if (view !== playlist.id || current !== playlist) return;
  const top = $('page').scrollTop;
  const filter = $('track-filter').querySelector('input').value;
  drawPlaylist();
  $('track-filter').querySelector('input').value = filter;
  filterTracks();
  $('page').scrollTop = top;
}

function createSheet(track) {
  const name = h('input', { required: true, maxLength: 150, placeholder: 'Mi playlist' });
  openSheet('Nueva playlist', { done: 'Crear', body: h('label', { className: 'form-row' }, 'Nombre', name), action: async () => {
    const title = name.value.trim();
    const { id } = await api('/playlists', 'POST', { title, video_ids: track ? [track.video_id] : [] });
    const fresh = { id, title, owned: true, privacy: 'PRIVATE', description: '', image: track?.image, tracks: track ? [track] : [] };
    // YouTube takes a few seconds to serve a new playlist, so show it from what we know.
    playlists.splice(playlists[0]?.id === LIKED ? 1 : 0, 0, { id, title, owned: true, image: fresh.image, count: fresh.tracks.length });
    opened.set(id, fresh);
    $('filter').value = '';
    view = id;
    current = fresh;
    document.body.classList.add('show-page');
    drawSidebar();
    drawPlaylist();
    if (track) setTimeout(() => { if (view === id) openPlaylist(id); }, 5000);
  } });
}

function editSheet(p) {
  const name = h('input', { required: true, maxLength: 150, value: p.title });
  const about = h('textarea', { rows: 3, maxLength: 5000, value: p.description });
  const options = Object.entries(PRIVACY).map(([value, text]) =>
    h('label', {}, h('input', { type: 'radio', name: 'privacy', value, checked: p.privacy === value }), text));
  const privacy = h('fieldset', { className: 'form-row' }, h('legend', {}, 'Quién puede verla'), h('div', { className: 'segments' }, options));
  openSheet('Editar playlist', { done: 'Guardar', body: [h('label', { className: 'form-row' }, 'Nombre', name),
    h('label', { className: 'form-row' }, 'Descripción', about), privacy], action: async () => {
    const change = { title: name.value.trim(), description: about.value.trim(), privacy: privacy.querySelector(':checked').value };
    await api(path(p.id), 'PATCH', change);
    Object.assign(p, change);
    const entry = playlists.find(item => item.id === p.id);
    if (entry) entry.title = p.title;
    drawSidebar();
    redraw(p);
  } });
}

function deleteSheet(p) {
  openSheet(`¿Borrar “${p.title}”?`, { done: 'Borrar', destructive: true,
    body: h('p', {}, `Se va a borrar de tu cuenta de YouTube Music${p.tracks.length ? ` con sus ${plural(p.tracks.length)}` : ''}. No se puede deshacer.`),
    action: async () => {
      await api(path(p.id), 'DELETE');
      playlists = playlists.filter(item => item.id !== p.id);
      opened.delete(p.id);
      drawSidebar();
      document.body.classList.remove('show-page');
      if (matchMedia('(min-width: 641px)').matches && playlists.length) show(playlists[0].id);
      document.body.classList.toggle('show-page', matchMedia('(min-width: 641px)').matches);
      toast(`Borraste “${p.title}”`);
    } });
}

/* ---------- Player ---------- */

const player = { video_id: null, waiting: null, playing: false, position: 0, duration: 0, problem: null, track: null };

function problemKind(message) {
  if (message.includes('Allow JavaScript')) return 'permission';
  if (message.includes('Automation')) return 'automation';
  if (message.includes('not running')) return 'closed';
  if (message.includes('no YouTube Music tab')) return 'idle';
  return 'other';
}
const PROBLEMS = {
  permission: ['Falta un permiso de Chrome', 'Lo activás una sola vez.'],
  automation: ['macOS no permite controlar Chrome', 'Lo activás una sola vez.'],
  closed: ['Chrome está cerrado', 'Abrilo para escuchar música.'],
  idle: ['Nada sonando', 'Elegí un tema o una playlist.'],
};
function setupSheet(kind) {
  const steps = kind === 'automation'
    ? ['Abrí Ajustes del Sistema > Privacidad y seguridad > Automatización.', 'Buscá la app desde la que corre esta página y activá Google Chrome.']
    : ['Hacé clic en la ventana de Chrome que tiene YouTube Music.', 'En la barra de menú de macOS, arriba de todo en la pantalla, abrí View > Developer. No está en el menú ⋮ de Chrome.', 'Elegí Allow JavaScript from Apple Events. Si no lo ves, abrí Help y buscá “Apple Events”.'];
  openSheet('Activar el control de Chrome', { done: 'Listo', cancel: false, onclose: poll, body: [
    h('p', {}, 'La música suena en tu pestaña de YouTube Music. Chrome necesita este permiso para que la manejes desde acá.'),
    h('ol', {}, steps.map(step => h('li', {}, step))),
    kind === 'permission' && h('p', { style: 'margin-top:12px' }, 'También vale para otras apps a las que macOS les permita controlar Chrome.')] });
}

function drawNow() {
  const kind = player.problem && problemKind(player.problem);
  $('player').classList.toggle('off', !!kind);
  document.body.classList.toggle('is-playing', player.playing && !kind);
  const key = JSON.stringify([kind, player.problem, player.title, player.byline, player.video_id]);
  if ($('now').dataset.key !== key) {
    $('now').dataset.key = key;
    if (kind) {
      const [title, text] = PROBLEMS[kind] || ['No se pudo leer el reproductor', player.problem];
      $('now').replaceChildren(cover(), h('div', {}, h('p', { className: 'title clip' }, title), h('p', { className: 'dim clip' }, text)),
        (kind === 'permission' || kind === 'automation') && h('button', { className: 'button', onclick: () => setupSheet(kind) }, 'Cómo activarlo') || '');
    } else {
      const image = player.track?.video_id === player.video_id && player.track.image
        || document.querySelector(`.track[data-video="${CSS.escape(player.video_id || '')}"] .cover img`)?.src
        || (player.video_id && `https://i.ytimg.com/vi/${encodeURIComponent(player.video_id)}/mqdefault.jpg`);
      $('now').replaceChildren(cover(image), h('div', {}, h('p', { className: 'title clip' }, player.title || 'Nada sonando'),
        h('p', { className: 'dim clip' }, player.byline || '')));
    }
  }
  $('toggle').dataset.player = player.playing ? 'pause' : 'play';
  $('toggle').setAttribute('aria-label', player.playing ? 'Pausar' : 'Reproducir');
  $('toggle').querySelector('use').setAttribute('href', player.playing ? '#i-pause' : '#i-play');
  drawTime();
  document.querySelectorAll('.track[data-video]').forEach(markRow);
}
function drawTime() {
  $('elapsed').textContent = player.duration ? clock(Math.min(player.position, player.duration)) : '';
  $('total').textContent = player.duration ? clock(player.duration) : '';
  $('progress').value = player.duration ? Math.min(1, player.position / player.duration) : 0;
}
function setPlayer(state) {
  Object.assign(player, { problem: null, video_id: state.video_id, title: state.title, byline: state.byline,
    playing: state.playing, position: state.position_seconds || 0, duration: state.duration_seconds || 0 });
  drawNow();
}
function playerFailed(error, asked) {
  player.waiting = null;
  if (error.code !== 'player') { drawNow(); if (asked) toast(error.message); return; }
  player.problem = error.message;
  player.playing = false;
  drawNow();
  const kind = problemKind(error.message);
  if (!asked) return;
  if (kind === 'permission' || kind === 'automation') setupSheet(kind);
  else toast(PROBLEMS[kind]?.join('. ') || error.message);
}

let playTurn = 0;
async function play(what, track) {
  const turn = ++playTurn;
  player.waiting = what.video_id || track?.video_id || null;
  player.track = track || null;
  document.querySelectorAll('.track[data-video]').forEach(markRow);
  if ($('sheet').open && player.problem && ['permission', 'automation'].includes(problemKind(player.problem))) $('sheet').close();
  try {
    const state = await api('/player/open', 'POST', what);
    if (turn !== playTurn) return;
    player.waiting = null;
    setPlayer(state);
    if (!state.playing) toast('Chrome abrió el tema pero no arrancó. Tocá reproducir.');
  } catch (error) { if (turn === playTurn) playerFailed(error, true); }
}
async function control(action) {
  if (action === 'play' || action === 'pause') { player.playing = action === 'play'; drawNow(); }
  try { setPlayer(await api('/player/' + action, 'POST', {})); } catch (error) { playerFailed(error, true); }
}
document.querySelectorAll('[data-player]').forEach(button => button.addEventListener('click', () => control(button.dataset.player)));

let polling = false;
async function poll() {
  if (polling || document.hidden || player.waiting) return;
  polling = true;
  try {
    const state = await api('/player');
    if (!player.waiting) setPlayer(state);
  } catch (error) { if (!player.waiting) playerFailed(error, false); }
  polling = false;
}
let tick = 0;
setInterval(() => {
  tick++;
  if (player.playing && player.duration) { player.position = Math.min(player.position + 1, player.duration); drawTime(); }
  if (tick % (player.problem ? 10 : 4) === 0) poll();
}, 1000);
document.addEventListener('visibilitychange', poll);

/* ---------- Window ---------- */

function filterTracks() {
  const wanted = $('track-filter').querySelector('input').value.trim().toLowerCase();
  document.querySelectorAll('#page .track').forEach(row => { row.hidden = !row.dataset.text?.includes(wanted); });
}
$('track-filter').addEventListener('input', filterTracks);
$('filter').addEventListener('input', drawSidebar);
$('filter').addEventListener('keydown', event => {
  if (event.key === 'Enter' || event.key === 'ArrowDown') { event.preventDefault(); $('sidebar').querySelector('.row')?.focus(); }
});
$('back').addEventListener('click', () => {
  document.body.classList.remove('show-page');
  $('sidebar').querySelector('[aria-current="page"]')?.focus();
});
$('page').addEventListener('scroll', () => {
  document.querySelector('.content').classList.toggle('scrolled', $('page').scrollTop > 120);
}, { passive: true });
document.addEventListener('keydown', event => {
  if (event.metaKey || event.ctrlKey || event.altKey || $('sheet').open) return;
  if (event.target.closest('input, textarea, button, [popover]')) return;
  if (event.key === ' ' && !player.problem) { event.preventDefault(); control(player.playing ? 'pause' : 'play'); }
  if (event.key === '/') { event.preventDefault(); $('filter').focus(); }
});

(async () => {
  poll();
  $('sidebar').replaceChildren(h('div', { className: 'empty' }, spinner()));
  try {
    await loadPlaylists();
    if (!playlists.length) return;
    if (matchMedia('(min-width: 641px)').matches) show(playlists[0].id);
  } catch (error) {
    $('sidebar').replaceChildren(h('p', { className: 'dim', style: 'padding:8px' }, error.message));
    $('page').replaceChildren(empty('note', 'No se pudo cargar tu biblioteca', error.message));
  }
})();
