import { GestureEngine } from "./gestures.js";
import { resolveSettings } from "./settings.js";
import { initMacros } from "./macros-ui.js";

const $ = (s) => document.querySelector(s);
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  del(k) { try { localStorage.removeItem(k); } catch {} },
};

const SCROLL_PX = 12; // finger pixels per wheel notch
const DEVICE_NAME = /iPhone/.test(navigator.userAgent) ? "iPhone" : "phone";

let ws = null;
let authed = false;
let needsPin = !store.get("pcr.token");
let pairMsg = null; // pair message to send as the first frame of the next connection
let retry = null;

// ---------- status ----------
function setStatus(kind) {
  const [cls, text] = { ok: ["green", "Connected"], retry: ["amber", "Reconnecting"], pair: ["red", "Needs pairing"] }[kind];
  $("#dot").className = "dot " + cls;
  $("#status").textContent = text;
}

function showPin(msg = "") {
  needsPin = true;
  authed = false;
  setStatus("pair");
  $("#pair-err").textContent = msg;
  $("#pair").hidden = false;
  $("#pin").focus();
}

// ---------- connection ----------
function connect() {
  clearTimeout(retry);
  if (ws && ws.readyState <= 1) return;
  if (needsPin && !pairMsg) return;
  const sock = (ws = new WebSocket(`ws://${location.host}/ws`));
  const tried = pairMsg ? pairMsg.pin : null;
  let replied = false;
  sock.onopen = () => {
    const first = pairMsg || { t: "hello", token: store.get("pcr.token") };
    pairMsg = null;
    sock.send(JSON.stringify(first));
  };
  sock.onmessage = (e) => { if (sock === ws) { replied = true; onMessage(JSON.parse(e.data)); } };
  sock.onclose = () => {
    if (sock !== ws) return;
    authed = false;
    macros.reset();
    if (needsPin) {
      if (tried && !replied) { // pair attempt died without an answer: give the PIN back
        pin.value = tried;
        pairMsg = null;
        $("#pair-go").disabled = pin.value.length !== 6;
        showPin("Can't reach the PC. Check it is on and try again.");
      }
      return;
    }
    setStatus("retry");
    retry = setTimeout(connect, 1000);
  };
  sock.onerror = () => sock.close();
}

function onMessage(m) {
  if (m.t === "ok") {
    store.set("pcr.token", m.token);
    needsPin = false;
    authed = true;
    $("#pair").hidden = true;
    setStatus("ok");
    let stored = null; // live read: a slider moved earlier this session must survive reconnects
    try { stored = JSON.parse(store.get("pcr.settings") || "null"); } catch {}
    const r = resolveSettings(stored, m);
    if (r.settings) { settings = { ...defaults, ...r.settings }; syncSliders(); } // no-stored case: PC values, not saved locally
    if (r.send) sendSettings();
    send({ t: "devices" });
    if (!$("#tab-macros").hidden) macros.onShow();
  } else if (["macros", "macro_done", "macro_err", "apps"].includes(m.t)) {
    macros.handle(m);
  } else if (m.t === "err") {
    if (m.reason === "bad_token" || m.reason === "revoked") {
      store.del("pcr.token");
      showPin(m.reason === "revoked" ? "This phone was removed. Pair again." : "");
    } else if (m.reason === "wrong_pin") {
      showPin("Wrong PIN. Try again.");
    } else if (m.reason === "pairing_disabled") {
      showPin("Pairing disabled. Restart PC Remote on the PC.");
    } else if (m.reason === "locked") {
      showPin("Too many attempts. Wait about a minute, then try again.");
    }
  } else if (m.t === "devices") {
    renderDevices(m.list);
  }
}

function send(msg) {
  if (!(authed && ws && ws.readyState === 1)) return false;
  ws.send(JSON.stringify(msg));
  return true;
}

document.addEventListener("visibilitychange", () => {
  emit(engine.cancel()); // release a held drag button before the page sleeps or wakes
  if (document.visibilityState !== "visible") return;
  frame = 0; // a rAF scheduled before backgrounding may never fire
  if (needsPin) return; // PIN overlay or pairing in flight: not ours to reconnect
  // After lock/background the socket can look OPEN but be dead; there is no app-level
  // ping, so always drop it (late events are ignored via `sock === ws`) and reconnect.
  const old = ws;
  ws = null;
  authed = false;
  if (old) old.close();
  macros.reset(); // the dropped socket's onclose is ignored, so reset here
  setStatus("retry");
  connect();
});

