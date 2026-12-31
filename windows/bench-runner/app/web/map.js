// The graphical map of one picture of the colony, drawn on a canvas with simple shapes. It needs nothing but the picture: no server, no game and no files of the game.
// A picture has everything that is there. What the fog hides is drawn only if the operator asks for it. In a picture that has only what was revealed, a hidden cell has the element -2.
import { fill, h, put } from './ui.js';

// ---- colours. The ground of the map is dark in both themes, as in the game
const GROUND = '#14181b', FOG = '#0b0d0f', OUTSIDE = '#050607', VACUUM = '#191d21', BUILT = '#6f747a', ACTION = '#ffd84a', PLAN = '#6aabf1', ORDER = '#f18a59';
const BLUE = ['#0e3d7e', '#0f4a96', '#1757ac', '#1b64be', '#2370cd', '#257de0', '#338ced', '#519ced', '#6aabf1', '#84b9f3', '#9dc8f7', '#b6d5f8'];
const NETS = { power: ['Power', '#e76624'], liquid: ['Plumbing', '#338ced'], gas: ['Ventilation', '#00a888'], conveyor: ['Conveyor', '#9887ef'], automation: ['Automation', '#0aac23'] };
const FLUIDS = { Oxygen: '#6f9fc4', ContaminatedOxygen: '#8a9a55', CarbonDioxide: '#5d5a63', Hydrogen: '#c07ab0', Methane: '#b98a3c', ChlorineGas: '#a5b83a', Steam: '#b9c3c9', SourGas: '#96763f', Water: '#2f78c4', DirtyWater: '#7c7a35', SaltWater: '#3d8fae',
  Brine: '#5a9c9a', CrudeOil: '#4b3a2c', Petroleum: '#a8772c', Naphtha: '#8a6f8a', Ethanol: '#8f7bb5', Magma: '#e2571f' };
const SOLIDS = { SandStone: '#a58a62', Sand: '#c2a878', Dirt: '#6b4f3a', Clay: '#a56f57', Algae: '#5d7f3a', Granite: '#7e7b86', IgneousRock: '#6c6468', SedimentaryRock: '#8a7f6a', Obsidian: '#473f52', Cuprite: '#a55c3b', IronOre: '#8a4a3a', GoldAmalgam: '#b8963c',
  Wolframite: '#566070', AluminumOre: '#9a8f8f', Cobaltite: '#4f6aa0', Rust: '#94502e', Carbon: '#3b3a3d', Fertilizer: '#7d6a4a', Phosphorite: '#74804f', OxyRock: '#7fa7a0', SlimeMold: '#6f7d46', BleachStone: '#a3ab72', Salt: '#c9b7b2', Katairite: '#3a3550',
  Ice: '#9cc4da', DirtyIce: '#a4a883', Snow: '#cfdde4', Regolith: '#77706e', MaficRock: '#565055', Unobtanium: '#1f2a33', ToxicSand: '#6f6a45', Fossil: '#b3a88d', Lime: '#b9b7a8' };
const KINDS = ['#8b7d76', '#7d7469', '#b09b6d', '#6f8052', '#5f7044', '#6b4f3a', '#9cb8c4'];              // for any other solid, by the first filter that it belongs to

