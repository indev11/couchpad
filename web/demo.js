// Demo mode: a stand-in socket that answers the PC's messages, so Couchpad can be tried (and reviewed) without a PC.
// Same message shapes as agent/pcremote/server.py. Nothing is sent anywhere.
const key = (label, k, mods, icon, id) => ({ id, label, icon, color: "accent", protected: false, steps: [{ key: k, mods }] });
const locked = (label, icon, id) => ({ id, label, icon, color: "accent", protected: true });
const seed = () => [{ id: "p-main", name: "Windows", buttons: [
  key("Switch App", "tab", ["alt"], "app", "b-switch"),
  key("Close Window", "f4", ["alt"], "close", "b-close"),
  key("Show Desktop", "d", ["win"], "monitor", "b-desktop"),
  key("File Explorer", "e", ["win"], "folder", "b-explorer"),
  key("Snip Screen", "s", ["win", "shift"], "camera", "b-shot"),
  key("Task Manager", "esc", ["ctrl", "shift"], "chart", "b-taskmgr"),
] }, { id: "p-power", name: "Power", buttons: [
  locked("Lock PC", "lock", "b-lock"),
  locked("Sleep", "moon", "b-sleep"),
] }];
const APPS = [{ id: "0123456789ab", name: "Browser" }, { id: "ba9876543210", name: "Media Player" }];
// Stand-ins for the icons a real PC sends.
const art = (letter, colour) => `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" rx="22" fill="${colour}"/><text x="48" y="66" font-family="sans-serif" font-size="52" font-weight="700" text-anchor="middle" fill="white">${letter}</text></svg>`)}`;
const APP_ART = { "0123456789ab": art("B", "#2f6fb0"), "ba9876543210": art("M", "#7a4fa8") };

// What a command would have done on the PC, in words. Null: not worth announcing (pointer movement, polling).
export function describe(m) {
  if (m.t === "key") return `Key ${[...(m.mods || []), m.key].join(" + ")}`;
  if (m.t === "text") return `Type "${m.s}"`;
  if (m.t === "media") return `Media: ${m.action.replaceAll("_", " ")}`;
  if (m.t === "click") return `${m.button} click`;
  if (m.t === "spotify") return m.act === "search" ? `Search Spotify for "${m.q}"` : "Open Spotify";
  if (m.t === "macro_run") return "Run macro";
  if (m.t === "open_url") return `Open ${m.url}`;
  if (m.t === "clip") return "Copy to the PC clipboard";
  if (m.t === "window") return m.act === "close" ? "Close window" : "Switch window";
  if (m.t === "obs_do") return m.act === "scene" ? `OBS scene ${m.scene}` : `OBS ${m.act}`;
  return null;
}

export class DemoSocket {
  constructor(announce = () => {}, later = (f) => setTimeout(f, 30)) {
    this.readyState = 0;
    this.announce = announce;
    this.later = later;
    this.pages = seed();
    this.windows = [{ id: 1, app: "Browser", title: "Video", front: true, admin: false }, { id: 2, app: "Music", title: "Playlist", front: false, admin: false }, { id: 3, app: "Files", title: "Downloads", front: false, admin: false }];
    this.mix = [["master", "Everything", 64], ["app:browser", "Browser", 80], ["app:music", "Music", 35], ["app:chat", "Chat", 90]].map(([id, name, volume]) => ({ id, name, volume, muted: false }));
    this.obs = { scene: "Gameplay", scenes: ["Gameplay", "Camera", "Be right back"], record: null, stream: null };
    this.rev = 1;
    this.next = 0;
    this.started = Date.now();
    later(() => { if (this.readyState === 0) { this.readyState = 1; this.onopen?.(); } });
  }

  close() {
    if (this.readyState === 3) return;
    this.readyState = 3;
    this.later(() => this.onclose?.());
  }

  reply(msg) {
    this.later(() => { if (this.readyState === 1) this.onmessage?.({ data: JSON.stringify(msg) }); });
  }

  grid() {
    const pages = this.pages.map((p) => ({ ...p, buttons: p.buttons.map((b) => { const a = APP_ART[b.steps?.[0]?.app]; return a ? { ...b, art: a } : b; }) }));
    return { t: "macros", pages, rev: String(this.rev), readonly: false, warning: null };
  }

  send(data) {
    if (this.readyState !== 1) return;
    const m = JSON.parse(data);
    const said = describe(m);
    if (said) this.announce(said);
    if (m.t === "hello" || m.t === "pair") this.reply({ t: "ok", token: "demo", gain: 1.5, accel: 0.04, features: ["open", "clip", "windows", "leave_admin", "mixer", "obs"] });
    else if (m.t === "ping") this.reply({ t: "pong" });
    else if (m.t === "devices") this.reply({ t: "devices", list: [{ name: "This phone (demo)", added: new Date().toISOString() }] });
    else if (m.t === "macros") this.reply(this.grid());
    else if (m.t === "apps") this.reply({ t: "apps", list: APPS });
    else if (m.t === "macro_save") {
      this.pages = m.pages.map((p) => ({ id: p.id || `p-${++this.next}`, name: p.name, buttons: p.buttons.map((b) => ({ protected: false, ...b, id: b.id || `b-demo${++this.next}` })) }));
      this.rev += 1;
      this.reply(this.grid());
    } else if (m.t === "deck_state") this.reply({ t: "deck_state", muted: false, playing: true, running: [], obs: this.obs });
    else if (m.t === "icon_put") this.reply({ t: "icon", img: "0123456789abcdef", art: `data:image/png;base64,${m.data}` });
    else if (m.t === "macro_run") this.reply({ t: "macro_done", id: m.id, ok: true, step: null, error: null });
    else if (m.t === "nowplaying") this.reply({ t: "nowplaying", title: "Demo Track", artist: "Couchpad", app: "demo", playing: true, pos: ((Date.now() - this.started) / 1000) % 200, dur: 200 });
    else if (m.t === "spotify") this.reply({ t: "spotify_done", ok: true });
    else if (m.t === "clip" || m.t === "open_url") this.reply({ t: "sent", what: m.t, ok: true });
    else if (m.t === "windows") this.reply({ t: "windows", list: this.windows });
    else if (m.t === "window") {
      this.windows = m.act === "close" ? this.windows.filter((w) => w.id !== m.id) : this.windows.map((w) => ({ ...w, front: w.id === m.id }));
      this.reply({ t: "windows", list: this.windows, ok: true });
    } else if (m.t === "mixer" || m.t === "mix_set") {
      const row = this.mix.find((r) => r.id === m.id);
      if (row) { row.volume = m.volume ?? row.volume; row.muted = m.muted ?? row.muted; }
      if (m.t === "mixer" || "muted" in m) this.reply({ t: "mixer", rows: this.mix });
    } else if (m.t === "obs" || m.t === "obs_do") {
      if (m.act === "scene") this.obs.scene = m.scene;
      else if (m.act) this.obs[m.act] = this.obs[m.act] ? null : "00:00:01";
      this.reply({ t: "obs", ...this.obs });
    }
  }
}
