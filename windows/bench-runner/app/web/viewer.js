// The Run Viewer: the map of the colony or what the agent has seen of it, everything that the agent does, and the time line. For an attempt that goes on and for one that is over.
// source gives it everything: load(mark), picture(point), events(after) and entry(seq). Nothing here can change the attempt.
import { api, count, fill, h, none, put, say, seconds } from './ui.js';
import { OVERLAYS, map, targets } from './map.js';

const KIND = { start: 'the start', woke: 'before the decisions', decided: 'after the decisions', orders: 'now', final: 'the end' };
export const label = p => p.kind === 'final' || p.kind === 'start' ? KIND[p.kind][0].toUpperCase() + KIND[p.kind].slice(1) : `Turn ${p.turn}, ${KIND[p.kind]}`;

// The source for an attempt that the dashboard has
export const live = id => ({ load: mark => api(`attempts/${id}/viewer?mark=${mark || ''}`), picture: p => api(`attempts/${id}/snapshots/${p.file}`), events: after => api(`attempts/${id}/activity?after=${after}`), entry: seq => api(`attempts/${id}/activity/${seq}`) });

// given: total (simulated seconds), strip (an element above the map), moved(point, live) after every change of the point, and fog (false if the pictures have nothing behind it)
export function viewer(source, given) {
  const state = { overlay: '', reveal: false, blueprints: true, orders: true, actions: true, follow: false, world: null, view: 'colony' }, kept = new Map();
  let data = { mark: null, points: [], maps: [], views: [], ids: {} }, at = -1, live = true, shown = null, hovered = null, busy = false, closed = false, playing = 0, wanted = 0, spoken = '';
  let picked = null, aiming = false;            // the line of the activity that the operator has chosen, and whether the map still has to go to what it points at

  // ---- the parts
  const colony = map(() => { cell(); }), agent = agentView(source), about = h('div.about', { hidden: true }), key = h('div.key'), empty = h('p.empty', {}, 'No picture of the colony yet');
  const choice = (name, text) => h('button', { type: 'button', 'aria-pressed': 'false', onclick: () => { state.view = name; draw(); } }, text), first = choice('colony', 'Colony View'), second = choice('agent', 'Agent View');
  const world = h('select', { 'aria-label': 'World', onchange: () => { state.world = Number(world.value); state.follow = false; follow.checked = false; draw(); } });
  const overlay = h('select', { 'aria-label': 'Overlay', onchange: () => { state.overlay = overlay.value; draw(); } });
  const box = (name, text, title) => { const input = h('input', { type: 'checkbox', checked: state[name], onchange: () => { state[name] = input.checked; if (name === 'follow' && state.follow) seen = null; draw(); } }); return [input, h('label.check', { title }, input, text)]; };
  let seen = null;              // the view that the map has followed last
  const [, blueprints] = box('blueprints', 'Blueprints'), [, orders] = box('orders', 'Orders'), [, actions] = box('actions', 'Actions', 'A yellow line around what the calls of this turn point at'), [follow, following] = box('follow', 'Follow the agent', 'Stay with the view that the agent has set'),
    [, reveal] = box('reveal', 'Reveal the fog', 'Only for you. The agent sees none of it');
  const side = h('aside.side', {}), toggle = h('button', { type: 'button', 'aria-expanded': 'true', onclick: () => { side.hidden = !side.hidden; toggle.setAttribute('aria-expanded', String(!side.hidden)); toggle.textContent = side.hidden ? 'Show the activity' : 'Hide the activity'; } }, 'Hide the activity');
  const zoom = by => () => state.view === 'agent' ? agent.zoom(by) : colony.zoom(by);
  const mapTools = h('span.set', {}, h('label', {}, 'Overlay ', overlay), blueprints, orders, actions, following, given.fog === false ? null : reveal);
  const tools = h('div.tools', {}, h('span.switch', { role: 'group', 'aria-label': 'View' }, first, second), h('label', {}, 'World ', world), mapTools,
    h('span.set.last', {}, h('button', { type: 'button', 'aria-label': 'Smaller', onclick: zoom(1 / 1.3) }, '−'), h('button', { type: 'button', 'aria-label': 'Larger', onclick: zoom(1.3) }, '+'), h('button', { type: 'button', onclick: () => state.view === 'agent' ? agent.zoom(0) : colony.home() }, 'Fit'), toggle));
  const line = timeline(n => { stop(); select(n); }, () => { stop(); live = true; select(data.points.length - 1); }, play);
  const feed = activity(source, { aim(t) { hovered = t; draw(); }, pick(row) { const i = moment(data.points, row, feed.ordered(row)); if (i < 0) return; stop(); live = false; aiming = true; select(i, row); }, turn(n) { const i = data.points.findIndex(p => p.turn === n && p.kind === 'decided'); if (i >= 0 || data.points.some(p => p.turn === n)) { stop(); select(i >= 0 ? i : data.points.findIndex(p => p.turn === n)); } } });
  put(side, h('h2', {}, 'Activity'), feed.element);
  const element = h('section.viewer', {}, tools, given.strip || null, h('div.table', {}, h('div.middle', {}, h('div.screen', {}, colony.element, agent.element, empty), key, about), side), line.element);

  function cell() { const a = colony.about(); about.hidden = !a || state.view === 'agent'; fill(about, a); }

  // ---- the time line
  // row: the line of the activity whose moment this is
  function select(n, row = null) {
    const before = data.points[at];
    at = Math.max(0, Math.min(data.points.length - 1, n));
    picked = row;
    if (data.points.length && at !== data.points.length - 1) live = false;           // without any picture it waits for the first one
    line.show(data.points, at, live, given.total);
    feed.pick(row);
    feed.reach(data.points[at] ? until() : Infinity, live, !row && data.points[at] !== before);
    fetch();
    if (given.moved) given.moved(data.points[at], live, feed.before(data.points[at] && until()));
  }
  // The last event that belongs to what is shown. For a chosen line it is its own answer, also if the picture was taken later in the turn.
  function until() { const p = data.points[at]; return picked ? picked.end : p ? p.seq : live ? Infinity : 0; }
  function stop() { clearInterval(playing); playing = 0; line.playing(false); }
  function play(pace) {
    if (playing) return stop();
    if (at >= data.points.length - 1) select(0);
    live = false;
    line.playing(true);
    playing = setInterval(() => { if (busy) return; if (at >= data.points.length - 1) stop(); else select(at + 1); }, 1000 / pace);
  }

  // The picture of the point. The last one stays until the next is there.
  async function fetch() {
    const p = data.points[at], turn = ++wanted;
    draw();
    if (!p) return;
    try {
      if (!kept.has(p.file)) {
        busy = true;
        kept.set(p.file, { ...await source.picture(p), id: p.file });
        if (kept.size > 12) kept.delete(kept.keys().next().value);
      }
      if (turn !== wanted || closed) return;
      shown = kept.get(p.file);
      colony.element.dataset.picture = shown.id;
      const numbers = shown.worlds.map(w => `${w.number} ${w.name}`).join();
      if (numbers !== spoken) {
        spoken = numbers;
        fill(world, shown.worlds.map(w => h('option', { value: w.number }, `${w.number} · ${w.name}`)));
        if (!shown.worlds.some(w => w.number === state.world)) state.world = shown.worlds[0].number;
        fill(overlay, OVERLAYS.filter(([k]) => k !== 'radiation' || shown.radiation).map(([k, v]) => h('option', { value: k, selected: k === state.overlay }, v)));
      }
      if (aiming && picked) { const t = picked.target; if (shown.worlds.some(w => w.number === t.world)) state.world = t.world; }
      draw();
      if (aiming && picked) colony.aim(picked.target);
      aiming = false;
    } catch (e) { if (turn === wanted && !shown) say(empty, e.message); } finally { if (turn === wanted) busy = false; }
  }

  function draw() {
    const p = data.points[at], colonial = state.view === 'colony';
    first.setAttribute('aria-pressed', String(colonial)); second.setAttribute('aria-pressed', String(!colonial));
    mapTools.hidden = !colonial; world.parentElement.hidden = !colonial; key.hidden = !colonial;
    colony.element.hidden = !colonial || !shown; agent.element.hidden = colonial; empty.hidden = !colonial || Boolean(shown);
    if (!colonial) { about.hidden = true; return agent.show(last(data.maps, until())); }
    if (!shown) return;
    const view = last(data.views, until());
    if (state.follow && view && view !== seen) { state.world = view.world; if (!seen || ['world', 'x', 'y', 'w', 'h'].some(k => seen[k] !== view[k])) queueMicrotask(() => colony.look([view.x, view.y, view.w, view.h])); seen = view; }
    world.value = state.world;
    colony.show(shown, { ...state, ids: data.ids, view: state.follow ? view : null, outlines: [...feed.targets(p, until()), ...[hovered, picked && picked.target].filter(Boolean).map(t => ({ ...t, strong: true }))] });
    fill(key, colony.legend());
    cell();
  }
  const last = (list, end) => list.reduce((found, v) => v.seq <= end ? v : found, null);

  fill(overlay, OVERLAYS.map(([k, v]) => h('option', { value: k }, v)));
  draw();
  line.show([], 0, true, given.total);
  let loading = false;
  return {
    element,
    async update() {
      if (loading || closed) return;
      loading = true;
      try {
        await feed.more();
        const next = await source.load(data.mark);
        if (closed || !next.points) return;
        const before = data.points[at], row = picked;
        data = next;
        if (live || !before) select(data.points.length - 1);
        else if (row) select(moment(data.points, row, feed.ordered(row)), row);                    // its own picture may have come only now
        else { const n = data.points.findIndex(p => p.n >= before.n); select(n < 0 ? data.points.length - 1 : n); }          // one of a pause that goes on is replaced by the next
      } finally { loading = false; }
    },
    close() { closed = true; stop(); feed.close(); colony.close(); }
  };
}

