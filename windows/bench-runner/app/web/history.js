// Benchmark History: every attempt that is kept, with search, filters and sorting, and what can be done with those that are chosen. And the page that compares them.
import { Refused, act, api, count, date, dialog, fill, h, none, OUTCOMES, outcome, put, say, seconds, size, span, toast } from './ui.js';
import { AGENTS, compare } from './compare.js';
import { live } from './viewer.js';

const MOST = 8;
const look = { search: '', outcome: '', agent: '', model: '', objective: '', by: 'date', down: true };          // stays while the dashboard is open, so that the way back leads to the same list
const chosen = new Set();
const state = a => a.state === 'over' ? (OUTCOMES[(a.outcome || {}).outcome] || [])[1] || none : a.state === 'running' ? 'Running' : 'Not started';
const COLUMNS = [['name', 'Attempt', a => a.name.toLowerCase()], ['agent', 'Agent', a => AGENTS[a.agent] || a.agent], ['model', 'Model', a => a.model], ['effort', 'Effort', a => a.effort], ['objective', 'Objective', a => a.objective], ['outcome', 'Outcome', state],
  ['simulated', 'Simulated', a => (a.result || {}).simulated_seconds, 'n'], ['wall', 'Real time', a => (a.result || {}).wall_seconds, 'n'], ['tokens', 'Tokens', a => (a.result || {}).tokens, 'n'], ['date', 'Date', a => a.date], ['storage', 'Storage', a => a.storage, 'n']];

