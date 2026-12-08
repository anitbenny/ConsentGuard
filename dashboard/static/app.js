'use strict';

const $ = (id) => document.getElementById(id);
const csrf = document.querySelector('meta[name="csrf-token"]').content;
const purposeInfo = {
  delivery: {title: 'Delivery', description: 'Let the delivery processor read the address for fulfilment.', field: 'address', icon: '<path d="M3 7h12v11H3zM15 11h4l3 4v3h-7M6 18a2 2 0 1 0 4 0M16 18a2 2 0 1 0 4 0"/>'},
  analytics: {title: 'Analytics', description: 'Let the analytics processor read purchase history for analysis.', field: 'order_history', icon: '<path d="M5 20V11M12 20V4M19 20v-8M3 21h19"/>'},
  order_status: {title: 'Order agent', description: 'Let a separately keyed agent request order status only.', field: 'order_status', icon: '<rect x="4" y="7" width="16" height="13" rx="3"/><path d="M12 3v4M8 12h.1M16 12h.1M8 16h8M1 12h3M20 12h3"/>'}
};
const attacks = {
  wrong_recipient: {title: 'Wrong recipient', text: 'Present the order agent’s token to the analytics processor.', control: 'Recipient binding', icon: '◇'},
  wrong_subject: {title: 'Another customer’s record', text: 'Use the selected customer’s delivery token on a different synthetic customer.', control: 'Subject binding', icon: '◎'},
  tampered_request: {title: 'Change a signed request', text: 'Sign a request for the address, then change the requested field.', control: 'Full request binding', icon: '⌁'},
  field_escalation: {title: 'Ask for an extra field', text: 'Request order status with a token scoped only to the address. The field really exists at this processor.', control: 'Field scope', icon: '▤'},
  stolen_token: {title: 'Use a stolen token', text: 'Present the delivery token with the agent’s different signing key.', control: 'Holder possession', icon: '⛨'},
  replay: {title: 'Replay the same request', text: 'Send a legitimate request, then repeat its exact signature, timestamp and nonce.', control: 'Replay protection', icon: '↻'}
};
const explanations = {
  allowed: 'The processor accepted the permission and released only the requested fields.',
  no_token: 'There is no permission token for this purpose. Give consent before requesting data.',
  revoked: 'The processor learned that this specific consent was withdrawn and denied access.',
  aud: 'The token was issued for a different recipient processor.',
  subject: 'The token belongs to a different customer than the requested record.',
  pop: 'The holder proof does not match the token or the exact request.',
  replay: 'The signed request is not fresh or its nonce was already used.',
  fields: 'The requested fields exceed the permission’s field scope.',
  purpose: 'The requested purpose does not match the permission.',
  cm_down: 'Fresh status could not be fetched. This processor applied its fail-closed policy.',
  consent: 'The cached-flag baseline did not find a usable consent flag.',
  unavailable: 'No processor response was received. This is separate from a deliberate access denial.'
};
let snapshot = {lab: null, consents: {}, counters: {}, latest: {}, actions: []};
let pid = 'P001', busy = false, refreshing = false, research = null, guideStep = 0;
let pendingPurposes = [], noticeData = [], afterConsent = null, toastTimer;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = String(text);
  return element;
}
function text(id, value) { $(id).textContent = value === null || value === undefined ? '—' : String(value); }
function pretty(value) { return JSON.stringify(value, null, 2); }
function notify(message, error = false) {
  clearTimeout(toastTimer); text('toast', message); $('toast').classList.toggle('error', error); $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, error ? 9000 : 5000);
}
async function api(path, body) {
  const response = await fetch(path, {method: body === undefined ? 'GET' : 'POST',
    headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
    body: body === undefined ? undefined : JSON.stringify(body), credentials: 'same-origin'});
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'The action was rejected. Check the selected inputs.');
  return result;
}
function setBusy(value) {
  busy = value; $('busy-status').hidden = !value; document.body.setAttribute('aria-busy', String(value));
  document.querySelectorAll('[data-mutate]').forEach(button => { button.disabled = value || (!snapshot.lab && button.id !== 'start-lab' && button.id !== 'guide-next'); });
  updateConsentConfirm();
}
function updateConsentConfirm() {
  const choices = [...$('notice-options').querySelectorAll('input')];
  $('give-reviewed').disabled = busy || !choices.length || choices.some(input => !input.checked);
}
async function perform(action) {
  if (busy) return;
  setBusy(true);
  try { await action(); } catch (error) { notify(error.message, true); }
  finally {
    while (refreshing) await new Promise(resolve => setTimeout(resolve, 30));
    await refresh(); setBusy(false); renderSnapshot();
  }
}
function table(container, rows, columns, emptyMessage = 'No observations available.') {
  container.replaceChildren();
  if (!rows.length) { container.append(node('p', 'help', emptyMessage)); return; }
  const result = node('table'), head = node('thead'), headings = node('tr');
  for (const [, label] of columns) headings.append(node('th', '', label));
  head.append(headings); result.append(head);
  const body = node('tbody');
  for (const row of rows) {
    const tr = node('tr');
    for (const [key] of columns) {
      const value = row[key];
      const td = node('td', ['reason', 'purpose', 'processor', 'pid', 'attack_id'].includes(key) ? 'mono' : '');
      if (['decision', 'result', 'status_label'].includes(key)) {
        const word = String(value ?? '—');
        const good = ['allow', 'PASS', 'BLOCKED', 'DETECTED', '200'].includes(word);
        const neutral = word === 'NOT_APPLICABLE';
        td.append(node('span', 'tag ' + (good ? 'success' : neutral ? 'neutral' : 'danger'), word));
      } else if (['settled_s_median', 'first_deny_s_median'].includes(key)) {
        td.textContent = value === '' || value == null ? 'Not observed' : Number(value).toFixed(3) + ' s';
      } else td.textContent = value === null || value === undefined ? '—' : Array.isArray(value) ? value.join(', ') : String(value);
      tr.append(td);
    }
    body.append(tr);
  }
  result.append(body); container.append(result);
}
function localTime(ts) { return new Date(ts * 1000).toLocaleTimeString('en-IN', {timeZone: 'Asia/Kolkata', hour12: false}); }
function createPurposeCards() {
  const list = $('purpose-list');
  for (const [purpose, info] of Object.entries(purposeInfo)) {
    const card = node('article', 'purpose-card'); card.dataset.purpose = purpose;
    // These fragments are fixed local markup; service data is always inserted as text.
    card.innerHTML = `<div class="purpose-icon" aria-hidden="true"><svg viewBox="0 0 24 24">${info.icon}</svg></div><div><div class="purpose-header"><h3>${info.title}</h3><span class="tag neutral" id="state-${purpose}">NOT GRANTED</span></div><p class="purpose-description">${info.description}</p><span class="field-chip">${info.field}</span><div class="purpose-actions"><button class="button secondary" data-mutate data-purpose-action="give" data-purpose="${purpose}">Give consent</button><button class="button subtle" data-mutate data-purpose-action="access" data-purpose="${purpose}">Request data</button><button class="text-button danger-text" data-mutate data-purpose-action="withdraw" data-purpose="${purpose}">Withdraw</button><button class="text-button receipt-link" data-purpose-action="receipt" data-purpose="${purpose}" hidden>View receipt</button></div><p class="last-access" id="last-${purpose}">No access request observed.</p></div>`;
    list.append(card);
  }
}
function renderSnapshot() {
  const lab = snapshot.lab;
  text('start-lab', lab ? 'Start new session' : 'Start live lab');
  text('lab-config', lab ? `${lab.design.toUpperCase()} · TTL ${lab.ttl}s · ${lab.propagation}` : 'No active session');
  text('attack-design', lab ? lab.design.toUpperCase() + ' · CURRENT DESIGN' : 'No active lab');
  $('baseline-warning').hidden = !lab || lab.design === 'h';
  text('evidence-path', lab ? 'Session evidence: ' + lab.run_dir : 'Each started session receives a new evidence directory.');
  for (const key of ['requests', 'allowed', 'denied', 'unavailable']) text('count-' + key, lab ? snapshot.counters[key] : '—');
  const health = $('service-health'); health.replaceChildren();
  if (!lab) health.append(node('span', 'health neutral', 'Services not started'));
  else for (const service of snapshot.services) health.append(node('span', 'health ' + (service.healthy ? 'healthy' : 'unhealthy'), (service.name === 'consent' ? 'Consent' : service.name[0].toUpperCase() + service.name.slice(1)) + (service.healthy ? ' online' : ' offline')));
  if (lab && lab.principals && $('customer').options.length !== lab.principals.length) {
    $('customer').replaceChildren(...lab.principals.map(value => { const option = node('option', '', value); option.value = value; return option; }));
    $('customer').value = pid;
  }
  for (const purpose of Object.keys(purposeInfo)) {
    const consent = snapshot.consents[purpose] || {state: 'not_granted'};
    const state = $('state-' + purpose); state.textContent = consent.state.replaceAll('_', ' ').toUpperCase();
    state.className = 'tag ' + (consent.state === 'granted' ? 'success' : consent.state === 'withdrawn' ? 'warning' : 'neutral');
    const last = snapshot.latest[purpose]; const label = $('last-' + purpose);
    label.className = 'last-access' + (last ? last.status === 200 ? ' good' : ' bad' : '');
    label.textContent = last ? `Last access: ${last.status ?? 'no response'} · ${last.reason}` : 'No access request observed.';
    const card = document.querySelector(`.purpose-card[data-purpose="${purpose}"]`);
    card.querySelector('[data-purpose-action="receipt"]').hidden = !consent.receipt;
    const withdraw = card.querySelector('[data-purpose-action="withdraw"]');
    withdraw.disabled = busy || !lab || consent.state !== 'granted';
    withdraw.title = consent.state === 'not_granted' ? 'Give consent before withdrawing it.' : '';
  }
  $('export-session').setAttribute('aria-disabled', String(!lab));
  const events = $('session-events'); events.replaceChildren();
  for (const action of snapshot.actions.filter(a => !['access', 'attack'].includes(a.operation)).slice().reverse()) {
    const row = node('div', 'session-event'); row.append(node('time', '', localTime(action.ts)), node('span', '', action.operation.replaceAll('_', ' ') + (action.purpose ? ' · ' + action.purpose.replaceAll('_', ' ') : ''))); events.append(row);
  }
}
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    snapshot = await api('/api/state?pid=' + encodeURIComponent(pid));
    setBusy(busy); renderSnapshot();
    if (snapshot.lab) {
      const audit = await api('/api/audit');
      const rows = audit.rows.slice().reverse().map(row => ({...row, time: localTime(row.ts), status_label: row.decision, field_label: row.fields.join(', ')}));
      $('audit-empty').hidden = rows.length > 0; $('audit-table').hidden = !rows.length;
      table($('audit-table'), rows, [['time', 'Time · IST'], ['principal_pid', 'Record subject'], ['processor', 'Processor'], ['purpose', 'Purpose'], ['field_label', 'Requested fields'], ['status_label', 'Decision'], ['reason', 'Reason']]);
    } else { $('audit-empty').hidden = false; $('audit-table').hidden = true; }
  } catch (error) { notify(error.message, true); } finally { refreshing = false; }
}
function showDecision(result) {
  const success = result.status === 200 && result.outcome !== 'SUCCEEDED';
  const panel = document.querySelector('.decision-panel'); panel.classList.remove('good', 'bad'); panel.classList.add(success ? 'good' : 'bad');
  text('decision-symbol', success ? '✓' : '×');
  text('decision-title', result.outcome === 'SUCCEEDED' ? 'Unauthorized access succeeded.' : result.status === 200 ? 'Access allowed.' : result.status == null ? 'Service unavailable.' : 'Access denied.');
  text('decision-explanation', explanations[result.reason] || 'Inspect the processor reason and audit evidence for this decision.');
  text('decision-status', result.status); text('decision-reason', result.reason);
  text('decision-duration', result.elapsed_ms.toFixed(2) + ' ms');
  $('response-data').hidden = !result.data; text('response-data', result.data ? pretty(result.data) : '');
}
function showAttack(result) {
  const panel = document.querySelector('.attack-result'); panel.classList.remove('good', 'bad'); panel.classList.add(result.outcome === 'BLOCKED' && result.target_verified ? 'good' : 'bad');
  text('attack-result-title', result.outcome === 'SUCCEEDED' ? 'Attack succeeded: data was released.' : result.outcome === 'BLOCKED' ? 'The request was blocked.' : 'The attack could not be evaluated.');
  text('attack-result-description', `${result.target_control} · Observed reason: ${result.reason}. ` + (result.target_verified ? 'This reason establishes the targeted control for this request.' : 'This result does not establish the targeted control. Check prerequisites, the design, and the actual blocking reason.'));
  $('attack-result-data').hidden = false; text('attack-result-data', pretty(result)); showDecision(result);
}
async function startLab() {
  await api('/api/lab/start', {design: $('design').value, ttl: Number($('ttl').value), propagation: $('propagation').value, fail_mode: $('fail-mode').value});
  snapshot = await api('/api/state?pid=' + pid); guideStep = 0; renderGuide();
  document.querySelector('.decision-panel').classList.remove('good', 'bad');
  text('decision-title', 'Make a request.'); text('decision-symbol', '◇'); text('decision-explanation', 'No permission was automatically granted. Review a notice to give consent.');
  for (const id of ['decision-status', 'decision-reason', 'decision-duration']) text(id, '—');
  $('response-data').hidden = true; notify('Live services started. Every request now goes through the selected design.');
}
async function reviewConsent(purposes, callback = null) {
  noticeData = (await api('/api/notices')).notices; pendingPurposes = purposes; afterConsent = callback;
  const options = $('notice-options'); options.replaceChildren();
  for (const purpose of purposes) {
    const notice = noticeData.find(row => row.purpose === purpose);
    if (!notice) throw new Error('The live service did not provide the selected notice.');
    const card = node('section', 'notice-option'); card.append(node('h3', '', purposeInfo[purpose].title), node('p', '', notice.text));
    const label = node('label'), input = document.createElement('input'); input.type = 'checkbox'; input.value = purpose; input.name = 'agree';
    label.append(input, node('span', '', 'I agree to this purpose for synthetic customer ' + pid + '.'));
    card.append(label, node('div', 'notice-hash', 'Notice version ' + notice.version + ' · SHA-256 ' + notice.sha256)); options.append(card);
  }
  $('give-reviewed').disabled = true; $('notice-dialog').showModal();
}
function showReceipt(purpose) {
  const receipt = snapshot.consents[purpose]?.receipt;
  if (!receipt) { notify('Give consent to obtain a signed receipt.'); return; }
  const root = $('receipt-details'); root.replaceChildren(node('span', 'tag ' + (receipt.verified ? 'success' : 'warning'), receipt.verified ? 'SIGNATURE VERIFIED' : 'VERIFICATION NOT AVAILABLE'));
  const dl = node('dl');
  for (const [key, value] of Object.entries(receipt)) {
    if (key === 'verified') continue;
    const row = node('div', 'receipt-detail'); row.append(node('dt', '', key.replaceAll('_', ' ')), node('dd', '', Array.isArray(value) ? value.join(', ') : value)); dl.append(row);
  }
  root.append(dl); $('receipt-dialog').showModal();
}
const guideTitles = ['Tell a story with real decisions.', 'Permissions are recorded. Now request the data.', 'Valid access works. Challenge its boundaries.', 'Withdraw analytics while leaving the other permissions intact.', 'Observe what changed at each processor.', 'The selective-withdrawal story is complete.'];
const guideDescriptions = ['Review the notices and explicitly give separate consent.', 'The services must return their actual access decisions.', 'Try a wrong recipient, another customer, and a tampered request.', 'The consent service records withdrawal of the analytics event.', 'Request analytics, delivery and order status again. Read each actual result.', 'Review the audit trail and export this session’s evidence.'];
function renderGuide() {
  text('guide-title', guideTitles[guideStep]); text('guide-description', guideDescriptions[guideStep]);
  text('guide-next', ['Begin walkthrough', 'Request permitted data', 'Run boundary checks', 'Withdraw analytics', 'Observe access again', 'Begin a fresh walkthrough'][guideStep]);
  [...$('guide-steps').children].forEach((li, i) => { li.className = i < guideStep ? 'done' : i === guideStep ? 'current' : ''; });
}
async function nextGuide() {
  if (guideStep === 5) { await startLab(); }
  if (guideStep === 0) {
    if (!snapshot.lab) await startLab();
    await reviewConsent(Object.keys(purposeInfo), () => { guideStep = 1; renderGuide(); }); return;
  }
  if (guideStep === 1) {
    const results = [];
    for (const purpose of Object.keys(purposeInfo)) { const result = await api('/api/access', {pid, purpose}); results.push(result); showDecision(result); }
    if (results.every(result => result.status === 200)) guideStep = 2;
    else notify('Permitted access did not succeed for every purpose. Inspect the actual responses and service health, then try again.', true);
  }
  else if (guideStep === 2) { for (const attack of ['wrong_recipient', 'wrong_subject', 'tampered_request']) showAttack(await api('/api/attack', {pid, attack})); guideStep = 3; }
  else if (guideStep === 3) { await api('/api/consent/withdraw', {pid, purpose: 'analytics'}); guideStep = 4; }
  else if (guideStep === 4) {
    const results = {};
    for (const purpose of ['analytics', 'delivery', 'order_status']) { results[purpose] = await api('/api/access', {pid, purpose}); showDecision(results[purpose]); }
    if (results.analytics.reason === 'revoked' && results.delivery.status === 200 && results.order_status.status === 200) guideStep = 5;
    else notify('The expected selective-withdrawal result was not observed yet. Inspect the design, cache and audit reasons, then request access again.', true);
  }
  renderGuide();
  if (guideStep === 5) document.querySelector('.lab-grid').scrollIntoView({behavior: 'smooth', block: 'start'});
}
async function loadResearch(force = false) {
  if (research && !force) return;
  text('research-loading', 'Verifying saved raw hashes and completed campaign records…'); $('research-loading').hidden = false;
  try {
    research = await api('/api/evidence'); $('research-loading').hidden = true; $('research-content').hidden = false;
    const metrics = $('research-metrics'); metrics.replaceChildren();
    for (const [label, value, detail] of [
      ['PROPAGATION TRIALS', research.propagation.trials, research.propagation.configurations + ' configurations · ' + research.propagation.reps + ' repetitions each'],
      ['OUTAGE TRIALS', research.outage.trials, research.outage.configurations + ' configurations · ' + research.outage.reps + ' repetitions each'],
      ['KEEP-ALIVE PAIRS', research.keepalive.pairs, 'Separate transport probe'],
      ['RECORDED FULL SUITE', research.recorded_tests.cases, 'Saved test cases · failures: ' + research.recorded_tests.failures]]) {
      const item = node('div', 'metric'); item.append(node('span', 'metric-label', label), node('strong', '', value), node('span', '', detail)); metrics.append(item);
    }
    text('acceptance-finding', `Original normal-condition delivery false denials: ${research.original_false_denials}. The original zero-false-denial criterion remains NOT MET. Live demonstration actions and later variants do not replace or pool with those observations.`);
    text('keepalive-description', 'Recorded exception types across the separate probe: ' + pretty(research.keepalive.exception_types));
    renderPropagation(); table($('acceptance-table'), research.acceptance, [['item', 'Criterion'], ['result', 'Observed result'], ['evidence', 'Evidence source']]);
    table($('historical-attacks-table'), research.attacks, [['design', 'Design'], ['attack_id', 'Attack'], ['attack_name', 'Scenario'], ['result', 'Result'], ['reason', 'Actual reason']]);
    text('research-sources', 'Verified historical sources: ' + research.sources.join(' · ') + '. These are recorded results, not a test run triggered by opening this page.');
  } catch (error) { $('research-content').hidden = true; text('research-loading', error.message); notify(error.message, true); }
}
function renderPropagation() {
  if (!research) return;
  const selected = $('history-design').value;
  const rows = research.propagation.rows.filter(row => selected === 'all' || row.design === selected);
  table($('propagation-table'), rows, [['design', 'Design'], ['prop', 'Propagation'], ['ttl', 'TTL s'], ['cond', 'Condition'], ['n', 'Trials'], ['settled_s_median', 'Last success median'], ['first_deny_s_median', 'First denial median'], ['false_denials', 'Delivery false denials']]);
}
function switchView(view) {
  document.querySelectorAll('.view').forEach(section => { section.hidden = section.id !== 'view-' + view; });
  document.querySelectorAll('[data-view]').forEach(button => { const active = button.dataset.view === view; button.classList.toggle('active', active); if (active) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current'); });
  text('view-label', {live: 'Live consent lab', attacks: 'Attack lab', research: 'Research evidence', architecture: 'How it works'}[view]);
  if (view === 'research') loadResearch();
  window.scrollTo({top: 0, behavior: 'instant'});
}

createPurposeCards();
for (const [attack, info] of Object.entries(attacks)) {
  const card = node('article', 'attack-card'); card.append(node('span', 'attack-icon', info.icon), node('h2', '', info.title), node('p', '', info.text), node('span', 'target-label', 'Target: ' + info.control));
  const button = node('button', 'button secondary', 'Run attack'); button.dataset.attack = attack; button.dataset.mutate = ''; card.append(button); $('attack-grid').append(card);
}
document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => switchView(button.dataset.view)));
document.querySelectorAll('[data-close-dialog]').forEach(button => button.addEventListener('click', () => button.closest('dialog').close()));
$('customer').addEventListener('change', () => { pid = $('customer').value; guideStep = 0; renderGuide(); refresh(); });
$('start-lab').addEventListener('click', () => perform(startLab));
$('stop-lab').addEventListener('click', () => perform(async () => { await api('/api/lab/stop', {}); guideStep = 0; renderGuide(); notify('Owned services stopped. The run evidence is preserved.'); }));
$('guide-next').addEventListener('click', () => perform(nextGuide));
$('purpose-list').addEventListener('click', event => {
  const button = event.target.closest('[data-purpose-action]'); if (!button) return;
  const purpose = button.dataset.purpose, action = button.dataset.purposeAction;
  if (action === 'receipt') { showReceipt(purpose); return; }
  perform(async () => {
    if (action === 'give') await reviewConsent([purpose]);
    if (action === 'access') showDecision(await api('/api/access', {pid, purpose}));
    if (action === 'withdraw') { await api('/api/consent/withdraw', {pid, purpose}); notify('Withdrawal recorded for ' + purposeInfo[purpose].title + '. Request data to observe enforcement.'); }
  });
});
$('notice-form').addEventListener('change', updateConsentConfirm);
$('notice-form').addEventListener('submit', event => {
  event.preventDefault();
  if (busy || !pendingPurposes.length || [...$('notice-options').querySelectorAll('input')].some(input => !input.checked)) { updateConsentConfirm(); return; }
  $('give-reviewed').disabled = true;
  perform(async () => {
    for (const purpose of pendingPurposes) { const notice = noticeData.find(row => row.purpose === purpose); await api('/api/consent/give', {pid, purpose, notice_version: notice.version, agree: true}); }
    $('notice-dialog').close(); notify('Separate consents recorded and receipt signatures verified.');
    if (afterConsent) afterConsent();
  }).finally(updateConsentConfirm);
});
$('attack-grid').addEventListener('click', event => { const button = event.target.closest('[data-attack]'); if (button) perform(async () => showAttack(await api('/api/attack', {pid, attack: button.dataset.attack}))); });
$('issuer-stop').addEventListener('click', () => perform(async () => { await api('/api/service', {action: 'stop'}); notify('This lab’s consent service is stopped. Existing processors remain available for requests.'); }));
$('issuer-restore').addEventListener('click', () => perform(async () => { await api('/api/service', {action: 'restore'}); notify('The consent service has been restored using its existing state.'); }));
$('reload-evidence').addEventListener('click', () => loadResearch(true));
$('history-design').addEventListener('change', renderPropagation);
$('export-session').addEventListener('click', event => { if (!snapshot.lab) { event.preventDefault(); notify('Start a session before exporting evidence.'); } });
renderGuide(); refresh();
setInterval(() => { if (!busy && snapshot.lab) refresh(); }, 4000);