// The picture for a line of the activity, or -1. No time passes within a turn, so there are only two: before the turn has changed anything, and with its orders. ordered: has the turn given an order by then?
export function moment(points, row, ordered) {
  if (row.event === 'outcome') return points.length - 1;
  const own = points.map((p, n) => n).filter(n => points[n].turn === (row.turn ?? 1)), early = own.filter(n => points[n].kind === 'start' || points[n].kind === 'woke'), late = own.filter(n => !early.includes(n));
  const found = ordered ? late[0] ?? own[own.length - 1] : early[0] ?? own[0];
  return found ?? points.reduce((last, p, n) => p.seq <= row.seq ? n : last, points.length ? 0 : -1);
}

// ---- what the agent has seen: its own answers, in their own words
function agentView(source) {
  const about = h('p.received'), board = h('select', { 'aria-label': 'Board', onchange: () => draw() }), exact = h('input', { type: 'checkbox', onchange: () => draw() }), text = h('pre.grid'), more = h('div.tables'), bar = h('div.set', {}, h('label', {}, 'Board ', board), h('label.check', {}, exact, 'Exact answer'));
  const element = h('div.agent', { hidden: true }, about, bar, h('div.scroll', { tabIndex: 0 }, text, more));
  let now, body = null, raw = '', high = 13;
  function draw() {
    bar.hidden = !body;
    fill(more);
    if (!body) { text.textContent = ''; return; }
    board.disabled = exact.checked;
    if (exact.checked) { text.textContent = raw; return; }
    const b = body.boards.find(x => x.name === board.value) || body.boards[0];
    text.textContent = b.grid.join('\n');
    put(more, h('ul.legend', {}, Object.entries(b.legend).map(([k, v]) => h('li', {}, h('code', {}, k), v))));
    for (const [name, t] of Object.entries(b)) if (t && Array.isArray(t.rows)) put(more, h('h3', {}, name.replace(/_/g, ' ')), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, t.fields.map(f => h('th', {}, f)))), h('tbody', {}, t.rows.map(r => h('tr', {}, r.map(v => h('td', {}, v === null ? none : typeof v === 'object' ? JSON.stringify(v) : String(v)))))))));
  }
  return { element, zoom(by) { high = by ? Math.max(6, Math.min(30, high * by)) : 13; text.style.fontSize = `${high}px`; }, async show(m) {
    if (now === (m ? m.entry : null)) return;
    now = m ? m.entry : null;
    body = null; raw = '';
    if (!m) { say(about, 'No map requested yet'); return draw(); }
    say(about, `The answer of get_map that the agent got ${m.turn === null ? '' : `in turn ${m.turn}, `}at ${seconds(m.simulated_seconds)}. World ${m.world}, x ${m.x} to ${m.x + m.w - 1}, y ${m.y} to ${m.y + m.h - 1}.`);
    try {
      const e = await source.entry(m.entry);
      if (now !== m.entry) return;
      raw = e.answer; body = JSON.parse(raw);
      const old = board.value;
      fill(board, body.boards.map(b => h('option', { value: b.name }, b.name)));
      if (body.boards.some(b => b.name === old)) board.value = old;
      draw();
    } catch (e) { say(about, e.message); now = undefined; }
  } };
}

