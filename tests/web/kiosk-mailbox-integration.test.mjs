import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
const read = name => readFileSync(new URL(name, import.meta.url), "utf8");
test("existing private mailbox panel stays in consolidated kiosk only",()=>{
  const html=read("../../kiosk/index.html");
  const publicPage=read("../../website/index.html");
  const js=read("../../kiosk/mailbox.mjs");
  for (const id of ["mentor-task","mentor-phase","mentor-stamp","mailbox-health",
                    "mailbox-messages","mailbox-updated"]) {
    assert.equal(html.split('id="'+id+'"').length,2);
    assert.ok(!publicPage.includes('id="'+id+'"'));
  }
  assert.ok(html.includes('src="/mailbox.mjs"'));
  assert.ok(js.includes('fetch("/api/mailbox"'));
  assert.ok(!js.includes("innerHTML"));
  assert.ok(js.includes("setTimeout(poll,5000)"));
  assert.ok(!publicPage.includes("/api/mailbox"));
});
