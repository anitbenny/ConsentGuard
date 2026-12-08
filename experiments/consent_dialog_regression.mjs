const [base,endpoint]=process.argv.slice(2),checks=[];let socket,seq=0;const pending=new Map();
function check(passed,name,actual=null){checks.push({passed:!!passed,name,actual});if(!passed)throw new Error(name)}
function send(method,params={}){const id=++seq;return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}))})}
async function evaluate(expression,awaitPromise=false){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise});if(r.exceptionDetails)throw new Error(r.exceptionDetails.text);return r.result.value}
async function wait(expression){for(let n=0;n<300;n++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,100));}throw new Error('Condition timed out: '+expression)}
async function click(s){await wait(`!document.querySelector(${JSON.stringify(s)}).disabled`);await evaluate(`document.querySelector(${JSON.stringify(s)}).click()`)}
try{
 const targets=await(await fetch(endpoint+'/json/list')).json();socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject});socket.onmessage=e=>{const m=JSON.parse(e.data),p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(new Error(m.error.message)):p.resolve(m.result)}};
 await send('Page.enable');await send('Runtime.enable');await send('Page.navigate',{url:base});await wait('document.querySelector("#purpose-list")?.children.length===3');
 await click('#start-lab');await wait('document.body.getAttribute("aria-busy")==="false" && document.querySelector("#lab-config").textContent.includes("TTL 0s")');
 // Preserve the real response; hold its delivery to expose the opening-dialog refresh window.
 await evaluate(`window.realFetch=window.fetch;window.holdState=true;window.fetch=async(...args)=>{const response=await realFetch(...args);if(holdState && String(args[0]).startsWith('/api/state')){holdState=false;window.stateHeld=true;await new Promise(resolve=>window.releaseState=resolve)}return response}`);
 await click('#guide-next');await wait('window.stateHeld && document.querySelector("#notice-dialog").open && document.body.getAttribute("aria-busy")==="true"');
 await evaluate(`document.querySelectorAll('#notice-options input').forEach(i=>i.click())`);
 check(await evaluate(`document.querySelector('#give-reviewed').disabled`),'Consent confirmation stays disabled while opening refresh is busy');
 await evaluate('releaseState()');await wait('document.body.getAttribute("aria-busy")==="false"');
 check(await evaluate(`!document.querySelector('#give-reviewed').disabled`),'Reviewed consent becomes actionable when refresh finishes');
 await evaluate(`document.querySelector('#notice-options input').click()`);
 check(await evaluate(`document.querySelector('#give-reviewed').disabled`),'Unchecked purpose keeps confirmation disabled');
 await evaluate(`document.querySelector('#notice-options input').click()`);await click('#give-reviewed');
 await wait(`!document.querySelector('#notice-dialog').open && [...document.querySelectorAll('.purpose-header .tag')].every(t=>t.textContent==='GRANTED')`);
 check(true,'After refresh the real service records every separately reviewed consent');
 console.log(JSON.stringify({passed:true,checks,screenshots:{}}));
}catch(error){console.log(JSON.stringify({passed:false,error:error.message,checks,screenshots:{}}));process.exitCode=1}
finally{try{if(socket){await evaluate('window.releaseState?.()');socket.close()}}catch{}}
