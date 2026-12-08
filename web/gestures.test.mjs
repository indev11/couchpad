import test from "node:test";
import assert from "node:assert/strict";
import { GestureEngine } from "./gestures.js";

const f = (id, x, y) => ({ id, x, y });
const sum = (msgs, t, k) => msgs.filter((m) => m.t === t).reduce((a, m) => a + m[k], 0);

test("one-finger tap at 120ms clicks left; at 250ms does not", () => {
  let g = new GestureEngine();
  g.touchStart([f(1, 10, 10)], 0);
  assert.deepEqual(g.touchEnd([], 120), [{ t: "click", button: "left" }]);
  g = new GestureEngine();
  g.touchStart([f(1, 10, 10)], 0);
  assert.deepEqual(g.touchEnd([], 250), []);
});

test("one-finger move emits delta", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 100, 100)], 0);
  assert.deepEqual(g.touchMove([f(1, 112, 96)], 16), [{ t: "move", dx: 12, dy: -4 }]);
  assert.deepEqual(g.touchMove([f(1, 113, 96)], 32), [{ t: "move", dx: 1, dy: 0 }]);
});

test("two-finger tap is a right click and no left click", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 10, 10)], 0);
  const a = g.touchStart([f(1, 10, 10), f(2, 50, 10)], 10);
  const b = g.touchEnd([f(2, 50, 10)], 100);
  const c = g.touchEnd([], 110);
  assert.deepEqual([...a, ...b, ...c], [{ t: "click", button: "right" }]);
});

test("two-finger drag scrolls; sign follows naturalScroll", () => {
  for (const [natural, sign] of [[true, 1], [false, -1]]) {
    const g = new GestureEngine({ naturalScroll: natural });
    g.touchStart([f(1, 10, 10), f(2, 50, 10)], 0);
    const out = g.touchMove([f(1, 10, 40), f(2, 50, 40)], 16);
    assert.deepEqual(out, [{ t: "scroll", dy: sign * 30 }]);
    assert.deepEqual(g.touchEnd([], 500), []);
  }
});

test("1 -> 2 -> 1 -> 2 fingers re-bases: no scroll/move jump", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 100, 100)], 0);
  g.touchMove([f(1, 110, 100)], 16);
  // second finger lands 200px lower: raw centroid y would jump by 100
  assert.deepEqual(g.touchStart([f(1, 110, 100), f(2, 110, 300)], 32), []);
  assert.deepEqual(g.touchMove([f(1, 110, 110), f(2, 110, 310)], 48), [{ t: "scroll", dy: 10 }]);
  // back to one finger: nothing emitted, even when it moves
  assert.deepEqual(g.touchEnd([f(2, 110, 310)], 64), []);
  assert.deepEqual(g.touchMove([f(2, 150, 330)], 80), []);
  // third landing far away again: still only the real 10px delta
  assert.deepEqual(g.touchStart([f(2, 150, 330), f(3, 150, 700)], 96), []);
  assert.deepEqual(g.touchMove([f(2, 150, 340), f(3, 150, 710)], 112), [{ t: "scroll", dy: 10 }]);
  assert.deepEqual(g.touchEnd([], 500), []);
});

test("tap then drag within 300ms holds left button", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 0, 0)], 0);
  assert.deepEqual(g.touchEnd([], 80), [{ t: "click", button: "left" }]);
  assert.deepEqual(g.touchStart([f(1, 50, 50)], 200), []);
  const m = g.touchMove([f(1, 60, 55)], 220);
  assert.deepEqual(m, [{ t: "button", button: "left", state: "down" }, { t: "move", dx: 10, dy: 5 }]);
  assert.deepEqual(g.touchMove([f(1, 62, 55)], 240), [{ t: "move", dx: 2, dy: 0 }]);
  assert.deepEqual(g.touchEnd([], 260), [{ t: "button", button: "left", state: "up" }]);
});

