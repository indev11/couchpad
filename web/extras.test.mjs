import test from "node:test";
import assert from "node:assert/strict";
import { asUrl, clockText } from "./extras.js";
import { DemoSocket } from "./demo.js";

test("asUrl: links get https, prose and other schemes do not", () => {
  assert.equal(asUrl(" https://example.com/a?b=1 "), "https://example.com/a?b=1");
  assert.equal(asUrl("youtube.com/watch"), "https://youtube.com/watch");
  for (const no of ["hello world", "hello", "file:///c:/x", "javascript:alert(1)", "v1.2", ""]) assert.equal(asUrl(no), null);
});

test("clockText", () => {
  assert.equal(clockText(0), "0:00");
  assert.equal(clockText(754_000), "12:34");
  assert.equal(clockText(3_725_000), "1:02:05");
});

test("demo answers the new messages like the PC does", () => {
  const got = [];
  const sock = new DemoSocket(() => {}, (f) => f());
  sock.readyState = 1;
  sock.onmessage = (e) => got.push(JSON.parse(e.data));
  const ask = (m) => { sock.send(JSON.stringify(m)); return got.at(-1); };
  assert.deepEqual(ask({ t: "hello" }).features, ["open", "clip", "windows", "leave_admin", "mixer", "obs"]);
  assert.deepEqual(ask({ t: "clip", s: "x" }), { t: "sent", what: "clip", ok: true });
  assert.equal(ask({ t: "window", act: "close", id: 1 }).list.length, 2);
  assert.equal(ask({ t: "mix_set", id: "master", muted: true }).rows[0].muted, true);
  assert.equal(ask({ t: "obs_do", act: "scene", scene: "Camera" }).scene, "Camera");
});
