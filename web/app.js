import { GestureEngine } from "./gestures.js";
import { resolveSettings } from "./settings.js";
import { initMacros } from "./macros-ui.js";
import { initSpotify } from "./spotify.js";
import { drawKeyboard } from "./keyboard.js";
import { initExtras } from "./extras.js";
import { charKey, holdRepeat, installMode, keyboardOpen, mergeMods, padMode, pinFromHash, shouldOnboard, toggleMod, watchdog, parseTarget } from "./couch.js";
import { DemoSocket } from "./demo.js";
import { buzz } from "./haptics.js";
import { initUnlock } from "./unlock.js";
import { applyTheme } from "./theme.js";
import { initSheets } from "./sheets.js";

initSheets();

const $ = (s) => document.querySelector(s);
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  del(k) { try { localStorage.removeItem(k); } catch {} },
};

const SCROLL_PX = 12; // finger pixels per wheel notch
// Inside the installed iOS/Android app the page is bundled, so the PC's address has to be asked for and remembered.
const native = !!globalThis.Capacitor?.isNativePlatform?.();
const ua = navigator.userAgent;
const DEVICE_NAME = (/iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android" : "Phone") + (native ? " app" : "");
// An https copy of this page (the website) cannot reach a PC, which only speaks http: it is always the demo.
const hosted = location.protocol === "https:" && !location.port && !native; // the project site; a PC's HTTPS has a port
let demo = hosted || new URLSearchParams(location.search).has("demo");
let tries = 0;
// The address that worked, then the PC's .local name for when its IP address has changed.
const hosts = () => (native ? [...new Set([store.get("pcr.host"), store.get("pcr.alt")].filter(Boolean))] : [location.host]);

let ws = null;
let authed = false;
let needsPin = !demo && !(store.get("pcr.token") && hosts().length);
let pairMsg = null; // pair message to send as the first frame of the next connection
let retry = null;
// QR link `#pin=NNNNNN`: read once, strip from the address bar, used the next time the PIN screen opens.
let hashPin = pinFromHash(location.hash);
if (hashPin !== null) history.replaceState(null, "", location.pathname + location.search);

// ---------- status ----------
let canLeaveAdmin = false; // the PC program can take the front back from Task Manager and the like
let canUnlock = false; // only the installed apps, and only where it was turned on at the PC
function setStatus(kind, reachable) { // reachable: locked, but the PC still takes input
  const [cls, text] = { ok: ["green", demo ? "Demo" : "Connected"], retry: ["amber", "Reconnecting"], pair: ["red", "Needs pairing"], locked: ["amber", "PC is locked"], admin: ["amber", "Admin window on PC"] }[kind];
  $("#admin-out").hidden = !(kind === "admin" && canLeaveAdmin);
  $("#unlock-open").hidden = !(kind === "locked" && canUnlock);
  if (kind === "admin" && !canLeaveAdmin && $("#pc-card").dataset.state !== "admin") announce("Windows blocks input to administrator windows. Close it with the PC's mouse.", 6000);
  $("#dot").className = "dot " + cls;
  $("#status").textContent = $("#conn-stat").textContent = reachable ? "Secure screen on PC" : text;
  $("#pc-card").dataset.state = kind;
  document.body.classList.toggle("offline", kind === "retry" || kind === "pair"); // dims what would do nothing
  $("#wake-open").hidden = !(kind === "retry" && !demo && store.get("pcr.wake"));
}

function showPin(msg = "") {
  needsPin = true;
  authed = false;
  setStatus("pair");
  $("#pair-err").textContent = msg;
  $("#pair").hidden = false;
  if (hashPin) { const p = hashPin; hashPin = null; pairWith(p); return; }
  if ($("#onboard").hidden) $("#pin").focus(); // the intro focuses it when it closes
}

// ---------- connection ----------
const OPEN_MS = 5000; // a socket to an unreachable PC can sit in "connecting" for a minute: retry sooner
let opening = null;
const dog = watchdog(() => send({ t: "ping" }), () => drop());

// The current socket is gone: keep what is on screen, and reconnect unless we are waiting for a PIN.
function lost(sock, tried) {
  if (sock !== ws) return;
  ws = null;
  authed = false;
  dog.stop();
  clearTimeout(opening);
  macros.reset();
  syncSpotify();
  if (needsPin) {
    if (tried) { // pair attempt died without an answer: give the PIN back
      pin.value = tried;
      pairMsg = null;
      $("#pair-go").disabled = pin.value.length !== 6;
      showPin(native ? `Can't reach ${sock.host}. Check the phone is on the same Wi-Fi and the PC is on.` : "Can't reach the PC. Check it is on and try again.");
    }
    return;
  }
  setStatus("retry");
  retry = setTimeout(connect, 1000);
}
function drop() { // a dead socket may never fire close itself
  const sock = ws;
  if (!sock) return;
  lost(sock, sock.unanswered);
  sock.close();
}

function connect() {
  clearTimeout(retry);
  if (ws && ws.readyState <= 1) return;
  if (needsPin && !pairMsg) return;
  const list = hosts(), host = list[tries++ % (list.length || 1)];
  const sock = (ws = demo ? new DemoSocket(announce) : new WebSocket(`${location.protocol === "https:" && !native ? "wss" : "ws"}://${host}/ws`));
  sock.host = host;
  sock.unanswered = pairMsg ? pairMsg.pin : null;
  clearTimeout(opening);
  opening = setTimeout(drop, OPEN_MS);
  sock.onopen = () => {
    const first = pairMsg || { t: "hello", token: store.get("pcr.token") };
    pairMsg = null;
    sock.send(JSON.stringify(first));
  };
  sock.onmessage = (e) => {
    if (sock !== ws) return;
    sock.unanswered = null;
    clearTimeout(opening);
    onMessage(JSON.parse(e.data), sock.host);
    if (authed && document.visibilityState === "visible") dog.seen();
  };
  sock.onclose = () => lost(sock, sock.unanswered);
  sock.onerror = () => sock.close();
}

function onMessage(m, host) {
  if (m.t === "pong") {
    setStatus(m.locked ? "locked" : m.admin ? "admin" : "ok", m.input);
  } else if (m.t === "ok") {
    if (!demo) { // demo must never overwrite a real pairing
      store.set("pcr.token", m.token);
      if (m.wake) { store.set("pcr.wake", JSON.stringify(m.wake)); showWake(); }
      if (native) {
        tries = 0;
        if (m.name && host) {
          store.set("pcr.alt", `${m.name}:${host.split(":").pop()}`);
          if (host !== store.get("pcr.alt")) store.set("pcr.host", host);
        }
      }
    }
    if (native && !demo) { // for Siri, which talks to the PC without opening this page
      globalThis.Capacitor?.Plugins?.Preferences?.set({ key: "siri", value: JSON.stringify({ hosts: hosts(), token: m.token }) });
    }
    const justPaired = needsPin && !demo;
    needsPin = false;
    authed = true;
    $("#pair").hidden = true;
    $("#pc-addr").textContent = demo ? "Living-room PC" : host;
    setStatus("ok");
    const features = m.features || []; // an older PC program lists none
    extras.features(features);
    macros.setObs(features.includes("obs"));
    canLeaveAdmin = features.includes("leave_admin");
    canUnlock = native && !!globalThis.crypto?.subtle && features.includes("unlock");
    syncSpotify();
    let stored = null; // live read: a slider moved earlier this session must survive reconnects
    try { stored = JSON.parse(store.get("pcr.settings") || "null"); } catch {}
    const r = resolveSettings(stored, m);
    if (r.settings) { settings = { ...defaults, ...r.settings }; syncSliders(); } // no-stored case: PC values, not saved locally
    if (r.send) sendSettings();
    if (justPaired && !stored && !store.get("pcr.tuned")) startTune();
    send({ t: "devices" });
    if (!$("#tab-macros").hidden) macros.onShow();
    syncDeck();
  } else if (["macros", "macro_done", "macro_err", "apps", "deck_state"].includes(m.t)) {
    macros.handle(m);
  } else if (m.t === "unlock_challenge" || m.t === "unlock_done") {
    unlocking.handle(m);
  } else if (["sent", "windows", "mixer", "obs"].includes(m.t)) {
    extras.handle(m);
  } else if (m.t === "nowplaying" || m.t === "spotify_done") {
    spotify.handle(m);
  } else if (m.t === "err") {
    if (m.reason === "bad_token" || m.reason === "revoked") {
      store.del("pcr.token");
      globalThis.Capacitor?.Plugins?.Preferences?.remove({ key: "siri" });
      showPin(m.reason === "revoked" ? "This phone was removed. Pair again." : "");
    } else if (m.reason === "window_closed") {
      showPin("Open Couchpad on the PC, then try again.");
    } else if (m.reason === "wrong_pin") {
      showPin("Wrong PIN. Try again.");
    } else if (m.reason === "pairing_disabled") {
      showPin("Pairing is off. Press New PIN in Couchpad on the PC.");
    } else if (m.reason === "locked") {
      showPin("Too many attempts. Wait about a minute, then try again.");
    }
  } else if (m.t === "devices") {
    renderDevices(m.list);
  }
}

const live = () => authed && !!ws && ws.readyState === 1;
const notConnected = () => announce("Not connected to the PC");

function send(msg) {
  if (!live()) return false;
  ws.send(JSON.stringify(msg));
  return true;
}

document.addEventListener("visibilitychange", () => {
  releaseAll();
  emit(engine.cancel()); // release a held drag button before the page sleeps or wakes
  syncSpotify();
  syncDeck();
  if (document.visibilityState !== "visible") { dog.stop(); return; }
  frame = 0; // a rAF scheduled before backgrounding may never fire
  if (needsPin) return; // PIN overlay or pairing in flight: not ours to reconnect
  // After lock/background the socket can look OPEN but be dead: ask, and only replace it if nothing answers.
  if (authed && ws && ws.readyState === 1) dog.probe(1500);
  else { drop(); connect(); }
});
addEventListener("online", () => { if (!needsPin && !authed) { drop(); connect(); } });

// ---------- pairing ----------
function setAddress(text) {
  const t = parseTarget(text);
  if (!t) { $("#pair-err").textContent = "Type the address the PC shows, for example 192.168.1.20"; return null; }
  if (t.host !== store.get("pcr.host")) { store.set("pcr.host", t.host); store.del("pcr.alt"); }
  tries = 0;
  $("#host").value = t.host;
  return t;
}
$("#host").value = store.get("pcr.host") || "";
async function scanQr() {
  const scanner = globalThis.Capacitor?.Plugins?.CapacitorBarcodeScanner;
  return (await scanner.scanBarcode({ hint: 0, scanInstructions: "Point at the QR code on your PC", scanButton: false, scanText: " ", cameraDirection: 1, scanOrientation: 3 })).ScanResult;
}
$("#scan").addEventListener("click", async () => {
  let text = "";
  try {
    text = await scanQr();
  } catch {
    $("#pair-err").textContent = "Could not scan. Type the address and PIN instead.";
    return;
  }
  const t = setAddress(text);
  if (t?.key) store.set("pcr.key", t.key);
  if (t && t.pin) pairWith(t.pin);
});
$("#demo-go").addEventListener("click", () => {
  demo = true;
  needsPin = false;
  $("#pair").hidden = true;
  onboard.hidden = true;
  $("#demo-exit").hidden = false;
  drop();
  connect();
});
$("#demo-exit").addEventListener("click", () => { location.href = hosted ? "../" : location.pathname; });
$("#demo-exit").hidden = !demo;

let sayTimer = 0;
function announce(text, ms = 1500) { // toast: "not connected", or in the demo what the PC would have done
  const t = $("#toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(sayTimer);
  sayTimer = setTimeout(() => { t.hidden = true; }, ms);
}

const pin = $("#pin");
pin.addEventListener("input", () => {
  pin.value = pin.value.replace(/\D/g, "").slice(0, 6);
  $("#pair-go").disabled = pin.value.length !== 6;
});
$("#pair-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (pin.value.length === 6) pairWith(pin.value);
});
function pairWith(p) {
  if (native && !setAddress($("#host").value)) return;
  pairMsg = { t: "pair", pin: p, name: DEVICE_NAME };
  pin.value = "";
  $("#pair-go").disabled = true;
  $("#pair-err").textContent = "";
  setStatus("retry");
  dog.stop();
  if (ws) { const old = ws; ws = null; old.close(); } // its late events are ignored: it is no longer `ws`
  connect();
}

// ---------- trackpad ----------
const engine = new GestureEngine();
let mx = 0, my = 0, sx = 0, sy = 0, frame = 0;

function flush() {
  frame = 0;
  if (ws?.bufferedAmount > 2048) { mx = my = sx = sy = 0; return; } // a stalled link: old movement must not replay
  if (mx || my) send({ t: "move", dx: mx, dy: my });
  mx = my = 0;
  const n = Math.trunc(sy / SCROLL_PX), k = Math.trunc(sx / SCROLL_PX);
  if (n || k) { send({ t: "scroll", dy: n, ...(k && { dx: k }) }); sy -= n * SCROLL_PX; sx -= k * SCROLL_PX; }
}

let taps = Number(store.get("pcr.taps")) || 0;
const LEARNED = 20;
document.body.classList.toggle("learned", taps >= LEARNED);
function practised() {
  if (taps >= LEARNED) return;
  store.set("pcr.taps", ++taps);
  document.body.classList.toggle("learned", taps >= LEARNED);
}

function emit(msgs) {
  if (!live()) { // nothing queued: stale movement must not replay after a reconnect
    mx = my = sx = sy = 0;
    if (msgs.some((m) => m.state !== "up")) notConnected();
    return;
  }
  for (const m of msgs) {
    if (m.t === "move") { mx += m.dx; my += m.dy; }
    else if (m.t === "scroll") { sx += m.dx || 0; sy += m.dy || 0; }
    else { if (m.t === "click" || m.t === "key" || m.state === "down") buzz(true); if (m.t === "click") practised(); flush(); send(m); }
  }
  if ((mx || my || sx || sy) && !frame) frame = requestAnimationFrame(flush);
}

// Pad and Type tabs share one engine: only one trackpad is visible at a time.
const list = (e) => [...e.targetTouches].map((t) => ({ id: t.identifier, x: t.clientX, y: t.clientY }));
for (const pad of document.querySelectorAll(".pad")) {
  for (const [type, fn] of [["touchstart", "touchStart"], ["touchmove", "touchMove"], ["touchend", "touchEnd"]]) {
    pad.addEventListener(type, (e) => { e.preventDefault(); emit(engine[fn](list(e), e.timeStamp)); }, { passive: false });
  }
  pad.addEventListener("touchcancel", (e) => { e.preventDefault(); emit(engine.cancel()); }, { passive: false });
}

// ---------- buttons ----------
// What a media or key button sends. Type tab and More keys honour (and use up) the modifier chips.
function action(b) {
  if (b.dataset.media) return { t: "media", action: b.dataset.media };
  if (b.dataset.text) { setArmed([]); return { t: "text", s: b.dataset.text }; }
  const fixed = b.dataset.mods ? b.dataset.mods.split(" ") : [];
  if (!b.closest(".armable")) return { t: "key", key: b.dataset.key, mods: fixed };
  const msg = { t: "key", key: b.dataset.key, mods: mergeMods(armed, fixed) };
  setArmed([]);
  return msg;
}
const HOLD = "[data-repeat], [data-btn]";

document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.matches(HOLD) && e.detail) return; // pointer presses are sent by the hold handler below
  const sends = b.dataset.media || b.dataset.key || b.dataset.text || b.dataset.btn;
  if (sends && !live()) return notConnected(); // no buzz: nothing happened
  buzz();
  if (b.dataset.btn) send({ t: "click", button: b.dataset.btn }); // keyboard or screen reader activation
  else if (sends) send(action(b));
  else if (b.dataset.mod) setArmed(toggleMod(armed, b.dataset.mod));
  else if (b.dataset.tab) { showTab(b.dataset.tab); if (b.dataset.tab === "type") typeNow(); } // same tap, so iOS allows it
  else if (b.dataset.kb) setKeyboard(b.dataset.kb);
  else if (b.dataset.layer) drawKeyboard($("#pckb"), b.dataset.layer, armed);
  else if (b.dataset.help) openHelp(b.dataset.help);
  else if (b.dataset.theme) store.set("pcr.theme", applyTheme(b.dataset.theme));
});

