import test from "node:test";
import assert from "node:assert/strict";
import { addStepAny, argvFromText, argvToText, buildPayload, cleanStep, kindOf, saveMessage } from "./model.js";

test("command steps can be added here (not on the phone)", () => {
  const b = addStepAny(addStepAny({ label: "x", steps: [] }, "run"), "script");
  assert.deepEqual(b.steps, [{ run: [] }, { script: "" }]);
  assert.equal(addStepAny(b, "shell"), b);
  assert.equal(kindOf({ run: [] }), "run");
});

test("argv text is one argument per line, blank lines dropped, spaces kept", () => {
  assert.deepEqual(argvFromText("notepad.exe\r\nC:\\My Files\\a b.txt\n\n  \n"), ["notepad.exe", "C:\\My Files\\a b.txt"]);
  assert.equal(argvToText(["a", "b c"]), "a\nb c");
  assert.equal(argvToText(undefined), "");
});

test("cleanStep whitelists fields and drops empty cwd and timeout", () => {
  assert.deepEqual(cleanStep({ run: ["a"], cwd: "", timeout: "", evil: 1 }), { run: ["a"] });
  assert.deepEqual(cleanStep({ script: "C:\\s.ps1", cwd: "C:\\", timeout: "20" }), { script: "C:\\s.ps1", cwd: "C:\\", timeout: 20 });
  assert.deepEqual(cleanStep({ key: "d", mods: ["win"], extra: 1 }), { key: "d", mods: ["win"] });
  assert.deepEqual(cleanStep({ url: "https://x", shell: true }), { url: "https://x" });
  assert.equal(cleanStep({ shell: "rm" }), null);
});

test("buildPayload keeps ids, defaults icon and colour, keeps command steps", () => {
  const p = buildPayload([{ id: "p", name: "Main", extra: 1, buttons: [{ label: "L", steps: [{ run: ["x"] }], protected: true }] }, { name: "New", buttons: [] }], "r1");
  assert.deepEqual(p, { rev: "r1", pages: [
    { id: "p", name: "Main", buttons: [{ label: "L", icon: "bolt", color: "accent", steps: [{ run: ["x"] }] }] },
    { name: "New", buttons: [] }] });
});

test("saveMessage explains each failure", () => {
  assert.match(saveMessage(409), /changed on the PC/);
  assert.match(saveMessage(422, { detail: "page 1 button 2: step 1: bad run" }), /bad run/);
  assert.match(saveMessage(423), /errors/);
  assert.match(saveMessage(0), /did not answer/);
});

test("reachability problems are explained, and only known ones", async () => {
  const { reachMessage } = await import("./model.js");
  assert.equal(reachMessage(null), null);
  assert.equal(reachMessage("toString"), null);
  assert.equal(reachMessage("public").command, false);
  assert.equal(reachMessage("blocked").command, true);
  assert.equal(reachMessage("no_rule").command, true);
});

test("addresses say which one is the VPN, and the Public warning names the network", async () => {
  const { addressLine, reachMessage, vpnHint } = await import("./model.js");
  assert.equal(addressLine("10.0.0.1", 8765, { kind: "vpn", name: "Mullvad" }), "http://10.0.0.1:8765  (VPN, phones usually cannot use it)");
  assert.equal(addressLine("192.168.1.2", 8765, { kind: "lan", name: "Ethernet" }), "http://192.168.1.2:8765  (Ethernet)");
  assert.equal(addressLine("192.168.1.2", 8765), "http://192.168.1.2:8765");
  assert.match(reachMessage("public", "Ethernet").title, /"Ethernet"/);
  assert.match(vpnHint("Mullvad"), /Local network sharing/);
});
