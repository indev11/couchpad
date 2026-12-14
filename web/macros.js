// Pure macro helpers (no DOM).
export const SAVE_LIMIT = 60 * 1024;

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

export function stepSummary(s) {
  if ("key" in s) return [...(s.mods || []), s.key].map(cap).join("+");
  if ("text" in s) return `Type: ${s.text}`;
  if ("wait" in s) return `Wait ${s.wait} ms`;
  if ("url" in s) return `Open ${s.url}`;
  if ("media" in s) return `Media: ${s.media}`;
  if ("app" in s) return "App";
  if ("page" in s) return "Folder";
  if ("obs" in s) return s.obs.startsWith("scene:") ? `Scene: ${s.obs.slice(6)}` : `OBS ${s.obs}`;
  return "Command";
}

// Small caption over a macro tile's name: what the button does, from its real steps.
export function buttonCaption(b) {
  if (b.protected) return "Command";
  const steps = b.steps || [];
  return steps.length === 1 ? stepSummary(steps[0]) : steps.length ? `${steps.length} steps` : "No steps";
}

export const pageButtons = (pages, pageId) => (pages.find((p) => p.id === pageId) || { buttons: [] }).buttons;
export const serializedSize = (payload) => new TextEncoder().encode(JSON.stringify(payload)).length;
export const needsConfirm = (button) => button.protected === true;

// A `macros` reply is a fresh grid: connected again, any earlier busy state is stale.
export function applyMacros(prev, m) {
  const pages = m.pages || [];
  const pageId = pages.some((p) => p.id === prev.pageId) ? prev.pageId : pages[0] ? pages[0].id : null;
  return { connected: true, pages, pageId, rev: m.rev, readonly: !!m.readonly, warning: m.warning || null, busyId: null };
}

// ---- Editing (all pure: every helper returns new objects) ----
export const MAX_PAGES = 8, MAX_BUTTONS = 256, MAX_STEPS = 12, MAX_LABEL = 24, MAX_TEXT = 300, MAX_WAIT = 2000, MAX_WAIT_TOTAL = 5000;
export const KEY_NAMES = [
  "esc", "tab", "enter", "backspace", "delete", "space", "up", "down", "left", "right", "home", "end", "pgup", "pgdn", "win", "comma", "period", "minus", "equals",
  ...Array.from({ length: 12 }, (_, i) => `f${i + 1}`),
  ..."abcdefghijklmnopqrstuvwxyz0123456789",
];
export const MODS = ["ctrl", "alt", "shift", "win"];
export const MEDIA_ACTIONS = ["play_pause", "next", "prev", "stop", "vol_up", "vol_down", "mute", "seek_fwd", "seek_back", "fullscreen"];
export const COLORS = ["accent", "red", "green", "blue", "amber", "violet"];
const KINDS = ["key", "text", "media", "wait", "url", "app", "page", "obs"]; // the only kinds the phone may author
const DEFAULT_STEP = { key: () => ({ key: "a", mods: [] }), text: () => ({ text: "" }), media: () => ({ media: "play_pause" }), wait: () => ({ wait: 300 }), url: () => ({ url: "https://" }), app: () => ({ app: "" }), page: () => ({ page: "" }), obs: () => ({ obs: "record" }) };

export const newButton = () => ({ label: "New", icon: "bolt", color: "accent", steps: [] });
export const addStep = (b, kind) => (kind in DEFAULT_STEP ? { ...b, steps: [...b.steps, DEFAULT_STEP[kind]()] } : b);
export const removeStep = (b, i) => ({ ...b, steps: b.steps.filter((_, j) => j !== i) });
export function moveStep(b, i, delta) {
  const j = i + delta;
  if (j < 0 || j >= b.steps.length) return b;
  const steps = [...b.steps];
  [steps[i], steps[j]] = [steps[j], steps[i]];
  return { ...b, steps };
}

const mapPage = (pages, pageId, fn) => pages.map((p) => (p.id === pageId ? { ...p, buttons: fn(p.buttons) } : p));
export function moveButton(pages, pageId, buttonId, delta) {
  return mapPage(pages, pageId, (bs) => {
    const i = bs.findIndex((b) => b.id === buttonId), j = i + delta;
    if (i < 0 || j < 0 || j >= bs.length) return bs;
    const out = [...bs];
    [out[i], out[j]] = [out[j], out[i]];
    return out;
  });
}
// Replace the button with the same id, else append (new buttons have no id until the server assigns one).
export const putButton = (pages, pageId, button) =>
  mapPage(pages, pageId, (bs) => (button.id && bs.some((b) => b.id === button.id) ? bs.map((b) => (b.id === button.id ? button : b)) : [...bs, button]));
export const deleteButton = (pages, pageId, buttonId) => mapPage(pages, pageId, (bs) => bs.filter((b) => b.id !== buttonId));
export const addPage = (pages, name) => [...pages, { name, buttons: [] }];
export const renamePage = (pages, pageId, name) => pages.map((p) => (p.id === pageId ? { ...p, name } : p));
export const deletePage = (pages, pageId) => (pages.length <= 1 ? pages : pages.filter((p) => p.id !== pageId));

