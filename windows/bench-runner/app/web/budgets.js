// The strip with what is left of the three budgets
import { count, h, none, say, seconds, span } from './ui.js';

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

// What was left at a point of the time line. known: the tokens and the real time that were used by then
export const remaining = (s, p, known) => p && { simulation_seconds_remaining: Math.max(0, s.game_seconds - p.simulated_seconds), tokens_remaining: Math.max(0, s.tokens - (known.tokens || 0)), wall_seconds_remaining: Math.max(0, s.wall_minutes * 60 - (known.wall || 0)) };
