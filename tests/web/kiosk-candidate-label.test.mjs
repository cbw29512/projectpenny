import test from "node:test";
import assert from "node:assert/strict";
import {candidateLabel} from "../../kiosk/state.mjs";
test("unreviewed drafts remain separate from experiments",()=>{
  assert.equal(candidateLabel(undefined),"Pending draft count unavailable");
  assert.equal(candidateLabel({pending_count:0,latest_title:null}),"Pending drafts: 0");
  assert.equal(candidateLabel({pending_count:1,latest_title:"Sticker idea"}),"Pending drafts: 1 · Latest: Sticker idea");
});
