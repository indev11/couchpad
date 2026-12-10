// Unlock the PC with its Windows password, from the installed phone app only (a page served over plain HTTP
// has no WebCrypto and could be altered on the way). The password is encrypted to the PC's key, whose
// fingerprint came from the QR code on the PC's screen, together with a one-time challenge.
const b64 = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const unb64 = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
export const MAX_BYTES = 174; // what fits in one RSA-2048 OAEP block beside the 16-byte challenge

export async function fingerprint(n, e) {
  return b64(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${n}.${e}`)));
}

// The "data" to send back, or null when the PC's key is not the one in the QR code.
export async function seal({ c, n, e }, password, pinned) {
  if (!pinned || (await fingerprint(n, e)) !== pinned) return null;
  const secret = new TextEncoder().encode(password), challenge = unb64(c);
  const plain = new Uint8Array(challenge.length + secret.length);
  plain.set(challenge);
  plain.set(secret, challenge.length);
  const key = await crypto.subtle.importKey("jwk", { kty: "RSA", n, e }, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
  try { return b64(await crypto.subtle.encrypt({ name: "RSA-OAEP" }, key, plain)); }
  finally { plain.fill(0); secret.fill(0); }
}

const WHY = {
  wrong: "Still locked. Check the password or PIN.",
  wait: "Too many tries. Wait five minutes.",
  not_locked: "The PC is not locked.",
};

// sheet: #unlocker. pinned(): the fingerprint saved from the QR code. rescan(): scan it again.
export function initUnlock({ send, announce, sheet, pinned, rescan }) {
  const field = sheet.querySelector("#unlock-pass"), err = sheet.querySelector("#unlock-err");
  const go = sheet.querySelector("#unlock-go"), scan = sheet.querySelector("#unlock-scan");
  let secret = "", timer = 0;

  const finish = () => { secret = ""; clearTimeout(timer); go.disabled = false; };
  const close = () => { sheet.hidden = true; field.value = ""; finish(); };
  const say = (text, needsScan = false) => { finish(); err.textContent = text; scan.hidden = !needsScan; };
  const needScan = () => say("Scan the QR code in the Couchpad window on your PC once.", true);

  sheet.querySelector("#unlock-x").addEventListener("click", close);
  sheet.addEventListener("click", (e) => { if (e.target === sheet) close(); });
  scan.addEventListener("click", async () => { if (await rescan()) say(""); });
  sheet.querySelector("form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!pinned()) return needScan();
    if (!field.value) return;
    if (new TextEncoder().encode(field.value).length > MAX_BYTES) return say("That is too long.");
    secret = field.value;
    field.value = "";
    err.textContent = "Unlocking…";
    go.disabled = true;
    timer = setTimeout(() => say("The PC did not answer."), 20000);
    if (!send({ t: "unlock_challenge" })) say("Not connected to the PC.");
  });

  return {
    open() {
      sheet.hidden = false;
      say("");
      if (!pinned()) needScan();
      else field.focus();
    },
    async handle(m) {
      if (m.t === "unlock_challenge") {
        if (!secret) return; // nobody asked
        const password = secret;
        secret = "";
        const data = await seal(m, password, pinned()).catch(() => null);
        if (data === null) needScan();
        else send({ t: "unlock", data });
      } else if (m.ok) {
        close();
        announce("PC unlocked");
      } else {
        say(WHY[m.why] || "Could not unlock the PC.");
      }
    },
  };
}