// Held buttons, one per finger (hold Left with one finger and drag on the pad with another).
// Mouse buttons stay down until release; the rest press on touch-down and repeat.
const held = new Map(); // pointerId -> stop
const release = (e) => { held.get(e.pointerId)?.(); held.delete(e.pointerId); };
const releaseAll = () => { for (const stop of held.values()) stop(); held.clear(); };
document.addEventListener("pointerdown", (e) => {
  const b = e.target.closest(HOLD);
  if (!b || e.button) return;
  release(e);
  if (!live()) return notConnected();
  const button = b.dataset.btn;
  if (button) {
    buzz(true);
    send({ t: "button", button, state: "down" });
    held.set(e.pointerId, () => send({ t: "button", button, state: "up" }));
  } else {
    const msg = action(b); // once: armed modifiers apply to every repeat
    held.set(e.pointerId, holdRepeat(() => { if (send(msg)) buzz(); }));
  }
});
for (const t of ["pointerup", "pointercancel"]) document.addEventListener(t, release);
addEventListener("blur", releaseAll);
document.addEventListener("contextmenu", (e) => { if (e.target.closest(`${HOLD}, .remote`)) e.preventDefault(); });
// Buttons near the text field must not take focus from it, or the phone keyboard drops.
$("#tab-type").addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });

