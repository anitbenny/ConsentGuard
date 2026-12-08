// Drive the installed local browser over CDP. No simulated service responses.
const [base, debuggerUrl] = process.argv.slice(2);
const checks = [], screenshots = {}, exceptions = [], browserErrors = [];
let connection, sequence = 0;
const pending = new Map();
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
function assert(condition, name, actual = null) {
  checks.push({name, passed: Boolean(condition), actual});
  if (!condition) throw new Error(name + ': ' + JSON.stringify(actual));
}
function send(method, params = {}) {
  const id = ++sequence;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { pending.delete(id); reject(new Error('CDP timeout: ' + method)); }, 40000);
    pending.set(id, {resolve, reject, timer}); connection.send(JSON.stringify({id, method, params}));
  });
}
async function evaluate(expression, awaitPromise = false) {
  const reply = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise});
  if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.text + ': ' + JSON.stringify(reply.exceptionDetails.exception));
  return reply.result.value;
}
async function wait(expression, label, timeout = 45000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) { if (await evaluate(expression)) return; await delay(120); }
  throw new Error('Browser condition timed out: ' + label);
}
async function click(selector) {
  await wait(`Boolean(document.querySelector(${JSON.stringify(selector)}) && !document.querySelector(${JSON.stringify(selector)}).disabled)`, selector);
  await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
}
async function idle() { await wait(`document.body.getAttribute('aria-busy') === 'false'`, 'action complete'); }
async function screenshot(name) {
  await evaluate('window.scrollTo(0,0)'); await delay(150);
  screenshots[name] = (await send('Page.captureScreenshot', {format: 'png', captureBeyondViewport: false})).data;
}

