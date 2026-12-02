import test from "node:test";
import assert from "node:assert/strict";
import {parseDailyReport} from "../../website/assets/ceo-daily-state.mjs";
const epoch=s=>Date.parse(s)/1000;
const metrics={plans_requested:1,plans_delegated:0,plans_held:1,listings_saved:0,
  internal_tasks_succeeded:1,internal_tasks_failed:0,internal_tasks_expired:0,
  internal_tasks_canceled:0,suggestions_reviewed:0};
function report(day,start,end){
  const t=epoch(end);
  return {schema:"penny-ceo-daily-v1",status:"reviewed",generated_at:t+1,expires_at:t+3600,
    payload:{schema:"penny-ceo-daily-v1",day,start:epoch(start),end:t,metrics}};
}
test("completed Eastern day, including both DST changes",()=>{
  for(const v of [
    report("2026-03-08","2026-03-08T05:00:00Z","2026-03-09T04:00:00Z"),
    report("2026-11-01","2026-11-01T04:00:00Z","2026-11-02T05:00:00Z")]){
    assert.equal(parseDailyReport(JSON.stringify(v),v.generated_at).metrics.plans_held,1);
    assert.equal(parseDailyReport(JSON.stringify(v),v.expires_at),null);
    assert.equal(parseDailyReport(JSON.stringify({...v,status:"candidate"}),v.generated_at),null);
    assert.equal(parseDailyReport(JSON.stringify({...v,payload:{...v.payload,secret:"private"}}),v.generated_at),null);
    assert.equal(parseDailyReport(JSON.stringify({...v,payload:{...v.payload,start:v.payload.start+1}}),v.generated_at),null);
  }
});