function showTab(name) {
  store.set("pcr.tab", name);
  document.body.dataset.tab = name;
  const lit = name === "type" ? "pad" : name; // typing is part of Touch
  for (const b of document.querySelectorAll("#bar [data-tab]")) b.setAttribute("aria-selected", String(b.dataset.tab === lit));
  for (const s of document.querySelectorAll(".tab")) s.hidden = s.id !== "tab-" + name;
  if (name === "more") send({ t: "devices" });
  if (name === "macros") macros.onShow();
  syncSpotify();
  syncDeck();
}
const macros = initMacros({ send, root: $("#macros"), panel: $("#obs"), onSide: () => syncSpotify() });
const spotify = initSpotify({ send, root: $("#tab-media"), mini: $("#mini-title") });
const extras = initExtras({ send, announce });
function syncSpotify() {
  const visible = (!$("#tab-media").hidden || !$("#tab-pad").hidden || !$("#tab-macros").hidden) && document.visibilityState === "visible";
  spotify.sync(visible, authed && !!ws && ws.readyState === 1);
  extras.sync(authed && !!ws && ws.readyState === 1);
}

// The Run screen stays lit with what the PC is doing.
let deckPoll = 0, wake = null;
function keepAwake(on) {
  const plugin = globalThis.Capacitor?.Plugins?.KeepAwake;
  if (plugin) { (on ? plugin.keepAwake() : plugin.allowSleep()).catch(() => {}); return; }
  if (!on) { wake?.release().catch(() => {}); wake = null; return; }
  navigator.wakeLock?.request("screen").then((w) => { wake = w; }).catch(() => {}); // not offered over plain http
}
const awake = $("#awake-on");
awake.checked = store.get("pcr.deck") === "1"; // the key the old Deck switch used, so its users stay awake
function syncDeck() {
  const shown = !$("#tab-macros").hidden && document.visibilityState === "visible";
  keepAwake(shown && awake.checked);
  clearInterval(deckPoll);
  if (!shown) return;
  send({ t: "deck_state" });
  deckPoll = setInterval(() => send({ t: "deck_state" }), 2000);
}
awake.addEventListener("change", () => { store.set("pcr.deck", awake.checked ? "1" : "0"); syncDeck(); });

