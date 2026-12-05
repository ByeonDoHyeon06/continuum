import { readQuota } from './codex-read.mjs';
// Explicit invocation only. Uses the installed CLI's existing account/configuration.
if (process.argv.length !== 3 || process.argv[2] !== '--read-quota') {
  console.error('Usage: node codex-read-cli.mjs --read-quota');
  process.exitCode = 2;
} else {
  try {
    const report = await readQuota('codex', ['app-server', '--listen', 'stdio://']);
    console.log(JSON.stringify(report, null, 2));
    if (!report.windows.length) process.exitCode = 3;
  } catch (error) {
    console.error('Quota probe failed:', error.message);
    process.exitCode = 1;
  }
}
