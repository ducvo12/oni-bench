// The page of an exported replay. Everything is in the same file: the data is in blocks that no browser runs, each packed, and this unpacks what is looked at. Nothing is asked for from anywhere.
import { fill, h, outcome, put } from './ui.js';
import { budgets, remaining } from './budgets.js';
import { viewer } from './viewer.js';
import { compare, named, performance, summary } from './compare.js';

const page = document.getElementById('page'), nav = document.getElementById('nav'), theme = document.getElementById('theme');
let index = null, close = null;

async function unpack(id) {
  const text = atob(document.getElementById(id).textContent), bytes = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);
  return JSON.parse(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text());
}

const source = a => ({ async load(mark) { return mark ? { mark } : { mark: 'all', points: a.points, maps: a.maps, views: a.views, ids: a.ids }; }, picture: p => unpack(p.file),
  async events(after) { const left = a.history.filter(e => e.seq > after); return { events: left.slice(0, 500), more: left.length > 500 }; }, async entry(seq) { return a.history.find(e => e.seq === seq); } });

function one(a) {
  const strip = budgets(), view = viewer(source(a), { total: a.settings.game_seconds, fog: index.whole, strip: h('div.strip', {}, strip.element), moved(p, live, known) { strip.update({ settings: a.settings, budget: remaining(a.settings, p, known) }); } });
  const charts = performance([a]);
  put(page, h('h1', {}, a.name, a.custom ? h('span.tag', {}, 'Custom prompt') : null), h('p.stage', {}, outcome(a), ` · ${index.words[a.reason] || a.reason}${a.detail ? ` · ${a.detail}` : ''}`), sight(), view.element, h('section', {}, h('h2', {}, 'Performance'), charts.element),
    h('section', {}, h('h2', {}, 'Measurements and configuration'), summary([a], index.words)), h('details.card', {}, h('summary', {}, a.custom ? 'Prompt (custom)' : 'Prompt (official)'), h('pre', {}, a.prompt)));
  view.update();
  return () => { view.close(); charts.close(); };
}

const sight = () => h('p.note', {}, index.whole ? 'This file has the full world. The fog hides what the player could not see at each moment, and Reveal the fog takes it away.' : 'This file has only what the player could see at the moment of each picture. Whatever was hidden then is not in it.');

function both() {
  const view = compare(index.attempts, { sources: index.attempts.map(source), words: index.words, fog: index.whole, link: (r, name) => h('a', { href: '#' + index.attempts.indexOf(r) }, name) });
  put(page, h('h1', {}, 'Compare Runs'), sight(), view.element);
  return view.close;
}

function route() {
  const several = index.attempts.length > 1, n = location.hash.slice(1), chosen = /^\d$/.test(n) && index.attempts[Number(n)] ? Number(n) : several ? -1 : 0;
  if (close) close();
  fill(page);
  [...nav.children].forEach(a => a.setAttribute('aria-current', a.dataset.n === String(chosen) ? 'page' : 'false'));
  close = chosen < 0 ? both() : one(index.attempts[chosen]);
  window.scrollTo(0, 0);
}

theme.addEventListener('change', () => { if (theme.value === 'system') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = theme.value; });
(async () => {
  if (!window.DecompressionStream) throw new Error('This browser is too old for this file. Use a current Edge, Chrome, Firefox or Safari.');
  index = await unpack('index');
  if (index.attempts.length > 1) put(nav, h('a', { href: '#all', 'data-n': '-1' }, 'Compare'), named(index.attempts).map((name, n) => h('a', { href: '#' + n, 'data-n': n }, name)));
  document.title = `${index.attempts.map(a => a.name).join(', ')} · ONI Bench replay`;
  window.addEventListener('hashchange', route);
  route();
})().catch(e => { fill(page, h('p.note.warn', {}, e.message)); console.error(e); });
