import test from "node:test";
import assert from "node:assert/strict";
import { resolveSettings } from "./settings.js";

test("first run: adopt server values, send nothing", () => {
  assert.deepEqual(resolveSettings(null, { gain: 2, accel: 0.1 }), { settings: { gain: 2, accel: 0.1 }, send: false });
});

test("user moved a slider: stored values win and are sent despite different server cfg", () => {
  const stored = { gain: 3, accel: 0.2 };
  assert.deepEqual(resolveSettings(stored, { gain: 1, accel: 0.04 }), { settings: stored, send: true });
});

test("no stored settings and no server values: nothing", () => {
  assert.deepEqual(resolveSettings(null, {}), { settings: null, send: false });
});
