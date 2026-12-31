// The frame around the pages: address, navigation, theme, the state that is asked for every second, and notifications.
import { api, fill, h, say, toast } from './ui.js';
import * as home from './home.js';
import * as form from './form.js';
import * as attempt from './attempt.js';
import * as history from './history.js';
import * as accounts from './accounts.js';
import * as settings from './settings.js';

const PAGES = [['', 'Home', home], ['new', 'New benchmark', form], ['history', 'History', history], ['accounts', 'Accounts', accounts], ['settings', 'Settings', settings]];
const page = document.getElementById('page'), nav = document.getElementById('nav'), now = document.getElementById('now');
let current = null, state = null, seen = null, lost = false;

function route() {
  const [name, ...rest] = location.hash.replace(/^#\/?/, '').split('/');
  const found = name === 'attempt' ? [null, 'Attempt', attempt] : name === 'compare' ? ['history', 'Compare Runs', history.compared] : PAGES.find(p => p[0] === name) || PAGES[0];
  if (current && current.close) current.close();
  for (const a of nav.children) a.setAttribute('aria-current', a.dataset.name === found[0] ? 'page' : 'false');
  document.title = found[1] + ' · ONI Bench';
  page.className = 'page-' + (name || 'home');
  fill(page);
  current = found[2].open(page, rest.map(decodeURIComponent)) || {};
  if (state && current.update) current.update(state);
  window.scrollTo(0, 0);
}

async function notifications() {
  const got = await api('notifications?after=' + seen);
  seen = got.last;
  for (const n of got.items) {
    toast(n.title, n.text, n.event === 'technical_failure' || n.event === 'low_disk');
    if (settings.inBrowser() && document.hidden) new Notification(n.title, { body: n.text, tag: 'oni-bench-' + n.id });
  }
}

async function poll() {
  try {
    state = await api('overview');
    if (seen === null) seen = state.notified;
    if (state.notified !== seen) await notifications();
    const a = state.active;
    now.hidden = !a;
    if (a) { now.href = '#/attempt/' + a.id; say(now, `${a.name} · ${a.stage}`); }
    if (current.update) current.update(state);
    if (lost) toast('Connected again', '');
    lost = false;
  } catch (e) {
    if (!lost) toast('No connection', e.message, true);
    lost = true;
  }
  document.body.classList.toggle('lost', lost);
  setTimeout(poll, lost ? 3000 : 1000);
}

for (const [name, title] of PAGES) nav.append(h('a', { href: '#/' + name, 'data-name': name }, title));
const theme = document.getElementById('theme');
theme.value = document.documentElement.dataset.theme || 'system';
theme.addEventListener('change', () => {
  if (theme.value === 'system') delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme.value;
  localStorage.setItem('theme', theme.value);
  window.dispatchEvent(new Event('themechange'));
});
window.addEventListener('hashchange', route);
route();
poll();
