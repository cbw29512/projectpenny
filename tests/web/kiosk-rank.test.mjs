import test from "node:test";
import assert from "node:assert/strict";
import {validBusinessRank,rankRows} from "../../kiosk/state.mjs";
const a={root_id:"a",title:"Stickers",score:2,missed:1,trials:3,created_at:10,last_success:40};
const b={root_id:"b",title:"Other",score:0,missed:1,trials:1,created_at:50,last_success:null};
test("proven businesses stay above newer misses",()=>{
  assert.equal(validBusinessRank([a,b],100),true);
  assert.deepEqual(rankRows([b,a]).map(r=>r.root_id),["a","b"]);
  assert.equal(validBusinessRank([a,a],100),false);
  assert.equal(validBusinessRank([{...a,trials:1}],100),false);
  assert.equal(validBusinessRank([{...b,last_success:90}],100),false);
});