// ---- the time line. A mark is a picture, at its place in simulated time. Before and after the decisions of a turn no time passes, so both lie at one place, and the arrows tell them apart
function timeline(choose, back, play) {
  let all = [], total = 1, drawn = '', at = 0, held = false;
  const nearest = e => { const r = track.getBoundingClientRect(), t = (e.clientX - r.left) / r.width * total; let best = 0; all.forEach((p, n) => { if (Math.abs(p.simulated_seconds - t) <= Math.abs(all[best].simulated_seconds - t)) best = n; }); if (all.length && best !== at) choose(best); };
  const step = by => { const n = Math.max(0, Math.min(all.length - 1, at + by)); if (n !== at) choose(n); };
  const track = h('div.track', { role: 'slider', tabIndex: 0, 'aria-label': 'Moment', onpointerdown: e => { held = true; track.setPointerCapture(e.pointerId); nearest(e); }, onpointermove: e => { if (held) nearest(e); }, onpointerup: () => { held = false; }, onpointercancel: () => { held = false; },
    onkeydown: e => { const by = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageUp: 10, PageDown: -10, Home: -1e9, End: 1e9 }[e.key]; if (by) { e.preventDefault(); step(by); } } });
  const text = h('strong'), time = h('span.quiet'), pace = h('select', { 'aria-label': 'Speed' }, [1, 2, 4, 8].map(n => h('option', { value: n, selected: n === 2 }, `${n} a second`)));
  const start = h('button', { type: 'button', onclick: () => play(Number(pace.value)) }, 'Play'), go = h('button.live', { type: 'button', onclick: back }, 'Latest'), here = h('b');
  const arrow = by => h('button', { type: 'button', 'aria-label': by < 0 ? 'Earlier' : 'Later', onclick: () => step(by) }, by < 0 ? '‹' : '›');
  return { element: h('div.timeline', {}, track, h('div.set', {}, arrow(-1), start, arrow(1), pace, text, time, go)), playing(on) { say(start, on ? 'Pause' : 'Play'); }, show(points, n, live, whole) {
    all = points; total = whole || 1; at = n;
    const p = points[n], left = x => `${Math.min(100, 100 * x / total)}%`, now = points.map(x => x.n).join();
    if (now !== drawn || !drawn) { drawn = now; fill(track, h('u'), points.filter(x => x.kind !== 'orders').map(x => { const m = h('i.' + x.kind); m.style.left = left(x.simulated_seconds); return m; }), here); }
    here.hidden = !p;
    if (p) { here.style.left = left(p.simulated_seconds); track.firstChild.style.width = left(p.simulated_seconds); }
    start.disabled = points.length < 2;
    for (const [k, v] of [['min', 0], ['max', Math.max(0, points.length - 1)], ['now', n], ['text', p ? `${label(p)}, ${seconds(p.simulated_seconds)}` : none]]) track.setAttribute('aria-value' + k, v);
    say(text, p ? label(p) : 'Nothing yet'); say(time, p ? `${seconds(p.simulated_seconds)} of ${seconds(total)}` : '');
    go.disabled = live;
  } };
}

