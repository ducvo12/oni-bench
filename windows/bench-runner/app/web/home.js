// Home: the attempt that is running, and the recent ones.
import { count, date, fill, h, outcome, seconds, span } from './ui.js';
import { stop } from './attempt.js';
import { budgets } from './budgets.js';
import { queue } from './queue.js';

export function open(page) {
  const active = h('section'), recent = h('section'), low = h('p.note.warn', { hidden: true });
  const line = queue(), decide = h('p.note.warn', { hidden: true });
  page.append(h('h1', {}, 'Benchmarks'), low, decide, active, line.element, recent);
  let shown = '', strip = null;
  return {
    update(state) {
      low.hidden = !state.disk.low;
      low.textContent = `Only ${(state.disk.free / 1e9).toFixed(1)} GB of disk space are left. Runs are kept until you delete them.`;
      const a = state.active, open = state.attempts.find(x => x.decision === 'open');
      decide.hidden = !open;
      if (open && decide.dataset.shown !== open.id) { decide.dataset.shown = open.id; fill(decide, h('strong', {}, `${open.name} had a technical failure. `), h('a', { href: '#/attempt/' + open.id }, 'Decide what happens now')); }
      line.update(state.queue, a);
      if (!a) { strip = null; active.dataset.id = ''; fill(active); }
      else {
        if (active.dataset.id !== a.id) {
          active.dataset.id = a.id;
          strip = budgets();
          fill(active, h('div.card.running', {}, h('div.row', {}, h('div', {}, h('h2', {}, a.name), h('p.stage')), h('div.buttons', {}, h('a.button', { href: '#/attempt/' + a.id }, 'Open'),
            h('button', { onclick: () => stop(a.id) }, 'Stop'))), strip.element));
        }
        active.querySelector('.stage').textContent = a.stopping ? 'Stopping' : a.stage;
        active.firstChild.classList.toggle('held', Boolean(a.hold));
        strip.update(a);
      }
      const key = JSON.stringify(state.attempts.map(x => [x.id, x.state, x.outcome, x.queued]));
      if (key === shown) return;
      shown = key;
      fill(recent, h('h2', {}, 'Recent attempts'), state.attempts.length ? [table(state.attempts.slice(0, 20)), h('p.more', {}, h('a', { href: '#/history' }, 'All attempts, compare and export'))] : h('div.empty', {}, h('p', {}, 'No attempts yet.'), h('a.button.primary', { href: '#/new' }, 'New benchmark')));
    }
  };
}

function table(attempts) {
  const go = a => () => { location.hash = '#/attempt/' + a.id; };
  return h('div.scroll', {}, h('table.runs', {}, h('thead', {}, h('tr', {}, ['Attempt', 'Outcome', 'Model', 'Simulated', 'Real time', 'Tokens', 'Created'].map((t, n) => h('th' + (n > 2 && n < 6 ? '.n' : ''), {}, t)))),
    h('tbody', {}, attempts.map(a => {
      const r = a.result || {};
      return h('tr', { onclick: go(a) }, h('td', {}, h('a', { href: '#/attempt/' + a.id }, a.name), a.custom ? h('span.tag', { title: 'The prompt was changed' }, 'Custom') : null),
        h('td', {}, a.state === 'over' ? outcome(a.outcome) : h('span.mark.quiet', {}, a.state === 'running' ? 'Running' : a.queued ? 'In the queue' : 'Not started')),
        h('td', {}, `${a.settings.model} · ${a.settings.effort}`), h('td.n', {}, seconds(r.simulated_seconds)), h('td.n', {}, span(r.wall_seconds)), h('td.n', {}, count(r.tokens)), h('td', {}, date(a.created)));
    }))));
}
