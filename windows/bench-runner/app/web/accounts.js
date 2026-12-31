// Accounts: which sign-ins attempts can use, how much of their included usage is left, and where to pause.
import { act, api, date, dialog, fill, h, toast } from './ui.js';

// The usage windows of an account, with the threshold as a line across each bar.
export function usage(account) {
  const c = account.checked;
  if (!c || !c.windows.length) return null;
  return h('div.windows', {}, c.windows.map(w => {
    const bar = h('i' + (w.used >= account.threshold ? '.full' : '')), line = h('u');
    bar.style.width = `${Math.min(100, Math.max(0, w.used))}%`;
    line.style.left = `${account.threshold}%`;
    const resets = typeof w.resets === 'number' ? w.resets : w.resets ? Date.parse(w.resets) / 1000 : null;
    return h('div', {}, h('span', {}, w.name), h('div.bar', { role: 'img', 'aria-label': `${w.used} percent used, pause at ${account.threshold}` }, bar, account.threshold < 100 ? line : null), h('span.n', {}, `${Math.round(w.used)} %`), h('small', {}, resets ? `resets ${date(resets)}` : ''));
  }));
}

export function state(account) {
  const c = account.checked;
  if (!c) return h('span.mark.quiet', {}, 'Not checked yet');
  if (c.problem) return h('span.mark.warn', {}, 'Cannot be used now');
  return h('span.mark.good', {}, 'Ready');
}

export function open(page) {
  const list = h('div'), name = h('input', { maxLength: 80, placeholder: 'Such as Work or Personal' }), provider = h('select', {}, h('option', { value: 'codex' }, 'Codex'), h('option', { value: 'claude' }, 'Claude Code'));
  const add = h('section.card', {}, h('h2', {}, 'Add an account'), h('p', {}, 'It gets a folder of its own, in which the program of the provider keeps the sign-in. Your usual sign-in stays as it is.'),
    h('div.fields', {}, h('label.field', {}, h('span', {}, 'Program'), provider), h('label.field', {}, h('span', {}, 'Name'), name)),
    h('button', { onclick: act(async () => { const a = await api('accounts', { provider: provider.value, name: name.value }); name.value = ''; await api(`accounts/${a.id}/signin`, {}); signing(a); }) }, 'Add and sign in'));
  page.append(h('h1', {}, 'Accounts'), h('p.hint.lead', {}, 'Attempts use only the usage that is included in the subscription, never usage credits or an API key. An account that could be charged is not used at all. Checking asks the program of the provider and no model.'), list, add);
  let shown = '', here = true;

  function signing(a) {
    toast('Sign in in the new window', `${a.program} asks you there. Come back afterwards and check the account.`);
  }

  function card(a) {
    const c = a.checked, post = (what, body = {}) => api(`accounts/${a.id}/${what}`, body);
    const limit = h('input', { type: 'number', min: 1, max: 100, step: 1, value: a.threshold, disabled: !here, 'aria-label': `Threshold for ${a.name}` });
    limit.addEventListener('change', act(async () => { if (limit.reportValidity()) await post('threshold', { threshold: Number(limit.value) }); }));
    const note = c && c.problem ? h('p.note.warn', {}, sentence(c.problem)) : null;
    return h('section.card', {}, h('div.row', {}, h('div', {}, h('h2', {}, a.name), h('p', {}, state(a), h('span.quiet', {}, ` · ${a.program}${c && c.plan ? ` · ${c.plan} plan` : ''}${c ? ` · checked ${date(c.at)}` : ''}`))),
      h('div.buttons', {}, h('button', { onclick: act(async () => { await post('check'); }) }, 'Check'),
        here && !a.usual ? h('button', { onclick: act(async () => { await post('signin'); signing(a); }) }, 'Sign in') : null,
        here && !a.usual ? h('button', { onclick: () => remove(a) }, 'Remove') : null)),
      note, here && c && c.other ? h('button', { onclick: act(async () => { await post('confirm'); }) }, 'Yes, use the account that is signed in now') : null, usage(a),
      h('label.check.limit', {}, 'Pause at', limit, h('span', {}, '% of the included usage in any window. All other use of the account counts too. A change applies when an attempt starts or is resumed.')));
  }

  function remove(a) {
    const close = dialog(`Remove ${a.name}?`, h('p', {}, 'It disappears from this list. Finished attempts stay. The folder with the sign-in is kept until you delete it.'),
      h('div.buttons', {}, h('button.danger', { onclick: act(async () => { const got = await api(`accounts/${a.id}/remove`, {}); close(); toast('Removed', `The sign-in is still in ${got.folder}`); }) }, 'Remove'), h('button', { onclick: () => close() }, 'Keep it')));
  }

  return {
    update(now) {
      const key = JSON.stringify([now.accounts, now.here]);
      if (key === shown || list.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
      shown = key;
      here = now.here;
      add.hidden = !here;
      fill(list, now.accounts.map(card));
    }
  };
}

export const sentence = text => text[0].toUpperCase() + text.slice(1) + (/[.!?]$/.test(text) ? '' : '.');
