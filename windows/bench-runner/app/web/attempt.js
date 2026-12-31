// One attempt: approval, controls, holds and the Run Viewer.
import { act, api, count, date, dialog, fill, h, none, outcome, put, say, seconds, size, span } from './ui.js';
import { sentence, usage } from './accounts.js';
import { viewer } from './viewer.js';

export function budgets() {
  const parts = {};
  const element = h('div.budgets', {}, [['simulation', 'Simulated time'], ['tokens', 'Tokens'], ['wall', 'Real time']].map(([key, label]) => {
    const left = h('strong'), of = h('small'), bar = h('i');
    parts[key] = { left, of, bar };
    return h('div', {}, h('small', {}, label), h('p', {}, left, ' ', of), h('div.bar', {}, bar));
  }));
  function show(key, left, whole, text) {
    const p = parts[key], known = left !== null && left !== undefined;
    say(p.left, known ? text(left) : none);
    say(p.of, known ? `left of ${text(whole)}` : '');
    p.bar.style.width = known ? `${Math.max(0, Math.min(100, 100 * left / whole))}%` : '0';
  }
  return { element, update(a) {
    const b = a.budget || {}, s = a.settings;
    show('simulation', b.simulation_seconds_remaining, s.game_seconds, seconds);
    show('tokens', b.tokens_remaining, s.tokens, count);
    show('wall', b.wall_seconds_remaining, s.wall_minutes * 60, span);
  } };
}

export function open(page, [id]) {
  const head = h('div.row'), body = h('div'), foot = h('div'), run = h('div');
  page.append(head, body, run, foot);
  page.classList.add('wide');
  let shown = '', strip = null, view = null, words = {}, last = null, past = null;
  api('choices').then(c => { words = c.words; shown = ''; if (last) draw(last); }).catch(() => {});

  function draw(a) {
    last = a;
    const key = JSON.stringify([a.state, a.stopping, a.dirty, a.notice, a.hold, a.queued, a.decision, a.waiting, a.inspect]);
    if (key !== shown) {
      shown = key;
      const post = what => act(async () => { await api(`attempts/${id}/${what}`, {}); });
      fill(head, h('div', {}, h('h1', {}, a.name, a.custom ? h('span.tag', {}, 'Custom prompt') : null), h('p.stage')), h('div.buttons', {},
        a.state === 'running' ? monitoring(a) : null, a.state === 'running' && !a.hold ? h('button.danger', { disabled: a.stopping, onclick: () => stop(id) }, a.stopping ? 'Stopping' : 'Stop') : null,
        h('a.button', { href: '#/new/' + id }, 'Duplicate')));
      fill(body); fill(foot);
      if (a.state === 'ready') put(body, a.queued ? queued(a) : approval(a));
      if (a.hold) put(body, a.hold.kind === 'technical' ? broken(a) : onHold(a));
      if (a.waiting && !a.hold) put(body, waiting(a));
      if (a.decision === 'open' && !a.dirty) put(body, decision(a));
      if (a.notice) put(body, h('section.card.attention', {}, h('h2', {}, 'ONI shows a notice about mods'), h('pre', {}, a.notice), h('button.primary', { onclick: post('acknowledge') }, 'I have read it, continue')));
      if (a.dirty) put(body, h('section.card.attention', {}, h('h2', {}, 'ONI was still open at the end'), h('p', {}, 'Close Oxygen Not Included. Then clean up, which takes the helper out of its mod folder.'), h('button', { onclick: post('cleanup') }, 'Clean up')));
      if (a.next || a.after) put(body, h('p.note', {}, a.next ? 'Started again as ' : 'This is a new start of ', h('a', { href: '#/attempt/' + (a.next || a.after) }, 'another attempt'), '.'));
      if (a.state === 'over') put(body, result(a, words));
      if (a.state !== 'ready' && !view) start(a);
      put(foot, configuration(a));
    }
    say(head.querySelector('.stage'), a.state === 'over' ? `Ended ${date(a.ended)}` : a.stopping ? 'Stopping' : a.stage);
    if (strip) strip.update(past ? { settings: a.settings, budget: past } : a.budget || !view ? a : { settings: a.settings, budget: whole });
  }

  // The viewer stays the same while everything around it changes, so that the map, its place and the open lines stay too.
  let whole = null;
  function start(a) {
    strip = budgets();
    const s = a.settings;
    view = viewer({ load: mark => api(`attempts/${id}/viewer?mark=${mark || ''}`), picture: p => api(`attempts/${id}/snapshots/${p.file}`), events: after => api(`attempts/${id}/activity?after=${after}`), entry: seq => api(`attempts/${id}/activity/${seq}`) }, {
      total: s.game_seconds, strip: h('div.strip', {}, strip.element), moved(p, live, known) {
        const left = p && { simulation_seconds_remaining: Math.max(0, s.game_seconds - p.simulated_seconds), tokens_remaining: Math.max(0, s.tokens - (known.tokens || 0)), wall_seconds_remaining: Math.max(0, s.wall_minutes * 60 - (known.wall || 0)) };
        whole = left; past = live ? null : left;
        if (last) draw(last);
      } });
    put(run, view.element);
  }

  return {
    async update(state) {
      const a = state.attempts.find(x => x.id === id);
      if (!a) { if (!last) fill(body, h('p.note.warn', {}, 'There is no such attempt.')); return; }
      draw(a);
      if (view) await view.update();
    },
    close() { page.classList.remove('wide'); if (view) view.close(); }
  };
}