test("same gesture after 400ms is a normal move, no drag", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 0, 0)], 0);
  g.touchEnd([], 80);
  g.touchStart([f(1, 50, 50)], 480);
  assert.deepEqual(g.touchMove([f(1, 60, 55)], 500), [{ t: "move", dx: 10, dy: 5 }]);
  assert.deepEqual(g.touchEnd([], 520), []);
});

test("tap drift: 5px is a tap, 9px is not", () => {
  for (const [dx, clicks] of [[5, 1], [9, 0]]) {
    const g = new GestureEngine();
    g.touchStart([f(1, 0, 0)], 0);
    g.touchMove([f(1, dx, 0)], 50);
    const end = g.touchEnd([], 100);
    assert.equal(end.filter((m) => m.t === "click").length, clicks);
  }
});

test("drag moves sum correctly", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 0, 0)], 0);
  const m = [...g.touchMove([f(1, 3, 0)], 10), ...g.touchMove([f(1, 7, 2)], 20)];
  assert.equal(sum(m, "move", "dx"), 7);
  assert.equal(sum(m, "move", "dy"), 2);
});

test("cancel after a short touch emits nothing (no click)", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 10, 10)], 0);
  assert.deepEqual(g.cancel(), []);
  assert.deepEqual(g.touchEnd([], 50), []); // state is gone: later end is inert
});

test("cancel mid-drag releases the button once", () => {
  const g = new GestureEngine();
  g.touchStart([f(1, 10, 10)], 0);
  g.touchEnd([], 50); // tap arms drag
  g.touchStart([f(1, 10, 10)], 100);
  const mv = g.touchMove([f(1, 30, 10)], 120);
  assert.ok(mv.some((m) => m.t === "button" && m.state === "down"));
  assert.deepEqual(g.cancel(), [{ t: "button", button: "left", state: "up" }]);
  assert.deepEqual(g.cancel(), []);
});

const two = (dx1, dy1, dx2 = dx1, dy2 = dy1) => [f(1, 100 + dx1, 100 + dy1), f(2, 200 + dx2, 100 + dy2)];
const three = (dx, dy) => [f(1, 50 + dx, 100 + dy), f(2, 100 + dx, 100 + dy), f(3, 150 + dx, 100 + dy)];

test("two fingers sideways scroll horizontally and stay on that axis", () => {
  const g = new GestureEngine();
  g.touchStart(two(0, 0), 0);
  assert.deepEqual(g.touchMove(two(30, 2), 16), [{ t: "scroll", dx: -30 }]);
  assert.deepEqual(g.touchMove(two(30, 22), 32), []);
});

test("pinch zooms with ctrl + equals / minus and never clicks", () => {
  for (const [d, key] of [[25, "equals"], [-25, "minus"]]) {
    const g = new GestureEngine();
    g.touchStart(two(0, 0), 0);
    assert.deepEqual(g.touchMove(two(-d, 0, d, 0), 16), [{ t: "key", key, mods: ["ctrl"] }]);
    assert.deepEqual(g.touchEnd([], 100), []);
  }
});

test("three-finger tap is a middle click", () => {
  const g = new GestureEngine();
  g.touchStart(three(0, 0), 0);
  assert.deepEqual(g.touchEnd([], 100), [{ t: "click", button: "middle" }]);
});

test("three-finger swipe sends one shortcut per gesture", () => {
  for (const [dx, dy, key, mod] of [[0, -60, "tab", "win"], [0, 60, "d", "win"], [60, 0, "tab", "alt"], [-60, 0, "tab", "alt"]]) {
    const g = new GestureEngine();
    g.touchStart(three(0, 0), 0);
    assert.deepEqual(g.touchMove(three(dx, dy), 16), [{ t: "key", key, mods: [mod] }]);
    assert.deepEqual(g.touchMove(three(2 * dx, 2 * dy), 32), []);
    assert.deepEqual(g.touchEnd([], 100), []);
  }
});
