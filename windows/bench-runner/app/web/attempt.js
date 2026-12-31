// One attempt: approval, budgets, controls and what the agent does.
import { act, api, count, date, dialog, fill, h, none, outcome, put, say, seconds, span } from './ui.js';
import { sentence, usage } from './accounts.js';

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
  const head = h('div.row'), body = h('div'), feed = activity(id);
  page.append(head, body);
  let shown = '', strip = null, words = {}, last = null;
  api('choices').then(c => { words = c.words; shown = ''; if (last) draw(last); }).catch(() => {});

  function draw(a) {
    last = a;
    const key = JSON.stringify([a.state, a.stopping, a.dirty, a.notice, a.hold, a.queued, a.decision]);
    if (key !== shown) {
      shown = key;
      strip = a.state === 'running' ? budgets() : null;
      const post = what => act(async () => { await api(`attempts/${id}/${what}`, {}); });
      fill(head, h('div', {}, h('h1', {}, a.name, a.custom ? h('span.tag', {}, 'Custom prompt') : null), h('p.stage')), h('div.buttons', {},
        a.state === 'running' && !a.hold ? h('button.danger', { disabled: a.stopping, onclick: () => stop(id) }, a.stopping ? 'Stopping' : 'Stop') : null,
        h('a.button', { href: '#/new/' + id }, 'Duplicate')));
      fill(body);
      if (a.state === 'ready') put(body, a.queued ? queued(a) : approval(a));
      if (a.hold) put(body, onHold(a));
      if (a.decision === 'open' && !a.dirty) put(body, decision(a));
      if (a.notice) put(body, h('section.card.attention', {}, h('h2', {}, 'ONI shows a notice about mods'), h('pre', {}, a.notice), h('button.primary', { onclick: post('acknowledge') }, 'I have read it, continue')));
      if (a.dirty) put(body, h('section.card.attention', {}, h('h2', {}, 'ONI was still open at the end'), h('p', {}, 'Close Oxygen Not Included. Then clean up, which takes the helper out of its mod folder.'), h('button', { onclick: post('cleanup') }, 'Clean up')));
      if (strip) put(body, h('section', {}, strip.element));
      if (a.next || a.after) put(body, h('p.note', {}, a.next ? 'Started again as ' : 'This is a new start of ', h('a', { href: '#/attempt/' + (a.next || a.after) }, 'another attempt'), '.'));
      if (a.state === 'over') put(body, result(a, words));
      if (a.state !== 'ready') put(body, feed.element);
      put(body, configuration(a));
    }
    say(head.querySelector('.stage'), a.state === 'over' ? `Ended ${date(a.ended)}` : a.stopping ? 'Stopping' : a.stage);
    if (strip) strip.update(a);
  }

  return {
    async update(state) {
      const a = state.attempts.find(x => x.id === id);
      if (!a) { if (!last) fill(body, h('p.note.warn', {}, 'There is no such attempt.')); return; }
      draw(a);
      if (a.state !== 'ready') await feed.more();
    },
    close: feed.close
  };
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
  const s = a.settings, text = h('pre', {}, '…'), box = h('details.card', { open: a.state === 'ready' }, h('summary', {}, 'Settings and prompt'),
    h('dl.summary', {}, [['Benchmark', a.benchmark], ['Start save', s.save], ['Account', a.account], ['Model', `${s.model} · ${s.effort}`], ['Web', s.web ? 'on' : 'off'], ['Simulation', `${s.game_seconds} s at ${s.speed}×`], ['Tokens', count(s.tokens)], ['Real time', span(s.wall_minutes * 60)]]
      .map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])), h('h3', {}, a.custom ? 'Prompt (custom)' : 'Prompt (official)'), text);
  api('attempts/' + a.id).then(d => { text.textContent = d.prompt; }).catch(() => {});
  return box;
}

// ---- the activity
const OFF = new Set(['tool_result', 'script', 'script_ended', 'file_version', 'file_deleted']);        // shown with the call that they belong to