// Type: opening the tab brings up the keyboard that was used last.
function typeNow() {
  if ($("#tab-type").dataset.kb === "phone") txt.focus();
}
function setKeyboard(kind) {
  store.set("pcr.keyboard", kind);
  $("#tab-type").dataset.kb = kind;
  const swap = $("#kb-swap");
  swap.dataset.kb = kind === "pc" ? "phone" : "pc";
  swap.textContent = kind === "pc" ? "Phone keyboard" : "PC keyboard";
  if (kind === "pc") txt.blur();
  else typeNow();
}
// The status line is a shortcut: retry at once when the link is down, otherwise show the PC.
$("#conn").addEventListener("click", () => {
  if (live() || needsPin) showTab("more");
  else { drop(); connect(); }
});

// Media: the controls stay put, one panel above them changes. It stays the way it was left.
function showPanel(name) {
  for (const b of document.querySelectorAll("#media-seg button")) b.setAttribute("aria-selected", String(b.dataset.panel === name));
  for (const p of document.querySelectorAll(".mpanel")) p.hidden = p.id !== "m-" + name;
  store.set("pcr.mediaPanel", name);
}
for (const b of document.querySelectorAll("#media-seg button")) {
  b.addEventListener("click", () => { showPanel(b.dataset.panel); syncSpotify(); }); // the mixer is only read while shown
}
showPanel(["video", "mixer", "spotify"].includes(store.get("pcr.mediaPanel")) ? store.get("pcr.mediaPanel") : "now");

