// Send to PC, the PC's open windows, its volume mixer, OBS, and the presentation timer.
const POLL_MS = 2000, HANDS_OFF_MS = 1500, DRAG_MS = 80;

// "youtube.com/x" counts as a link; "hello world" does not. The PC accepts http and https only.
export function asUrl(text) {
  const t = text.trim();
  if (!t || /\s/.test(t)) return null;
  if (/^https?:\/\//i.test(t)) return t;
  return /^[\w-]+(\.[\w-]+)*\.[a-z]{2,}(?=[/?:]|$)/i.test(t) ? `https://${t}` : null;
}

export function clockText(ms) {
  const s = Math.floor(ms / 1000), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  const two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
}

const make = (tag, props = {}, ...kids) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
};

export function initExtras({ send, announce }) {
  const $ = (s) => document.querySelector(s);

  // ---------- send to PC ----------
  const box = $("#send-text");
  $("#send").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = box.value, kind = e.submitter?.value || "clip";
    if (!text.trim()) return;
    if (kind === "clip") send({ t: "clip", s: text }) || announce("Not connected to the PC");
    else if (asUrl(text)) send({ t: "open_url", url: asUrl(text) }) || announce("Not connected to the PC");
    else announce("That is not a web link. Use Copy.", 2500);
  });

  // ---------- windows ----------
  const sheet = $("#windows"), winList = $("#win-list");
  const closeSheet = () => { sheet.hidden = true; };
  let wanted = null; // the action waiting for its answer
  $("#win-open").addEventListener("click", () => {
    if (!send({ t: "windows" })) return announce("Not connected to the PC");
    winList.replaceChildren(make("li", { className: "hint", textContent: "Asking the PC…" }));
    sheet.hidden = false;
    $("#windows-x").focus();
  });
  $("#windows-x").addEventListener("click", closeSheet);
  sheet.addEventListener("click", (e) => { if (e.target === sheet) closeSheet(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !sheet.hidden) closeSheet(); });

  function renderWindows(rows) {
    winList.replaceChildren(...(rows.length ? rows.map((w) => {
      const act = (name) => () => { if (send({ t: "window", act: name, id: w.id })) wanted = name; };
      const go = make("button", { className: "win-go", disabled: w.admin, onclick: act("focus") },
        make("b", { textContent: w.app }), make("small", { textContent: w.admin ? "Administrator window, use the PC mouse" : w.title }));
      if (w.front) go.setAttribute("aria-current", "true");
      const x = make("button", { className: "win-x ghost", textContent: "×", disabled: w.admin, onclick: act("close") });
      x.setAttribute("aria-label", `Close ${w.app}`);
      return make("li", {}, go, x);
    }) : [make("li", { className: "hint", textContent: "No open windows" })]));
  }

  // ---------- volume mixer ----------
  const mixList = $("#mix-list"), mixRows = new Map();
  function mixRow(r) {
    const name = make("b"), out = make("output");
    const range = make("input", { type: "range", min: 0, max: 100, step: 1 });
    const mute = make("button", { className: "round" });
    mute.innerHTML = '<svg><use href="#i-mute"/></svg>';
    const row = { li: make("li", {}, make("div", {}, name, out), range, mute), name, out, range, mute, touched: 0, muted: false, timer: 0 };
    const push = () => { row.timer = 0; send({ t: "mix_set", id: r.id, volume: Number(range.value) }); };
    range.addEventListener("input", () => {
      row.touched = Date.now();
      out.textContent = `${range.value}%`;
      row.timer ||= setTimeout(push, DRAG_MS);
    });
    range.addEventListener("change", () => { clearTimeout(row.timer); push(); });
    mute.addEventListener("click", () => send({ t: "mix_set", id: r.id, muted: !row.muted }));
    return row;
  }
  function renderMixer(rows) {
    $("#mix-empty").hidden = rows.length > 0;
    const ids = new Set(rows.map((r) => r.id));
    for (const [id, row] of mixRows) if (!ids.has(id)) { row.li.remove(); mixRows.delete(id); }
    for (const r of rows) {
      let row = mixRows.get(r.id);
      if (!row) mixRows.set(r.id, (row = mixRow(r)));
      row.name.textContent = r.name;
      row.muted = r.muted;
      row.li.classList.toggle("muted-row", r.muted);
      row.mute.setAttribute("aria-pressed", String(r.muted));
      row.mute.setAttribute("aria-label", `${r.muted ? "Unmute" : "Mute"} ${r.name}`);
      row.range.setAttribute("aria-label", `${r.name} volume`);
      if (Date.now() - row.touched > HANDS_OFF_MS) { // never move a slider under the finger
        row.range.value = r.volume;
        row.out.textContent = r.muted ? "Muted" : `${r.volume}%`;
      }
      mixList.append(row.li);
    }
  }

  // ---------- OBS ----------
  let obsState = null;
  const obsDo = (act, scene) => send({ t: "obs_do", act, scene }) || announce("Not connected to the PC");
  $("#obs-record").addEventListener("click", () => obsDo("record"));
  $("#obs-stream").addEventListener("click", () => { // going live (or ending it) is public: ask first
    if (confirm(obsState?.stream ? "Stop the stream?" : "Start streaming now?")) obsDo("stream");
  });
  function renderObs(m) {
    $("#obs-msg").hidden = !m.error;
    $("#obs-msg").textContent = m.error || "";
    $("#obs-body").hidden = !!m.error;
    if (m.error) return;
    obsState = m;
    for (const [id, time, idle, busy] of [["#obs-record", m.record, "Start recording", "Recording"], ["#obs-stream", m.stream, "Start stream", "Live"]]) {
      const b = $(id);
      b.classList.toggle("live", !!time);
      b.querySelector("b").textContent = time ? busy : idle;
      b.querySelector("small").textContent = time || "";
    }
    const scenes = $("#obs-scenes"), key = JSON.stringify([m.scenes, m.scene]);
    if (scenes.dataset.key === key) return;
    scenes.dataset.key = key;
    scenes.replaceChildren(...m.scenes.map((name) => {
      const b = make("button", { className: "tile", textContent: name, onclick: () => obsDo("scene", name) });
      b.setAttribute("aria-pressed", String(name === m.scene));
      return b;
    }));
  }
  const sides = document.querySelectorAll("#macro-seg [data-side]");
  function showSide(side) {
    for (const b of sides) b.setAttribute("aria-selected", String(b.dataset.side === side));
    $("#obs").hidden = side !== "obs";
    $("#macros").hidden = side === "obs";
  }

  // ---------- presentation timer ----------
  let since = 0, ticking = 0;
  $("#clock").addEventListener("click", () => {
    clearInterval(ticking);
    since = since ? 0 : Date.now();
    const paint = () => { $("#clock-time").textContent = clockText(since ? Date.now() - since : 0); };
    paint();
    $("#clock-hint").textContent = since ? "Tap to reset" : "Tap to start timer";
    if (since) ticking = setInterval(paint, 500);
  });

  // Ask the PC only for what is on screen.
  const polls = [["mixer", () => !$("#tab-media").hidden && !$("#m-mixer").hidden], ["obs", () => !$("#tab-macros").hidden && !$("#obs").hidden]];
  const running = new Map();
  function sync(connected) {
    for (const [what, visible] of polls) {
      const want = connected && document.visibilityState === "visible" && visible();
      if (want && !running.has(what)) { send({ t: what }); running.set(what, setInterval(() => send({ t: what }), POLL_MS)); }
      if (!want && running.has(what)) { clearInterval(running.get(what)); running.delete(what); }
    }
  }
  for (const b of sides) b.addEventListener("click", () => { showSide(b.dataset.side); sync(true); });

  return {
    sync,
    features(list) {
      for (const e of document.querySelectorAll("[data-feature]")) e.hidden = !list.includes(e.dataset.feature);
      if (!list.includes("obs")) showSide("macros");
      if (!list.includes("mixer") && !$("#m-mixer").hidden) $('#media-seg [data-panel="now"]').click();
      if (!list.includes("windows")) closeSheet();
    },
    handle(m) {
      if (m.t === "sent") {
        if (!m.ok) return announce("The PC could not do that", 2500);
        box.value = "";
        box.blur();
        announce(m.what === "clip" ? "On the PC's clipboard. Press Ctrl+V there." : "Opened on the PC", 2500);
      } else if (m.t === "windows") {
        if (m.ok === false) announce("Windows did not allow that", 2500);
        if (m.ok && wanted === "focus") closeSheet();
        else renderWindows(m.list);
        wanted = null;
      } else if (m.t === "mixer") renderMixer(m.rows);
      else if (m.t === "obs") renderObs(m);
    },
  };
}