// ---- before an advance
function monitoring(a) {
  const mode = h('select', { disabled: a.stopping, onchange: act(async () => { await api(`attempts/${a.id}/inspect`, { mode: mode.value }); }) }, [['auto', 'Run by itself'], ['manual', 'Wait for me']].map(([v, t]) => h('option', { value: v, selected: v === a.inspect }, t)));
  return h('label.inline', { title: 'What happens when the agent wants time to pass' }, 'Each advance ', mode);
}

function waiting(a) {
  const w = a.waiting;
  return h('section.card.attention', {}, h('h2', {}, 'The agent waits for you'), h('p', {}, `It wants ${seconds(w.seconds)} to pass, with ${seconds(w.left)} left. Its orders are on the map below. The game stands still, and so does the clock of the attempt.`),
    h('div.buttons', {}, h('button.primary', { disabled: w.going || a.stopping, onclick: act(async () => { await api(`attempts/${a.id}/continue`, {}); }) }, 'Continue once'),
      h('button', { disabled: a.stopping, onclick: act(async () => { await api(`attempts/${a.id}/inspect`, { mode: 'auto' }); }) }, 'Continue and run by itself')),
    h('p.hint', {}, 'It waits as long as you want, also when this page or the dashboard is closed. The agent does not learn of it.'));
}

// A failure of the provider while everything else is still there
function broken(a) {
  const hold = a.hold, agree = h('input', { type: 'checkbox' }), again = h('button', { disabled: true, onclick: act(async () => { await api(`attempts/${a.id}/restart`, { approve: agree.checked }); }) }, 'Restart');
  agree.addEventListener('change', () => { again.disabled = !agree.checked || a.stopping; });
  return h('section.card.attention', {}, h('h2', {}, 'The provider has failed'), h('p.note.warn', {}, hold.why), hold.account ? h('p.note.warn', {}, `${sentence(hold.account)} It stays on hold.`) : null,
    h('p', {}, hold.resumable ? 'The agent, the runner and the game are still there and agree on what was done last. Resume goes on in the same conversation with the same budgets, and nothing is done twice.'
      : `Resume is not safe: ${hold.differs || 'this is still being checked'}.`),
    h('p.hint', {}, 'The game and the clock of the attempt stand still. Nothing is tried again by itself, the queue waits, and neither the agent nor the records of the benchmark have any of this.'),
    h('label.check', {}, agree, 'For Restart: I approve one new live attempt with the same save and settings, a new conversation and an empty workspace'),
    h('div.buttons', {}, h('button.primary', { disabled: !hold.resumable || hold.resuming || a.stopping, onclick: act(async () => { await api(`attempts/${a.id}/resume`, {}); }) }, hold.resuming ? 'Checking' : 'Resume'), again,
      h('button.danger', { disabled: a.stopping, onclick: () => stop(a.id) }, a.stopping ? 'Stopping' : 'Cancel the attempt')));
}

