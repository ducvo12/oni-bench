// Settings: notifications, the start save, and what is still missing for a live attempt.
import { act, api, date, fill, h, seed, toast } from './ui.js';

export const EVENTS = { attempt_completed: 'An attempt is over', queue_completed: 'The queue is done', technical_failure: 'A technical failure', usage_hold: 'A pause because the included usage is up',
  waiting_advance: 'An attempt waits before an advance', low_disk: 'Low disk space', milestone: 'Milestones in the colony' };

const field = (label, input) => h('label.field', {}, h('span', {}, label), input);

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
  const name = h('input', { value: 'first-night' }), file = h('input', { placeholder: 'C:\\…\\my colony.sav', size: 50 });
  const browse = h('button', { type: 'button', onclick: act(async () => { const got = await api('saves/browse', {}); if (got.file) file.value = got.file; }) }, 'Browse…');
  const look = async () => {
    fill(checks, h('li.quiet', {}, 'Checking…'));
    fill(checks, (await api('setup')).map(c => h('li', {}, h('span.mark.' + (c.ok ? 'good' : 'warn'), {}, c.ok ? 'Ready' : 'Missing'), h('strong', {}, c.name), h('span', {}, c.text))));
  };
  const local = [];
  const only = section => { local.push(section); return section; };
  page.append(h('h1', {}, 'Settings'),
    h('section.card', {}, h('h2', {}, 'Setup'), h('p.hint', {}, 'What a live attempt needs. This check starts neither ONI nor an agent.'), checks, h('button', { onclick: act(look) }, 'Check again')),
    only(h('section.card', {}, h('h2', {}, 'Start save'), h('p.hint', {}, 'The file is copied and the copy is pinned by its hash. Your own save is not changed. Every attempt begins with the same copy, and a name is never replaced. Any colony can be a start. Its seed and its duplicants are read from the file.'),
      h('div.fields', {}, h('div.browse', {}, field('File', file), browse), field('Name', name)),
      h('button', { onclick: act(async () => { const saves = await api('saves', { name: name.value, file: file.value }), made = saves.find(s => s.id === name.value.trim()); toast('Registered', `${made.id}: ${seed(made.seed)}, duplicants: ${made.duplicants}`); await look(); }) }, 'Register'))),
    h('section.card', {}, h('h2', {}, 'Notifications'), h('p.hint', {}, 'They appear here and, while the tray icon is there, on the Windows desktop. The agent never learns of them.'), events,
      h('div.fields', {}, field('Warn below this many GB of free disk space', disk)), h('label.check', {}, here, 'Also show them as notifications of this browser')), only(remote()));
  disk.addEventListener('change', act(async () => { await api('settings', { low_disk_gb: Number(disk.value) }); }));
  look().catch(e => fill(checks, h('li', {}, e.message)));
  return {
    update(state) {
      for (const section of local) section.hidden = !state.here;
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

// Watching and steering from another device of the operator. See app/remote.py for who gets in.
function remote() {
  const on = h('input', { type: 'checkbox' }), host = h('input', { placeholder: 'my-pc.tail1234.ts.net', size: 34, spellcheck: false }), users = h('input', { placeholder: 'you@example.com', size: 34, spellcheck: false }), port = h('input', { type: 'number', min: 1024, max: 65535 });
  const devices = h('ul.devices'), code = h('div'), note = h('p.hint');
  const show = got => {
    on.checked = got.on; host.value = got.host; users.value = got.users.join(', '); port.value = got.port;
    note.textContent = !got.on ? '' : got.listening === got.port ? `Ready for tailscale serve on port ${got.port}.` : `Quit ONI Bench and start it again, so that it uses port ${got.port}.`;
    fill(devices, got.devices.map(d => h('li', {}, h('strong', {}, d.name), h('span.quiet', {}, `paired ${date(d.at)}, last seen ${date(d.seen)}`), h('button', { onclick: act(async () => { fill(devices); const now = await api('remote/drop', { id: d.id }); show({ ...got, ...now }); }) }, 'Remove'))));
  };
  const load = async () => show(await api('remote'));
  load().catch(() => {});
  return h('section.card', {}, h('h2', {}, 'Remote access'), h('p.hint', {}, 'Watch and steer from your own devices through Tailscale Serve. This program opens no port and does not change Tailscale: SETUP.md has the one command to run yourself. Accounts, start saves and these settings stay on this computer.'),
    h('label.check', {}, on, 'Answer requests from Tailscale Serve'),
    h('div.fields', {}, field('Name of this computer in the tailnet', host), field('Login names that may use it', users), field('Local port', port)),
    h('div.buttons', {}, h('button', { onclick: act(async () => { await api('remote', { on: on.checked, host: host.value, users: users.value.split(/[\s,]+/).filter(Boolean), port: Number(port.value) }); await load(); toast('Saved', ''); }) }, 'Save'),
      h('button', { onclick: act(async () => { const got = await api('remote/pair', {}); fill(code, h('p.note', {}, 'Open ', h('strong', {}, `https://${host.value}`), ' on the other device and enter ', h('strong.code', {}, got.code), `. The code is good for one device and ${Math.round(got.seconds / 60)} minutes.`)); }) }, 'Pair a device'),
      h('button', { onclick: act(load) }, 'Refresh')), note, code, devices);
}
