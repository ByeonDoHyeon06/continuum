import { inspectQuota } from "./quota-observation.mjs";
function check(name, condition){if(!condition)throw new Error("failed: "+name);}
function runTests(){
  const a=inspectQuota("codex",{id:7,result:{rateLimits:{primary:{usedPercent:92,windowDurationMins:300,resetsAt:1800000000},secondary:{usedPercent:25,windowDurationMins:10080,resetsAt:1800100000}}}});
  check("codex primary/secondary",a.windows.length===2&&a.windows[0].usedPercent===92&&a.windows[1].durationMinutes===10080);
  check("no eligibility claim",a.eligibleToResume===null&&a.coverage==="unverified");
  const b=inspectQuota("claude",{session_id:"PRIVATE",rate_limits:{five_hour:{used_percentage:88,resets_at:1800000000},seven_day:{used_percentage:10,resets_at:1800100000}},secret:"PRIVATE"});
  check("claude windows",b.windows.length===2&&b.windows[0].durationMinutes===300);
  check("redaction",!JSON.stringify(b).includes("PRIVATE"));
  check("missing quota",inspectQuota("claude",{}).issues.includes("missing-or-invalid-quota"));
  check("zero usage valid",inspectQuota("claude",{rate_limits:{five_hour:{used_percentage:0,resets_at:1800000000}}}).windows[0].usedPercent===0);
  check("invalid percent",inspectQuota("codex",{result:{rateLimits:{primary:{usedPercent:101}}}}).windows.length===0);
  check("no string coercion",inspectQuota("claude",{rate_limits:{five_hour:{used_percentage:"90"}}}).windows.length===0);
  check("unknown reset",inspectQuota("claude",{rate_limits:{five_hour:{used_percentage:99,resets_at:-1}}}).windows[0].resetsAtEpochSeconds===null);
  check("additional windows",inspectQuota("codex",{result:{rateLimits:{primary:{usedPercent:1,resetsAt:1800000000},individualLimit:{remainingPercent:2}},rateLimitsByLimitId:{other:{}}}}).issues.includes("additional-limit-map-uninterpreted"));
  check("uninterpreted metadata",inspectQuota("codex",{result:{rateLimits:{primary:{usedPercent:1},individualLimit:{remainingPercent:2}}}}).issues.includes("uninterpreted-quota-fields"));
  check("null secondary",inspectQuota("codex",{result:{rateLimits:{primary:{usedPercent:1,resetsAt:1800000000},secondary:null}}}).windows.length===1);
  check("malformed window",inspectQuota("claude",{rate_limits:{five_hour:[]}}).issues.includes("malformed-window"));
  let rejected=false;try{inspectQuota("gemini",{});}catch{rejected=true;}check("unsupported provider",rejected);
  return 14;
}
console.log("Passed offline assertions:", runTests());
