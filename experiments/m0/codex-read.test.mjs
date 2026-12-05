import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { readQuota } from './codex-read.mjs';
const fake = fileURLToPath(new URL('./fake-app-server.mjs', import.meta.url));
const run = (mode, timeoutMs = 3000) => readQuota(process.execPath,[fake,mode],{timeoutMs});
test('read-only handshake, numeric output, notifications and privacy', async () => {
  const result = await run('ok');
  assert.equal(result.windows[0].usedPercent,92);
  assert.equal(result.eligibleToResume,null);
  assert.equal(result.coverage,'unverified');
  assert.ok(!JSON.stringify(result).includes('PRIVATE'));
  assert.ok(Number.isFinite(Date.parse(result.observedAt)));
});
test('empty payload never implies eligibility', async () => {
  const result = await run('empty');
  assert.equal(result.windows.length,0);
  assert.equal(result.eligibleToResume,null);
});
for (const [mode,expected] of [['timeout','timeout'],['exit','server-exited'],['malformed','invalid-json'],['large','response-too-large'],['server-request','unexpected-server-request'],['wrong-id','unexpected-response-id'],['rpc-error','rpc-error']]) {
  test(mode,async () => assert.rejects(run(mode,mode==='timeout'?300:3000),{message:expected}));
}
test('missing binary',async()=>assert.rejects(readQuota('continuum-nonexistent-test-binary',[],{timeoutMs:3000}),{message:'spawn-failed'}));