const bands = (lows, colours, names) => lows.map((low, n) => ({ low, colour: colours[n], name: names[n] }));
const words = (lows, unit) => lows.map((low, n) => n === 0 ? 'none' : n === lows.length - 1 ? `${low.toLocaleString('en-US')} ${unit} or more` : `${low.toLocaleString('en-US')} to ${lows[n + 1].toLocaleString('en-US')} ${unit}`);
const scale = (lows, unit) => bands(lows, ['#20262b', ...lows.slice(1).map((_, n) => BLUE[Math.round(n * (BLUE.length - 1) / (lows.length - 2))])], words(lows, unit));
const SCALES = {
  temperature: bands([-1e9, -20, 0, 10, 20, 30, 40, 75, 200], ['#84b9f3', '#338ced', '#1b64be', '#25415f', '#383838', '#7a3a33', '#b5443f', '#eb6263', '#ffb0a8'],
    ['below −20 °C', '−20 to 0 °C', '0 to 10 °C', '10 to 20 °C', '20 to 30 °C', '30 to 40 °C', '40 to 75 °C', '75 to 200 °C', '200 °C or more']),
  light: scale([0, 1, 500, 1000, 5000, 20000, 50000], 'lux'),
  radiation: scale([0, .0001, 25, 100, 500, 2000, 10000], 'rads per cycle'),
  germs: scale([0, 1, 100, 1000, 10000, 100000, 1000000], 'germs'),
  decor: bands([-1e9, -30, 0, 1, 30, 60, 120], ['#eb6263', '#7a3a33', '#383838', '#25415f', '#1b64be', '#338ced', '#84b9f3'], ['below −30', '−30 to −1', '0', '1 to 29', '30 to 59', '60 to 119', '120 or more'])
};
SCALES.radiation[1].name = 'above 0 to 25 rads per cycle';
const AIR = { 0: ['Unbreathable', '#3a3f44'], 1: ['Barely breathable', '#1757ac'], 2: ['Breathable', '#338ced'], 3: ['Very breathable', '#9dc8f7'] };
export const OVERLAYS = [['', 'Materials'], ['oxygen', 'Oxygen'], ['temperature', 'Temperature'], ['fluids', 'Gases and liquids'], ...Object.entries(NETS).map(([k, v]) => [k, v[0]]), ['priorities', 'Priorities'], ['rooms', 'Rooms'], ['germs', 'Germs'],
  ['decor', 'Decor'], ['light', 'Light'], ['radiation', 'Radiation']];
const SIGNS = { dig: 'X', deconstruct: 'D', sweep: 'S', move_to: 'V', mop: 'M', harvest: 'H', uproot: 'U', wrangle: 'W', attack: 'A', disinfect: 'I', empty_pipe: 'E', configure: 'C', build: 'B' };       // the letters of the agent's map

const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
const mix = (a, b, part) => a.map((v, i) => Math.round(v + (b[i] - v) * part));
const level = (table, value) => table.reduce((found, b) => value >= b.low ? b : found, table[0]);
const spaced = name => name.replace(/([a-z])([A-Z])/g, '$1 $2');

// ---- what a picture says about one world
function layer(picture, number, reveal) {
  const w = picture.worlds.find(x => x.number === number) || picture.worlds[0], gone = new Set(w.gone);
  return { ...w, all: picture.width, reveal, elements: picture.elements, colours: picture.colours || {}, things: reveal ? w.objects.filter((_, i) => !gone.has(i)).concat(w.hidden) : w.objects };
}

const open = (l, i) => l.element[i] >= 0 && (l.reveal || l.seen[i] === '1');
const spot = (l, cell) => [cell % l.all, Math.floor(cell / l.all)];
const place = (l, x, y) => x < l.x || y < l.y || x >= l.x + l.w || y >= l.y + l.h ? -1 : (y - l.y) * l.w + x - l.x;
const planned = o => o.kind === 'order' ? o.action === 'build' : o.planned === true;
const box = (l, o) => o.rect || [...spot(l, o.cell), 1, 1];           // x, y, w, h in cells
const ranked = o => o.priority !== null && o.priority !== undefined;

function colour(l, id) {
  const e = l.elements[id];
  if (!e || e.state === 'Vacuum') return VACUUM;
  if (e.state === 'Solid') return SOLIDS[id] || KINDS[e.filters.find(f => f < 7)] || '#7d7469';
  return l.colours[id] || FLUIDS[id] || (e.state === 'Gas' ? '#7c8791' : '#4a6f8f');
}

