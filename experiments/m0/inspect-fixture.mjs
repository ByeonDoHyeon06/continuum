// Read a synthetic or explicitly sanitized JSON fixture from stdin. No network or host control.
import { inspectQuota } from "./quota-observation.mjs";
const provider = process.argv[2];
try {
  let data = "";
  for await (const chunk of process.stdin) {
    data += chunk;
    if (Buffer.byteLength(data) > 1024 * 1024) throw new Error("input too large");
  }
  const result = inspectQuota(provider, JSON.parse(data));
  console.log(JSON.stringify(result, null, 2));
} catch {
  console.error("Invalid fixture or unsupported provider.");
  process.exitCode = 1;
}
