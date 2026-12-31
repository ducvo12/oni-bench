// Attempts side by side: the summary, the charts and the colonies on one time line. For the page of the dashboard and for a replay in a file, so it asks nobody for anything but the sources that it is given.
import { count, date, fill, h, none, outcome, put, say, seconds, span } from './ui.js';
import { OVERLAYS, map } from './map.js';
import { label } from './viewer.js';
import { bars, chart, keys, swatch } from './charts.js';

export const AGENTS = { codex: 'Codex', claude: 'Claude Code' };
export const named = records => records.map((r, n) => records.length > 1 ? `${'ABCDEFGH'[n]} · ${r.name}` : r.name);
const missing = () => h('span.quiet', {}, 'Unavailable');
const METRICS = [['simulated_seconds', 'Simulated time', seconds], ['wall_seconds', 'Real time that counts', span], ['tokens_total', 'Tokens', count], ['tokens_input', 'Input tokens', count], ['tokens_cached_input', 'of these from the cache', count], ['tokens_output', 'Output tokens', count],
  ['tokens_reasoning_output', 'of these for reasoning', count], ['model_replies', 'Model replies', count], ['mcp_calls', 'Tool calls by the agent', count], ['mcp_calls_by_scripts_and_batches', 'Tool calls inside scripts and batches', count], ['script_executions', 'Script runs', count],
  ['script_seconds', 'Script execution time', seconds], ['web_searches', 'Web searches', count]];
const yes = v => v ? 'on' : 'off';
const SETTINGS = [['Benchmark', r => r.benchmark], ['Objective', r => r.objective], ['Start save', r => r.seed ? `${r.settings.save} (${r.seed})` : r.settings.save, r => [r.settings.save, r.save_sha256]], ['Agent', r => AGENTS[r.settings.agent] || r.settings.agent], ['Model', r => r.settings.model],
  ['Reasoning effort', r => r.settings.effort], ['Web', r => yes(r.settings.web)], ['Speed', r => `${r.settings.speed}×`], ['Simulated time limit', r => seconds(r.settings.game_seconds)], ['Token limit', r => count(r.settings.tokens)], ['Real time limit', r => r.settings.wall_minutes === null ? none : span(r.settings.wall_minutes * 60)],
  ['Tool profile', r => r.settings.profile || none], ['Prompt', r => r.custom ? 'custom' : 'official', r => r.prompt]];

export function settings(records) {
  return SETTINGS.map(([name, show, value = show]) => ({ name, cells: records.map(show), differs: new Set(records.map(r => JSON.stringify(value(r)))).size > 1 }));
}

// ---- side by side
export function summary(records, words, link) {
  const names = named(records), rows = settings(records), differing = rows.filter(r => r.differs), tools = [...new Set(records.flatMap(r => Object.keys(r.calls || {})))].sort();
  const row = (name, cells, kind = '') => h('tr' + kind, {}, h('th', { scope: 'row' }, name, kind === '.differs' ? h('span.tag', {}, 'differs') : null), cells.map(c => h('td', {}, c === null || c === undefined ? missing() : c)));
  const part = name => h('tr.part', {}, h('th', { colSpan: records.length + 1, scope: 'colgroup' }, name));
  return h('div', {}, records.length > 1 ? h('p.note', {}, differing.length ? `Different settings: ${differing.map(d => d.name.toLowerCase()).join(', ')}.` : 'All settings are the same.') : null, h('div.scroll', {}, h('table.compared', {},
    h('thead', {}, h('tr', {}, h('td'), records.map((r, n) => h('th', { scope: 'col' }, records.length > 1 ? swatch(n) : null, link ? link(r, names[n]) : names[n], h('small', {}, date(r.date)))))),
    h('tbody', {}, row('Outcome', records.map(r => r.outcome && outcome(r))), row('Reason for the end', records.map(r => r.reason && (words[r.reason] || r.reason))), records.some(r => r.detail) ? row('Detail', records.map(r => r.detail || none)) : null,
      part('Measurements'), METRICS.map(([key, name, show]) => row(name, records.map(r => r.metrics[key] === null || r.metrics[key] === undefined ? null : show(r.metrics[key])))),
      records.some(r => r.missing.length) ? row('What could not be measured', records.map(r => r.missing.length ? r.missing.join('; ') : none)) : null,
      part('Tool calls by the agent, by tool'), tools.map(t => row(t, records.map(r => r.calls ? count(r.calls[t] || 0) : null))),
      part('Configuration'), rows.map(r => row(r.name, r.cells, r.differs ? '.differs' : ''))))));
}

