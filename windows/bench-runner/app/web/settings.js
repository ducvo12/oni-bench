// Settings: notifications, the start save, and what is still missing for a live attempt.
import { act, api, fill, h, toast } from './ui.js';

export const EVENTS = { attempt_completed: 'An attempt is over', queue_completed: 'The queue is done', technical_failure: 'A technical failure', usage_hold: 'A hold because of subscription usage',
  waiting_advance: 'An attempt waits before an advance', low_disk: 'Low disk space', milestone: 'Milestones in the colony' };

// This choice belongs to the browser, not to the program.
export function inBrowser() {
  try { return 'Notification' in window && Notification.permission === 'granted' && localStorage.getItem('notify') === 'yes'; } catch (e) { return false; }
}

export function open(page) {
  const events = h('div.checks'), checks = h('ul.setup'), disk = h('input', { type: 'number', min: 0, max: 10000, step: 1 });
  let known = false;
  const here = h('input', { type: 'checkbox', checked: inBrowser(), onchange: async () => {
    if (here.checked && 'Notification' in window && await Notification.requestPermission() === 'granted') localStorage.setItem('notify', 'yes');
    else { if (here.checked) toast('Not allowed', 'The browser does not allow notifications for this page.', true); localStorage.removeItem('notify'); here.checked = false; }
  } });
  const field = (label, input) => h('label.field', {}, h('span', {}, label), input);
  const name = h('input', { value: 'first-night' }), file = h('input', { placeholder: 'C:\\…\\my colony.sav', size: 50 }), seed = h('input', { placeholder: 'V-SNDST-C-…' }), people = h('input', { type: 'number', min: 1, max: 100, value: 3 });
  const look = async () => {
    fill(checks, h('li.quiet', {}, 'Checking…'));
    fill(checks, (await api('setup')).map(c => h('li', {}, h('span.mark.' + (c.ok ? 'good' : 'warn'), {}, c.ok ? 'Ready' : 'Missing'), h('strong', {}, c.name), h('span', {}, c.text))));
  };
  page.append(h('h1', {}, 'Settings'),
    h('section.card', {}, h('h2', {}, 'Setup'), h('p.hint', {}, 'What a live attempt needs. This check starts neither ONI nor an agent.'), checks, h('button', { onclick: act(look) }, 'Check again')),
    h('section.card', {}, h('h2', {}, 'Start save'), h('p.hint', {}, 'The file is copied and the copy is pinned by its hash. Your own save is not changed. Every attempt begins with the same copy, and a name is never replaced.'),
      h('div.fields', {}, field('Name', name), field('File', file), field('Seed', seed), field('Duplicants', people)),
      h('button', { onclick: act(async () => { await api('saves', { name: name.value, file: file.value, seed: seed.value, duplicants: Number(people.value) }); toast('Registered', name.value); await look(); }) }, 'Register')),
    h('section.card', {}, h('h2', {}, 'Notifications'), h('p.hint', {}, 'They appear here and, while the tray icon is there, on the Windows desktop. The agent never learns of them.'), events,
      h('div.fields', {}, field('Warn below this many GB of free disk space', disk)), h('label.check', {}, here, 'Also show them as notifications of this browser')));
  disk.addEventListener('change', act(async () => { await api('settings', { low_disk_gb: Number(disk.value) }); }));
  look().catch(e => fill(checks, h('li', {}, e.message)));
  return {
    update(state) {
      if (known) return;
      known = true;
      disk.value = state.settings.low_disk_gb;
      fill(events, Object.entries(EVENTS).map(([key, text]) => {
        const box = h('input', { type: 'checkbox', checked: state.settings.notifications[key] });
        box.addEventListener('change', act(async () => { await api('settings', { notifications: { [key]: box.checked } }); }));
        return h('label.check', {}, box, text);
      }));
    }
  };
}