// ---------- pairing ----------
const pin = $("#pin");
pin.addEventListener("input", () => {
  pin.value = pin.value.replace(/\D/g, "").slice(0, 6);
  $("#pair-go").disabled = pin.value.length !== 6;
});
$("#pair-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (pin.value.length !== 6) return;
  pairMsg = { t: "pair", pin: pin.value, name: DEVICE_NAME };
  pin.value = "";
  $("#pair-go").disabled = true;
  $("#pair-err").textContent = "";
  setStatus("retry");
  if (ws && ws.readyState <= 1) { ws.onclose = null; ws.close(); }
  ws = null;
  connect();
});

// ---------- trackpad ----------
const engine = new GestureEngine();
let mx = 0, my = 0, sy = 0, frame = 0;

function flush() {
  frame = 0;
  if (mx || my) send({ t: "move", dx: mx, dy: my });
  mx = my = 0;
  const n = Math.trunc(sy / SCROLL_PX);
  if (n) { send({ t: "scroll", dy: n }); sy -= n * SCROLL_PX; }
}

function emit(msgs) {
  for (const m of msgs) {
    if (m.t === "move") { mx += m.dx; my += m.dy; }
    else if (m.t === "scroll") sy += m.dy;
    else { flush(); send(m); }
  }
  if ((mx || my || sy) && !frame) frame = requestAnimationFrame(flush);
}

const pad = $("#pad");
const list = (e) => [...e.targetTouches].map((t) => ({ id: t.identifier, x: t.clientX, y: t.clientY }));
for (const [type, fn] of [["touchstart", "touchStart"], ["touchmove", "touchMove"], ["touchend", "touchEnd"]]) {
  pad.addEventListener(type, (e) => { e.preventDefault(); emit(engine[fn](list(e), e.timeStamp)); }, { passive: false });
}
pad.addEventListener("touchcancel", (e) => { e.preventDefault(); emit(engine.cancel()); }, { passive: false });

// ---------- buttons ----------
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.media) send({ t: "media", action: b.dataset.media });
  else if (b.dataset.key) send({ t: "key", key: b.dataset.key, mods: b.dataset.mods ? [b.dataset.mods] : [] });
  else if (b.dataset.tab) showTab(b.dataset.tab);
});
$("#tab-keys").addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); }); // keep keyboard up

function showTab(name) {
  for (const b of document.querySelectorAll("#tabs button")) b.setAttribute("aria-selected", String(b.dataset.tab === name));
  for (const s of document.querySelectorAll(".tab")) s.hidden = s.id !== "tab-" + name;
  if (name === "more") send({ t: "devices" });
  if (name === "macros") macros.onShow();
}
const macros = initMacros({ send, root: $("#macros") });

// ---------- keys ----------
// The field is only a keyboard buffer: whatever is typed is sent and cleared, so an
// empty field means Backspace can always be forwarded as a key press.
const txt = $("#txt");
function drain() {
  if (txt.value) send({ t: "text", s: txt.value });
  txt.value = "";
}
txt.addEventListener("input", (e) => { if (!e.isComposing) drain(); });
txt.addEventListener("compositionend", drain);
txt.addEventListener("keydown", (e) => {
  if (e.isComposing) return;
  if (e.key === "Enter") { e.preventDefault(); drain(); send({ t: "key", key: "enter", mods: [] }); }
  else if (e.key === "Backspace" && !txt.value) send({ t: "key", key: "backspace", mods: [] });
});

// ---------- settings ----------
const defaults = { gain: 1.0, accel: 0.04 };
let settings = { ...defaults };
const sliders = {};
function syncSliders() { for (const k in sliders) sliders[k](); }
try { settings = { ...defaults, ...JSON.parse(store.get("pcr.settings") || "{}") }; } catch {}

function sendSettings() { send({ t: "settings", gain: settings.gain, accel: settings.accel }); }
for (const k of ["gain", "accel"]) {
  const el = $("#" + k), out = $(`#${k}-out`);
  const show = () => { out.textContent = Number(el.value).toFixed(k === "gain" ? 1 : 2); };
  sliders[k] = () => { el.value = settings[k]; show(); };
  sliders[k]();
  el.addEventListener("input", show);
  el.addEventListener("change", () => {
    settings[k] = Number(el.value);
    store.set("pcr.settings", JSON.stringify(settings));
    sendSettings();
  });
}

function renderDevices(items) {
  const ul = $("#devices");
  ul.replaceChildren(...(items.length ? items : [null]).map((d) => {
    const li = document.createElement("li");
    if (!d) { li.className = "muted"; li.textContent = "None"; return li; }
    const when = new Date(d.added);
    li.append(Object.assign(document.createElement("span"), { textContent: d.name }),
      Object.assign(document.createElement("span"), { className: "muted", textContent: isNaN(when) ? "" : when.toLocaleDateString() }));
    return li;
  }));
}

// ---------- start ----------
if (needsPin) showPin(); else { setStatus("retry"); connect(); }
