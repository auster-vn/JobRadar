import http from "k6/http";
import exec from "k6/execution";
import {check} from "k6";
import {Rate, Trend} from "k6/metrics";

const base = __ENV.STAGING_URL;
if (!base || !/^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(base) && __ENV.CONFIRM_STAGING !== "1")
  throw new Error("Provide a staging URL and set CONFIRM_STAGING=1 for remote staging.");
const duration = __ENV.DURATION || "15m";
const rate = Number(__ENV.RATE || 10);
const throttled = new Rate("responses_429");
const failures = new Rate("responses_5xx");
const latency = {jobs:new Trend("jobs_ms",true),market:new Trend("market_ms",true),salary:new Trend("salary_ms",true)};
export const options = {
  scenarios:{pilot:{executor:"constant-arrival-rate",rate,timeUnit:"1s",duration,preAllocatedVUs:12,maxVUs:60}},
  thresholds:{responses_5xx:["rate<0.01"],checks:["rate>0.99"],dropped_iterations:["count==0"],
    jobs_ms:["p(95)<500"],market_ms:["p(95)<800"],salary_ms:["p(95)<800"]},
};
export default function () {
  const slot = exec.scenario.iterationInTest%20;
  const label=slot<12?"jobs":slot<17?"market":"salary";
  const url=base+(label==="jobs"?(slot%2 ? "/api/jobs?limit=20&level=mid" : "/api/jobs?limit=20&query=developer") :
    label==="market"?"/api/analytics/market/overview":"/api/salary/bands?title=Backend%20Developer&level=mid&location=Ho%20Chi%20Minh");
  const result=http.get(url,{tags:{flow:label},timeout:"10s"});
  latency[label].add(result.timings.duration);
  throttled.add(result.status===429);
  failures.add(result.status>=500);
  check(result,{"request succeeded":r=>r.status===200});
}
