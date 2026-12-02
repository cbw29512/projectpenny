import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

test("four stable launch product IDs and accurate preview status",()=>{
  const html=readFileSync("website/index.html","utf8");
  const section=html.match(/<section id="penny-store"[\s\S]*?<\/section>/)?.[0];
  assert.ok(section);
  assert.deepEqual([...section.matchAll(/data-merch-id="([^"]+)"/g)].map(x=>x[1]),
    ["underfunded-mug-v1","underfunded-shirt-v1","underfunded-hoodie-v1","underfunded-sticker-v1"]);
  assert.equal([...section.matchAll(/In development · not for sale/g)].length,4);
  assert.match(section,/Every net merchandise dollar supports Penny/);
  assert.doesNotMatch(section,/<form|<button|https?:\/\/|Buy now|Add to cart/i);
});
test("store does not relax existing CSP",()=>{
  assert.match(readFileSync("website/_headers","utf8"),/connect-src 'none'/);
  assert.doesNotMatch(readFileSync("website/assets/merch-store.css","utf8"),/url\(|@import/);
});
