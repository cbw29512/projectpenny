import test from "node:test";
import assert from "node:assert/strict";
import {validLearning,learningLabels,validSnapshot} from "../../kiosk/state.mjs";
const empty={active:0,pending:0,recall_events:0,recalled_records:0,last_recall_at:null};
test("zero is observed, absent data is unavailable, selection is not applied learning",()=>{
  assert.ok(validLearning(empty,100));
  assert.equal(learningLabels(undefined).active,"—");
  assert.match(learningLabels(empty).recall,/no recall recorded/);
  const recalled={...empty,active:1,pending:1,recall_events:2,recalled_records:1,last_recall_at:99};
  assert.ok(validLearning(recalled,100));
  assert.match(learningLabels(recalled).recall,/2 attempts · 1 records selected/);
  for (const bad of [{...empty,active:-1},{...empty,pending:"1"},
    {...empty,last_recall_at:99},{...recalled,last_recall_at:101},
    {...recalled,private_content:"unexpected"}]) assert.ok(!validLearning(bad,100));
  const s={sampled_at:100,paused:false,enabled:true,uncertain:false,visitor_busy:false,
    counts:{},recent:[],active:null,latest_plan:null,latest_measurement:null};
  assert.ok(validSnapshot({...s,learning:empty},100));
  assert.ok(!validSnapshot({...s,learning:{...empty,active:-1}},100));
});
