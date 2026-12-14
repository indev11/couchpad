import { fmtTime, progressAt } from "./couch.js";

const POLL_MS = 2000, TICK_MS = 500;

// Spotify segment: polls {t:"nowplaying"} every 2 s while visible and connected, advances the bar locally in between.
export function initSpotify({ send, root, mini }) {
  const $ = (s) => root.querySelector(s);
  const [title, artist, fill, posEl, durEl, state, msg] = ["#np-title", "#np-artist", "#np-fill", "#np-pos", "#np-dur", "#np-state", "#sp-msg"].map($);
  let np = null, at = 0, poll = 0, tick = 0, active = false, connected = false, msgTimer = 0;

  function paint() {
    const has = np && !np.none;
    if (mini) mini.textContent = has ? [np.title, np.artist].filter(Boolean).join(" · ") : "";
    if (!connected && has) { state.textContent = "Not connected"; return; } // keep the last track on screen
    if (!connected) { title.textContent = "Not connected"; artist.textContent = ""; state.textContent = ""; fill.style.transform = "scaleX(0)"; posEl.textContent = durEl.textContent = fmtTime(null); return; }
    title.textContent = has ? np.title || "Unknown" : "Nothing playing";
    artist.textContent = has ? np.artist : "";
    state.textContent = has ? (np.playing ? "Playing" : "Paused") : "";
    const p = has ? progressAt(np.pos, np.dur, np.playing, Date.now() - at) : null;
    fill.style.transform = `scaleX(${p == null ? 0 : p / np.dur})`;
    posEl.textContent = fmtTime(p);
    durEl.textContent = fmtTime(has ? np.dur : null);
  }

  $("#sp-open").addEventListener("click", () => send({ t: "spotify", act: "open" }));
  $("#sp-search").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = $("#sp-q"), v = q.value.trim();
    if (v && send({ t: "spotify", act: "search", q: v })) q.blur();
  });

  const ask = () => send({ t: "nowplaying" });
  function say(text) {
    msg.textContent = text;
    clearTimeout(msgTimer);
    msgTimer = setTimeout(() => { msg.textContent = ""; }, 3000);
  }

  return {
    // visible: Spotify segment on screen and page awake; ok: socket authenticated. Call whenever either may have changed.
    sync(visible, ok) {
      connected = ok;
      const want = visible && ok;
      if (want && !active) { ask(); poll = setInterval(ask, POLL_MS); tick = setInterval(paint, TICK_MS); }
      if (!want && active) { clearInterval(poll); clearInterval(tick); }
      active = want;
      if (visible) paint();
    },
    handle(m) {
      if (m.t === "nowplaying") { np = m; at = Date.now(); paint(); }
      else if (m.t === "spotify_done" && !m.ok) say("Could not open Spotify");
    },
  };
}
