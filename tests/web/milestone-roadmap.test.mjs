import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {MILESTONES,roadmap} from "../../website/assets/milestone-roadmap-state.mjs";

const NOW=1700000000;
function fixture(receipts,refunds=0,costs=0,fees=0) {
  return {status:"reviewed",version:1,generated_at:NOW-5,expires_at:NOW+60,
    payload:{schema:"penny-progress-v1",business:null,finance:{
      commercial_receipts:receipts,commercial_refunds:refunds,
      community_support:100000000000,founder_cash_funding:100000000000,
      founder_paid_costs:0,operating_expenses:costs,payment_fees:fees,
      commercial_result_after_recorded_costs:receipts-refunds-costs-fees,
      matched_cash:0,statement_at:NOW-10}}};
}
const get=(f,now=NOW)=>roadmap(JSON.stringify(f),now);
test("million is not terminal; next planned threshold is five million",()=>{
  const state=get(fixture(100000000));
  assert.equal(state.next.cents,500000000);
  assert.equal(state.rows.find(r=>r.cents===100000000).status,"threshold_met");
});
test("support and founder money do not unlock thresholds",()=>{
  const state=get(fixture(0));
  assert.equal(state.amount,0);
  assert.ok(state.rows.every(r=>r.status==="not_yet"));
});
test("refunds, expenses and fees reduce eligibility",()=>{
  const state=get(fixture(100000,10000,80000,9500));
  assert.equal(state.amount,500);
  assert.equal(state.next.cents,1000);
});
test("stale, missing and inconsistent data do not show thresholds met",()=>{
  const wrong=fixture(1000);wrong.payload.finance.commercial_result_after_recorded_costs=999999;
  for(const state of [get(wrong),get(fixture(1000),NOW+60),
    get({status:"unavailable",payload:null}),roadmap("{",NOW)]) {
    assert.equal(state.amount,null);
    assert.ok(state.rows.every(r=>r.status==="unverified"));
  }
});
test("beyond largest listed threshold has no termination flag",()=>{
  const state=get(fixture(200000000000));
  assert.equal(state.next,null);
  assert.equal(state.status,"reviewed");
  assert.ok(state.rows.every(r=>r.status==="threshold_met"));
  assert.ok(MILESTONES.every((m,i)=>!i||m.cents>MILESTONES[i-1].cents));
});
test("website uses actual snapshot, no fake initial figures or network writes",()=>{
  const html=readFileSync("website/index.html","utf8");
  assert.match(html,/id="milestone-roadmap-list"/);
  assert.match(html,/src="\/assets\/milestone-roadmap.mjs"/);
  assert.doesNotMatch(readFileSync("website/assets/milestone-roadmap.mjs","utf8"),/\bfetch\s*\(|innerHTML\s*=/);
});
