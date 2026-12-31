// Before the page is drawn, so that it does not flash in the other colours.
(function () {
  let chosen = 'system';
  try { chosen = localStorage.getItem('theme') || 'system'; } catch (e) { /* no storage */ }
  if (chosen === 'light' || chosen === 'dark') document.documentElement.dataset.theme = chosen;
})();
