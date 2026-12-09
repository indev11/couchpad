import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { charKey, fmtTime, openSections, progressAt, installMode, keyboardOpen, mergeMods, pinFromHash, toggleMod } from "./couch.js";
import { KEY_NAMES, MODS } from "./macros.js";

test("modifier chips: toggle keeps canonical order, merge unions", () => {
  let armed = [];
  armed = toggleMod(armed, "shift");
  armed = toggleMod(armed, "ctrl");
  assert.deepEqual(armed, ["ctrl", "shift"]);
  assert.deepEqual(toggleMod(armed, "ctrl"), ["shift"]);
  assert.deepEqual(mergeMods(["shift"], ["ctrl", "shift"]), ["ctrl", "shift"]);
  assert.deepEqual(mergeMods([], []), []);
});

test("typed char to key: letters, digits, caps add shift, punctuation, else null", () => {
  assert.deepEqual(charKey("c"), { key: "c", mods: [] });
  assert.deepEqual(charKey("7"), { key: "7", mods: [] });
  assert.deepEqual(charKey("V"), { key: "v", mods: ["shift"] });
  assert.deepEqual(charKey(" "), { key: "space", mods: [] });
  assert.deepEqual(charKey("."), { key: "period", mods: [] });
  assert.equal(charKey("é"), null);
  assert.equal(charKey("ab"), null);
  assert.equal(charKey("toString"), null);
});

test("pin fragment: valid, invalid, absent", () => {
  assert.equal(pinFromHash("#pin=123456"), "123456");
  assert.equal(pinFromHash("#pin=12345"), "");
  assert.equal(pinFromHash("#pin=12a456"), "");
  assert.equal(pinFromHash("#pin="), "");
  assert.equal(pinFromHash(""), null);
  assert.equal(pinFromHash("#other=1"), null);
});

test("keyboard open only when the visual viewport is much shorter", () => {
  assert.equal(keyboardOpen(844, 844), false);
  assert.equal(keyboardOpen(844, 780), false); // Safari toolbar shifts
  assert.equal(keyboardOpen(844, 470), true);
});

test("install banner mode", () => {
  const ios = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari";
  const base = { ua: ios, standalone: false, dismissed: false, canPrompt: false };
  assert.equal(installMode(base), "ios");
  assert.equal(installMode({ ...base, standalone: true }), null);
  assert.equal(installMode({ ...base, dismissed: true }), null);
  assert.equal(installMode({ ...base, ua: "Android Chrome", canPrompt: true }), "android");
  assert.equal(installMode({ ...base, ua: "Android Chrome" }), null);
  assert.equal(installMode({ ...base, ua: "Android Chrome", canPrompt: true, standalone: true }), null);
});

test("every key button in index.html uses a key and mods the PC accepts", () => {
  const html = readFileSync(new URL("./index.html", import.meta.url), "utf8");
  const keys = [...html.matchAll(/data-key="([^"]*)"/g)].map((m) => m[1]);
  const mods = [...html.matchAll(/data-mods="([^"]*)"/g)].flatMap((m) => m[1].split(" "));
  assert.ok(keys.length > 40);
  for (const k of keys) assert.ok(KEY_NAMES.includes(k), `unknown key ${k}`);
  for (const m of mods) assert.ok(MODS.includes(m), `unknown mod ${m}`);
  // video-site keys with no media-key equivalent; play, volume, fullscreen and next are the buttons above
  for (const k of ["j", "l", "c", "comma", "period", "t", "end", "0", "9"]) {
    assert.ok(new RegExp(`id="m-video"[\\s\\S]*data-key="${k}"`).test(html), `video ${k} missing`);
  }
});

test("openSections: saved choice wins, else the old Media mode is carried over", () => {
  assert.deepEqual(openSections(null, "youtube"), ["video"]);
  assert.deepEqual(openSections(null, "spotify"), ["spotify"]);
  assert.deepEqual(openSections(null, "player"), []);
  assert.deepEqual(openSections("", "anime"), []);
  assert.deepEqual(openSections("video mixer", null), ["video", "mixer"]);
});

test("progress: only a playing track advances, clamped to duration, unknown stays null", () => {
  assert.equal(progressAt(10, 200, true, 2500), 12.5);
  assert.equal(progressAt(10, 200, false, 2500), 10);
  assert.equal(progressAt(199, 200, true, 5000), 200);
  assert.equal(progressAt(null, 200, true, 1000), null);
  assert.equal(progressAt(5, null, true, 1000), null);
});

test("fmtTime: m:ss, h:mm:ss, unknown", () => {
  assert.equal(fmtTime(0), "0:00");
  assert.equal(fmtTime(75.9), "1:15");
  assert.equal(fmtTime(3725), "1:02:05");
  assert.equal(fmtTime(null), "-:--");
  assert.equal(fmtTime(-3), "-:--");
});

test("watchdog: pings when quiet, gives up only when nothing answers", async (t) => {
  const { watchdog } = await import("./couch.js");
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let pings = 0, dead = 0;
  const dog = watchdog(() => pings++, () => dead++);
  dog.seen();
  t.mock.timers.tick(4999);
  assert.equal(pings, 0);
  t.mock.timers.tick(1);
  assert.equal(pings, 1);
  dog.seen(); // the pong
  t.mock.timers.tick(4999);
  assert.equal(dead, 0);
  t.mock.timers.tick(1);
  t.mock.timers.tick(4000); // no pong this time
  assert.deepEqual([pings, dead], [2, 1]);
});

test("watchdog: probe asks at once with a short deadline, stop cancels", async (t) => {
  const { watchdog } = await import("./couch.js");
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let pings = 0, dead = 0;
  const dog = watchdog(() => pings++, () => dead++);
  dog.probe(1500);
  assert.equal(pings, 1);
  t.mock.timers.tick(1500);
  assert.equal(dead, 1);
  dog.probe(1500);
  dog.stop();
  t.mock.timers.tick(60000);
  assert.deepEqual([pings, dead], [2, 1]);
});

test("PC address: typed or scanned, default port, junk refused", async () => {
  const { parseTarget } = await import("./couch.js");
  assert.deepEqual(parseTarget(" 192.168.1.5 "), { host: "192.168.1.5:8765", pin: null });
  assert.deepEqual(parseTarget("mypc.local:9000"), { host: "mypc.local:9000", pin: null });
  assert.deepEqual(parseTarget("http://192.168.1.5:8765/#pin=123456"), { host: "192.168.1.5:8765", pin: "123456" });
  assert.deepEqual(parseTarget("http://10.0.0.2:80/"), { host: "10.0.0.2:80", pin: null });
  for (const bad of ["", "hello world", "https://x", "javascript://x", "ftp://1.2.3.4", "http://a:b@host", "http://"]) assert.equal(parseTarget(bad), null, bad);
});