export function open(page) {
  const disk = h('p.quiet'), low = h('p.note.warn', { hidden: true }), body = h('tbody'), found = h('span.quiet'), bar = h('div.buttons.chosen'), empty = h('p.quiet', { hidden: true }, 'No attempt fits.');
  let all = [], words = {}, here = false, shown = '';
  const search = h('input', { type: 'search', placeholder: 'Name, model, outcome…', value: look.search, 'aria-label': 'Search', oninput: () => { look.search = search.value; draw(); } });
  const filters = [['outcome', 'Outcome', state], ['agent', 'Agent', a => AGENTS[a.agent] || a.agent], ['model', 'Model', a => a.model], ['objective', 'Objective', a => a.objective]].map(([key, label, value]) => {
    const pick = h('select', { onchange: () => { look[key] = pick.value; draw(); } });
    return { key, value, element: h('label', {}, label + ' ', pick), offer() { const there = [...new Set([...all.map(value), look[key]].filter(Boolean))].sort(); fill(pick, h('option', { value: '' }, 'All'), there.map(v => h('option', { value: v, selected: v === look[key] }, v))); } };
  });
  const every = h('input', { type: 'checkbox', 'aria-label': 'Choose all in this list', onchange: () => { for (const a of listed()) if (a.state === 'over') chosen[every.checked ? 'add' : 'delete'](a.id); draw(); } });
  const heads = COLUMNS.map(([key, name, , kind]) => h('th' + (kind ? '.n' : ''), { scope: 'col' }, h('button.plain', { type: 'button', onclick: () => { look.down = look.by === key ? !look.down : ['date', 'simulated', 'wall', 'tokens', 'storage'].includes(key); look.by = key; draw(); } }, name)));
  const table = h('table.runs.all', {}, h('thead', {}, h('tr', {}, h('th.pick', {}, every), heads, h('th', {}, h('span.unseen', {}, 'Actions')))), body);
  page.classList.add('wide');
  page.append(h('h1', {}, 'Benchmark History'), low, h('div.tools.filters', {}, search, filters.map(f => f.element), found), bar, h('div.scroll', {}, table), empty, disk);

  function listed() {
    const parts = look.search.toLowerCase().split(/\s+/).filter(Boolean), value = COLUMNS.find(c => c[0] === look.by)[2];
    const text = a => [a.name, AGENTS[a.agent] || a.agent, a.model, a.effort, a.objective, a.benchmark, state(a), a.outcome ? words[a.outcome.reason] || a.outcome.reason : '', a.outcome && a.outcome.detail, a.custom ? 'custom prompt' : '', a.id].join(' ').toLowerCase();
    const kept = all.filter(a => filters.every(f => !look[f.key] || f.value(a) === look[f.key]) && parts.every(p => text(a).includes(p)));
    // What was not measured is at the end, whatever the direction.
    return kept.sort((a, b) => { const x = value(a), y = value(b), none = v => v === null || v === undefined; if (none(x) || none(y)) return none(x) - none(y); return (typeof x === 'number' ? x - y : String(x).localeCompare(String(y))) * (look.down ? -1 : 1) || b.date - a.date; });
  }

  function draw() {
    const now = listed(), over = now.filter(a => a.state === 'over');
    heads.forEach((th, n) => { const on = COLUMNS[n][0] === look.by; if (on) th.setAttribute('aria-sort', look.down ? 'descending' : 'ascending'); else th.removeAttribute('aria-sort'); });
    for (const id of [...chosen]) if (!all.some(a => a.id === id && a.state === 'over')) chosen.delete(id);
    every.checked = over.length > 0 && over.every(a => chosen.has(a.id));
    every.indeterminate = !every.checked && over.some(a => chosen.has(a.id));
    empty.hidden = now.length > 0;
    say(found, now.length === all.length ? `${all.length} attempts` : `${now.length} of ${all.length} attempts`);
    fill(body, now.map(row));
    const ids = all.filter(a => chosen.has(a.id)).sort((a, b) => a.date - b.date).map(a => a.id);
    fill(bar, h('span.quiet', {}, ids.length ? `${ids.length} chosen` : 'Choose attempts to compare or export them.'), h('button', { type: 'button', disabled: ids.length < 2 || ids.length > MOST, title: ids.length > MOST ? `Up to ${MOST} at a time` : null, onclick: () => { location.hash = '#/compare/' + ids.join('+'); } }, 'Compare'),
      h('button', { type: 'button', disabled: !ids.length, onclick: () => exporting(ids) }, 'Export'), ids.length > MOST ? h('span.quiet', {}, `Up to ${MOST} can be compared at a time.`) : null);
  }

  function row(a) {
    const r = a.result || {}, tick = h('input', { type: 'checkbox', checked: chosen.has(a.id), disabled: a.state !== 'over', 'aria-label': 'Choose ' + a.name, onchange: () => { chosen[tick.checked ? 'add' : 'delete'](a.id); draw(); } });
    return h('tr', { 'data-id': a.id }, h('td.pick', {}, tick), h('td', {}, h('a', { href: '#/attempt/' + a.id }, a.name), a.custom ? h('span.tag', { title: 'The prompt was changed' }, 'Custom') : null), h('td', {}, AGENTS[a.agent] || a.agent), h('td', {}, a.model), h('td', {}, a.effort), h('td', {}, a.objective),
      h('td', {}, a.state === 'over' ? outcome(a.outcome, words) : h('span.mark.quiet', {}, state(a))), h('td.n', {}, seconds(r.simulated_seconds)), h('td.n', {}, span(r.wall_seconds)), h('td.n', {}, count(r.tokens)), h('td', {}, date(a.date)), h('td.n', {}, a.storage === null ? none : size(a.storage)),
      h('td.deeds', {}, h('a.button', { href: '#/new/' + a.id, title: 'A new attempt with the same configuration' }, 'Duplicate'), a.state === 'running' ? null : h('button.danger', { type: 'button', disabled: !here || Boolean(a.keeps), title: here ? a.keeps : 'Only on the computer itself', onclick: () => remove(a) }, 'Delete')));
  }

  async function read() {
    const got = await api('history');
    all = got.attempts; words = got.words;
    low.hidden = !got.disk.low;
    say(low, `Only ${size(got.disk.free)} of disk space are left. Nothing is deleted by itself.`);
    say(disk, `All attempts take ${size(all.reduce((t, a) => t + (a.storage || 0), 0))}. ${size(got.disk.free)} are free on this disk. Attempts are kept until you delete them.`);
    for (const f of filters) f.offer();
    draw();
  }

  function remove(a) {
    const close = dialog(`Delete ${a.name}?`, h('p', {}, `This deletes its records, pictures of the colony, saves and workspace${a.storage ? `, ${size(a.storage)}` : ''}. It cannot be undone. Files that you have exported stay.`),
      h('div.buttons', {}, h('button.danger', { onclick: act(async () => { await api(`attempts/${a.id}/delete`, { confirm: a.id }); chosen.delete(a.id); close(); toast('Deleted', a.name); await read(); }) }, 'Delete the attempt'), h('button', { onclick: () => close() }, 'Keep it')));
  }

  return {
    update(s) {
      const key = JSON.stringify(s.attempts.map(a => [a.id, a.state, a.outcome, a.dirty, a.decision]));
      if (key === shown && here === s.here) return;
      shown = key; here = s.here;
      read().catch(e => { shown = ''; fill(body); say(disk, e.message); });
    },
    close() { page.classList.remove('wide'); }
  };
}