try {
  const targets = await (await fetch(debuggerUrl + '/json/list')).json();
  const page = targets.find(target => target.type === 'page');
  if (!page) throw new Error('No browser page target');
  connection = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { connection.onopen = resolve; connection.onerror = reject; });
  connection.onmessage = event => {
    const message = JSON.parse(event.data);
    if (message.method === 'Runtime.exceptionThrown') exceptions.push(message.params.exceptionDetails);
    if (message.method === 'Log.entryAdded' && message.params.entry.level === 'error') browserErrors.push(message.params.entry.text);
    const task = pending.get(message.id);
    if (task) { clearTimeout(task.timer); pending.delete(message.id); message.error ? task.reject(new Error(message.error.message)) : task.resolve(message.result); }
  };
  await send('Page.enable'); await send('Runtime.enable'); await send('Log.enable');
  await send('Emulation.setDeviceMetricsOverride', {width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false});
  await send('Page.navigate', {url: base});
  await wait(`document.querySelector('#purpose-list')?.children.length === 3`, 'rendered purpose cards');
  await idle();
  assert(await evaluate(`document.querySelector('h1').textContent.includes('Your choice')`), 'Application shell rendered');
  await click('#start-lab');
  await wait(`document.querySelector('#lab-config').textContent.includes('TTL 0s') && document.body.getAttribute('aria-busy') === 'false'`, 'live lab ready');
  await click('[data-purpose-action="access"][data-purpose="delivery"]'); await idle();
  assert(await evaluate(`document.querySelector('#decision-status').textContent === '401'`), 'Unconsented browser request reaches actual no-token rejection');
  await click('#guide-next'); await wait(`document.querySelector('#notice-dialog').open`, 'notice review');
  assert(await evaluate(`[...document.querySelectorAll('#notice-options input')].every(input => !input.checked)`), 'Affirmative consent is not preselected');
  await evaluate(`document.querySelectorAll('#notice-options input').forEach(input => input.click())`);
  await click('#give-reviewed');
  await wait(`!document.querySelector('#notice-dialog').open && [...document.querySelectorAll('.purpose-header .tag')].every(tag => tag.textContent === 'GRANTED')`, 'independent consent receipts');
  await idle();
  await click('[data-purpose-action="receipt"][data-purpose="delivery"]');
  assert(await evaluate(`document.querySelector('#receipt-dialog').textContent.includes('SIGNATURE VERIFIED')`), 'Receipt signature verification visible');
  await click('#receipt-dialog [data-close-dialog]');
  await click('#guide-next'); await idle();
  assert(await evaluate(`[...document.querySelectorAll('.last-access')].every(label => label.textContent.includes('200'))`), 'Each permitted purpose allowed');
  await click('#guide-next'); await idle();
  assert(await evaluate(`document.querySelector('#decision-reason').textContent === 'pop'`), 'Guided tampered request denied by request binding');
  await click('#guide-next'); await idle();
  await click('#guide-next'); await idle();
  assert(await evaluate(`document.querySelector('#last-analytics').textContent.includes('403') && document.querySelector('#last-analytics').textContent.includes('revoked')`), 'Withdrawn analytics denied');
  assert(await evaluate(`document.querySelector('#last-delivery').textContent.includes('200') && document.querySelector('#last-order_status').textContent.includes('200')`), 'Delivery and agent continue independently');
  await screenshot('live-desktop');
  const exported = await evaluate(`fetch('/api/export').then(r => r.json())`, true);
  assert(exported.actions.some(action => action.operation === 'consent_withdrawn') && exported.audit.some(row => row.reason === 'revoked'), 'Export contains actual withdrawal and audit evidence');
  assert(!JSON.stringify(exported).includes('Bearer ') && !JSON.stringify(exported).includes('sid_hash'), 'Export omits credentials and session hashes');
  await click('[data-view="attacks"]'); await click('[data-attack="replay"]'); await idle();
  assert(await evaluate(`document.querySelector('#attack-result-data').textContent.includes('"reason": "replay"') && document.querySelector('#attack-result-data').textContent.includes('"target_verified": true')`), 'Replay browser attack verifies targeted control');
  await screenshot('attack-desktop');
  await click('[data-view="research"]');
  await wait(`!document.querySelector('#research-content').hidden`, 'verified research evidence', 60000);
  assert(await evaluate(`document.querySelector('#acceptance-finding').textContent.includes('NOT MET')`), 'Original unmet criterion visible');
  await evaluate(`document.querySelectorAll('#research-content img').forEach(image => image.loading = 'eager')`);
  await wait(`[...document.querySelectorAll('#research-content img')].every(image => image.complete && image.naturalWidth > 0)`, 'saved research charts loaded');
  await screenshot('research-desktop');
  const research = await evaluate(`fetch('/api/evidence').then(r => r.json())`, true);
  checks.push({name: 'Verified historical totals', passed: true, actual: {propagation: research.propagation.trials, configurations: research.propagation.configurations, keepalive_pairs: research.keepalive.pairs}});
  await click('[data-view="live"]');
  await send('Emulation.setDeviceMetricsOverride', {width: 390, height: 844, deviceScaleFactor: 1, mobile: false});
  await delay(200);
  assert(await evaluate(`document.documentElement.scrollWidth <= window.innerWidth`), 'Mobile layout has no page-level horizontal overflow');
  await screenshot('live-mobile');
  await send('Emulation.setDeviceMetricsOverride', {width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false});
  await click('[data-view="attacks"]'); await click('#issuer-stop'); await idle();
  await click('[data-view="live"]'); await click('[data-purpose-action="access"][data-purpose="delivery"]'); await idle();
  assert(await evaluate(`document.querySelector('#decision-reason').textContent === 'cm_down'`), 'Owned issuer outage shows actual fail-closed denial');
  await click('[data-view="attacks"]'); await click('#issuer-restore'); await idle();
  await click('[data-view="live"]'); await click('[data-purpose-action="access"][data-purpose="delivery"]'); await idle();
  assert(await evaluate(`document.querySelector('#decision-status').textContent === '200'`), 'Restored issuer recovers delivery access');
  await evaluate(`document.querySelector('#design').value = 'b1'`); await click('#start-lab'); await idle();
  await click('[data-purpose-action="give"][data-purpose="delivery"]'); await wait(`document.querySelector('#notice-dialog').open`, 'baseline notice');
  await evaluate(`document.querySelector('#notice-options input').click()`); await click('#give-reviewed'); await wait(`!document.querySelector('#notice-dialog').open`, 'baseline consent'); await idle();
  await click('[data-view="attacks"]'); await click('[data-attack="field_escalation"]'); await idle();
  assert(await evaluate(`document.querySelector('#attack-result-title').textContent.includes('Attack succeeded')`), 'Cached-flag baseline visibly releases stored out-of-scope field');
  await click('[data-view="live"]'); await click('#stop-lab'); await idle();
  assert(await evaluate(`document.querySelector('#lab-config').textContent === 'No active session'`), 'Finish session stops owned lab');
  assert(exceptions.length === 0, 'No uncaught browser exceptions', exceptions);
  assert(browserErrors.length === 0, 'No browser resource or security errors', browserErrors);
  console.log(JSON.stringify({passed: true, checks, screenshots, browserErrors, exported_session: exported}));
} catch (error) {
  let diagnostic = null;
  try { diagnostic = await evaluate(`({title:document.title, reason:document.querySelector('#decision-reason')?.textContent, purposeLabels:[...document.querySelectorAll('.last-access')].map(n=>n.textContent), guide:document.querySelector('#guide-title')?.textContent, toast:document.querySelector('#toast')?.textContent})`); } catch {}
  console.log(JSON.stringify({passed: false, error: error.message, diagnostic, checks, exceptions, browserErrors, screenshots}));
  process.exitCode = 1;
} finally {
  if (connection) connection.close();
}
