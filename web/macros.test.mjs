import test from "node:test";
import assert from "node:assert/strict";
import { stepSummary, buttonCaption, pageButtons, serializedSize, SAVE_LIMIT, needsConfirm } from "./macros.js";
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

test("buttonCaption describes the real steps", () => {
  assert.equal(buttonCaption({ protected: true }), "Command");
  assert.equal(buttonCaption({ steps: [{ key: "d", mods: ["win"] }] }), "Win+D");
  assert.equal(buttonCaption({ steps: [{ text: "a" }, { wait: 100 }] }), "2 steps");
  assert.equal(buttonCaption({ steps: [] }), "No steps");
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

test("ICONS has the 27 names plus fallback", () => {
  const names = "mic mic-off volume play pause skip monitor camera lock moon power globe app keyboard text folder music video home search star bolt settings clock close clipboard chart".split(" ");
  assert.equal(names.length, 27);
  for (const n of [...names, "fallback"]) assert.ok(typeof ICONS[n] === "string" && ICONS[n].length > 0, n);
});

test("applyMacros clears busy, reconnects and keeps the current page if it exists", async () => {
  const { applyMacros } = await import("./macros.js");
  const pages = [{ id: "a", buttons: [] }, { id: "b", buttons: [] }];
  const prev = { connected: false, pageId: "b", busyId: "x" };
  const s = applyMacros(prev, { pages, rev: 3, readonly: true, warning: "w" });
  assert.deepEqual([s.connected, s.busyId, s.pageId, s.rev, s.readonly, s.warning], [true, null, "b", 3, true, "w"]);
  assert.equal(applyMacros({ pageId: "gone" }, { pages }).pageId, "a");
});

// ---- Task 6: editing helpers ----
import * as M from "./macros.js";

const B = (id, extra = {}) => ({ id, label: id, icon: "bolt", color: "accent", steps: [{ key: "a", mods: [] }], ...extra });
const grid = () => [{ id: "p1", name: "One", buttons: [B("a"), B("b"), B("c")] }, { id: "p2", name: "Two", buttons: [B("d")] }];
const ids = (pages, pid) => pageButtons(pages, pid).map((b) => b.id).join("");

test("newButton is a blank bolt button", () => {
  assert.deepEqual(M.newButton(), { label: "New", icon: "bolt", color: "accent", steps: [] });
  assert.notEqual(M.newButton().steps, M.newButton().steps);
});

test("moveButton swaps neighbours, clamps, never mutates", () => {
  const g = grid(), snap = JSON.stringify(g);
  assert.equal(ids(M.moveButton(g, "p1", "b", -1), "p1"), "bac");
  assert.equal(ids(M.moveButton(g, "p1", "b", 1), "p1"), "acb");
  assert.equal(ids(M.moveButton(g, "p1", "a", -1), "p1"), "abc");
  assert.equal(ids(M.moveButton(g, "p1", "c", 1), "p1"), "abc");
  assert.equal(ids(M.moveButton(g, "p1", "zzz", 1), "p1"), "abc");
  assert.deepEqual(M.moveButton(g, "p1", "b", 1).map((p) => p.id), ["p1", "p2"]);
  assert.equal(JSON.stringify(g), snap);
});

test("addStep defaults per kind; unknown kind is a no-op", () => {
  const b = M.newButton();
  const defs = { key: { key: "a", mods: [] }, text: { text: "" }, media: { media: "play_pause" }, wait: { wait: 300 }, url: { url: "https://" }, app: { app: "" } };
  for (const [k, v] of Object.entries(defs)) assert.deepEqual(M.addStep(b, k).steps, [v], k);
  assert.deepEqual(b.steps, []);
  assert.deepEqual(M.addStep(b, "run").steps, []);
});

test("removeStep and moveStep return new buttons", () => {
  const b = { label: "x", steps: [{ wait: 1 }, { wait: 2 }, { wait: 3 }] };
  assert.deepEqual(M.removeStep(b, 1).steps, [{ wait: 1 }, { wait: 3 }]);
  assert.deepEqual(M.moveStep(b, 0, 1).steps.map((s) => s.wait), [2, 1, 3]);
  assert.deepEqual(M.moveStep(b, 0, -1).steps.map((s) => s.wait), [1, 2, 3]);
  assert.deepEqual(M.moveStep(b, 2, 1).steps.map((s) => s.wait), [1, 2, 3]);
  assert.equal(b.steps.length, 3);
  assert.deepEqual(b.steps.map((s) => s.wait), [1, 2, 3]);
});

test("draftErrors mirrors the server limits", () => {
  const ok = { label: "Hi", steps: [{ key: "a", mods: ["ctrl"] }, { wait: 2000 }, { url: "https://x.io" }, { app: "0123456789ab" }, { media: "mute" }, { text: "t" }] };
  assert.deepEqual(M.draftErrors(ok), []);
  const bad = (patch) => M.draftErrors({ ...ok, ...patch }).length > 0;
  assert.ok(bad({ label: "x".repeat(25) }));
  assert.ok(bad({ label: "   " }));
  assert.ok(bad({ steps: [] }));
  assert.ok(bad({ steps: Array.from({ length: 13 }, () => ({ wait: 0 })) }));
  assert.ok(!bad({ steps: Array.from({ length: 12 }, () => ({ wait: 0 })) }));
  assert.ok(bad({ steps: [{ text: "x".repeat(301) }] }));
  assert.ok(!bad({ steps: [{ text: "x".repeat(300) }] }));
  assert.ok(bad({ steps: [{ text: "" }] }));
  assert.ok(bad({ steps: [{ wait: 2001 }] }));
  assert.ok(bad({ steps: [{ wait: -1 }] }));
  assert.ok(bad({ steps: [{ wait: 2000 }, { wait: 2000 }, { wait: 1001 }] }));
  assert.ok(!bad({ steps: [{ wait: 2000 }, { wait: 2000 }, { wait: 1000 }] }));
  assert.ok(bad({ steps: [{ url: "ftp://x" }] }));
  assert.ok(bad({ steps: [{ url: "https://" }] }));
  assert.ok(bad({ steps: [{ app: "" }] }));
  assert.ok(bad({ steps: [{ app: "XYZ" }] }));
  assert.ok(bad({ steps: [{ key: "nope", mods: [] }] }));
  assert.ok(bad({ steps: [{ key: "a", mods: ["hyper"] }] }));
  assert.ok(bad({ steps: [{ media: "explode" }] }));
  assert.ok(bad({ steps: [{ run: ["calc"] }] }));
  assert.ok(bad({ steps: [{ text: "a", url: "https://x.io" }] }));
});

test("draftErrors on a protected button only checks the label", () => {
  assert.deepEqual(M.draftErrors({ label: "Lock", protected: true }), []);
  assert.ok(M.draftErrors({ label: "", protected: true }).length > 0);
});

test("canSave blocks over-size and over-count payloads", () => {
  assert.deepEqual(M.canSave(grid()), { ok: true });
  const big = [{ id: "p", name: "P", buttons: [B("a", { steps: Array.from({ length: 12 }, () => ({ text: "x".repeat(300) })) })] }];
  const many = [{ id: "p", name: "P", buttons: Array.from({ length: 20 }, (_, i) => B("b" + i, { steps: Array.from({ length: 12 }, () => ({ text: "x".repeat(300) })) })) }];
  assert.equal(M.canSave(big).ok, true);
  assert.deepEqual(M.canSave(many), { ok: false, reason: "Too many or too large buttons" });
  const tooMany = [{ id: "p", name: "P", buttons: Array.from({ length: 257 }, (_, i) => B("b" + i)) }];
  assert.equal(M.canSave(tooMany).ok, false);
});

test("KEY_NAMES matches protocol.KEY_NAMES", () => {
  assert.equal(M.KEY_NAMES.length, 67); // 19 named + f1..f12 + a-z + 0-9
  assert.equal(new Set(M.KEY_NAMES).size, 67);
  for (const k of ["comma", "period", "esc", "pgdn", "win", "f12", "a", "z", "0", "9"]) assert.ok(M.KEY_NAMES.includes(k), k);
  assert.equal(M.MEDIA_ACTIONS.length, 10);
});

test("page helpers return new objects and keep one page", () => {
  const g = grid(), snap = JSON.stringify(g);
  const added = M.addPage(g, "Three");
  assert.equal(added.length, 3);
  assert.deepEqual(added[2], { name: "Three", buttons: [] });
  assert.equal(M.renamePage(g, "p2", "Deux")[1].name, "Deux");
  assert.deepEqual(M.deletePage(g, "p1").map((p) => p.id), ["p2"]);
  const one = [g[0]];
  assert.equal(M.deletePage(one, "p1"), one);
  assert.equal(JSON.stringify(g), snap);
});

test("putButton replaces by id or appends; deleteButton removes", () => {
  const g = grid(), snap = JSON.stringify(g);
  assert.equal(M.putButton(g, "p1", { ...B("b"), label: "Changed" })[0].buttons[1].label, "Changed");
  const appended = M.putButton(g, "p2", M.newButton());
  assert.equal(appended[1].buttons.length, 2);
  assert.equal(ids(M.deleteButton(g, "p1", "b"), "p1"), "ac");
  assert.equal(JSON.stringify(g), snap);
});

test("buildSavePayload never sends run/script/protected and strips protected steps", () => {
  const pages = [{ id: "p1", name: "One", buttons: [
    { id: "lock", label: "Lock", icon: "lock", color: "red", protected: true, steps: [{ run: ["rundll32"] }], run: ["x"], script: "y" },
    { id: "pw", label: "Pw", icon: "bolt", color: "accent", protected: true },
    { label: "New", icon: "bolt", color: "blue", protected: false, run: "z", steps: [
      { key: "a", mods: ["ctrl"], run: ["evil"], script: "s" }, { run: ["calc"] }, { script: "x" },
      { text: "hi", url: "https://x.io" }, { wait: 5, cwd: "C:\\" }] },
  ] }];
  const p = M.buildSavePayload(pages, "r1");
  assert.equal(p.t, "macro_save");
  assert.equal(p.rev, "r1");
  const [lock, pw, nb] = p.pages[0].buttons;
  assert.deepEqual(lock, { id: "lock", label: "Lock", icon: "lock", color: "red" });
  assert.deepEqual(pw, { id: "pw", label: "Pw", icon: "bolt", color: "accent" });
  assert.equal("id" in nb, false);
  assert.deepEqual(nb.steps, [{ key: "a", mods: ["ctrl"] }, { text: "hi" }, { wait: 5 }]);
  const s = JSON.stringify(p);
  assert.ok(!/"(run|script|protected|cwd)"/.test(s), s);
  for (const st of nb.steps) assert.ok(Object.keys(st).filter((k) => ["key", "text", "media", "wait", "url", "app"].includes(k)).length === 1);
});

test("ICONS lookup ignores prototype names", async () => {
  const { iconMarkup } = await import("./icons.js");
  assert.equal(iconMarkup("__proto__"), ICONS.fallback);
  assert.equal(iconMarkup("constructor"), ICONS.fallback);
  assert.equal(iconMarkup("bolt"), ICONS.bolt);
});

test("keys move to where they are dropped", () => {
  const pages = [{ id: "p", name: "P", buttons: [B("a"), B("b"), B("c")] }];
  assert.deepEqual(M.moveTo(pages, "p", "a", "c")[0].buttons.map((b) => b.id), ["b", "c", "a"]);
  assert.equal(M.moveTo(pages, "p", "a", "zz")[0].buttons, pages[0].buttons);
});

test("key state only shows what the PC reported, and says so in words", () => {
  const mute = B("m", { steps: [{ media: "mute" }] }), scene = B("s", { steps: [{ obs: "scene:Cam" }] });
  assert.equal(M.keyState(mute, {}), "");
  assert.equal(M.keyState(mute, { muted: true }), "live");
  assert.equal(M.stateText(mute, { muted: true }), "Muted");
  assert.equal(M.keyState(scene, { obs: { scene: "Cam" } }), "on");
  assert.equal(M.stateText(scene, { obs: { scene: "Cam" } }), "Current");
  assert.equal(M.stateText(B("app"), { running: ["app"] }), "Open");
  assert.equal(M.stateText({ id: "r", label: "R", protected: true }, {}), "Asks first");
  assert.equal(M.stateText(B("f", { steps: [{ page: "p2" }] }), {}), "Folder");
});