export function stop(id) {
  const close = dialog('Stop this attempt?', h('p', {}, 'The simulation and the agent stop at once, and the attempt counts as stopped by the operator. It cannot be continued.'),
    h('div.buttons', {}, h('button.danger', { onclick: act(async () => { await api(`attempts/${id}/stop`, {}); close(); }) }, 'Stop the attempt'), h('button', { onclick: () => close() }, 'Keep it running')));
}

// The pause because of the included usage. Only the operator ends it, one way or the other.
function onHold(a) {
  const hold = a.hold;
  return h('section.card.attention', {}, h('h2', {}, 'On hold'), h('p', {}, `The game and ${a.settings.model} stand still, and so does the clock of the attempt. The account ${a.account} is why: ${hold.why}.`),
    hold.looked ? h('p.note.warn', {}, `Looked at again ${date(hold.looked)}. It stays on hold.`) : null,
    h('p.hint', {}, 'Nothing goes on by itself, also not when the usage window has begun anew. Resume looks at the same account again first and goes on only if everything is confirmed. ',
      h('a', { href: '#/accounts' }, 'Accounts'), ' has the usage and the threshold.'),
    h('div.buttons', {}, h('button.primary', { disabled: hold.resuming || a.stopping, onclick: act(async () => { await api(`attempts/${a.id}/resume`, {}); }) }, hold.resuming ? 'Checking' : 'Resume'),
      h('button.danger', { disabled: a.stopping, onclick: () => stop(a.id) }, a.stopping ? 'Stopping' : 'Cancel the attempt')));
}

// After a technical failure. The attempt does not count, and the queue waits for this.
function decision(a) {
  const agree = h('input', { type: 'checkbox' }), again = h('button.primary', { disabled: true, onclick: act(async () => { const b = await api(`attempts/${a.id}/restart`, { approve: agree.checked }); location.hash = '#/attempt/' + b.id; }) }, 'Restart');
  const log = h('pre', {}, '…'), more = h('details', {}, h('summary', {}, 'What BenchRunner printed'), log);
  more.addEventListener('toggle', async () => { if (more.open) try { log.textContent = (await api(`attempts/${a.id}/diagnostics`)).text || 'Nothing'; } catch (e) { log.textContent = e.message; } });
  agree.addEventListener('change', () => { again.disabled = !agree.checked; });
  return h('section.card.attention', {}, h('h2', {}, 'Decide what happens now'), h('p', {}, a.failed ? `It failed during: ${a.failed}.` : 'It failed before it began.'), h('p.note.warn', {}, a.problem), more,
    h('p', {}, 'This attempt does not count, and nothing is tried again by itself. The queue waits. The agent and the records of the benchmark have none of this.'),
    h('label.check', {}, agree, 'I approve one new live attempt with the same save and settings, a new conversation and an empty workspace'),
    h('div.buttons', {}, h('button', { disabled: true, title: a.resumable }, 'Resume'), again, h('button', { onclick: act(async () => { await api(`attempts/${a.id}/cancel`, {}); }) }, 'Cancel')),
    h('small', {}, a.resumable));
}

function queued(a) {
  return h('section.card', {}, h('h2', {}, 'In the queue'), h('p', {}, 'Approved. It starts when it is its turn and the queue is running.'), h('div.buttons', {}, h('a.button', { href: '#/' }, 'Show the queue'),
    h('button', { onclick: act(async () => { await api('queue/remove', { id: a.id }); }) }, 'Take out of the queue')));
}

