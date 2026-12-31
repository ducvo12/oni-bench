// Charts of what was measured: lines over time and bars by name, as plain SVG and HTML. An attempt has the same colour and the same letter in all of them.
import { fill, h, none, put } from './ui.js';

const NS = 'http://www.w3.org/2000/svg', HIGH = 230, LEFT = 58, RIGHT = 16, TOP = 12, BOTTOM = 26;
const s = (tag, given, ...children) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(given)) e.setAttribute(k, v); e.append(...children); return e; };
export const swatch = n => h(`i.swatch.c${n + 1}`, { 'aria-hidden': 'true' });
export const keys = names => h('ul.legend', {}, names.map((name, n) => h('li', {}, swatch(n), name)));

const TIMES = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 28800];
function step(most, parts, time) {
  const least = most / parts;
  if (time) return TIMES.find(t => t >= least) || Math.ceil(least / 28800) * 28800;
  const ten = 10 ** Math.floor(Math.log10(least));
  return [1, 2, 5, 10].map(n => n * ten).find(n => n >= least * .999);
}
function ticks(most, parts, time) {
  const by = step(Math.max(most, 1e-9), parts, time), out = [];
  for (let n = 0; n * by <= most * 1.0001; n++) out.push(n * by);
  return out;
}

// The value at x: that of the last point before it, or on the way to the next one where the values are joined. Nothing before the first point, and the last value after the end.
function at(line, x, joined) {
  const all = line.points;
  let low = 0, high = all.length;
  while (low < high) { const m = low + high >> 1; if (all[m][0] <= x) low = m + 1; else high = m; }
  if (!low) return null;
  const a = all[low - 1], b = all[low];
  return { value: joined && b && b[0] > a[0] ? a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]) : a[1], over: !b && x > a[0] };
}

