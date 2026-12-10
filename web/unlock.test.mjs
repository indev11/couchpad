import { test } from "node:test";
import assert from "node:assert/strict";
import { constants, generateKeyPairSync, privateDecrypt } from "node:crypto";
import { fingerprint, seal } from "./unlock.js";
import { parseTarget } from "./couch.js";

const { publicKey, privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const { n, e } = publicKey.export({ format: "jwk" });
const challenge = Buffer.alloc(16, 7);

test("the password goes out encrypted, after the challenge", async () => {
  const data = await seal({ c: challenge.toString("base64url"), n, e }, "pässword 1", await fingerprint(n, e));
  const plain = privateDecrypt({ key: privateKey, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: "sha256" }, Buffer.from(data, "base64url"));
  assert.deepEqual(plain.subarray(0, 16), challenge);
  assert.equal(plain.subarray(16).toString("utf8"), "pässword 1");
});

test("nothing is sealed for a key the QR code did not name", async () => {
  const m = { c: challenge.toString("base64url"), n, e };
  assert.equal(await seal(m, "x", "A".repeat(43)), null);
  assert.equal(await seal(m, "x", null), null);
});

test("the QR code can carry the key fingerprint", () => {
  const key = "a".repeat(43);
  assert.deepEqual(parseTarget(`http://192.168.1.5:8765/#pin=123456&k=${key}`), { host: "192.168.1.5:8765", pin: "123456", key });
  assert.equal(parseTarget("http://192.168.1.5:8765/#pin=123456&k=short").key, undefined);
});
