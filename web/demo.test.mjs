import test from "node:test";
import assert from "node:assert/strict";
import { DemoSocket, describe } from "./demo.js";
import { applyMacros, buildSavePayload } from "./macros.js";

function open() {
  const got = [], said = [], queue = [];
  const sock = new DemoSocket((s) => said.push(s), (f) => queue.push(f));
  const run = () => { while (queue.length) queue.shift()(); };
  sock.onmessage = (e) => got.push(JSON.parse(e.data));
  run();
  const send = (m) => { sock.send(JSON.stringify(m)); run(); return got.at(-1); };
  return { sock, send, got, said };
}

test("answers what the app asks, in the shapes the app reads", () => {
  const { send } = open();
  assert.equal(send({ t: "hello", token: "x" }).t, "ok");
  assert.equal(send({ t: "ping" }).t, "pong");
  const grid = applyMacros({ pageId: null }, send({ t: "macros" }));
  assert.equal(grid.pageId, "p-main");
  const pages = [...grid.pages, { name: "Two", buttons: [] }];
  const saved = send(buildSavePayload(pages, grid.rev));
  assert.ok(saved.pages[1].id);
  assert.equal(saved.pages[1 - 1].buttons[0].protected, false);
  assert.ok(saved.pages.find((p) => p.name === "Power").buttons.every((b) => b.protected));
  assert.equal(send({ t: "nowplaying" }).playing, true);
});

test("input commands are announced, not answered; closed sockets stay silent", () => {
  const { sock, send, got, said } = open();
  send({ t: "move", dx: 1, dy: 1 });
  send({ t: "key", key: "c", mods: ["ctrl"] });
  assert.equal(got.length, 0);
  assert.deepEqual(said, ["Key ctrl + c"]);
  assert.equal(describe({ t: "ping" }), null);
  sock.close();
  send({ t: "ping" });
  assert.equal(got.length, 0);
});