// ---- the activity
const OFF = new Set(['tool_result', 'script', 'script_ended', 'file_version', 'file_deleted', 'model_reply']);        // shown with the call or the turn that they belong to
const brief = value => { const t = typeof value === 'string' ? value : JSON.stringify(value); return t === '{}' ? '' : t.length > 160 ? t.slice(0, 160) + '…' : t; };
const number = (n, what) => `${n} ${what}${n === 1 ? '' : 's'}`;
const total = t => (t.inputTokens || 0) + (t.outputTokens || 0);

function words(e) {
  switch (e.event) {
    case 'attempt': return ['Attempt', 'The colony is ready'];
    case 'turn_started': return ['Agent', `${e.model} · ${e.effort} got the prompt`];
    case 'agent_message': return ['Message', e.text];
    case 'reasoning_summary': return ['Reasoning summary', (e.summary || []).map(s => typeof s === 'string' ? s : s.text || '').join(' ')];
    case 'web_search': return ['Web search', e.query || brief(e.action || '')];
    case 'tool_call': return [e.tool, brief(e.arguments || {})];
    case 'call_declined': return ['Declined', `${e.tool}: ${e.why}`];
    case 'interval': return ['Time', `${seconds(e.elapsed)} passed, ${e.reason}. ${number((e.happened || []).length, 'event')}`];
    case 'unanswered': return ['No answer', e.tool];
    case 'outcome': return ['End', e.ending ? e.ending.reason.replace(/_/g, ' ') : 'unknown'];
    default: return [e.event.replace(/_/g, ' '), ''];
  }
}