// given: title, x and y ({name, format, time}), lines ([{n, name, points: [[x, y]]}]) and joined (straight between the points instead of a step at each)
export function chart(given) {
  const { lines, x, y, joined } = given, some = lines.filter(l => l.points.length), lacking = lines.filter(l => !l.points.length);
  const box = h('div.plot', { tabIndex: 0, role: 'img', 'aria-label': `${given.title}. Left and right arrow keys read the values.` }), tip = h('div.tip', { hidden: true });
  const most = Math.max(1, ...some.map(l => l.points[l.points.length - 1][0])), high = Math.max(...some.map(l => Math.max(...l.points.map(p => p[1]))), 0) || 1;
  const rise = step(high, 4), top = Math.ceil(high / rise - 1e-9) * rise, all = [...new Set(some.flatMap(l => l.points.map(p => p[0])))].sort((a, b) => a - b);
  let wide = 0, marks = null, here = null;
  const X = v => LEFT + v / most * (wide - LEFT - RIGHT), Y = v => TOP + (1 - v / top) * (HIGH - TOP - BOTTOM);

  function draw() {
    const now = Math.round(box.clientWidth);
    if (!now || now === wide) return;
    wide = now;
    const svg = s('svg', { width: wide, height: HIGH, 'aria-hidden': 'true' });
    for (const v of ticks(top, Math.round(top / rise))) svg.append(s('line', { class: v ? 'gridline' : 'baseline', x1: LEFT, x2: wide - RIGHT, y1: Y(v), y2: Y(v) }), s('text', { x: LEFT - 8, y: Y(v) + 4, 'text-anchor': 'end' }, y.format(v)));
    for (const v of ticks(most, Math.max(2, Math.floor((wide - LEFT) / 90)), x.time)) svg.append(s('text', { x: X(v), y: HIGH - 8, 'text-anchor': v ? 'middle' : 'start' }, x.format(v)));
    for (const l of some) {
      let path = '', old = null;
      for (const [a, b] of l.points) { path += old === null ? `M${X(a).toFixed(1)} ${Y(b).toFixed(1)}` : joined ? `L${X(a).toFixed(1)} ${Y(b).toFixed(1)}` : `H${X(a).toFixed(1)}V${Y(b).toFixed(1)}`; old = b; }
      const [a, b] = l.points[l.points.length - 1];
      svg.append(s('path', { class: `series c${l.n + 1}`, d: path }), s('circle', { class: `end c${l.n + 1}`, cx: X(a), cy: Y(b), r: 5 }));
    }
    marks = s('g', {});
    svg.append(marks);
    fill(box, svg, tip);
    if (here !== null) read(here);
  }

  function read(v) {
    here = v;
    marks.replaceChildren();
    tip.hidden = v === null;
    if (v === null) return;
    marks.append(s('line', { class: 'cross', x1: X(v), x2: X(v), y1: TOP, y2: HIGH - BOTTOM }));
    const rows = some.map(l => [l, at(l, v, joined)]);
    for (const [l, got] of rows) if (got) marks.append(s('circle', { class: `end c${l.n + 1}`, cx: X(v), cy: Y(got.value), r: 4 }));
    fill(tip, h('div', {}, x.format(v, true)), rows.map(([l, got]) => h('div.value', {}, swatch(l.n), h('strong', {}, got ? y.format(got.value, true) : none), ` ${l.name}`, got && got.over ? ', ended' : '')));
    tip.style.left = `${X(v) + 14 + tip.offsetWidth > wide ? Math.max(0, X(v) - 14 - tip.offsetWidth) : X(v) + 14}px`;
    tip.style.top = `${TOP}px`;
  }
  box.addEventListener('pointermove', e => { if (marks) read(Math.max(0, Math.min(most, (e.clientX - box.getBoundingClientRect().left - LEFT) / (wide - LEFT - RIGHT) * most))); });
  box.addEventListener('pointerleave', () => { if (marks) read(null); });
  box.addEventListener('blur', () => { if (marks) read(null); });
  box.addEventListener('keydown', e => {
    if (!marks || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
    e.preventDefault();
    const now = here === null ? -1 : here;
    read(e.key === 'Home' ? all[0] : e.key === 'End' ? all[all.length - 1] : e.key === 'ArrowRight' ? all.find(v => v > now) ?? all[all.length - 1] : [...all].reverse().find(v => v < now) ?? all[0]);
  });
  const watcher = new ResizeObserver(draw);
  if (some.length) watcher.observe(box);

  const table = h('div.scroll'), more = h('details', {}, h('summary', {}, 'As a table'), table);
  more.addEventListener('toggle', () => {
    if (more.open && !table.firstChild) put(table, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, x.name), lines.map(l => h('th.n', {}, l.name)))),
      h('tbody', {}, [...new Set([...ticks(most, 12, x.time), most])].map(v => h('tr', {}, h('td', {}, x.format(v, true)), lines.map(l => { const got = at(l, v, joined); return h('td.n', {}, got ? y.format(got.value, true) : none); }))))));
  });
  return { close() { watcher.disconnect(); }, element: h('figure.chart', {}, h('figcaption', {}, h('strong', {}, given.title), h('small', {}, `${y.name} by ${x.name}`)),
    some.length ? box : h('p.quiet', {}, 'Unavailable'), some.length && lacking.length ? h('p.hint', {}, `Unavailable for ${lacking.map(l => l.name).join(', ')}.`) : null, some.length ? more : null) };
}

// Bars by name, one for each attempt. all: [{n, name, values: {name: number} or null}]
export function bars(title, all, format) {
  const known = all.filter(a => a.values), names = [...new Set(known.flatMap(a => Object.keys(a.values)))], sum = name => known.reduce((t, a) => t + (a.values[name] || 0), 0), most = Math.max(1, ...known.flatMap(a => Object.values(a.values)));
  names.sort((a, b) => sum(b) - sum(a) || a.localeCompare(b));
  return h('figure.chart', {}, h('figcaption', {}, h('strong', {}, title)), names.length ? h('dl.bars', {}, names.map(name => [h('dt', {}, name), h('dd', {}, known.map(a => {
    const bar = h(`i.c${a.n + 1}`), value = a.values[name] || 0;
    bar.style.setProperty('--part', value / most);
    return h('div', { title: `${a.name}: ${format(value)}` }, bar, format(value));
  }))])) : h('p.quiet', {}, known.length ? 'None' : 'Unavailable'), known.length && known.length < all.length ? h('p.hint', {}, `Unavailable for ${all.filter(a => !a.values).map(a => a.name).join(', ')}.`) : null);
}