// The colour of every cell under an overlay, one pixel for each, and what the colours mean
function paint(l, overlay) {
  const image = new ImageData(l.w, l.h), legend = new Map(), ground = rgb(GROUND), tint = l.palette.map(id => rgb(colour(l, id))), state = l.palette.map(id => l.elements[id].state), germs = new Map();
  for (let i = 0; i < l.germ.length; i += 3) germs.set(l.germ[i], (germs.get(l.germ[i]) || 0) + l.germ[i + 2]);
  const note = (key, c, name) => { const old = legend.get(key); if (old) old.n++; else legend.set(key, { colour: c, name, n: 1 }); };
  for (let i = 0; i < l.w * l.h; i++) {
    const e = l.element[i], solid = e >= 0 && state[e] === 'Solid';
    let c;
    if (e === -1) c = rgb(OUTSIDE);
    else if (!open(l, i)) c = rgb(FOG);
    else {
      const own = l.built[i] === '1' ? rgb(BUILT) : tint[e], dim = solid ? mix(ground, own, .3) : ground, id = l.palette[e];
      if (SCALES[overlay]) {
        const b = level(SCALES[overlay], overlay === 'germs' ? germs.get(i) || 0 : l[overlay][i] || 0), empty = state[e] === 'Vacuum' && overlay === 'temperature';
        c = empty ? ground : mix(rgb(b.colour), ground, solid ? .35 : 0);
        if (!empty) note(b.low, b.colour, b.name);
      } else if (overlay === 'oxygen') {
        const a = state[e] === 'Gas' && AIR[l.air[i]];
        c = a ? rgb(a[1]) : dim;
        if (a) note(Number(l.air[i]), a[1], a[0]);
      } else if (overlay === 'fluids') {
        const flows = state[e] === 'Gas' || state[e] === 'Liquid';
        c = flows ? tint[e] : dim;
        if (flows) note(e, colour(l, id), l.elements[id].name);
      } else if (overlay === 'rooms') {
        c = l.room[i] >= 0 && !solid ? mix(ground, rgb('#257de0'), .55) : dim;
        if (l.room[i] >= 0) note(l.room[i], '#1c5194', spaced(l.rooms[l.room[i]]));
      } else if (overlay) c = dim;
      else {
        c = solid ? own : state[e] === 'Liquid' ? mix(ground, own, .85) : state[e] === 'Gas' ? mix(ground, own, .28) : own;
        if (l.built[i] === '1') note('built', BUILT, 'Built tile'); else if (state[e] !== 'Vacuum') note(e, `rgb(${c.join()})`, l.elements[id].name);
      }
      if (l.reveal && l.seen[i] !== '1') c = mix(c, rgb(FOG), .45);
    }
    image.data.set([...c, 255], 4 * ((l.h - 1 - Math.floor(i / l.w)) * l.w + i % l.w));
  }
  const canvas = document.createElement('canvas');
  canvas.width = l.w; canvas.height = l.h;
  canvas.getContext('2d').putImageData(image, 0, 0);
  const order = SCALES[overlay] ? (a, b) => a[0] - b[0] : overlay === 'oxygen' ? (a, b) => b[0] - a[0] : (a, b) => b[1].n - a[1].n;
  return { canvas, legend: [...legend].sort(order).map(([, v]) => v) };
}

// ---- what a tool call points at: rectangles in cells, and the numbers of things
export function targets(tool, given) {
  const out = { rects: [], ids: [], world: null }, whole = v => Number.isInteger(v);
  if (!given || typeof given !== 'object' || /^(get_(?!configure)|find$|batch$|run_script$|\w+_files?$|set_research|surrender|advance|choose_printable)/.test(tool)) return out;
  if (whole(given.world)) out.world = given.world;
  if (whole(given.x) && whole(given.y)) out.rects.push([given.x, given.y, whole(given.w) ? given.w : 1, whole(given.h) ? given.h : 1]);
  for (const list of [given.path, given.cells]) if (Array.isArray(list)) for (const c of list) if (Array.isArray(c) && whole(c[0]) && whole(c[1])) out.rects.push([c[0], c[1], 1, 1]);
  for (const list of [given.ids, given.dupe_ids, given.debris_ids, [given.id]]) if (Array.isArray(list)) out.ids.push(...list.filter(whole));
  return out;
}

