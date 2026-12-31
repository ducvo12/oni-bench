// The only page for a device that is not paired yet.
const problem = document.getElementById('problem');

document.getElementById('form').addEventListener('submit', async event => {
  event.preventDefault();
  problem.hidden = true;
  let text = 'The computer does not answer.';
  try {
    const reply = await fetch('/pair', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-ONI-Bench': '1' }, body: JSON.stringify({ code: document.getElementById('code').value, name: document.getElementById('name').value }) });
    if (reply.ok) { location.replace('/'); return; }
    text = (await reply.json()).error;
  } catch (e) { /* the text above */ }
  problem.textContent = text;
  problem.hidden = false;
});
