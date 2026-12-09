import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { LAYERS } from "./keyboard.js";

const py = readFileSync(new URL("../agent/pcremote/protocol.py", import.meta.url), "utf8");
const named = [...py.slice(py.indexOf("KEY_NAMES"), py.indexOf("MODS =")).matchAll(/"([a-z]+)"/g)].map((m) => m[1]);
const all = Object.values(LAYERS).flat(2);

test("every key of the PC keyboard is one the PC accepts", () => {
  const known = new Set([...named, ..."abcdefghijklmnopqrstuvwxyz0123456789", ...Array.from({ length: 12 }, (_, i) => `f${i + 1}`)]);
  for (const k of all) {
    if (k.key) assert.ok(known.has(k.key), k.key);
    if (k.layer) assert.ok(LAYERS[k.layer], k.layer);
    assert.ok(k.key || k.text || k.mod || k.layer, k.label);
  }
});

test("the PC keyboard has letters, digits, F-keys, arrows and every modifier", () => {
  const keys = new Set(all.map((k) => k.key));
  for (const k of [..."abcdefghijklmnopqrstuvwxyz0123456789", "f1", "f12", "left", "up", "down", "right", "backspace", "delete", "enter", "space", "esc", "tab"]) assert.ok(keys.has(k), k);
  assert.deepEqual([...new Set(all.map((k) => k.mod).filter(Boolean))].sort(), ["alt", "ctrl", "shift", "win"]);
});
