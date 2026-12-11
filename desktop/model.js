// Pure helpers for the desktop macro editor (no DOM). Shared phone helpers come from /macros.js;
// these add what only the PC may author: run and script steps. The server validates everything again.
export const STEP_KINDS = { key: "Keys", text: "Text", media: "Media", wait: "Wait", url: "Link", app: "App", page: "Folder", obs: "OBS", run: "Command", script: "Script" };
export const COMMAND_KINDS = ["run", "script"];
export const kindOf = (s) => Object.keys(STEP_KINDS).find((k) => k in s);

const NEW = {
  key: () => ({ key: "a", mods: [] }), text: () => ({ text: "" }), media: () => ({ media: "play_pause" }), wait: () => ({ wait: 300 }),
  url: () => ({ url: "https://" }), app: () => ({ app: "" }), page: () => ({ page: "" }), obs: () => ({ obs: "record" }), run: () => ({ run: [] }), script: () => ({ script: "" }),
};
export const addStepAny = (b, kind) => (kind in NEW ? { ...b, steps: [...b.steps, NEW[kind]()] } : b);

// Command line editor: one argument per line, so spaces and quotes inside an argument need no escaping.
export const argvFromText = (t) => t.split(/\r?\n/).filter((a) => a.trim() !== "");
export const argvToText = (argv) => (argv || []).join("\n");

// Whitelist copy of a step: only known fields leave the window; empty cwd and timeout are dropped.
export function cleanStep(s) {
  const k = kindOf(s);
  if (!k) return null;
  if (k === "key") return { key: s.key, mods: Array.isArray(s.mods) ? [...s.mods] : [] };
  if (!COMMAND_KINDS.includes(k)) return { [k]: s[k] };
  const out = { [k]: k === "run" ? [...(s.run || [])] : s.script };
  if (typeof s.cwd === "string" && s.cwd.trim()) out.cwd = s.cwd;
  if (s.timeout !== undefined && s.timeout !== "" && s.timeout !== null) out.timeout = Number(s.timeout);
  return out;
}

export function buildPayload(pages, rev) {
  return {
    rev,
    pages: pages.map((p) => ({
      ...(p.id ? { id: p.id } : {}), name: p.name,
      buttons: p.buttons.map((b) => ({ ...(b.id ? { id: b.id } : {}), label: b.label, icon: b.icon || "bolt", color: b.color || "accent", ...(b.img ? { img: b.img } : {}), steps: b.steps.map(cleanStep).filter(Boolean) })),
    })),
  };
}

export const deepCopy = (x) => JSON.parse(JSON.stringify(x));

// Friendly text for the error a save comes back with.
export function saveMessage(status, data) {
  if (status === 409) return "macros.json changed on the PC, so your edit was not saved. The new version is loaded: check it, then save your edit again.";
  if (status === 423) return "macros.json has errors, so editing is off. Fix the file, then Reload.";
  if (status === 422) return `Not saved: ${data && data.detail ? data.detail : "something is not valid"}.`;
  if (status === 500) return "Not saved: could not write macros.json.";
  return "Not saved: Couchpad did not answer. Is it still running?";
}

// Why phones cannot reach this PC (netinfo.reachability), in words. Null means nothing to say.
const ADMIN = "Open Command Prompt as Administrator, paste this, press Enter. It allows Couchpad on private networks only.";
const REACH = {
  public: { title: "Phones are blocked: this network is set to Public", command: false,
    text: "If this is your home network, open Windows Settings, Network & internet, choose your connection and set it to Private. Leave it Public on networks you do not trust." },
  blocked: { title: "Windows Firewall is blocking Couchpad", command: true, text: ADMIN },
  no_rule: { title: "Windows Firewall has not allowed Couchpad yet", command: true, text: ADMIN },
};
export function reachMessage(code, adapter) {
  if (!Object.hasOwn(REACH, code)) return null;
  const r = REACH[code];
  return adapter && code === "public" ? { ...r, title: `Phones are blocked: the network "${adapter}" is set to Public` } : r;
}

const KINDS = { vpn: "VPN, phones usually cannot use it", tailscale: "Tailscale, phone needs Tailscale too", virtual: "virtual adapter" };
export function addressLine(ip, port, label) {
  const note = label && (KINDS[label.kind] || label.name);
  return `http://${ip}:${port}${note ? `  (${note})` : ""}`;
}

export const vpnHint = (name) => `A VPN is on (${name}). If the phone cannot connect, turn on "Local network sharing" (also called LAN access) in the VPN app, or pause it while pairing.`;