function approval(a) {
  const problems = h('div'), agree = h('input', { type: 'checkbox' }), start = h('button.primary', { disabled: true, onclick: act(async () => { await api(`attempts/${a.id}/start`, { approve: agree.checked }); }) }, 'Start the live attempt');
  const later = h('button', { disabled: true, onclick: act(async () => { await api('queue/add', { id: a.id, approve: agree.checked }); }) }, 'Add to the queue');
  agree.addEventListener('change', () => { start.disabled = later.disabled = !agree.checked; });
  const check = async () => {
    fill(problems, h('p.quiet', {}, 'Checking the files and the account…'));
    const got = await api(`attempts/${a.id}/preflight`, {});
    fill(problems, got.problems.length ? h('div.note.warn', {}, h('strong', {}, 'This would stop the start:'), h('ul', {}, got.problems.map(p => h('li', {}, sentence(p))))) : h('p.note.good', {}, 'The files, Steam, the start save and the account are ready.'), usage(got.account));
  };
  check().catch(e => fill(problems, h('p.note.warn', {}, e.message)));
  return h('section.card.attention', {}, h('h2', {}, 'Approve the live start'),
    h('p', {}, `This opens Oxygen Not Included through Steam without a window and lets ${a.settings.model} play. It uses the included usage of the account ${a.account} and nothing beyond it.`),
    problems, h('div.buttons', {}, h('button', { onclick: act(check) }, 'Check again')), h('label.check', {}, agree, 'I approve this one live attempt with the settings and the prompt below'), h('div.buttons', {}, start, later));
}

function result(a, words) {
  const r = a.result || {}, o = a.outcome;
  return h('section.card', {}, h('h2', {}, outcome(o), ' · ', words[o.reason] || o.reason), o.detail ? h('p', {}, o.detail) : null, a.problem && a.decision !== 'open' ? h('p.note.warn', {}, a.problem) : null,
    h('dl.figures', {}, [['Simulated time', seconds(r.simulated_seconds)], ['Real time', span(r.wall_seconds)], ['Tokens', count(r.tokens)], ['Tool calls', count(r.calls)], ['Model replies', count(r.model_replies)]].map(([k, v]) => h('div', {}, h('dt', {}, k), h('dd', {}, v)))));
}

function configuration(a) {
  const s = a.settings, text = h('pre', {}, '…'), disk = h('div'), box = h('details.card', { open: a.state === 'ready' }, h('summary', {}, 'Settings and prompt'),
    h('dl.summary', {}, [['Benchmark', a.benchmark], ['Start save', s.save], ['Account', a.account], ['Model', `${s.model} · ${s.effort}`], ['Web', s.web ? 'on' : 'off'], ['Simulation', `${s.game_seconds} s at ${s.speed}×`], ['Tokens', count(s.tokens)], ['Real time', span(s.wall_minutes * 60)]]
      .map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])), h('h3', {}, a.custom ? 'Prompt (custom)' : 'Prompt (official)'), text);
  api('attempts/' + a.id).then(d => {
    text.textContent = d.prompt;
    if (!d.storage) return;
    fill(disk, h('dl.summary', {}, [['Pictures of the colony', d.storage.snapshots], ['Saves before an advance', d.storage.checkpoints], ['Final save', d.storage.saves], ['Everything else', d.storage.records], ['In all', d.storage.all]].map(([k, v]) => [h('dt', {}, k), h('dd', {}, size(v))])),
      d.checkpoints.length ? h('ul.plainlist', {}, d.checkpoints.map(c => h('li', {}, `Save ${c.number}, before turn ${c.turn} went on, ${seconds(c.simulated_seconds_left)} left, ${size(c.bytes)}, ${c.whole ? 'whole' : 'damaged'}`))) : null, h('p.hint', {}, 'Nothing is deleted by itself, except that only the two newest saves before an advance are kept.'));
  }).catch(() => {});
  return h('div.stack', {}, box, a.state === 'ready' ? null : h('details.card', {}, h('summary', {}, 'Storage'), disk));
}
