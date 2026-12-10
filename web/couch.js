// Pure helpers for the Couchpad UI (modifier chips, typed keys, pairing link, layout, install banner). No DOM access.
import { MODS } from "./macros.js";

// Union of modifier lists in the protocol's canonical order.
export const mergeMods = (a, b = []) => MODS.filter((m) => a.includes(m) || b.includes(m));
export const toggleMod = (armed, m) => (armed.includes(m) ? armed.filter((x) => x !== m) : mergeMods(armed, [m]));

// One typed character as a `key` message, so an armed modifier can apply to it (ctrl + c). null: send as text.
const PUNCT = { " ": "space", ",": "comma", ".": "period" };
export function charKey(ch) {
  if (/^[a-z0-9]$/.test(ch)) return { key: ch, mods: [] };
  if (/^[A-Z]$/.test(ch)) return { key: ch.toLowerCase(), mods: ["shift"] };
  return Object.hasOwn(PUNCT, ch) ? { key: PUNCT[ch], mods: [] } : null;
}

// `#pin=123456` from the QR link. null: no pin in the fragment; "": present but not 6 digits.
export function pinFromHash(hash) {
  const v = new URLSearchParams(String(hash).replace(/^#/, "")).get("pin");
  if (v === null) return null;
  return /^\d{6}$/.test(v) ? v : "";
}

// The on-screen keyboard shrinks the visual viewport, not the layout one.
export const keyboardOpen = (layoutH, visualH) => layoutH - visualH > 150;

// Which install banner to show: "android" (native prompt available), "ios" (Share sheet hint) or null.
export function installMode({ ua, standalone, dismissed, canPrompt }) {
  if (standalone || dismissed) return null;
  if (canPrompt) return "android";
  return /iPhone|iPad|iPod/.test(ua) ? "ios" : null;
}

// Which Media sections are open. Before 0.4.2 Media had one mode at a time ("youtube" was an old name for "anime").
export function openSections(saved, oldMode) {
  if (saved != null) return saved.split(" ").filter(Boolean);
  const was = { youtube: "video", anime: "video", mixer: "mixer", spotify: "spotify" }[oldMode];
  return was ? [was] : [];
}

// Now-playing progress. elapsedMs: time since the reply carrying pos arrived; only a playing track advances.
export const progressAt = (pos, dur, playing, elapsedMs) =>
  pos == null || !dur ? null : Math.min(dur, pos + (playing ? Math.max(0, elapsedMs) / 1000 : 0));
// 75 -> "1:15", 3725 -> "1:02:05"; null -> "-:--".
export function fmtTime(sec) {
  if (sec == null || !(sec >= 0)) return "-:--";
  const t = Math.floor(sec), h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = String(t % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

// Hold-to-repeat for the D-pad arrows: one press now, then every `every` ms once held for `delay` ms. Returns stop().
export function holdRepeat(fire, delay = 400, every = 150) {
  let iv = 0;
  fire();
  const t = setTimeout(() => { fire(); iv = setInterval(fire, every); }, delay);
  return () => { clearTimeout(t); clearInterval(iv); };
}

// The intro carousel runs once, before the first pairing; a QR link (#pin=, even a malformed one) goes straight to pairing.
export const shouldOnboard = ({ seen, paired, hashPin }) => !seen && !paired && hashPin === null;

// Saved Pad segment.
export const padMode = (stored) => (["dpad", "present"].includes(stored) ? stored : "trackpad");

// Link liveness: after `every` ms without a message, ping; if nothing arrives within `wait`, the socket is dead.
// A phone gets no close event when the PC sleeps or leaves the network.
export function watchdog(ping, dead, every = 5000, wait = 4000) {
  let timer;
  const probe = (ms = wait) => { clearTimeout(timer); timer = setTimeout(dead, ms); ping(); };
  return {
    seen() { clearTimeout(timer); timer = setTimeout(probe, every); },
    probe,
    stop() { clearTimeout(timer); },
  };
}

// A PC address as typed or scanned: "192.168.1.5", "mypc.local:8765", or the pairing link
// "http://192.168.1.5:8765/#pin=123456". Returns {host: "name:port", pin: "123456" | null}, or null.
// A QR code from a PC that can be unlocked also carries `&k=`, the fingerprint of its key.
export function parseTarget(text) {
  const raw = String(text).trim();
  if (!raw || /\s/.test(raw)) return null;
  let u;
  try { u = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(raw) ? raw : `http://${raw}`); } catch { return null; }
  if (u.protocol !== "http:" || u.username || u.password) return null;
  if (!/^[a-z0-9.-]+$/i.test(u.hostname) && !u.hostname.startsWith("[")) return null;
  const key = new URLSearchParams(u.hash.replace(/^#/, "")).get("k");
  return { host: `${u.hostname}:${u.port || (raw.includes(`${u.hostname}:80`) ? 80 : 8765)}`, pin: pinFromHash(u.hash) || null,
    ...(/^[\w-]{43}$/.test(key || "") && { key }) };
}
