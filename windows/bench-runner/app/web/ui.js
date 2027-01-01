// Small helpers for all pages. Everything that comes from a run is put in as text, never as HTML.

export function h(tag, given, ...children) {
  const [name, ...classes] = tag.split('.');
  const e = document.createElement(name || 'div');
  if (classes.length) e.className = classes.join(' ');
  for (const [key, value] of Object.entries(given || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) e.addEventListener(key.slice(2), value);
    else if (key in e && key !== 'list' && key !== 'form' && !key.startsWith('aria')) e[key] = value;
    else e.setAttribute(key, value === true ? '' : value);
  }
  put(e, ...children);
  return e;
}

export function put(e, ...children) {
  for (const c of children.flat(Infinity)) if (c !== undefined && c !== null && c !== false) e.append(c);
  return e;
}

export function fill(e, ...children) {
  e.replaceChildren();
  return put(e, ...children);
}

// Changes the text only if it is another one, so that a selection by the user survives.
export function say(e, text) {
  if (e.textContent !== text) e.textContent = text;
}

export class Refused extends Error {}

export async function api(path, body) {
  let reply, value;
  try {
    reply = await fetch('/api/' + path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-ONI-Bench': '1' }, body: JSON.stringify(body) });
  } catch (e) {
    throw new Refused('The background program does not answer. Start ONI Bench again.');
  }
  try { value = await reply.json(); } catch (e) { value = { error: reply.status === 401 ? 'Open the dashboard again from the tray icon, or pair this device again.' : 'The answer could not be read.' }; }
  if (!reply.ok) throw new Refused(value.error || 'The request failed.');
  return value;
}

export function toast(title, text, bad) {
  const t = h('div.toast' + (bad ? '.bad' : ''), {}, h('strong', {}, title), text ? h('div', {}, text) : null, h('button.plain', { title: 'Close', 'aria-label': 'Close', onclick: () => t.remove() }, '×'));
  document.getElementById('toasts').append(t);
  setTimeout(() => t.remove(), bad ? 15000 : 8000);
}

// Runs what a button does, with the button off meanwhile. Problems are shown.
export function act(work) {
  return async event => {
    const b = event.currentTarget;
    b.disabled = true;
    try { await work(event); } catch (e) { toast('That did not work', e.message, true); if (!(e instanceof Refused)) console.error(e); }
    b.disabled = false;
  };
}

export const none = '—';
export const seed = s => s ? `seed ${s}` : 'seed unknown';
export const count = n => n === null || n === undefined ? none : Math.round(n).toLocaleString('en-US');
export function span(seconds) {
  if (seconds === null || seconds === undefined) return none;
  const s = Math.max(0, Math.round(seconds)), m = Math.floor(s / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min` : m ? `${m}:${String(s % 60).padStart(2, '0')} min` : `${s} s`;
}
export const seconds = n => n === null || n === undefined ? none : `${Math.round(n * 10) / 10} s`;
export const size = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.ceil(n / 1e3)} kB`;
export const date = at => at ? new Date(at * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : none;

export const OUTCOMES = { success: ['good', 'Success'], failure: ['bad', 'Failure'], invalid: ['warn', 'Invalid'], stopped: ['quiet', 'Stopped'] };
export function outcome(o, words) {
  if (!o) return h('span.mark.quiet', {}, none);
  const [kind, name] = OUTCOMES[o.outcome] || ['quiet', o.outcome];
  return h('span.mark.' + kind, { title: words && words[o.reason] || o.reason }, name);
}

// A window over the page. Returns its close function.
export function dialog(title, ...children) {
  const d = h('dialog', {}, h('header', {}, h('h2', {}, title), h('button.plain', { 'aria-label': 'Close', onclick: () => d.close() }, '×')), ...children);
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  d.showModal();
  return () => d.close();
}
