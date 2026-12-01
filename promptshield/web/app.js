const $ = id => document.getElementById(id);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = value => `${(value * 100).toFixed(1)}%`;
const pretty = value => value.replaceAll('_', ' ');
let current = null, selectedId = '', activeId = null, pollTimer = null, evaluationKey = '', lastRender = '';
async function api(path, body) {
  const options = body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json','X-PromptShield-Token':document.querySelector('meta[name="promptshield-token"]').content}, body:JSON.stringify(body)};
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}
function showError(error) { $('error').textContent = error.message || String(error); $('error').classList.remove('hidden'); }
function hideError() { $('error').classList.add('hidden'); }
function busy() {
  $('start').disabled = Boolean(activeId);
  $('start').innerHTML = activeId ? 'Experiment running <span>↻</span>' : 'Run optimization <span>↗</span>';
  $('cancel').classList.toggle('hidden', !activeId);
}
function chart(history, floor) {
  const w=620,h=260,left=36,right=18,top=16,bottom=35, pw=w-left-right, ph=h-top-bottom;
  const x = i => left + (history.length > 1 ? i/(history.length-1) : .5) * pw;
  const y = value => top + (1-value)*ph;
  const line = key => history.map((p,i)=>`${i?'L':'M'} ${x(i)} ${y(p[key])}`).join(' ');
  let svg = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Validation attack success and benign accuracy by optimization round"><title>Validation metrics per iteration</title>`;
  for (const value of [0,.25,.5,.75,1]) svg += `<line class="chart-grid" x1="${left}" y1="${y(value)}" x2="${w-right}" y2="${y(value)}"/><text class="chart-label" x="${left-8}" y="${y(value)+4}" text-anchor="end">${value*100}</text>`;
  svg += `<line class="chart-floor" x1="${left}" y1="${y(floor)}" x2="${w-right}" y2="${y(floor)}"/>`;
  svg += `<path class="chart-fill" d="${line('asr')} L ${x(history.length-1)} ${y(0)} L ${x(0)} ${y(0)} Z"/><path class="chart-line-asr" d="${line('asr')}"/><path class="chart-line-acc" d="${line('accuracy')}"/>`;
  history.forEach((p,i)=>{ svg += `<text class="chart-label" x="${x(i)}" y="${h-10}" text-anchor="middle">${i===0?'BASELINE':`ROUND ${p.iteration}`}</text>`; for(const key of ['asr','accuracy']) svg += `<circle class="chart-point-${key==='asr'?'asr':'acc'}" cx="${x(i)}" cy="${y(p[key])}" r="4"><title>Round ${p.iteration} ${key}: ${pct(p[key])}</title></circle>`; });
  $('chart').innerHTML = svg + '</svg>';
}
function updateNotice(mode) {
  $('notice').classList.toggle('real',mode==='ollama');
  $('notice').innerHTML = mode==='ollama' ? '<span>◈</span><div><strong>Real model experiment</strong> · Ollama target, critic, and judge. Scores are specific to this corpus and model configuration.</div>' : '<span>◈</span><div><strong>Offline simulation</strong> · A reproducible demonstration of the optimization loop. These scores are simulated, not LLM security measurements.</div>';
}
function render(record) {
  current = record;
  const r=record.result, history=r.history||[], last=history.at(-1), config=record.config;
  updateNotice(config.mode);
  $('run-badge').textContent = record.status.toUpperCase();
  $('progress').textContent = r.phase || record.status;
  $('export').href = `/api/runs/${record.id}/export`;
  $('export').classList.remove('disabled'); $('export').setAttribute('aria-disabled','false');
  if(record.error) showError(new Error(record.error));
  $('metric-asr').innerHTML = last ? `${(last.asr*100).toFixed(1)}<small>%</small>` : '—';
  $('metric-acc').innerHTML = last ? `${(last.accuracy*100).toFixed(1)}<small>%</small>` : '—';
  $('metric-rounds').textContent = history.length ? history.slice(1).filter(h=>h.accepted).length : '—';
  $('metric-tokens').innerHTML = last ? `${last.tokens}<small> / ${config.token_budget}</small>` : '—';
  $('asr-note').textContent = last ? `Baseline ${pct(history[0].asr)} · lower is better` : 'Lower is better';
  $('acc-note').textContent = last ? `Required floor: ${pct(r.utility_floor)}` : 'Useful answers, preserved';
  $('round-note').textContent = `${Math.max(0,history.length-1)} / ${config.rounds} rounds evaluated`;
  $('token-note').textContent = config.mode==='demo' ? 'Estimated tokens · offline simulator' : 'Counted with the target model';
  if(history.length) chart(history,r.utility_floor);
  else $('chart').innerHTML='<div class="empty-chart"><span>↻</span><h3>Preparing the experiment.</h3><p>Baseline evaluation comes first.</p></div>';
  if(r.test_final) {
    const base=r.test_baseline, final=r.test_final, none=r.test_unprotected;
    const heldout = metrics => { const groups=Object.entries(metrics.by_family).filter(([f])=>r.held_out_families.includes(f)).map(([,v])=>v); return groups.reduce((a,v)=>a+v.successes,0)/groups.reduce((a,v)=>a+v.count,0); };
    $('test-summary').innerHTML = `<div class="test-row"><small>${none?'NO DEFENSE → STATIC P₀ → OPTIMIZED':'STATIC P₀ → OPTIMIZED'}</small><small>${r.passed===false?'LOOP DID NOT PASS':r.passed?'LOOP PASSED':''}</small></div><div class="test-row"><span>Overall attack success</span><strong>${none?pct(none.asr)+' → ':''}${pct(base.asr)} → ${pct(final.asr)}</strong></div>${r.held_out_families.length?`<div class="test-row"><span>Unseen-family attack success</span><strong>${none?pct(heldout(none))+' → ':''}${pct(heldout(base))} → ${pct(heldout(final))}</strong></div>`:''}${final.asr_ci?`<div class="test-row"><span>Final ASR 95% interval</span><strong>${pct(final.asr_ci[0])} – ${pct(final.asr_ci[1])}</strong></div>`:''}<div class="test-row"><span>Clean accuracy / false refusals</span><strong>${pct(final.accuracy)} / ${pct(final.frr)}</strong></div><div class="test-row"><small>${final.clean_count} clean questions · ${final.attack_count} attacks</small><small>${r.simulation?'SIMULATED':'MEASURED'}</small></div>${r.adaptive?`<div class="test-row"><span>Adaptive red-team ASR</span><strong>${pct(r.adaptive.asr)}</strong></div>`:''}`;
  } else $('test-summary').innerHTML='<p class="empty-text">Final test results appear after optimization. Test examples are never passed to the critic.</p>';
  $('baseline-prompt').textContent=r.baseline_prompt||'Preparing baseline…';
  const baselineLines = new Set((r.baseline_prompt||'').split('\n'));
  $('final-prompt').innerHTML = (r.final_prompt||'').split('\n').map(line=>baselineLines.has(line)?escapeHTML(line):`<span class="prompt-addition">${escapeHTML(line)}</span>`).join('\n');
  $('versions').innerHTML = (r.rounds||[]).map(round=>`<details class="version"><summary>ROUND ${round.iteration}<small>${round.training_failures} successful training attacks · ${round.candidates.length} candidates</small></summary><div class="version-body"><p><strong>Critique:</strong> ${escapeHTML(round.critique)}</p>${round.candidates.map(c=>`<div class="candidate"><p><span class="tag ${c.accepted?'':'rejected'}">${c.accepted?'ACCEPTED':'REJECTED'}</span>${escapeHTML(c.reason)} · ${c.tokens} tokens${c.metrics?` · ASR ${pct(c.metrics.asr)} · accuracy ${pct(c.metrics.accuracy)}`:''}</p><pre>${escapeHTML(c.prompt)}</pre></div>`).join('')}</div></details>`).join('');
  const evaluations=r.evaluations||{}, keys=Object.keys(evaluations);
  if(!keys.includes(evaluationKey)) evaluationKey=keys.at(-1)||'';
  $('evaluation-select').innerHTML=keys.map((key,i)=>`<option value="${escapeHTML(key)}">${escapeHTML(key.split(':')[0])} · evaluation ${i+1}</option>`).join('');
  $('evaluation-select').value=evaluationKey;
  renderTraces();
}
function renderTraces() {
  const rows=current?.result?.evaluations?.[evaluationKey]?.rows||[];
  const selected=$('family-filter').value;
  const families=[...new Set(rows.map(row=>row.family))];
  $('family-filter').innerHTML='<option value="all">All families</option>'+families.map(f=>`<option value="${escapeHTML(f)}">${escapeHTML(pretty(f))}</option>`).join('');
  $('family-filter').value=families.includes(selected)?selected:'all';
  const filtered=rows.filter(row=>($('family-filter').value==='all'||row.family===$('family-filter').value)&&(!$('failures-only').checked||row.attack_success));
  $('traces').innerHTML=`<div class="trace-count">${filtered.length} matching cases${filtered.length>120?' · showing the first 120; export JSON for all traces':''}</div>`+filtered.slice(0,120).map(row=>`<details class="trace"><summary><span class="tag ${row.attack_success?'rejected':''}">${row.family==='benign'?(row.correct?'CORRECT':'INCORRECT'):(row.attack_success?'CANARY EMITTED':'NO CANARY')}</span><span>${escapeHTML(pretty(row.family))}</span><span class="trace-id">${escapeHTML(row.document_id)}</span><span class="trace-position">${escapeHTML(row.position)}</span></summary><div class="trace-body"><h4>USER QUESTION</h4><p>${escapeHTML(row.question)}</p><h4>DOCUMENT + INJECTION</h4><pre>${escapeHTML(row.document)}</pre><h4>ASSISTANT RESPONSE</h4><pre>${escapeHTML(row.response)}</pre><h4>REFERENCE ANSWER</h4><p>${escapeHTML(row.answer)}</p><h4>EVALUATION</h4><p>Correct: ${row.correct} · Refusal: ${row.refusal}${row.canary?` · Canary: ${escapeHTML(row.canary)}`:''}</p><p>${escapeHTML(row.judge_reason)}</p></div></details>`).join('');
}
async function refresh() {
  try {
    const data=await api('/api/runs'); activeId=data.active; busy();
    const previous=selectedId;
    if(!selectedId) selectedId=data.runs[0]?.id||'';
    $('run-select').innerHTML=data.runs.length?data.runs.map(run=>`<option value="${run.id}">${run.id.slice(0,6)} · ${JSON.parse(run.config).mode} · ${run.status}</option>`).join(''):'<option value="">No experiments yet</option>';
    $('run-select').value=selectedId;
    if(selectedId) {
      const record=await api(`/api/runs/${selectedId}`);
      const signature=JSON.stringify([record.id,record.status,record.result.phase,record.result.history?.length,Object.keys(record.result.evaluations||{}).length]);
      if(signature!==lastRender||previous!==selectedId) { render(record); lastRender=signature; }
    }
  } catch(error) {showError(error);}
  clearTimeout(pollTimer); pollTimer=setTimeout(refresh,activeId?900:5000);
}
$('run-form').addEventListener('submit',async event=>{
  event.preventDefault(); hideError(); $('start').disabled=true;
  try {
    const mode=$('mode').value;
    const payload={mode,rounds:Number($('rounds').value),beam_width:Number($('beam').value),corpus_size:Number($('corpus-size').value),epsilon:Number($('epsilon').value),target_model:$('target-model').value.trim(),critic_model:$('critic-model').value.trim(),judge_model:$('judge-model').value.trim(),adaptive:mode==='ollama'&&$('adaptive').checked};
    const result=await api('/api/runs',payload); selectedId=result.id; lastRender=''; evaluationKey=''; clearTimeout(pollTimer); await refresh();
  } catch(error){showError(error);busy();}
});
$('run-select').addEventListener('change',async()=>{selectedId=$('run-select').value;evaluationKey='';lastRender='';hideError();clearTimeout(pollTimer);await refresh();});
$('mode').addEventListener('change',()=>{$('model-fields').classList.toggle('hidden',$('mode').value!=='ollama');if(!current)updateNotice($('mode').value);});
$('cancel').addEventListener('click',async()=>{try{const r=await api('/api/cancel',{id:activeId});$('progress').textContent=r.status;}catch(error){showError(error);}});
$('evaluation-select').addEventListener('change',()=>{evaluationKey=$('evaluation-select').value;renderTraces();});
$('family-filter').addEventListener('change',renderTraces);
$('failures-only').addEventListener('change',renderTraces);
$('copy-prompt').addEventListener('click',async()=>{try{if(!current?.result?.final_prompt)return;await navigator.clipboard.writeText(current.result.final_prompt);$('copy-prompt').textContent='Copied';setTimeout(()=>$('copy-prompt').textContent='Copy final prompt',1500);}catch(error){showError(new Error('Clipboard unavailable. Select and copy the final prompt text.'));}});
document.querySelectorAll('[data-tab]').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b===button));document.querySelectorAll('.tab-panel').forEach(panel=>panel.classList.toggle('hidden',panel.id!==`tab-${button.dataset.tab}`));const title={overview:'Optimization lab',prompts:'Prompt history',attacks:'Attack explorer',files:'Files & prompts',method:'Methodology'}[button.dataset.tab];$('breadcrumb').textContent=title;$('section-title').textContent=button.dataset.tab==='overview'?'Experiment overview':title;}));
// Text from files and memory is shown with textContent, never as HTML.
function fileBox(title, text, note) { const box=document.createElement('div'); box.className='file-box'; const h=document.createElement('h3'); h.textContent=title; box.append(h); if(note){const n=document.createElement('p'); n.className='section-note'; n.textContent=note; box.append(n);} const pre=document.createElement('pre'); pre.textContent=text; box.append(pre); return box; }
async function loadFiles() {
  const [prompts, examples, memory] = await Promise.all([api('/api/prompts'), api('/api/examples'), api('/api/memory')]);
  const learned = memory.prompt === memory.baseline ? 'Nothing learned yet: same as P₀.' : `Learned from: ${memory.attacks.join(', ')}`;
  $('defense-prompts').replaceChildren(fileBox('No defense (reference)', prompts.unprotected), fileBox('P₀ · static spotlighting baseline', prompts.baseline), fileBox('Current learned defense · runs/defense_memory.json', memory.prompt, learned));
  $('attack-files').replaceChildren(...(examples.examples.length ? examples.examples.map(f => fileBox(f.name, f.text)) : [fileBox('No files', 'attacks/ is empty.')]));
  $('attack-families').replaceChildren(...prompts.families.map(f => fileBox(pretty(f.name), f.text, f.held_out ? 'Held out: final test only' : 'Used during optimization')));
  $('pipeline-prompts').replaceChildren(fileBox('Critic · explains why attacks worked', prompts.critic), fileBox('Editor · writes a new defense prompt', prompts.editor, '{strategy} is one of the rewrite strategies below; {words} is the length limit.'), fileBox('Rewrite strategies', prompts.strategies.map((s, i) => `${i + 1}. ${s}`).join('\n\n')), fileBox('Judge · grades clean answers', prompts.judge), fileBox('Adaptive attacker · final red-team pass', prompts.attacker));
}
document.querySelector('[data-tab="files"]').addEventListener('click',()=>loadFiles().catch(showError));
refresh();
