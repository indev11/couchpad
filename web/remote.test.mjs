import test, { mock } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { holdRepeat, padMode, shouldOnboard } from "./couch.js";

test("holdRepeat: one press on tap, repeats from 400 ms every 150 ms, nothing after stop", () => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval"] });
  try {
    let n = 0;
    const stop = holdRepeat(() => n++);
    assert.equal(n, 1);
    mock.timers.tick(399); assert.equal(n, 1);
    mock.timers.tick(1); assert.equal(n, 2);
    mock.timers.tick(150); assert.equal(n, 3);
    mock.timers.tick(300); assert.equal(n, 5);
    stop();
    mock.timers.tick(1000); assert.equal(n, 5);
  } finally { mock.timers.reset(); }
});

test("holdRepeat: released before 400 ms is a single press", () => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval"] });
  try {
    let n = 0;
    const stop = holdRepeat(() => n++);
    mock.timers.tick(200);
    stop();
    mock.timers.tick(2000);
    assert.equal(n, 1);
  } finally { mock.timers.reset(); }
});

test("shouldOnboard: first run only, never once paired or opened from a QR link", () => {
  assert.equal(shouldOnboard({ seen: false, paired: false, hashPin: null }), true);
  assert.equal(shouldOnboard({ seen: true, paired: false, hashPin: null }), false);
  assert.equal(shouldOnboard({ seen: false, paired: true, hashPin: null }), false);
  assert.equal(shouldOnboard({ seen: false, paired: false, hashPin: "123456" }), false);
  assert.equal(shouldOnboard({ seen: false, paired: false, hashPin: "" }), false);
});

test("padMode: trackpad unless presentation was saved; an old D-pad choice opens the trackpad", () => {
  assert.equal(padMode("dpad"), "trackpad");
  assert.equal(padMode("present"), "present");
  assert.equal(padMode(null), "trackpad");
  assert.equal(padMode("junk"), "trackpad");
});

// Every key button in the page must be one the PC accepts (agent/pcremote/protocol.py KEY_NAMES / MODS).
test("key map: every data-key / data-mods in index.html is a protocol key", () => {
  const proto = readFileSync(new URL("../agent/pcremote/protocol.py", import.meta.url), "utf8");
  const named = /KEY_NAMES = frozenset\(\s*\[([^\]]*)\]/.exec(proto)[1].match(/"([a-z]+)"/g).map((s) => s.slice(1, -1));
  const keys = new Set([...named, ...Array.from({ length: 12 }, (_, i) => `f${i + 1}`), ..."abcdefghijklmnopqrstuvwxyz0123456789"]);
  const mods = new Set(/MODS = frozenset\(\{([^}]*)\}/.exec(proto)[1].match(/"([a-z]+)"/g).map((s) => s.slice(1, -1)));
  const html = readFileSync(new URL("./index.html", import.meta.url), "utf8");
  const used = [...html.matchAll(/data-key="([^"]*)"/g)].map((m) => m[1]);
  assert.ok(used.length > 40);
  for (const k of used) assert.ok(keys.has(k), `unknown key ${k}`);
  for (const [, m] of html.matchAll(/data-mods="([^"]*)"/g)) for (const x of m.split(" ")) assert.ok(mods.has(x), `unknown mod ${x}`);
  // arrows repeat (More keys), Back is Alt+Left, Task view is Win+Tab
  for (const k of ["up", "down", "left", "right"]) assert.match(html, new RegExp(`data-key="${k}" data-repeat`));
  assert.match(html, /data-key="enter"/);
  assert.match(html, /data-key="left" data-mods="alt"/);
  assert.match(html, /data-key="tab" data-mods="win"/);
});