// ---- the map itself. The camera stays where it is, whatever is shown, until the operator moves it. pick(cell) hears of a click.
export function map(pick) {
  const canvas = h('canvas', { tabIndex: 0, role: 'img', 'aria-label': 'Map of the colony. Drag or use the arrow keys to move, and the wheel or plus and minus to zoom. Shift and an arrow key choose a tile.' });
  const tip = h('div.tip', { hidden: true }), element = h('div.map', {}, canvas, tip), cameras = new Map();
  let l = null, base = null, key = '', state = {}, drag = null, wanted = false, chosen = null;

  const size = () => { const r = element.getBoundingClientRect(); return [r.width || 1, r.height || 1]; };
  function camera() {
    if (!cameras.has(l.number)) cameras.set(l.number, home());
    return cameras.get(l.number);
  }
  // Everything that the player can see, or the whole world without the fog
  function home() {
    let x0 = Infinity, y0 = Infinity, x1 = -1, y1 = -1;
    for (let i = 0; i < l.w * l.h; i++) if (open(l, i)) { const x = i % l.w, y = Math.floor(i / l.w); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    return around(x1 < 0 ? [l.x, l.y, l.w, l.h] : [l.x + x0, l.y + y0, x1 - x0 + 1, y1 - y0 + 1], 1);
  }
  function around([x, y, w, high], spare) {
    const [W, H] = size();
    return { x: x + w / 2, y: y + high / 2, z: Math.max(1, Math.min(48, W / (w + spare), H / (high + spare))) };
  }
  function zoom(by, px, py) {
    if (!l) return;
    const c = camera(), [W, H] = size(), z = Math.max(1, Math.min(64, c.z * by)), dx = (px ?? W / 2) - W / 2, dy = (py ?? H / 2) - H / 2;
    c.x += dx / c.z - dx / z; c.y -= dy / c.z - dy / z; c.z = z;
    draw();
  }
  const cell = event => { const r = canvas.getBoundingClientRect(), c = camera(); return [Math.floor(c.x + (event.clientX - r.left - r.width / 2) / c.z), Math.floor(c.y - (event.clientY - r.top - r.height / 2) / c.z)]; };
  function choose(x, y) { chosen = place(l, x, y) < 0 ? null : [x, y]; draw(); if (pick) pick(chosen); }

  canvas.addEventListener('wheel', e => { if (!l) return; e.preventDefault(); const r = canvas.getBoundingClientRect(); zoom(Math.exp(-e.deltaY / 400), e.clientX - r.left, e.clientY - r.top); }, { passive: false });
  canvas.addEventListener('pointerdown', e => { if (!l || e.button) return; drag = { x: e.clientX, y: e.clientY, far: false }; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', e => {
    if (!l) return;
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y, c = camera();
      drag.far = drag.far || Math.abs(dx) + Math.abs(dy) > 3;
      if (!drag.far) return;
      c.x -= dx / c.z; c.y += dy / c.z; drag.x = e.clientX; drag.y = e.clientY;
      tip.hidden = true;
      return draw();
    }
    const r = element.getBoundingClientRect(), lines = short(l, ...cell(e), state.ids);
    tip.hidden = !lines;
    if (!lines) return;
    fill(tip, lines.map((t, i) => h(i ? 'div' : 'strong', {}, t)));
    tip.style.left = `${Math.min(e.clientX - r.left + 14, r.width - tip.offsetWidth - 6)}px`;
    tip.style.top = `${Math.min(e.clientY - r.top + 14, r.height - tip.offsetHeight - 6)}px`;
  });
  canvas.addEventListener('pointerup', e => { if (l && drag && !drag.far) choose(...cell(e)); drag = null; });
  canvas.addEventListener('pointercancel', () => { drag = null; });
  canvas.addEventListener('pointerleave', () => { tip.hidden = true; });
  canvas.addEventListener('keydown', e => {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!l || !way && !['+', '-', '='].includes(e.key)) return;
    e.preventDefault();
    if (!way) return zoom(e.key === '-' ? 1 / 1.3 : 1.3);
    const c = camera(), [x, y] = chosen || [Math.floor(c.x), Math.floor(c.y)];
    if (e.shiftKey) return choose(x + way[0], y + way[1]);
    c.x += way[0] * 60 / c.z; c.y += way[1] * 60 / c.z;
    draw();
  });
  const watcher = new ResizeObserver(() => draw());
  watcher.observe(element);

  function draw() {
    if (wanted) return;
    wanted = true;
    requestAnimationFrame(() => { wanted = false; if (l) now(); });
  }

  function now() {
    const [W, H] = size(), more = window.devicePixelRatio || 1, c = camera(), z = c.z, ctx = canvas.getContext('2d');
    if (canvas.width !== Math.round(W * more) || canvas.height !== Math.round(H * more)) { canvas.width = Math.round(W * more); canvas.height = Math.round(H * more); }
    ctx.setTransform(more, 0, 0, more, 0, 0);
    ctx.fillStyle = OUTSIDE;
    ctx.fillRect(0, 0, W, H);
    const X = x => W / 2 + (x - c.x) * z, Y = y => H / 2 - (y - c.y) * z;          // the left and the lower edge of a cell
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(base.canvas, X(l.x), Y(l.y + l.h), l.w * z, l.h * z);
    const rect = ([x, y, w, high], inset = 0) => [X(x) + inset, Y(y + high) + inset, w * z - 2 * inset, high * z - 2 * inset];
    const inView = ([x, y, w, high]) => X(x + w) > 0 && X(x) < W && Y(y) > 0 && Y(y + high) < H;
    const middle = at => { const [x, y] = spot(l, at); return [X(x) + z / 2, Y(y) - z / 2]; };
    const font = high => { ctx.font = `600 ${high}px "Segoe UI", system-ui, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; };
    const text = (t, x, y, room, ink = '#fff', high = 11) => {
      font(high);
      if (ctx.measureText(t).width > room) return false;
      ctx.fillStyle = ink;
      ctx.fillText(t, x, y);
      return true;
    };
    const plate = (r, round, back, edge) => { ctx.fillStyle = back; ctx.strokeStyle = edge; ctx.lineWidth = z < 5 ? .5 : 1; ctx.beginPath(); ctx.roundRect(...r, round); ctx.fill(); ctx.stroke(); };
    const net = NETS[state.overlay], numbered = state.overlay === 'priorities', muted = Boolean(state.overlay) && !numbered;
    const things = l.things.filter(o => inView(box(l, o))), of = kind => things.filter(o => o.kind === kind);

    for (const o of of('building')) {
      if (o.utility) continue;
      if (o.solid) { if (z >= 10) { ctx.strokeStyle = 'rgb(255 255 255 / .22)'; ctx.lineWidth = 1; ctx.strokeRect(...rect(o.rect, .5)); } continue; }
      const r = rect(o.rect, Math.min(1, z / 8)), x = r[0] + r[2] / 2, y = r[1] + r[3] / 2;
      ctx.globalAlpha = o.backwall ? .25 : muted ? .45 : 1;
      plate(r, Math.min(3, z / 4), '#5a5349', '#d9cbb0');
      if (z >= 6 && !o.backwall && !numbered && !text(o.type, x, y, r[2] - 4, '#f3ead8') && z >= 9) text(o.symbol || '', x, y, r[2], '#f3ead8');
    }
    for (const o of of('plant')) {
      const r = rect(o.rect, z / 7), x = r[0] + r[2] / 2, y = r[1] + r[3] / 2;
      ctx.globalAlpha = muted ? .45 : 1;
      plate(r, Math.min(r[2], r[3]) / 2.2, '#2f6b34', '#9ad08d');
      if (z >= 9 && !numbered && !text(o.type, x, y, r[2] - 2, '#e4f5de')) text(o.type[0], x, y, r[2], '#e4f5de');
    }
    for (const o of of('debris')) {
      const [x, y, w] = rect(box(l, o)), d = Math.max(1.5, w / 3.2);
      ctx.globalAlpha = muted ? .4 : 1;
      ctx.fillStyle = o.element ? colour(l, o.element) : '#cfc7b8';
      ctx.fillRect(x + w / 2 - d / 2, y + w - d - 1, d, d);
      if (z >= 5) { ctx.strokeStyle = 'rgb(255 255 255 / .55)'; ctx.lineWidth = 1; ctx.strokeRect(x + w / 2 - d / 2, y + w - d - 1, d, d); }
    }
    // wires, pipes and rails with their bridges and connections: faint in the first view, whole in their own
    for (const o of things) {
      if (!['segment', 'bridge', 'port'].includes(o.kind) || !NETS[o.net] || state.overlay && state.overlay !== o.net || planned(o) && !state.blueprints || o.kind === 'port' && !net) continue;
      const [x, y] = middle(o.cell);
      ctx.strokeStyle = ctx.fillStyle = NETS[o.net][1]; ctx.globalAlpha = net ? 1 : .55; ctx.lineWidth = net ? Math.max(1.5, z / 6) : Math.max(1, z / 12);
      ctx.setLineDash(planned(o) ? [3, 3] : []);
      ctx.beginPath();
      if (o.kind === 'segment') {
        for (const [bit, dx, dy] of [[1, -1, 0], [2, 1, 0], [4, 0, -1], [8, 0, 1]]) if (o.links & bit) { ctx.moveTo(x, y); ctx.lineTo(x + dx * z / 2, y + dy * z / 2); }
        ctx.stroke();
        if (!o.links) { ctx.arc(x, y, z / 6, 0, 7); ctx.fill(); }
      } else if (o.kind === 'bridge') {
        if (typeof o.pair === 'number') { ctx.moveTo(x, y); ctx.lineTo(...middle(o.pair)); ctx.stroke(); ctx.beginPath(); }
        ctx.arc(x, y, z / 5, 0, 7); ctx.fill();
      } else {
        ctx.lineWidth = 1.5; ctx.arc(x, y, z / 3.4, 0, 7); ctx.stroke();
        if (o.role !== 'input') ctx.fill();
      }
      ctx.setLineDash([]);
    }
    for (const o of of('entity')) {
      const [left, top, w] = rect(box(l, o)), dupe = o.type === 'Duplicant', r = Math.max(2.5, w / 2.3), x = left + w / 2, y = top + w / 2;
      ctx.globalAlpha = muted ? .6 : 1;
      ctx.fillStyle = dupe ? '#fff' : '#d28e05'; ctx.strokeStyle = GROUND; ctx.lineWidth = 1.5;
      ctx.beginPath();
      if (dupe) ctx.arc(x, y, r, 0, 7); else { ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y); ctx.closePath(); }
      ctx.fill(); ctx.stroke();
      if (z >= 9) text((o.name || o.type)[0], x, y + .5, w, GROUND, Math.min(13, z * .62));
      if (dupe && z >= 12 && o.name) { font(11); ctx.lineWidth = 3; ctx.strokeStyle = 'rgb(0 0 0 / .7)'; ctx.strokeText(o.name, x, top - 6); ctx.fillStyle = '#fff'; ctx.fillText(o.name, x, top - 6); }
    }
    ctx.globalAlpha = 1;
    // what waits to be built, and every other order
    const taken = new Map();
    for (const o of of('order')) {
      const plan = planned(o);
      if (!(plan ? state.blueprints : state.orders) || o.utility && net && o.net !== state.overlay) continue;
      const ink = plan ? PLAN : ORDER;
      for (const r of plan && !o.utility ? [o.rect] : (o.at || []).map(at => [...spot(l, at), 1, 1])) {
        const [x, y, w, high] = rect(r, Math.min(1, z / 8)), n = taken.get(r.join()) || 0;
        taken.set(r.join(), n + 1);
        ctx.globalAlpha = .28; ctx.fillStyle = ink; ctx.fillRect(x, y, w, high);
        ctx.globalAlpha = 1; ctx.strokeStyle = ink; ctx.lineWidth = z < 5 ? .5 : 1; ctx.setLineDash(plan ? [4, 3] : []); ctx.strokeRect(x, y, w, high); ctx.setLineDash([]);
        if (z >= 8 && n < 3 && !numbered && !(plan && text(o.type, x + w / 2, y + high / 2, w - 4)))
          text(plan ? o.symbol || SIGNS.build : SIGNS[o.action] || '?', x + w / 2 + (n ? (n - 1.5) * 8 : 0), y + high / 2 + .5, w, '#fff', Math.min(12, z * .7));
      }
    }
    if (numbered && z >= 6) for (const o of things.filter(ranked)) {
      const [x, y, w, high] = rect(box(l, o)), top = o.priority === '!', n = top ? 9 : o.priority;
      ctx.fillStyle = top ? '#dc3c3d' : BLUE[Math.round((n - 1) * 1.3)];
      ctx.beginPath(); ctx.arc(x + w / 2, y + high / 2, Math.min(9, z / 2.1), 0, 7); ctx.fill();
      text(String(o.priority), x + w / 2, y + high / 2 + .5, 40, !top && n > 6 ? GROUND : '#fff', Math.min(12, z * .7));
    }
    if (state.overlay === 'rooms') {
      const sum = new Map();
      for (let i = 0; i < l.room.length; i++) if (l.room[i] >= 0 && open(l, i)) { const s = sum.get(l.room[i]) || [0, 0, 0]; s[0] += i % l.w; s[1] += Math.floor(i / l.w); s[2]++; sum.set(l.room[i], s); }
      for (const [r, [x, y, n]] of sum) text(spaced(l.rooms[r]), X(l.x + x / n + .5), Y(l.y + y / n + .5), 300);
    }
    // what the agent acts on, the view that it has, and the tile that the operator has chosen
    const frame = (r, ink, wide, dash, out) => {
      const [x, y, w, high] = rect(r, -out);
      ctx.setLineDash(dash);
      for (const [style, line] of [['rgb(0 0 0 / .6)', wide + 1.5], [ink, wide]]) { ctx.strokeStyle = style; ctx.lineWidth = line; ctx.strokeRect(x, y, w, high); }
      ctx.setLineDash([]);
    };
    if (state.view && state.view.world === l.number) frame([state.view.x, state.view.y, state.view.w, state.view.h], '#efefef', 1, [6, 4], 1);
    if (state.actions) for (const t of state.outlines || []) if (t.world === null || t.world === l.number) for (const r of aims(t)) frame(r, ACTION, t.strong ? 2.5 : 1.2, [], 1.5);
    if (chosen) frame([...chosen, 1, 1], '#fff', 1.5, [], 1);
  }

  // The rectangles of a target. A number whose thing is not in this picture, or in the fog, has no place in it. What was built is its own whole outline, and the tile that was asked for only without it.
  function aims(t) {
    const out = [];
    if (t.ids.length && state.ids) for (const o of l.things) if (t.ids.includes(state.ids[o.key])) out.push(box(l, o));
    return t.built && out.length ? out : [...t.rects, ...out];
  }

  return {
    element, zoom,
    // given: world, overlay, reveal, blueprints, orders, actions, outlines, ids and view
    show(picture, given) {
      state = given;
      const next = [picture.id, given.world, given.overlay, given.reveal].join('|');
      if (next !== key) {
        key = next;
        tip.hidden = true;
        l = layer(picture, given.world, given.reveal);
        base = paint(l, given.overlay);
        if (chosen && place(l, ...chosen) < 0) chosen = null;
        if (pick) pick(chosen);
      }
      draw();
    },
    home() { if (l) { cameras.set(l.number, home()); draw(); } },
    look(r) { if (l) { cameras.set(l.number, around(r, 4)); draw(); } },
    aim(t) {                    // brings what a call points at into view, unless some of it is there
      const all = l ? aims(t) : [], [W, H] = size(), c = l && camera();
      if (all.length && !all.some(([x, y]) => Math.abs(x - c.x) * c.z < W / 2 && Math.abs(y - c.y) * c.z < H / 2)) { c.x = all[0][0]; c.y = all[0][1]; draw(); }
    },
    about() { return l && chosen ? describe(l, chosen, state.ids) : null; },
    legend() { return l ? legend(l, base.legend, state) : null; },
    close() { watcher.disconnect(); }
  };
}

// ---- words for a tile
const things = (l, x, y) => l.things.filter(o => (o.at || [o.cell]).some(c => { const s = spot(l, c); return s[0] === x && s[1] === y; }));
const called = o => o.kind === 'order' ? `${o.action.replace(/_/g, ' ')}: ${o.type}` : o.name && o.name !== o.type ? `${o.name} (${o.type})` : o.type;
const mass = kg => kg >= 1000 ? `${(kg / 1000).toFixed(1)} t` : kg >= 1 ? `${Math.round(kg * 10) / 10} kg` : `${Math.round(kg * 1e4) / 10} g`;
const number = (o, ids) => ids && ids[o.key] ? `#${ids[o.key]}` : '';

function short(l, x, y, ids) {
  const i = place(l, x, y);
  if (i < 0 || l.element[i] === -1) return null;
  if (!open(l, i)) return [`${x}, ${y}`, 'Not revealed'];
  const all = things(l, x, y).filter(o => o.kind !== 'port' && o.kind !== 'bridge');
  return [`${x}, ${y}`, `${l.elements[l.palette[l.element[i]]].name}, ${mass(l.kg[i])}, ${l.temperature[i]} °C`, ...all.slice(0, 5).map(o => `${called(o)} ${number(o, ids)}`.trim()), ...(all.length > 5 ? [`and ${all.length - 5} more`] : [])];
}

function describe(l, [x, y], ids) {
  const i = place(l, x, y), out = h('div', {}, h('h3', {}, `Tile ${x}, ${y}`));
  if (l.element[i] === -1) return put(out, h('p.quiet', {}, 'Outside this world'));
  if (!open(l, i)) return put(out, h('p.quiet', {}, 'Not revealed'));
  const facts = [['Element', l.elements[l.palette[l.element[i]]].name], ['Mass', mass(l.kg[i])], ['Temperature', `${l.temperature[i]} °C`]], germs = [];
  for (let n = 0; n < l.germ.length; n += 3) if (l.germ[n] === i) germs.push(`${l.germs[l.germ[n + 1]]}, ${l.germ[n + 2].toLocaleString('en-US')}`);
  if (AIR[l.air[i]]) facts.push(['Air', AIR[l.air[i]][0]]);
  if (l.room[i] >= 0) facts.push(['Room', spaced(l.rooms[l.room[i]])]);
  facts.push(['Light', `${l.light[i]} lux`], ['Decor', String(l.decor[i])]);
  if (l.radiation.length) facts.push(['Radiation', `${l.radiation[i]} rads per cycle`]);
  if (germs.length) facts.push(['Germs', germs.join('; ')]);
  if (l.seen[i] !== '1') facts.push(['Fog', 'hidden from the agent']);
  put(out, h('dl.summary', {}, facts.map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])));
  for (const o of things(l, x, y)) {
    const more = [number(o, ids) || 'the agent has no number for it', o.kind === 'order' ? 'order' : o.planned ? 'planned' : '', ranked(o) ? `priority ${o.priority}` : '', o.element && l.elements[o.element] ? l.elements[o.element].name : '', o.kg ? mass(o.kg) : '',
      o.count ? `${o.count} pieces` : '', NETS[o.net] ? NETS[o.net][0].toLowerCase() : '', o.role || '', o.wild === true ? 'wild' : ''];
    put(out, h('p.thing', {}, h('strong', {}, called(o)), h('small', {}, more.filter(Boolean).join(' · '))));
  }
  return out;
}

