// Demo mode: a stand-in socket that answers the PC's messages, so Couchpad can be tried (and reviewed) without a PC.
// Same message shapes as agent/pcremote/server.py. Nothing is sent anywhere.
const key = (label, k, mods, icon, id) => ({ id, label, icon, color: "accent", protected: false, steps: [{ key: k, mods }] });
const locked = (label, icon, id) => ({ id, label, icon, color: "accent", protected: true });
const seed = () => [{ id: "p-main", name: "Main", buttons: [
  key("Mute Mic", "k", ["win", "alt"], "mic-off", "b-mute"),
  key("Show Desktop", "d", ["win"], "monitor", "b-desktop"),
  key("Screenshot", "s", ["win", "shift"], "camera", "b-shot"),
  key("Task Manager", "esc", ["ctrl", "shift"], "chart", "b-taskmgr"),
  locked("Lock PC", "lock", "b-lock"),
  locked("Sleep", "moon", "b-sleep"),
] }];
const APPS = [{ id: "0123456789ab", name: "Browser" }, { id: "ba9876543210", name: "Media Player" }];

// What a command would have done on the PC, in words. Null: not worth announcing (pointer movement, polling).
export function describe(m) {
  if (m.t === "key") return `Key ${[...(m.mods || []), m.key].join(" + ")}`;
  if (m.t === "text") return `Type "${m.s}"`;
  if (m.t === "media") return `Media: ${m.action.replaceAll("_", " ")}`;
  if (m.t === "click") return `${m.button} click`;
  if (m.t === "spotify") return m.act === "search" ? `Search Spotify for "${m.q}"` : "Open Spotify";
  if (m.t === "macro_run") return "Run macro";
  return null;
}

export class DemoSocket {
  constructor(announce = () => {}, later = (f) => setTimeout(f, 30)) {
    this.readyState = 0;
    this.announce = announce;
    this.later = later;
    this.pages = seed();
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

  grid() { return { t: "macros", pages: this.pages, rev: String(this.rev), readonly: false, warning: null }; }

  send(data) {
    if (this.readyState !== 1) return;
    const m = JSON.parse(data);
    const said = describe(m);
    if (said) this.announce(said);
    if (m.t === "hello" || m.t === "pair") this.reply({ t: "ok", token: "demo", gain: 1, accel: 0.04 });
    else if (m.t === "ping") this.reply({ t: "pong" });
    else if (m.t === "devices") this.reply({ t: "devices", list: [{ name: "This phone (demo)", added: new Date().toISOString() }] });
    else if (m.t === "macros") this.reply(this.grid());
    else if (m.t === "apps") this.reply({ t: "apps", list: APPS });
    else if (m.t === "macro_save") {
      this.pages = m.pages.map((p) => ({ id: p.id || `p-${++this.next}`, name: p.name, buttons: p.buttons.map((b) => ({ protected: false, ...b, id: b.id || `b-demo${++this.next}` })) }));
      this.rev += 1;
      this.reply(this.grid());
    } else if (m.t === "macro_run") this.reply({ t: "macro_done", id: m.id, ok: true, step: null, error: null });
    else if (m.t === "nowplaying") this.reply({ t: "nowplaying", title: "Demo Track", artist: "Couchpad", app: "demo", playing: true, pos: ((Date.now() - this.started) / 1000) % 200, dur: 200 });
    else if (m.t === "spotify") this.reply({ t: "spotify_done", ok: true });
  }
}