function activity(id) {
  const list = h('ol.activity'), element = h('section', {}, h('h2', {}, 'Activity'), list), calls = new Map();
  let after = 0, busy = false, closed = false;

  function add(e) {
    if (e.event === 'tool_result') { const c = calls.get(e.call); if (c) c.done(e); return; }
    if (OFF.has(e.event)) return;
    const row = line(id, e);
    if (e.event === 'tool_call') calls.set(e.seq, row);
    const parent = e.within && calls.get(e.within);
    (parent ? parent.inner : list).append(row.element);
  }

  return { element, close() { closed = true; }, async more() {
    if (busy || closed) return;
    busy = true;
    try {
      for (let more = true; more && !closed;) {
        const got = await api(`attempts/${id}/activity?after=${after}`);
        const stay = list.children.length > 12 && window.innerHeight + window.scrollY >= document.body.scrollHeight - 80;
        for (const e of got.events) { after = e.seq; add(e); }
        if (got.events.length && stay) window.scrollTo(0, document.body.scrollHeight);
        more = got.more;
      }
    } finally { busy = false; }
  } };
}

const brief = value => { const t = typeof value === 'string' ? value : JSON.stringify(value); return t === '{}' ? '' : t.length > 160 ? t.slice(0, 160) + '…' : t; };
const total = t => (t.inputTokens || 0) + (t.outputTokens || 0);

function words(e) {
  switch (e.event) {
    case 'attempt': return ['Attempt', 'The colony is ready'];
    case 'turn_started': return ['Agent', `${e.model} · ${e.effort} got the prompt`];
    case 'agent_message': return ['Message', e.text];
    case 'reasoning_summary': return ['Reasoning', (e.summary || []).map(s => typeof s === 'string' ? s : s.text || '').join(' ')];
    case 'web_search': return ['Web', e.query || brief(e.action || '')];
    case 'model_reply': return ['Tokens', `${count(total(e.tokens))} for a reply, ${count(total(e.used))} in all`];
    case 'tool_call': return [e.tool, brief(e.arguments || {})];
    case 'call_declined': return ['Declined', `${e.tool}: ${e.why}`];
    case 'interval': return ['Time', `${seconds(e.elapsed)} passed, ${e.reason}. ${(e.happened || []).length} events`];
    case 'unanswered': return ['No answer', e.tool];
    case 'outcome': return ['End', e.ending ? e.ending.reason.replace(/_/g, ' ') : 'unknown'];
    default: return [e.event.replace(/_/g, ' '), ''];
  }
}

function line(id, e) {
  const [label, text] = words(e), state = h('span.answer'), inner = h('ol'), whole = h('pre', { hidden: true });
  let answer = null;
  const toggle = async () => {
    whole.hidden = !whole.hidden;
    more.setAttribute('aria-expanded', String(!whole.hidden));
    if (whole.hidden || whole.textContent) return;
    try {
      const parts = [await api(`attempts/${id}/activity/${e.seq}`)];
      if (answer) parts.push(await api(`attempts/${id}/activity/${answer.seq}`));
      whole.textContent = parts.map(p => JSON.stringify(p, null, 2)).join('\n\n');
    } catch (problem) { whole.textContent = ''; whole.hidden = true; }
  };
  const more = h('button.plain.line', { 'aria-expanded': 'false', onclick: toggle },
    h('time', { title: `Simulated time. Turn ${e.turn || none}` }, typeof e.simulated_seconds === 'number' ? `${Math.round(e.simulated_seconds)} s` : ''), h('b', {}, label), h('span.what', {}, text), state);
  return { element: h('li.e-' + e.event, {}, more, whole, inner), inner, done(r) {
    answer = r;
    if (r.failed) { more.parentElement.classList.add('failed'); state.textContent = 'failed: ' + brief(r.answer || ''); } else state.textContent = r.withheld ? 'the attempt ended' : '';
  } };
}