const ORDERS = /^(?!get_|inspect_|find$|batch$|run_script$|\w+_files?$|surrender$)/;         // calls that change the colony, or let it go on with what was ordered

export function activity(source, { aim, pick, turn }) {
  const list = h('ol.activity'), calls = new Map(), rows = [], events = [];
  let after = 0, busy = false, closed = false, head = null, limit = Infinity;

  // A line for the turn, with the tokens that it took. Everything until the next advance is under it.
  function begin(e) {
    const tokens = h('span.answer'), n = e.turn, at = seconds(e.simulated_seconds);
    head = { turn: n, used: 0, tokens };
    list.append(h('li.turn', {}, h('button.plain.line', { type: 'button', title: 'Show this turn on the map', onclick: () => turn(n) }, h('b', {}, `Turn ${n}`), h('span.what', {}, `from ${at}`), tokens)));
  }

  function add(e) {
    events.push(e);
    if (e.event === 'tool_result') { const c = calls.get(e.call); if (c) c.done(e); return; }
    if (e.turn !== null && e.turn !== undefined && (!head || head.turn !== e.turn) && e.event !== 'interval' && e.event !== 'outcome' && !e.within) begin(e);
    if (e.event === 'model_reply' && head) { head.used += total(e.tokens); say(head.tokens, `${count(head.used)} tokens`); }
    if (OFF.has(e.event)) return;
    const row = line(source, e, aim, pick), parent = e.within && calls.get(e.within), into = parent ? parent.inner : list;
    row.seq = e.seq;
    if (e.event === 'tool_call') calls.set(e.seq, row);
    // The same tool several times in a row is one line that can be opened. A call that failed stays in sight.
    const before = into.lastElementChild && into.lastElementChild.row;
    if (before && e.event === 'tool_call' && before.tool === e.tool && !parentOf(e.tool)) (before.lead || before).repeat(row);
    into.append(row.element);
    rows.push(row);
    row.mark(limit);
  }
  const parentOf = tool => tool === 'batch' || tool === 'run_script';

  return { element: h('div.feed', {}, list), close() { closed = true; },
    async more() {
      if (busy || closed) return;
      busy = true;
      const feed = list.parentElement;
      try {
        for (let more = true; more && !closed;) {
          const got = await source.events(after), stay = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 60;
          for (const e of got.events) { after = e.seq; add(e); }
          if (got.events.length && stay) feed.scrollTop = feed.scrollHeight;
          more = got.more;
        }
      } finally { busy = false; }
    },
    // Whatever came after the chosen moment is pale. go: bring the moment into view
    reach(seq, live, go) {
      limit = live ? Infinity : seq;
      for (const r of rows) r.mark(limit);
      const next = live || !go ? null : [...rows].reverse().find(r => r.seq <= limit && !r.element.closest('ol ol'));
      if (next) { const feed = list.parentElement; feed.scrollTop += next.element.getBoundingClientRect().bottom - feed.getBoundingClientRect().top - feed.clientHeight * .7; }
    },
    pick(row) { for (const r of rows) r.element.classList.toggle('picked', r === row); },
    ordered(row) { return rows.some(r => r.turn === row.turn && r.seq <= row.end && r.tool && ORDERS.test(r.tool) && !r.element.classList.contains('failed')); },
    targets(p, until) { return p ? [...calls.values()].filter(c => c.turn === p.turn && c.seq <= until && (c.target.rects.length || c.target.ids.length)).map(c => c.target) : []; },
    // The last thing of each kind that was known at a moment, for the budgets
    before(until) { const out = {}; if (until !== undefined) for (const e of events) if (e.seq <= until) { if (e.event === 'model_reply') out.tokens = total(e.used); if (typeof e.wall_seconds === 'number') out.wall = e.wall_seconds; } return out; }
  };
}

