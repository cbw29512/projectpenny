import test from "node:test";
import assert from "node:assert/strict";
import { projectCompanyQueue, projectExternalIntelligence } from "../kiosk/command-center-state.mjs";

test("research assignment is not proof of inference activity", () => {
  const board = {connection:"connected", lanes:{running:[{assignee:"research",title:"R001"},{assignee:"penny",title:"P01"}],ready:[{assignee:"research"}],blocked:[{assignee:"qc"}]}};
  const result = projectCompanyQueue(board,"online");
  assert.equal(result.status,"ASSIGNED");
  assert.equal(result.assignment,"R001");
  assert.equal(result.assigned,2);
  assert.equal(result.blocked,1);
  assert.equal(result.ownerDependencies,null);
  assert.equal(result.suggestions,null);
  assert.equal(result.learning,null);
});
test("stale scheduler does not become empty company", () => {
  const result = projectCompanyQueue({connection:"stale",lanes:{running:[{assignee:"research",title:"old"}]}},"unknown");
  assert.equal(result.status,"UNKNOWN");
  assert.equal(result.assigned,null);
  assert.equal(result.blocked,null);
});
test("down gateway is distinct from assigned work", () => {
  assert.equal(projectCompanyQueue({connection:"connected",lanes:{running:[{assignee:"research",title:"R001"}]}},"down").status,"DOWN");
});


test("external intelligence counts remain separated and stale data is unknown", () => {
  const snapshot = {schema:"penny-external-intelligence/v1",sampled_at:100,
    counts:{lead:1,source_reported:0,corroborated:1},
    recent:[{kind:"failure",level:"corroborated",retrieved_at:90},
      {kind:"opportunity",level:"lead",retrieved_at:80}]};
  assert.deepEqual(projectExternalIntelligence(snapshot,100),
    {lead:1,reported:0,corroborated:1});
  assert.equal(projectExternalIntelligence(snapshot,146),null);
  assert.equal(projectExternalIntelligence(null,100),null);
  assert.equal(projectExternalIntelligence({...snapshot,counts:{lead:1,source_reported:0,corroborated:0}},100),null);
  assert.equal(projectExternalIntelligence({...snapshot,recent:[{...snapshot.recent[0],text:"untrusted raw post"},snapshot.recent[1]]},100),null);
});