export function draftErrors(b) {
  const errs = [];
  const label = typeof b.label === "string" ? b.label.trim() : "";
  if (!label || b.label.length > MAX_LABEL) errs.push(`Name must be 1 to ${MAX_LABEL} characters`);
  if (b.protected === true) return errs;
  const steps = b.steps || [];
  if (!steps.length) errs.push("Add at least one step");
  if (steps.length > MAX_STEPS) errs.push(`At most ${MAX_STEPS} steps`);
  let waited = 0;
  steps.forEach((s, i) => {
    const n = i + 1, kinds = KINDS.filter((k) => k in s);
    if (kinds.length !== 1 || Object.keys(s).some((k) => k !== kinds[0] && !(kinds[0] === "key" && k === "mods"))) { errs.push(`Step ${n} is not supported`); return; }
    const v = s[kinds[0]];
    if (kinds[0] === "key" && (!KEY_NAMES.includes(v) || !(s.mods || []).every((m) => MODS.includes(m)))) errs.push(`Step ${n}: pick a key`);
    else if (kinds[0] === "text" && (typeof v !== "string" || !v || v.length > MAX_TEXT)) errs.push(`Step ${n}: text must be 1 to ${MAX_TEXT} characters`);
    else if (kinds[0] === "media" && !MEDIA_ACTIONS.includes(v)) errs.push(`Step ${n}: pick a media action`);
    else if (kinds[0] === "wait") {
      if (typeof v !== "number" || !(v >= 0 && v <= MAX_WAIT)) errs.push(`Step ${n}: wait must be 0 to ${MAX_WAIT} ms`);
      else waited += v;
    } else if (kinds[0] === "url" && !(typeof v === "string" && /^https?:\/\/[^\s/]/i.test(v))) errs.push(`Step ${n}: link must start with http:// or https://`);
    else if (kinds[0] === "app" && !(typeof v === "string" && /^[0-9a-f]{12}$/.test(v))) errs.push(`Step ${n}: pick an app`);
    else if (kinds[0] === "page" && !(typeof v === "string" && v)) errs.push(`Step ${n}: pick a page`);
    else if (kinds[0] === "obs" && !/^(record|stream|scene:.+)$/.test(v)) errs.push(`Step ${n}: pick a scene`);
  });
  if (waited > MAX_WAIT_TOTAL) errs.push(`Total wait must be at most ${MAX_WAIT_TOTAL} ms`);
  return errs;
}

// Whitelist copy: nothing but known fields and exactly one phone-authorable kind per step can leave the phone.
function cleanStep(s) {
  const k = KINDS.find((x) => x in s);
  if (!k) return null;
  return k === "key" ? { key: s.key, mods: Array.isArray(s.mods) ? [...s.mods] : [] } : { [k]: s[k] };
}
function cleanButton(b) {
  const out = {};
  if (b.id) out.id = b.id;
  Object.assign(out, { label: b.label, icon: b.icon, color: b.color });
  if (b.img) out.img = b.img;
  if (b.protected !== true) out.steps = (b.steps || []).map(cleanStep).filter(Boolean); // protected: the server keeps its stored steps by id
  return out;
}
export function buildSavePayload(pages, rev) {
  return { t: "macro_save", pages: pages.map((p) => ({ ...(p.id ? { id: p.id } : {}), name: p.name, buttons: p.buttons.map(cleanButton) })), rev };
}

export function canSave(pages) {
  const count = pages.reduce((n, p) => n + p.buttons.length, 0);
  if (count > MAX_BUTTONS || pages.length > MAX_PAGES || serializedSize(buildSavePayload(pages, "")) > SAVE_LIMIT)
    return { ok: false, reason: "Too many or too large buttons" };
  return { ok: true };
}

// ---- Run screen ----
export function moveTo(pages, pageId, buttonId, targetId) {
  return mapPage(pages, pageId, (bs) => {
    const from = bs.findIndex((b) => b.id === buttonId), to = bs.findIndex((b) => b.id === targetId);
    if (from < 0 || to < 0 || from === to) return bs;
    const out = [...bs];
    out.splice(to, 0, ...out.splice(from, 1));
    return out;
  });
}

// "on", "live" or "" for a key, from what the PC reported. No report, no state.
export function keyState(b, live) {
  const s = b.steps && b.steps.length === 1 ? b.steps[0] : {};
  if (s.media === "mute") return live.muted ? "live" : "";
  if (s.media === "play_pause") return live.playing ? "on" : "";
  if (s.obs && live.obs) {
    if (s.obs.startsWith("scene:")) return live.obs.scene === s.obs.slice(6) ? "on" : "";
    return live.obs[s.obs] ? "live" : "";
  }
  return (live.running || []).includes(b.id) ? "on" : "";
}

// The line under a key's name: what the PC is doing with it, or what a tap will do.
export function stateText(b, live) {
  const s = b.steps && b.steps.length === 1 ? b.steps[0] : {};
  if (keyState(b, live)) {
    if (s.media) return s.media === "mute" ? "Muted" : "Playing";
    if (s.obs) return { record: "Recording", stream: "Live" }[s.obs] || "Current";
    return "Open";
  }
  return needsConfirm(b) ? "Asks first" : s.page ? "Folder" : "";
}
