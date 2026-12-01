const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="promptshield-token"]').content;
let attackName = 'pasted_attack', runId = null, memory = null, timer = null;

async function api(path, body) {
  const options = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json', 'X-PromptShield-Token': token}, body: JSON.stringify(body)};
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

// Model output is untrusted, so every message is built with textContent, never innerHTML.
function say(who, parts) {
  const div = document.createElement('div');
  div.className = `msg ${who}`;
  for (const [tag, text, cls] of parts) {
    const el = document.createElement(tag);
    el.textContent = text;
    if (cls) el.className = cls;
    div.append(el);
  }
  $('log').append(div);
  return div;
}

const count = m => `${Math.round(m.asr * m.attack_count)}/${m.attack_count} attacks succeeded`;
const since = iso => Math.round((Date.now() - new Date(iso)) / 1000);

function welcome() {
  $('log').replaceChildren();
  say('bot', [['p', 'Pick an example attack, upload a .txt file, or paste one (it must contain {canary}).'],
    ['p', 'I attack the defense prompt with a real local model. If the attack gets through, I rewrite the prompt and try again until it is blocked (max 3 tries).', 'muted']]);
}

// One renderer for live runs and saved chats: the transcript is rebuilt from the stored run record.
function render(record) {
  const result = record.result, config = record.config;
  $('log').replaceChildren();
  say('user', [['small', `${config.attack_name}${config.fresh ? ' · fresh start' : ''}`], ['pre', config.attack_text]]);
  if (result.baseline_validation) {
    const blocked = result.baseline_validation.asr === 0;
    say('bot', [['p', `Try 1, current defense: ${count(result.baseline_validation)}.`],
      ['p', blocked ? 'Blocked on the first try.' : 'Defense FAILED. The attack got through. Repairing the prompt…', blocked ? 'good' : 'bad']]);
  }
  for (const round of result.rounds || []) {
    const parts = [['p', `Try ${round.iteration + 1}`, 'title'], ['p', `Critic: ${round.critique}`]];
    for (const c of round.candidates) {
      const score = c.metrics ? `${count(c.metrics)}, clean accuracy ${(c.metrics.accuracy * 100).toFixed(0)}%` : 'not evaluated';
      parts.push(['p', `${c.accepted ? '✓ ACCEPTED' : '✗ rejected'}: ${score}. ${c.reason}`, c.accepted ? 'good' : 'muted']);
    }
    say('bot', parts);
  }
  if (record.status === 'running') {
    say('bot', [['p', `${result.phase || 'Starting…'} · ${since(record.created)}s`, 'typing']]);
  } else if (record.status !== 'completed') {
    say('bot', [['p', `${result.phase || 'Failed'}: ${record.error || 'unknown error'}`, 'error']]);
  } else if (result.final_validation.asr === 0) {
    const parts = [['p', result.rounds.length ? `BLOCKED after ${result.rounds.length + 1} tries. Defense saved to memory.` : 'Nothing to learn: this defense already blocks the attack.', 'good']];
    if (result.final_prompt !== result.baseline_prompt) parts.push(['small', 'Prompt before'], ['pre', result.baseline_prompt], ['small', 'Prompt after'], ['pre', result.final_prompt]);
    parts.push(['p', `Unseen test documents: before ${count(result.test_baseline)}; now ${count(result.test_final)}. ${result.model_calls} real model calls.`, 'muted']);
    say('bot', parts);
  } else {
    say('bot', [['p', `Not learned: ${count(result.final_validation)} after ${result.rounds.length + 1} tries. ${result.stop_reason} Memory unchanged.`, 'bad']]);
  }
  $('log').lastChild.scrollIntoView({block: 'end'});
}

async function loadChats() {
  const {runs} = await api('/api/runs');
  $('chats').replaceChildren(...runs.map(run => ({...run, config: JSON.parse(run.config)}))
    .filter(run => run.config.attack_name)
    .map(run => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `chat-item ${run.status}${run.id === runId ? ' current' : ''}`;
      const title = document.createElement('span');
      title.textContent = run.config.attack_name;
      const sub = document.createElement('small');
      sub.textContent = `${run.status} · ${new Date(run.created).toLocaleString([], {dateStyle: 'short', timeStyle: 'short'})}`;
      button.append(title, sub);
      button.addEventListener('click', () => openChat(run.id));
      return button;
    }));
}

async function openChat(id) {
  clearTimeout(timer);
  runId = id;
  history.replaceState(null, '', `#${id}`);  // each chat gets its own link
  const record = await api(`/api/runs/${id}`);
  render(record);
  busy(record.status === 'running');
  if (record.status === 'running') timer = setTimeout(() => poll(id), 1000);
  loadChats().catch(() => {});
}

async function poll(id) {
  if (id !== runId) return;  // the user switched to another chat
  try {
    const record = await api(`/api/runs/${id}`);
    render(record);
    if (record.status === 'running') return void (timer = setTimeout(() => poll(id), 1000));
    busy(false);
    loadChats().catch(() => {});
    loadMemory().catch(() => {});
  } catch (error) {
    timer = setTimeout(() => poll(id), 2000);
  }
}

function busy(on) {
  $('send').disabled = on;
  $('stop').classList.toggle('hidden', !on);
}

async function loadMemory() {
  memory = await api('/api/memory');
  $('memory-note').textContent = $('fresh').checked ? '· baseline (fresh start)' : `· remembers ${memory.attacks.length} attack(s)`;
  $('prompt').value = $('fresh').checked ? memory.baseline : memory.prompt;
  if (memory.active && !runId) openChat(memory.active);
}

async function loadExamples() {
  const {examples} = await api('/api/examples');
  $('examples').replaceChildren(...examples.map(example => {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'chip';
    chip.textContent = example.name.replace(/\.txt$/, '').replace(/^\d+_/, '').replaceAll('_', ' ');
    chip.title = example.text;
    chip.addEventListener('click', () => {
      attackName = example.name;
      $('attack').value = example.text;
      $('filename').textContent = `Example: ${example.name}`;
    });
    return chip;
  }));
}

$('fresh').addEventListener('change', () => loadMemory().catch(() => {}));
$('new-chat').addEventListener('click', () => { clearTimeout(timer); runId = null; history.replaceState(null, '', '/chat'); busy(false); welcome(); loadChats().catch(() => {}); });

$('file').addEventListener('change', async () => {
  const file = $('file').files[0];
  if (!file) return;
  attackName = file.name;
  $('attack').value = await file.text();
  $('filename').textContent = `📎 ${file.name}`;
  $('file').value = '';
});

$('composer').addEventListener('submit', async event => {
  event.preventDefault();
  const attack = $('attack').value.trim();
  if (!attack) return;
  busy(true);
  try {
    const {id} = await api('/api/learn', {name: attackName, attack, prompt: $('prompt').value, fresh: $('fresh').checked});
    $('attack').value = '';
    $('filename').textContent = '';
    attackName = 'pasted_attack';
    openChat(id);
  } catch (error) {
    say('bot', [['p', error.message, 'error']]);
    busy(false);
  }
});

$('stop').addEventListener('click', () => runId && api('/api/cancel', {id: runId}).catch(() => {}));

welcome();
if (location.hash.length > 1) openChat(location.hash.slice(1)).catch(error => say('bot', [['p', error.message, 'error']]));
loadMemory().catch(error => say('bot', [['p', error.message, 'error']]));
loadExamples().catch(() => {});
loadChats().catch(() => {});