// ---- a file with the chosen attempts
async function download(path) {
  const reply = await fetch('/api/' + path);
  if (!reply.ok) throw new Refused((await reply.json().catch(() => ({}))).error || 'The file could not be made.');
  const name = (/filename="([^"]+)"/.exec(reply.headers.get('Content-Disposition')) || [])[1] || 'oni-bench', url = URL.createObjectURL(await reply.blob()), a = h('a', { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return name;
}

export function exporting(ids) {
  const choice = (group, value, on, title, text) => h('label.check', {}, h('input', { type: 'radio', name: group, value, checked: on, onchange: show }), h('span', {}, h('strong', {}, title), h('br'), h('small', {}, text)));
  const sight = h('fieldset', { hidden: true }, h('legend', {}, 'What the replay has of the colony'), choice('sight', 'whole', true, 'The full world', 'The fog is on at first and can be taken away. Whoever gets the file can see all of the terrain in it, also what the agent never saw.'),
    choice('sight', 'revealed', false, 'Only what was revealed', 'Each picture has only what the player could see at its moment. What was hidden is not in the file, also if it was found later.'));
  const form = h('form', {}, h('fieldset', {}, h('legend', {}, 'Format'), choice('format', 'csv', true, 'CSV', 'One row with the measurements of each attempt, for a spreadsheet or statistics'), choice('format', 'json', false, 'JSON', 'All measurements, and everything that the agent decided and did in order'),
    choice('format', 'replay', false, 'Replay', 'One HTML file with the map, the time line, the activity and the charts. It opens in a browser without ONI, ONI Bench or the internet')), sight,
    h('p.hint', {}, 'No format has credentials, accounts, folders of this computer or private reasoning. A look at the file is still a good idea before you give it to others: a custom prompt and what the agent has written are in it.'));
  const picked = group => form.querySelector(`input[name=${group}]:checked`).value;
  function show() { sight.hidden = picked('format') !== 'replay'; }
  const close = dialog(`Export ${ids.length === 1 ? 'one attempt' : `${ids.length} attempts`}`, form, h('div.buttons', {}, h('button.primary', { onclick: act(async () => {
    const name = await download(`export?format=${picked('format')}&sight=${picked('sight')}&ids=${ids.join(',')}`);
    close();
    toast('Exported', name);
  }) }, 'Export'), h('button', { onclick: () => close() }, 'Cancel')));
}

// ---- the page #/compare/<id>+<id>…
export const compared = { open(page, [list]) {
  const ids = (list || '').split('+').filter(Boolean), body = h('div', {}, h('p.quiet', {}, 'Loading…'));
  let view = null, closed = false;
  page.classList.add('wide');
  page.append(h('div.row', {}, h('h1', {}, 'Compare Runs'), h('div.buttons', {}, h('button', { onclick: () => exporting(ids) }, 'Export'), h('a.button', { href: '#/history' }, 'Benchmark History'))), body);
  api('compare?ids=' + ids.join(',')).then(got => {
    if (closed) return;
    view = compare(got.attempts, { sources: got.attempts.map(a => live(a.id)), words: got.words, fog: true, link: (r, name) => h('a', { href: '#/attempt/' + r.id }, name) });
    fill(body, view.element);
  }).catch(e => fill(body, h('p.note.warn', {}, e.message)));
  return { close() { closed = true; page.classList.remove('wide'); if (view) view.close(); } };
} };