// ---- charts. The series of an attempt: [real seconds, simulated seconds, tokens, calls]
export function performance(records) {
  const two = n => String(n).padStart(2, '0'), clock = v => v >= 3600 ? `${Math.floor(v / 3600)}:${two(Math.floor(v / 60) % 60)}:${two(v % 60)}` : `${Math.floor(v / 60)}:${two(v % 60)}`;
  const names = named(records), body = h('div.charts'), REAL = { name: 'real time (min:s)', time: true, format: (v, exact) => exact ? span(v) : clock(v) }, SIMULATED = { name: 'simulated time', format: v => seconds(v) };
  const short = (v, exact) => exact || v < 1000 ? count(v) : v < 1e6 ? `${v / 1000}k` : `${v / 1e6}M`;
  let open = [], real = true;
  const lines = (a, b) => records.map((r, n) => ({ n, name: names[n], points: r.series.map(p => [p[a], p[b]]) }));
  const over = h('select', { onchange: () => { real = over.value === 'real'; draw(); } }, h('option', { value: 'real' }, 'real time'), h('option', { value: 'simulated' }, 'simulated time'));
  function draw() {
    close();
    const x = real ? REAL : SIMULATED, at = real ? 0 : 1;
    // What was not measured has no line, also when the history has some of it.
    const kept = (all, key) => all.map((l, n) => records[n].metrics[key] === null || records[n].metrics[key] === undefined ? { ...l, points: [] } : l);
    open = [chart({ title: 'Tokens', x, y: { name: 'tokens so far', format: short }, lines: kept(lines(at, 2), 'tokens_total') }), chart({ title: 'Tool calls', x, y: { name: 'calls by the agent so far', format: short }, lines: kept(lines(at, 3), 'mcp_calls') }),
      chart({ title: 'Simulation', x: REAL, y: { name: 'simulated time', format: v => seconds(v) }, lines: lines(0, 1), joined: true })];
    fill(body, open.map(c => c.element), bars('Tool calls by tool', records.map((r, n) => ({ n, name: names[n], values: r.calls })), count));
  }
  function close() { for (const c of open) c.close(); }
  draw();
  return { close, element: h('div', {}, h('div.tools', {}, h('label', {}, 'Tokens and tool calls over ', over), records.length > 1 ? keys(names) : null), body) };
}

