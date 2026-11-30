import test from "node:test";
import assert from "node:assert/strict";
import {parseCEOJournal} from "../../website/assets/ceo-journal-state.mjs";
const sample={schema:"penny-ceo-journal-v1",status:"reviewed",generated_at:1800000000,
  expires_at:1800003600,events:[{kind:"listing_draft_saved",day_epoch:1799971200}]};
const parse=(v,now=1800000001)=>parseCEOJournal(JSON.stringify(v),now);
test("public journal refuses private candidates, raw reasons and stale events",()=>{
  assert.equal(parse(sample).status,"reviewed");
  assert.equal(parse(sample).events[0].label,"A private product listing was updated successfully.");
  assert.equal(parse({...sample,status:"candidate"}).status,"unavailable");
  assert.equal(parse(sample,1800003600).status,"stale");
  for(const event of [{...sample.events[0],reason:"private"},
    {kind:"secret",day_epoch:1799971200},{kind:"ceo_held",day_epoch:1800000001}]){
    assert.equal(parse({...sample,events:[event]}).status,"unavailable");
  }
  assert.equal(parse({...sample,events:Array(21).fill(sample.events[0])}).status,"unavailable");
});
