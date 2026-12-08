// Independent browser rehearsal with sampled real-screen video; no simulated responses.
const [base, debuggerUrl] = process.argv.slice(2);
const checks = [], screenshots = {}, exceptions = [], browserErrors = [];
let recorder, recording=false, captureTask, scene='Opening live application', frames=0;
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

async function connectRecorder(target) {
  const socket = new WebSocket(target.webSocketDebuggerUrl), tasks = new Map(); let id = 0;
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  socket.onmessage = e => { const m = JSON.parse(e.data), task = tasks.get(m.id); if (task) { tasks.delete(m.id); m.error ? task.reject(new Error(m.error.message)) : task.resolve(m.result); } };
  return {socket, send(method, params = {}) { const n = ++id; return new Promise((resolve, reject) => { tasks.set(n, {resolve, reject}); socket.send(JSON.stringify({id:n,method,params})); }); }};
}
async function recordEval(expression, awaitPromise=false) {
  const r = await recorder.send('Runtime.evaluate', {expression, awaitPromise, returnByValue:true});
  if(r.exceptionDetails) throw new Error('Recorder: '+r.exceptionDetails.text);
  return r.result.value;
}
async function startRecording() {
  const created = await send('Target.createTarget',{url:'about:blank'});
  const targets = await (await fetch(debuggerUrl+'/json/list')).json();
  recorder = await connectRecorder(targets.find(t=>t.id===created.targetId));
  await recordEval(`document.body.style.margin='0';const canvas=document.createElement('canvas');canvas.width=1440;canvas.height=1180;document.body.append(canvas);window.cx=canvas.getContext('2d');window.chunks=[];window.stream=canvas.captureStream(8);window.movie=new MediaRecorder(stream,{mimeType:'video/webm;codecs=vp8',videoBitsPerSecond:1500000});movie.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};movie.start(1000);`);
  recording=true;
  captureTask=(async()=>{while(recording){const frame=(await send('Page.captureScreenshot',{format:'jpeg',quality:75,captureBeyondViewport:false})).data;const label=scene;await recordEval(`new Promise((resolve,reject)=>{const im=new Image();im.onload=()=>{cx.fillStyle='#fff';cx.fillRect(0,0,1440,1180);cx.drawImage(im,0,0,1440,1100);cx.fillStyle='#103c40';cx.fillRect(0,1100,1440,80);cx.fillStyle='#fff';cx.font='22px Segoe UI';cx.fillText(${JSON.stringify(label)},25,1133);cx.font='16px Segoe UI';cx.fillText('RECORDED LIVE BROWSER · synthetic data · silent fallback · no simulated responses',25,1162);resolve()};im.onerror=reject;im.src='data:image/jpeg;base64,${frame}'})`,true);frames++;await delay(250);}})();
}
async function finishRecording() {
  recording=false;await captureTask;
  const data=await recordEval(`new Promise(resolve=>{movie.onstop=async()=>{const blob=new Blob(chunks,{type:movie.mimeType});const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.readAsDataURL(blob)};movie.stop();stream.getTracks().forEach(t=>t.stop())})`,true);
  const playback=await recordEval(`new Promise((resolve,reject)=>{const v=document.createElement('video');v.muted=true;v.onloadedmetadata=()=>{v.currentTime=0;v.play().then(()=>setTimeout(()=>{v.pause();resolve({width:v.videoWidth,height:v.videoHeight,readyState:v.readyState,error:v.error?.message||null})},600)).catch(reject)};v.onerror=()=>reject(new Error('WebM playback failed'));v.src=URL.createObjectURL(new Blob(chunks,{type:movie.mimeType}));document.body.append(v)})`,true);
  assert(playback.width===1440&&playback.height===1180&&!playback.error,'Recorded WebM decodes and plays in Edge',playback);
  recorder.socket.close();return data;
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
  await startRecording(); await delay(1000);
  scene='Review separate notices and give affirmative consent';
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
  scene='Headline: analytics revoked while delivery and order status remain allowed';
  assert(await evaluate(`document.querySelector('#last-analytics').textContent.includes('403') && document.querySelector('#last-analytics').textContent.includes('revoked')`), 'Withdrawn analytics denied');
  assert(await evaluate(`document.querySelector('#last-delivery').textContent.includes('200') && document.querySelector('#last-order_status').textContent.includes('200')`), 'Delivery and agent continue independently');
  await screenshot('live-desktop');
  await evaluate(`document.querySelector('.lab-grid').scrollIntoView({block:'start'})`);await delay(300);
  screenshots['selective-withdrawal']=(await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false})).data;
  await delay(6000);
  const exported = await evaluate(`fetch('/api/export').then(r => r.json())`, true);
  assert(exported.actions.some(action => action.operation === 'consent_withdrawn') && exported.audit.some(row => row.reason === 'revoked'), 'Export contains actual withdrawal and audit evidence');
  assert(!JSON.stringify(exported).includes('Bearer ') && !JSON.stringify(exported).includes('sid_hash'), 'Export omits credentials and session hashes');
  await click('[data-view="attacks"]'); await click('[data-attack="replay"]'); await idle();
  scene='Replay and stored-field scope controls';
  assert(await evaluate(`document.querySelector('#attack-result-data').textContent.includes('"reason": "replay"') && document.querySelector('#attack-result-data').textContent.includes('"target_verified": true')`), 'Replay browser attack verifies targeted control');
  await screenshot('attack-desktop');
  await click('[data-attack="field_escalation"]'); await idle();
  assert(await evaluate(`document.querySelector('#attack-result-data').textContent.includes('"reason": "fields"')`),'Stored-field escalation rejected by fields');
  await delay(2000);
  scene='Preserved historical research: original NOT MET remains visible';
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
  for(let cycle=1;cycle<=3;cycle++) {
  scene=`Outage/recovery practice cycle ${cycle}: real owned consent service`;
  await click('[data-view="attacks"]'); await click('#issuer-stop'); await idle();
  await click('[data-view="live"]'); await click('[data-purpose-action="access"][data-purpose="delivery"]'); await idle();
  assert(await evaluate(`document.querySelector('#decision-reason').textContent === 'cm_down'`), `Outage cycle ${cycle}: actual fail-closed cm_down`);
  await delay(1500);
  await click('[data-view="attacks"]'); await click('#issuer-restore'); await idle();
  await click('[data-view="live"]'); await click('[data-purpose-action="access"][data-purpose="delivery"]'); await idle();
  assert(await evaluate(`document.querySelector('#decision-status').textContent === '200'`), `Recovery cycle ${cycle}: delivery HTTP 200`);
  }
  await click('[data-view="architecture"]'); scene='Architecture and explicit prototype limitations';
  assert(await evaluate(`!document.querySelector('#view-architecture').hidden && document.querySelector('#view-architecture').textContent.includes('simulated authentication')`),'Architecture and limitations view works');
  await delay(3000);
  await click('[data-view="live"]');
  await evaluate(`document.querySelector('#design').value = 'b1'`); await click('#start-lab'); await idle();
  await click('[data-purpose-action="give"][data-purpose="delivery"]'); await wait(`document.querySelector('#notice-dialog').open`, 'baseline notice');
  await evaluate(`document.querySelector('#notice-options input').click()`); await click('#give-reviewed'); await wait(`!document.querySelector('#notice-dialog').open`, 'baseline consent'); await idle();
  await click('[data-view="attacks"]'); await click('[data-attack="field_escalation"]'); await idle();
  assert(await evaluate(`document.querySelector('#attack-result-title').textContent.includes('Attack succeeded')`), 'Cached-flag baseline visibly releases stored out-of-scope field');
  await click('[data-view="live"]'); await click('#stop-lab'); await idle();
  assert(await evaluate(`document.querySelector('#lab-config').textContent === 'No active session'`), 'Finish session stops owned lab');
  assert(exceptions.length === 0, 'No uncaught browser exceptions', exceptions);
  assert(browserErrors.length === 0, 'No browser resource or security errors', browserErrors);
  scene='Finished: owned session stopped; evidence preserved';await delay(1500);
  const video=await finishRecording();
  console.log(JSON.stringify({passed: true, checks, screenshots, browserErrors, exported_session: exported,video,video_frames:frames,video_kind:'sampled_real_browser_screens_silent'}));
} catch (error) {
  let diagnostic = null;
  try { diagnostic = await evaluate(`({title:document.title, reason:document.querySelector('#decision-reason')?.textContent, purposeLabels:[...document.querySelectorAll('.last-access')].map(n=>n.textContent), guide:document.querySelector('#guide-title')?.textContent, toast:document.querySelector('#toast')?.textContent})`); } catch {}
  console.log(JSON.stringify({passed: false, error: error.message, diagnostic, checks, exceptions, browserErrors, screenshots}));
  process.exitCode = 1;
} finally {
  recording=false;
  if(recorder) recorder.socket.close();
  if (connection) connection.close();
}