function legend(l, all, state) {
  const out = [], swatch = (colour, name, kind = 'i') => { const s = h(kind); s.style.background = colour; out.push(h('li', {}, s, name)); };
  for (const e of all.slice(0, 12)) swatch(e.colour, e.name);
  if (all.length > 12) out.push(h('li.quiet', {}, `and ${all.length - 12} more`));
  if (NETS[state.overlay]) { swatch(NETS[state.overlay][1], NETS[state.overlay][0], 'i.line'); out.push(h('li.quiet', {}, 'Ring: input. Disc: output or bridge. Dashed: planned')); }
  if (state.overlay === 'priorities') out.push(h('li.quiet', {}, 'The priority of each building and order, 1 to 9 and !'));
  if (!state.overlay) {
    if (state.blueprints && l.things.some(planned)) out.push(h('li', {}, h('i.plan'), 'Blueprint'));
    if (state.orders) for (const a of new Set(l.things.filter(o => o.kind === 'order' && !planned(o)).map(o => o.action))) out.push(h('li', {}, h('i.order', {}, SIGNS[a] || '?'), a.replace(/_/g, ' ')));
  }
  if (state.reveal) out.push(h('li.quiet', {}, 'Darker: hidden from the agent'));
  return h('ul.legend', {}, out);
}
