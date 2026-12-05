// Experimental, offline-only. Not a production quota adapter.
export function inspectQuota(provider, payload) {
  const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
  if (!["codex", "claude"].includes(provider)) throw new Error("unsupported provider");
  const windows = [];
  const issues = new Set();
  const source = provider === "codex" ? "app-server-read-fixture" : "statusline-fixture";
  const root = provider === "codex" ? payload?.result : payload;
  const limits = provider === "codex" ? root?.rateLimits : root?.rate_limits;
  if (!isObject(limits)) issues.add("missing-or-invalid-quota");
  const names = provider === "codex" ? ["primary", "secondary"] : ["five_hour", "seven_day", "spend_limit"];
  for (const name of names) {
    const entry = limits?.[name];
    if (entry === null || entry === undefined) continue;
    if (!isObject(entry)) { issues.add("malformed-window"); continue; }
    const used = provider === "codex" ? entry.usedPercent : entry.used_percentage;
    const reset = provider === "codex" ? entry.resetsAt : entry.resets_at;
    if (typeof used !== "number" || !Number.isFinite(used) || used < 0 || used > 100) {
      issues.add("invalid-used-percent"); continue;
    }
    const resetAt = Number.isSafeInteger(reset) && reset > 0 ? reset : null;
    if (resetAt === null) issues.add("unknown-reset");
    const duration = provider === "codex" ? entry.windowDurationMins : (name === "five_hour" ? 300 : name === "seven_day" ? 10080 : null);
    windows.push({window:name, unit:"percent", usedPercent:used, resetsAtEpochSeconds:resetAt, durationMinutes:Number.isSafeInteger(duration)&&duration>0?duration:null});
  }
  if (isObject(limits)) {
    if (Object.keys(limits).some(key => !names.includes(key) && limits[key] !== null && limits[key] !== undefined)) issues.add("uninterpreted-quota-fields");
  }
  if (provider === "codex" && root?.rateLimitsByLimitId != null) issues.add("additional-limit-map-uninterpreted");
  if (!windows.length) issues.add("no-usable-windows");
  return {provider,source,coverage:"unverified",windows,issues:[...issues].sort(),eligibleToResume:null};
}
