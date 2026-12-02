import test from "node:test";
import assert from "node:assert/strict";
import { stepSummary, pageButtons, serializedSize, SAVE_LIMIT, needsConfirm } from "./macros.js";
import { ICONS } from "./icons.js";

test("stepSummary covers every step kind", () => {
  assert.equal(stepSummary({ key: "m", mods: ["ctrl", "shift"] }), "Ctrl+Shift+M");
  assert.equal(stepSummary({ key: "enter" }), "Enter");
  assert.equal(stepSummary({ text: "hello" }), "Type: hello");
  assert.equal(stepSummary({ wait: 300 }), "Wait 300 ms");
  assert.equal(stepSummary({ url: "https://x.io" }), "Open https://x.io");
  assert.equal(stepSummary({ media: "mute" }), "Media: mute");
  assert.equal(stepSummary({ app: "calc" }), "App");
  assert.equal(stepSummary({ run: ["a"] }), "Command");
  assert.equal(stepSummary({ script: "x" }), "Command");
});

test("serializedSize counts UTF-8 bytes", () => {
  assert.equal(serializedSize({ a: "é" }), JSON.stringify({ a: "é" }).length + 1);
  assert.equal(SAVE_LIMIT, 60 * 1024);
});

test("needsConfirm only for protected === true", () => {
  assert.equal(needsConfirm({ protected: true }), true);
  assert.equal(needsConfirm({ protected: false }), false);
  assert.equal(needsConfirm({}), false);
});

test("pageButtons", () => {
  const pages = [{ id: "p1", buttons: [{ id: "a" }] }];
  assert.deepEqual(pageButtons(pages, "p1"), [{ id: "a" }]);
  assert.deepEqual(pageButtons(pages, "nope"), []);
});

test("ICONS has the 24 names plus fallback", () => {
  const names = "mic mic-off volume play pause skip monitor camera lock moon power globe app keyboard text folder music video home search star bolt settings clock".split(" ");
  assert.equal(names.length, 24);
  for (const n of [...names, "fallback"]) assert.ok(typeof ICONS[n] === "string" && ICONS[n].length > 0, n);
});
