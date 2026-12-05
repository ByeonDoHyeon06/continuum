import { createInterface } from 'node:readline';
const mode = process.argv[2];
const input = createInterface({ input: process.stdin });
let step = 0;
const send = x => console.log(JSON.stringify(x));
for await (const line of input) {
  const m = JSON.parse(line);
  if (step === 0 && m.method === 'initialize' && m.id === 1) {
    step++;
    if (mode === 'timeout') continue;
    if (mode === 'exit') process.exit(0);
    if (mode === 'malformed') { console.log('not JSON'); continue; }
    if (mode === 'large') { console.log('x'.repeat(1024 * 1024 + 1)); continue; }
    if (mode === 'server-request') { send({id:99,method:'approval/request'}); continue; }
    if (mode === 'wrong-id') { send({id:10,result:{}}); continue; }
    if (mode === 'rpc-error') { send({id:1,error:{message:'PRIVATE'}}); continue; }
    send({id:1,result:{codexHome:'PRIVATE'}});
  } else if (step === 1 && m.method === 'initialized' && !Object.hasOwn(m,'id')) {
    step++;
  } else if (step === 2 && m.id === 2 && m.method === 'account/rateLimits/read') {
    step++;
    send({method:'account/updated',params:{email:'PRIVATE'}});
    send({id:2,result:mode==='empty'?{}:{rateLimits:{primary:{usedPercent:92,resetsAt:1800000000,windowDurationMins:300}},private:'PRIVATE'}});
  } else {
    send({id:99,error:{message:'unexpected method'}});
    process.exit(1);
  }
}
