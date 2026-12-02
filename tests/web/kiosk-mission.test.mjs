import test from "node:test";
import assert from "node:assert/strict";
import {missionProgress} from "../../kiosk/state.mjs";
const finance=(net_receipts,expenses)=>({status:"recorded_unreconciled",net_receipts,expenses,community_support:999999999,recorded_cash:999999999});
test("mission excludes funding and keeps first cent visible",()=>{
  const p=missionProgress(finance(2,1));
  assert.equal(p.earned,1);
  assert.equal(p.remaining,99999999);
  assert.equal(p.percent,0.000001);
});
test("negative starting result increases the remaining target",()=>{
  const p=missionProgress(finance(0,15000));
  assert.equal(p.earned,-15000);
  assert.equal(p.remaining,100015000);
  assert.equal(p.bar,0);
});
test("unknown is not zero and goal is not a ceiling",()=>{
  assert.equal(missionProgress(null),null);
  assert.equal(missionProgress(finance("1",0)),null);
  const p=missionProgress(finance(120000000,0));
  assert.equal(p.remaining,0);
  assert.equal(p.bar,100);
  assert.equal(p.percent,120);
});