function line(source, e, aim, pick) {
  const [name, text] = words(e), state = h('span.answer'), inner = h('ol'), whole = h('pre', { hidden: true }), target = e.event === 'tool_call' ? targets(e.tool, e.arguments) : { rects: [], ids: [], world: null };
  let answer = null;
  const toggle = async () => {
    whole.hidden = !whole.hidden;
    more.setAttribute('aria-expanded', String(!whole.hidden));
    if (whole.hidden || whole.textContent) return;
    try {
      const parts = [await source.entry(e.seq)];
      if (answer) parts.push(await source.entry(answer.seq));
      whole.textContent = parts.map(p => JSON.stringify(p, null, 2)).join('\n\n');
    } catch (problem) { whole.textContent = ''; whole.hidden = true; }
  };
  const points = target.rects.length || target.ids.length;
  const more = h('button.plain.line', { type: 'button', 'aria-expanded': 'false', title: 'Show this moment on the map', onclick: () => { pick(row); toggle(); }, onpointerenter: points ? () => aim(target) : null, onpointerleave: points ? () => aim(null) : null, onfocus: points ? () => aim(target) : null, onblur: points ? () => aim(null) : null },
    h('time', { title: 'Simulated time' }, typeof e.simulated_seconds === 'number' ? `${Math.round(e.simulated_seconds)} s` : ''), h('b', {}, name), h('span.what', {}, text), state);
  const element = h('li.e-' + e.event, {}, more, whole, inner), members = [];
  const row = { element, inner, target, event: e.event, tool: e.event === 'tool_call' ? e.tool : null, turn: e.turn, end: e.seq, lead: null,
    done(r) {
      answer = r;
      if (r.turn === e.turn) row.end = r.seq;             // that of an advance belongs to the next turn
      if (r.failed) { element.classList.add('failed'); state.textContent = 'failed: ' + brief(r.answer || ''); } else state.textContent = r.withheld ? 'the attempt ended' : '';
      if (e.tool === 'build' && !r.failed) try { const b = JSON.parse(r.answer); if (Number.isInteger(b.id)) { target.ids.push(b.id); target.built = true; } } catch (x) { /* a long answer that came cut */ }
    },
    repeat(other) {
      members.push(other);
      other.lead = row;
      other.element.classList.add('again');
      if (members.length === 1) {
        const all = h('button.times', { type: 'button', 'aria-expanded': 'false', onclick: () => { const on = element.classList.toggle('opened'); all.setAttribute('aria-expanded', String(on)); for (const m of members) m.element.classList.toggle('shown', on); } });
        row.times = all;
        more.after(all);
      }
      if (element.classList.contains('opened')) other.element.classList.add('shown');
      say(row.times, `× ${members.length + 1}`);
      row.times.title = `${members.length + 1} times in a row`;
    },
    mark(limit) { element.classList.toggle('later', e.seq > limit); }
  };
  element.row = row;
  return row;
}