const MODES = ["trackpad", "present"], MODE_NAMES = ["trackpad", "presentation"];
function setPadMode(mode) {
  const at = MODES.indexOf(mode), next = MODES[(at + 1) % MODES.length];
  $("#mode use").setAttribute("href", ["#i-pad", "#i-present"][at]);
  $("#mode").setAttribute("aria-label", `Pad mode: ${MODE_NAMES[at]}. Tap for ${MODE_NAMES[(at + 1) % 2]}`);
  $("#mode").dataset.next = next;
  $("#tab-pad").dataset.mode = mode;
  if (mode !== "trackpad") endTune();
  emit(engine.cancel()); // a drag held on the hidden trackpad must not stay pressed
  releaseAll();
  store.set("pcr.padMode", mode);
}
setPadMode(padMode(store.get("pcr.padMode")));
applyTheme(store.get("pcr.theme"));
$("#mode").addEventListener("click", () => setPadMode($("#mode").dataset.next));
$("#win-open").addEventListener("click", () => { $("#help").hidden = true; });
$("#jump").addEventListener("change", (e) => {
  const n = Number(e.target.value);
  if (!send({ t: "key", key: n > 9 ? "end" : String(n), mods: [] })) notConnected();
});

$("#admin-out").addEventListener("click", () => { buzz(); send({ t: "leave_admin" }); });

