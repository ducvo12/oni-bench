// The queue on the home page: attempts that begin one after another.
import { act, api, fill, h } from './ui.js';
import { sentence } from './accounts.js';

export function queue() {
  const element = h('section');
  let shown = '';
  return { element, update(q, active) {
    const key = JSON.stringify([q, Boolean(active)]);
    if (key === shown) return;
    shown = key;
    element.hidden = !q.items.length && !q.why;
    const turn = on => act(async () => { await api('queue', { on }); });
    const move = (id, to) => act(async () => { await api('queue/move', { id, to }); });
    const state = q.on ? q.starting ? 'Starting the next attempt' : active ? 'Goes on when the running attempt is over' : 'Running' : q.why ? sentence(q.why) : 'Starts when you say so';
    fill(element, h('div.row', {}, h('div', {}, h('h2', {}, 'Queue'), h('p' + (q.why && !q.on ? '.note.warn' : '.stage'), {}, state)),
      h('div.buttons', {}, q.decision && !q.on ? h('a.button.primary', { href: '#/attempt/' + q.decision }, 'Decide') : null,
        q.on ? h('button', { onclick: turn(false) }, 'Pause the queue') : q.items.length ? h('button' + (q.decision ? '' : '.primary'), { disabled: Boolean(q.decision), onclick: turn(true) }, q.why ? 'Continue' : 'Start the queue') : null)),
      q.items.length ? h('ol.queue', {}, q.items.map((a, n) => h('li', {}, h('a', { href: '#/attempt/' + a.id }, a.name), h('span.buttons', {},
        h('button.plain', { title: 'Earlier', 'aria-label': `${a.name}: earlier`, disabled: !n, onclick: move(a.id, n - 1) }, '↑'), h('button.plain', { title: 'Later', 'aria-label': `${a.name}: later`, disabled: n === q.items.length - 1, onclick: move(a.id, n + 1) }, '↓'),
        h('button.plain', { title: 'Take out of the queue', 'aria-label': `${a.name}: take out of the queue`, onclick: act(async () => { await api('queue/remove', { id: a.id }); }) }, '×'))))) : null);
  } };
}
