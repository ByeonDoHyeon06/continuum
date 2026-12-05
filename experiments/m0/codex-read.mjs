import { spawn } from 'node:child_process';
import { inspectQuota } from './quota-observation.mjs';

// M0 experiment: read-only protocol, no thread/turn/login/reset calls.
export function readQuota(command, args, { timeoutMs = 10000 } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { shell: false, stdio: ['pipe', 'pipe', 'ignore'] });
    let stage = 0, buffer = '', received = 0, settled = false;
    const timer = setTimeout(() => finish('timeout'), timeoutMs);
    function finish(error, value) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      child.stdin.destroy();
      child.stdout.destroy();
      child.kill();
      if (error) reject(new Error(error)); else resolve(value);
    }
    function send(message) {
      if (!settled) child.stdin.write(JSON.stringify(message) + '\n');
    }
    child.on('error', () => finish('spawn-failed'));
    child.on('exit', () => finish('server-exited'));
    child.stdin.on('error', () => finish('transport-error'));
    child.stdout.on('error', () => finish('transport-error'));
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => {
      received += Buffer.byteLength(chunk);
      if (received > 1024 * 1024) return finish('response-too-large');
      buffer += chunk;
      let end;
      while (!settled && (end = buffer.indexOf('\n')) !== -1) {
        const line = buffer.slice(0, end);
        buffer = buffer.slice(end + 1);
        if (!line.trim()) continue;
        let msg;
        try { msg = JSON.parse(line); } catch { return finish('invalid-json'); }
        if (!msg || typeof msg !== 'object' || Array.isArray(msg)) return finish('invalid-message');
        if (typeof msg.method === 'string') {
          if (Object.hasOwn(msg, 'id')) return finish('unexpected-server-request');
          continue; // Notifications are not quota coverage evidence.
        }
        if (msg.id !== stage + 1) return finish('unexpected-response-id');
        if (Object.hasOwn(msg, 'error')) return finish('rpc-error');
        if (!msg.result || typeof msg.result !== 'object' || Array.isArray(msg.result)) return finish('invalid-result');
        if (stage === 0) {
          stage = 1;
          send({ method: 'initialized' });
          send({ id: 2, method: 'account/rateLimits/read' });
        } else {
          const report = inspectQuota('codex', msg);
          finish(null, { ...report, source: 'app-server-read-probe', observedAt: new Date().toISOString() });
        }
      }
    });
    send({ id: 1, method: 'initialize', params: { clientInfo: { name: 'continuum_m0_probe', version: '0.0.0' } } });
  });
}