const unlocking = initUnlock({
  send, announce, sheet: $("#unlocker"),
  pinned: () => store.get("pcr.key"),
  rescan: async () => { // already paired: only the key is taken from the code
    const t = parseTarget(await scanQr().catch(() => ""));
    if (t?.key) store.set("pcr.key", t.key);
    return !!t?.key;
  },
});
$("#unlock-open").addEventListener("click", () => { buzz(); unlocking.open(); });

// ---------- keys ----------
// Modifier chips arm ctrl/shift/alt/win for the next key only.
let armed = [];
function setArmed(next) {
  armed = next;
  for (const c of document.querySelectorAll("[data-mod]")) c.setAttribute("aria-pressed", String(armed.includes(c.dataset.mod)));
}
function pressKey(key, fixed = []) {
  send({ t: "key", key, mods: mergeMods(armed, fixed) });
  if (armed.length) setArmed([]);
}

// The field is only a keyboard buffer: whatever is typed is sent and cleared, so an
// empty field means Backspace can always be forwarded as a key press.
const txt = $("#txt");
drawKeyboard($("#pckb"), "abc", armed);
setKeyboard(store.get("pcr.keyboard") === "pc" ? "pc" : "phone");
$("#kb-hide").addEventListener("click", () => txt.blur());
function drain() {
  const v = txt.value;
  txt.value = "";
  if (!v) return;
  const k = armed.length ? charKey(v) : null; // ctrl armed + typed "c" is a shortcut, not text
  if (k) pressKey(k.key, k.mods);
  else { // the PC takes 500 characters a message, so a long paste goes in pieces
    const chars = Array.from(v);
    for (let i = 0; i < chars.length; i += 500) send({ t: "text", s: chars.slice(i, i + 500).join("") });
  }
}
txt.addEventListener("input", (e) => { if (!e.isComposing) drain(); });
txt.addEventListener("compositionend", drain);
txt.addEventListener("keydown", (e) => {
  if (e.isComposing) return;
  if (e.key === "Enter") { e.preventDefault(); drain(); pressKey("enter"); }
  else if (e.key === "Backspace" && !txt.value) pressKey("backspace");
});

