// New benchmark: what an attempt is made of. The defaults are those of the benchmark, and whatever differs from them is marked.
import { act, api, count, fill, h, span, toast } from './ui.js';
import { EVENTS } from './settings.js';
import { sentence, usage } from './accounts.js';

const NAMES = ['game_seconds', 'tokens', 'wall_minutes'];

export function open(page, [from]) {
  const box = h('div.quiet', {}, 'Loading…');
  page.append(h('h1', {}, 'New benchmark'), box);
  draw(box, from).catch(e => fill(box, h('p.note.warn', {}, e.message)));
}

function range([low, high]) {
  return Array.from({ length: high - low + 1 }, (_, n) => low + n);
}

async function draw(box, from) {
  const choices = await api('choices');
  const benchmarks = choices.benchmarks;
  let own = benchmarks[0];
  const inputs = {}, marks = {};
  const pick = (options, value) => h('select', {}, options.map(([v, t]) => h('option', { value: v, selected: v === value }, t)));
  const mark = (key, input) => {
    inputs[key] = input;
    marks[key] = h('span.changed', { hidden: true }, 'changed');
    input.addEventListener('input', update);
    return marks[key];
  };
  const field = (key, label, input, hint) => h('label.field', {}, h('span', {}, label, mark(key, input)), input, hint ? h('small', {}, hint) : null);
  const number = key => h('input', { type: 'number', min: choices.ranges[key][0], max: choices.ranges[key][1], step: 1, required: true });

  const benchmark = pick(benchmarks.map(b => [b.id, b.name]), own.id), name = h('input', { maxLength: 80, required: true });
  const save = pick(choices.saves.length ? choices.saves.map(s => [s.id, s.seed ? `${s.id} (${s.seed})` : s.id]) : [[own.defaults.save, `${own.defaults.save} (not registered)`]]);
  const agent = pick(choices.agents.map(a => [a.id, a.name])), account = h('select'), model = h('select'), offline = h('p.note.warn', { hidden: true }), usageNow = h('div'), effort = h('select'), web = h('input', { type: 'checkbox' }), why = h('small');
  const prompt = h('textarea', { rows: 14, spellcheck: false, maxLength: choices.longest, 'aria-label': 'Prompt' }), actual = h('pre'), about = h('p.note.warn', { hidden: true });
  const inspect = pick([['auto', 'Runs by itself'], ['manual', 'Waits for me']], 'auto');
  const summary = h('dl.summary'), problem = h('p.note.warn', { hidden: true }), presets = h('select', { 'aria-label': 'Preset' }), presetName = h('input', { placeholder: 'Name for a new preset', maxLength: 80, 'aria-label': 'Name for a new preset' });

  const program = () => choices.agents.find(a => a.id === agent.value);

  // The models and accounts of the chosen program. Another program begins with its first model, because none is right for both.
  function agents(wantModel, wantAccount) {
    const p = program();
    fill(model, p.models.map(m => h('option', { value: m.id }, m.name)));
    model.value = wantModel || (p.id === own.defaults.agent ? own.defaults.model : (p.models[0] || {}).id);
    fill(account, choices.accounts.filter(a => a.provider === p.id).map(a => h('option', { value: a.id }, a.name)));
    account.value = wantAccount || p.id;
    offline.hidden = !p.problem;
    offline.textContent = p.problem || '';
  }

  function efforts(wanted) {
    const m = program().models.find(x => x.id === model.value), all = m ? m.efforts : [own.defaults.effort];
    fill(effort, all.map(e => h('option', { value: e }, e)));
    effort.value = [wanted, own.defaults.effort, all[0]].find(e => all.includes(e));
  }

  const speeds = h('select', {}, range(choices.ranges.speed).map(n => h('option', { value: n }, n + '×')));
  const left = h('form.sections', { onsubmit: e => e.preventDefault() },
    h('fieldset', {}, h('legend', {}, 'Benchmark'), h('div.fields', {}, h('label.field', {}, h('span', {}, 'Benchmark'), benchmark), h('label.field', {}, h('span', {}, 'Name of the attempt'), name), field('save', 'Start save', save),
      field('speed', 'Simulation speed', speeds, `This benchmark accepts ${choices.ranges.speed[0]}× to ${choices.ranges.speed[1]}×`))),
    h('fieldset', {}, h('legend', {}, 'Agent'), h('div.fields', {}, field('agent', 'Program', agent), field('account', 'Account', account), field('model', 'Model', model), field('effort', 'Reasoning effort', effort)), usageNow, offline,
      h('label.check', {}, web, h('span', {}, 'Web access', mark('web', web))), why),
    h('fieldset', {}, h('legend', {}, 'Budgets'), h('div.fields', {}, field('game_seconds', 'Simulated seconds', number('game_seconds'), 'Counted from the handoff to the agent'),
      field('tokens', 'Model tokens', number('tokens'), 'Input and output, cached input included'), field('wall_minutes', 'Real minutes', number('wall_minutes')))),
    h('fieldset', {}, h('legend', {}, 'Monitoring'), h('div.fields', {}, h('label.field', {}, h('span', {}, 'Each advance'), inspect, h('small', {}, 'Waiting shows you the orders before time passes. It costs the agent no time, and you can change it during the attempt'))), h('p', {}, 'You are told about: ' + (Object.keys(EVENTS).filter(e => choices.notifications[e]).map(e => EVENTS[e].toLowerCase()).join(', ') || 'nothing') + '.'),
      h('small', {}, h('a', { href: '#/settings' }, 'Change the notifications'), ' for all attempts. The agent never learns of them.')),
    h('fieldset', {}, h('legend', {}, 'Prompt'), about, prompt, h('p.hint', {}, 'The names in braces stand for the budgets: ', NAMES.map((n, i) => [i ? ', ' : '', h('code', {}, `{${n}}`)]), '. The evaluation stays the same whatever the text says.'),
      h('div.buttons', {}, h('button', { type: 'button', onclick: () => { prompt.value = own.prompt; update(); } }, 'Restore the official prompt')), h('details', {}, h('summary', {}, 'What the agent will read'), actual)));

  const right = h('aside.card', {}, h('h2', {}, 'Attempt'), summary, problem,
    h('button.primary', { type: 'button', onclick: act(create) }, 'Create attempt'), h('p.hint', {}, 'Nothing starts yet. You check and approve the live start on the next page.'),
    h('h3', {}, 'Presets'), h('div.stack', {}, presets, h('div.buttons', {}, h('button', { type: 'button', onclick: act(async () => { if (presets.value) use(choices.presets[presets.value]); }) }, 'Use'),
      h('button', { type: 'button', onclick: act(async () => { if (presets.value) { choices.presets = await api('presets/delete', { name: presets.value }); listed(); } }) }, 'Delete')),
    presetName, h('button', { type: 'button', onclick: act(async () => { choices.presets = await api('presets', { name: presetName.value, request: request() }); listed(presetName.value.trim()); toast('Preset saved', presetName.value.trim()); }) }, 'Save as preset')));

  benchmark.addEventListener('input', () => { own = benchmarks.find(b => b.id === benchmark.value); use({ sets: own.defaults, prompt: null }); });
  agent.addEventListener('input', () => { agents(); efforts(own.defaults.effort); update(); });
  model.addEventListener('input', () => { efforts(effort.value); update(); });
  prompt.addEventListener('input', update);
  inspect.addEventListener('input', update);

  function listed(chosen) {
    const all = Object.keys(choices.presets).sort();
    fill(presets, h('option', { value: '' }, all.length ? 'Choose a preset' : 'No presets yet'), all.map(p => h('option', { value: p, selected: p === chosen }, p)));
  }

  function sets() {
    return { save: save.value, agent: agent.value, model: model.value, effort: effort.value, web: web.checked, speed: Number(speeds.value), game_seconds: Number(inputs.game_seconds.value), tokens: Number(inputs.tokens.value),
      wall_minutes: Number(inputs.wall_minutes.value) };
  }

  function request() {
    const text = prompt.value.trim();
    return { benchmark: own.id, sets: sets(), prompt: text === own.prompt ? null : text, account: account.value, inspect: inspect.value };
  }

  function use(given) {
    if (given.benchmark && given.benchmark !== own.id) { own = benchmarks.find(b => b.id === given.benchmark) || own; benchmark.value = own.id; }
    const want = { ...own.defaults, ...given.sets };
    // A save or model that is gone shows up as an empty choice, so that nothing else takes its place unnoticed.
    save.value = want.save;
    agent.value = want.agent;
    agents(want.model, given.account);
    efforts(want.effort);
    web.checked = want.web;
    web.disabled = own.rules.web === true;
    why.textContent = web.disabled ? 'Stays on: the text of this benchmark tells the agent that it can search the web.' : '';
    speeds.value = want.speed;
    inspect.value = given.inspect || 'auto';
    for (const key of NAMES) inputs[key].value = want[key];
    prompt.value = given.prompt || own.prompt;
    if (!name.value) name.value = own.name;
    update();
  }

  function update() {
    const now = sets(), text = prompt.value.trim(), custom = text !== own.prompt;
    for (const key in marks) marks[key].hidden = key === 'account' || now[key] === own.defaults[key];
    const chosen = choices.accounts.find(a => a.id === account.value);
    fill(usageNow, chosen && chosen.checked ? [chosen.checked.problem ? h('p.note.warn', {}, sentence(chosen.checked.problem)) : null, usage(chosen)] : h('p.hint', {}, 'The account is checked before the start.'));
    actual.textContent = text.replace(/\{(game_seconds|wall_minutes)\}/g, (_, k) => now[k]).replace(/\{tokens\}/g, now.tokens.toLocaleString('en-US'));
    const missing = custom ? NAMES.filter(n => own.prompt.includes(`{${n}}`) && !text.includes(`{${n}}`)) : [];
    about.hidden = !custom;
    about.textContent = 'Changed. This attempt will be marked as a custom experiment.' + (missing.length ? ` The text no longer has ${missing.map(m => `{${m}}`).join(' and ')}. Check that it does not promise a different budget.` : '');
    const changed = Object.keys(marks).filter(k => !marks[k].hidden);
    fill(summary, [['Benchmark', own.name], ['Agent', program().name], ['Account', chosen ? chosen.name : 'none'], ['Model', `${now.model || 'none'} · ${now.effort}`], ['Web', now.web ? 'on' : 'off'], ['Simulation', `${now.game_seconds} s at ${now.speed}×`], ['Tokens', count(now.tokens)], ['Real time', span(now.wall_minutes * 60)],
      ['Tools', own.tools], ['Each advance', inspect.value === 'manual' ? 'waits for you' : 'runs by itself'], ['Settings', changed.length ? `${changed.length} changed` : 'official'], ['Prompt', custom ? 'custom' : 'official']].map(([k, v]) => [h('dt', {}, k), h('dd', {}, String(v))]));
  }

  async function create() {
    problem.hidden = true;
    if (!left.reportValidity()) return;
    try {
      const a = await api('attempts', { name: name.value, request: request() });
      location.hash = '#/attempt/' + a.id;
    } catch (e) { problem.textContent = e.message; problem.hidden = false; }
  }

  let first = { sets: own.defaults, prompt: null };
  if (from) {
    const old = await api('attempts/' + from);
    name.value = old.name;
    first = old.request;
  }
  listed();
  use(first);
  fill(box, left, right);
  box.className = 'columns';
}