// ---- the colonies at one moment of simulated time
export function replay(records, sources, fog) {
  const names = named(records), state = { overlay: '', reveal: false, blueprints: true, orders: true, world: 1 };
  const columns = records.map((r, n) => {
    const colony = map(null), when = h('strong'), ended = h('span'), empty = h('p.empty', {}, 'Loading…'), key = h('div.key');
    return { r, source: sources[n], colony, when, ended, empty, key, kept: new Map(), points: [], ids: {}, wanted: 0, busy: false, picture: null, end: r.metrics.simulated_seconds,
      element: h('section.one', {}, h('header', {}, h('h3', {}, records.length > 1 ? swatch(n) : null, names[n]), h('p', {}, when, ended)), h('div.screen', {}, colony.element, empty), key) };
  });
  let t = 0, whole = 1, playing = 0, closed = false;
  const slider = h('input', { type: 'range', min: 0, max: 1, step: .1, value: 0, 'aria-label': 'Simulated time', oninput: () => { stop(); set(Number(slider.value)); } }), time = h('strong');
  const pace = h('select', { 'aria-label': 'Speed' }, [10, 30, 60, 120, 300].map(n => h('option', { value: n, selected: n === 60 }, `${n} s a second`))), start = h('button', { type: 'button', onclick: play }, 'Play');
  const arrow = way => h('button', { type: 'button', 'aria-label': way < 0 ? 'The picture before' : 'The next picture', onclick: () => {
    stop();
    const all = [...new Set(columns.flatMap(c => c.points.map(p => p.simulated_seconds)))].sort((a, b) => a - b), next = way > 0 ? all.find(v => v > t) : all.reverse().find(v => v < t);
    if (next !== undefined) set(next);
  } }, way < 0 ? '‹' : '›');
  const box = (name, text, title) => { const input = h('input', { type: 'checkbox', checked: state[name], onchange: () => { state[name] = input.checked; draw(); } }); return h('label.check', { title }, input, text); };
  const overlay = h('select', { onchange: () => { state.overlay = overlay.value; draw(); } }, OVERLAYS.map(([k, v]) => h('option', { value: k }, v))), world = h('select', { onchange: () => { state.world = Number(world.value); draw(); } }), worlds = h('label', { hidden: true }, 'World ', world);
  const all = what => () => { for (const c of columns) what(c.colony); };

  function draw() {
    for (const c of columns) {
      const there = c.picture && c.picture.worlds.some(w => w.number === state.world);
      c.colony.element.hidden = c.key.hidden = !there; c.empty.hidden = Boolean(there);
      if (!there) { say(c.empty, c.busy ? 'Loading…' : c.picture ? 'This world is not known here' : 'No picture is available'); continue; }
      c.colony.show(c.picture, { ...state, ids: c.ids, view: null, outlines: [] });
      fill(c.key, c.colony.legend());
    }
  }
  async function get(c) {
    const p = c.points.reduce((found, q) => q.simulated_seconds <= t ? q : found, null), turn = ++c.wanted;
    say(c.when, p ? `Captured at ${seconds(p.simulated_seconds)}` : `No picture at or before ${seconds(t)}`);
    say(c.ended, c.end !== null && c.end !== undefined && t >= c.end ? ` · Ended at ${seconds(c.end)}` : p ? ` · ${label(p)}` : '');
    c.element.classList.toggle('over', c.end !== null && c.end !== undefined && t >= c.end);
    if (!p) { c.picture = null; c.busy = false; return; }
    try {
      if (!c.kept.has(p.file)) {
        c.busy = true;
        c.kept.set(p.file, { ...await c.source.picture(p), id: p.file });
        if (c.kept.size > 6) c.kept.delete(c.kept.keys().next().value);
      }
      if (turn !== c.wanted || closed) return;
      c.picture = c.kept.get(p.file);
      c.element.dataset.picture = c.picture.id;
      const known = new Map(columns.flatMap(k => k.picture ? k.picture.worlds.map(w => [w.number, w.name]) : []));
      if (known.size > world.options.length) { fill(world, [...known].map(([n, name]) => h('option', { value: n, selected: n === state.world }, `${n} · ${name}`))); worlds.hidden = known.size < 2; }
    } catch (e) { if (turn === c.wanted) { c.picture = null; say(c.when, e.message); } } finally { if (turn === c.wanted) c.busy = false; }
  }
  async function set(v) {
    t = Math.max(0, Math.min(whole, Math.round(v * 10) / 10));
    slider.value = t;
    slider.setAttribute('aria-valuetext', seconds(t));
    say(time, `${seconds(t)} of ${seconds(whole)}`);
    await Promise.all(columns.map(async c => { await get(c); if (!closed) draw(); }));
  }
  function stop() { clearInterval(playing); playing = 0; say(start, 'Play'); }
  function play() {
    if (playing) return stop();
    if (t >= whole) set(0);
    say(start, 'Pause');
    playing = setInterval(() => { if (columns.some(c => c.busy)) return; if (t >= whole) stop(); else set(t + Number(pace.value) / 5); }, 200);
  }
  (async () => {
    await Promise.all(columns.map(async c => { try { const got = await c.source.load(null); c.points = got.points; c.ids = got.ids; } catch (e) { c.points = []; } }));
    if (closed) return;
    whole = Math.max(1, ...columns.map(c => Math.max(c.end || 0, ...c.points.map(p => p.simulated_seconds))));
    slider.max = whole;
    await set(0);
  })();
  return { close() { closed = true; stop(); for (const c of columns) c.colony.close(); }, element: h('section.viewer.together', {}, h('div.tools', {}, h('label', {}, 'Overlay ', overlay), worlds, box('blueprints', 'Blueprints'), box('orders', 'Orders'), fog ? box('reveal', 'Reveal the fog', 'The agents saw none of it') : null,
    h('span.set.last', {}, h('button', { type: 'button', 'aria-label': 'Smaller', onclick: all(m => m.zoom(1 / 1.3)) }, '−'), h('button', { type: 'button', 'aria-label': 'Larger', onclick: all(m => m.zoom(1.3)) }, '+'), h('button', { type: 'button', onclick: all(m => m.home()) }, 'Fit'))),
    h('div.side-by-side', {}, columns.map(c => c.element)), h('div.timeline', {}, slider, h('div.set', {}, arrow(-1), start, arrow(1), pace, time))) };
}

// All three with their tabs. given: sources (one for each attempt), words, fog (is there anything behind the fog in the pictures?) and link(record, name)
export function compare(records, given) {
  const body = h('div'), tabs = h('div.switch', { role: 'group', 'aria-label': 'View' });
  let open = null;
  const views = [['Summary', () => ({ element: summary(records, given.words, given.link) })], ['Performance', () => performance(records)], ['Replay', () => replay(records, given.sources, given.fog)]];
  function show(n) {
    close();
    [...tabs.children].forEach((b, k) => b.setAttribute('aria-pressed', String(k === n)));
    open = views[n][1]();
    fill(body, open.element);
  }
  function close() { if (open && open.close) open.close(); open = null; }
  put(tabs, views.map(([name], n) => h('button', { type: 'button', onclick: () => show(n) }, name)));
  show(0);
  return { element: h('div', {}, tabs, body), close };
}