const moreKeys = $("#morekeys");
$("#morekeys-open").addEventListener("click", () => { txt.blur(); moreKeys.hidden = false; $("#morekeys-x").focus(); });
const closeMoreKeys = () => { moreKeys.hidden = true; };
$("#morekeys-x").addEventListener("click", closeMoreKeys);
moreKeys.addEventListener("click", (e) => { if (e.target === moreKeys) closeMoreKeys(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !moreKeys.hidden) closeMoreKeys(); });

// iOS keeps the layout viewport full height under the keyboard: size the app to the visible part instead,
// so the text field and key rows sit right above the keyboard and the trackpad strip shrinks.
const vv = window.visualViewport;
function fitViewport() {
  const open = keyboardOpen(window.innerHeight, vv.height);
  document.body.classList.toggle("kb-open", open);
  document.body.style.height = open ? `${vv.height}px` : "";
  if (open && window.scrollY) window.scrollTo(0, 0);
}
if (vv) { vv.addEventListener("resize", fitViewport); vv.addEventListener("scroll", fitViewport); }

// ---------- install banner ----------
let installEvt = null;
const standalone = native || matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
function updateInstall() {
  const mode = installMode({ ua: navigator.userAgent, standalone, dismissed: store.get("pcr.installDismissed") === "1", canPrompt: !!installEvt });
  $("#install").hidden = !mode;
  $("#install").dataset.mode = mode || "";
  for (const b of document.querySelectorAll(".install-go")) b.hidden = !installEvt;
}
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvt = e; updateInstall(); });
addEventListener("appinstalled", () => { installEvt = null; updateInstall(); });
for (const b of document.querySelectorAll("#install-go, .install-go")) b.addEventListener("click", () => {
  if (!installEvt) return;
  installEvt.prompt();
  installEvt.userChoice.finally(() => { installEvt = null; updateInstall(); });
});
$("#install-x").addEventListener("click", () => { store.set("pcr.installDismissed", "1"); updateInstall(); });
updateInstall();

// ---------- settings ----------
const defaults = { gain: 1.5, accel: 0.04 };
let settings = { ...defaults };
const sliders = {};
function syncSliders() { for (const k in sliders) sliders[k](); }
try { settings = { ...defaults, ...JSON.parse(store.get("pcr.settings") || "{}") }; } catch {}

function sendSettings() { send({ t: "settings", gain: settings.gain, accel: settings.accel }); }
for (const k of ["gain", "accel"]) {
  const el = $("#" + k), outs = document.querySelectorAll(`[data-out="${k}"]`);
  const show = () => {
    for (const o of outs) o.textContent = Number(el.value).toFixed(k === "gain" ? 1 : 2);
  };
  sliders[k] = () => { el.value = settings[k]; show(); };
  sliders[k]();
  el.addEventListener("input", show);
  el.addEventListener("change", () => {
    settings[k] = Number(el.value);
    store.set("pcr.settings", JSON.stringify(settings));
    sendSettings();
  });
}

// Once, right after the first pairing: the one setting that differs from hand to hand, tried on the real pad.
function startTune() {
  showTab("pad");
  setPadMode("trackpad");
  $("#tune-gain").value = settings.gain;
  $("#tune").hidden = false;
  $("#tab-pad").classList.add("tuning");
}
function endTune() {
  if ($("#tune").hidden) return;
  $("#tune").hidden = true;
  $("#tab-pad").classList.remove("tuning");
  store.set("pcr.tuned", "1");
}
for (const type of ["input", "change"]) { // the Settings slider does the showing, saving and sending
  $("#tune-gain").addEventListener(type, (e) => { $("#gain").value = e.target.value; $("#gain").dispatchEvent(new Event(type)); });
}
$("#tune-done").addEventListener("click", endTune);

