import test from "node:test";
import assert from "node:assert/strict";
import {validBoard,boardGroups} from "../../kiosk/state.mjs";
const row={opportunity_id:"a",title:"Idea",lane:"target_met",state:"measured",updated_at:1,finance_status:"unavailable",direct_result_cents:null};
test("board preserves operational outcomes and missing finance",()=>{assert.equal(validBoard([row],2),true);assert.equal(boardGroups([row]).find(g=>g.key==="target_met").rows.length,1);assert.equal(validBoard([{...row,direct_result_cents:0}],2),false);assert.equal(validBoard([{...row,lane:"profitable"}],2),false);});