const vibration = $("#haptics");
vibration.checked = store.get("pcr.haptics") !== "0";
vibration.addEventListener("change", () => { store.set("pcr.haptics", vibration.checked ? "1" : "0"); buzz(); });

function renderDevices(items) {
  $("#dev-count").textContent = items.length;
  const ul = $("#devices");
  ul.replaceChildren(...(items.length ? items : [null]).map((d) => {
    const li = document.createElement("li");
    if (!d) { li.className = "muted"; li.textContent = "None"; return li; }
    const when = new Date(d.seen || d.added); // last used
    li.append(Object.assign(document.createElement("span"), { textContent: d.name }),
      Object.assign(document.createElement("span"), { className: "muted", textContent: isNaN(when) ? "" : when.toLocaleDateString() }));
    return li;
  }));
}

// ---------- devices & help ----------
function showWake() {
  let w = null;
  try { w = JSON.parse(store.get("pcr.wake")); } catch {}
  if (!w) return;
  $("#wake-mac").textContent = w.mac;
  $("#wake-ip").textContent = w.broadcast;
}
showWake();
const tinted = $("#tinted");
tinted.checked = store.get("pcr.tinted") === "1";
document.body.classList.toggle("tinted", tinted.checked);
tinted.addEventListener("change", () => { document.body.classList.toggle("tinted", tinted.checked); store.set("pcr.tinted", tinted.checked ? "1" : "0"); });
document.body.classList.toggle("native", native);
const shownHost = (native && store.get("pcr.host")) || location.host;
$("#pc-addr").textContent = shownHost;
$("#fw-cmd").textContent = $("#fw-cmd").textContent.replace("8765", shownHost.split(":")[1] || "80");
$("#refresh").addEventListener("click", () => {
  if (authed) send({ t: "devices" });
  else if (!needsPin) connect(); // skip the 1 s retry wait
});
const help = $("#help");
function openHelp(name) {
  for (const s of help.querySelectorAll("section[data-help]")) s.hidden = s.dataset.help !== name;
  $("#help-title").textContent = help.querySelector(`section[data-help="${name}"]`).dataset.title;
  help.hidden = false;
  $("#help-x").focus();
}
const closeHelp = () => { help.hidden = true; };
$("#help-x").addEventListener("click", closeHelp);
help.addEventListener("click", (e) => { if (e.target === help) closeHelp(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !help.hidden) closeHelp(); });

// ---------- first-run intro ----------
const onboard = $("#onboard"), obSteps = onboard.querySelectorAll(".ob-step");
let obAt = 0;
function obShow(i) {
  obAt = Math.max(0, Math.min(obSteps.length - 1, i));
  obSteps.forEach((s, j) => { s.hidden = j !== obAt; });
  $("#ob-n").textContent = obAt + 1;
  $("#ob-next").textContent = obAt === obSteps.length - 1 ? "Get started" : "Continue";
}
function obDone() {
  store.set("pcr.onboarded", "1");
  onboard.hidden = true;
  if (!$("#pair").hidden) pin.focus();
}
$("#ob-next").addEventListener("click", () => (obAt === obSteps.length - 1 ? obDone() : obShow(obAt + 1)));
$("#ob-skip").addEventListener("click", obDone);
let obX = null; // horizontal swipe between steps
onboard.addEventListener("pointerdown", (e) => { obX = e.clientX; });
onboard.addEventListener("pointerup", (e) => {
  const dx = obX === null ? 0 : e.clientX - obX;
  obX = null;
  if (Math.abs(dx) > 50) obShow(obAt + (dx < 0 ? 1 : -1));
});

// ---------- start ----------
if (!demo && shouldOnboard({ seen: store.get("pcr.onboarded") === "1", paired: !needsPin, hashPin })) { obShow(0); onboard.hidden = false; }
else if (hashPin !== null) store.set("pcr.onboarded", "1");
const lastTab = store.get("pcr.tab"); // iOS reloads a backgrounded web app: come back where you were
if (lastTab && document.getElementById("tab-" + lastTab)) showTab(lastTab);
if (needsPin) showPin(); else { setStatus("retry"); connect(); }
