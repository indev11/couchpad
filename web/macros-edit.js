// Edit sheets for the Macros tab: the button editor and a small dialog. DOM only; state lives in macros-ui.js.
import { ICONS, iconSvg, useSvg } from "./icons.js";
import { COLORS, KEY_NAMES, MEDIA_ACTIONS, MODS, MAX_LABEL, MAX_TEXT, MAX_WAIT, addStep, moveStep, removeStep } from "./macros.js";

export const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const btn = (text, cls, onClick, label) => {
  const b = el("button", cls, text);
  b.type = "button";
  if (label) b.setAttribute("aria-label", label);
  b.addEventListener("click", onClick);
  return b;
};
const MEDIA_LABELS = { play_pause: "Play / Pause", next: "Next track", prev: "Previous track", stop: "Stop", vol_up: "Volume up", vol_down: "Volume down", mute: "Mute", seek_fwd: "Seek forward", seek_back: "Seek back", fullscreen: "Fullscreen" };
const KIND_NAMES = { key: "Keys", text: "Text", media: "Media", wait: "Wait", url: "Link", app: "App", page: "Folder", obs: "OBS" };
const kindOf = (s) => Object.keys(KIND_NAMES).find((k) => k in s);
const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function select(options, value, onChange, label) {
  const s = el("select");
  s.setAttribute("aria-label", label);
  for (const [v, text] of options) { const o = el("option", "", text); o.value = v; s.append(o); }
  s.value = value;
  s.addEventListener("change", () => onChange(s.value));
  return s;
}

function fillApps(s, apps, loaded, current) {
  const opts = loaded ? apps.map((a) => [a.id, a.name]) : [];
  if (!loaded) opts.push(["", "Loading apps…"]);
  else if (!current) opts.unshift(["", "Choose an app"]);
  else if (!apps.some((a) => a.id === current)) opts.unshift([current, "Unknown app"]);
  s.replaceChildren(...opts.map(([v, text]) => { const o = el("option", "", text); o.value = v; return o; }));
  s.value = current;
}

const restoreFocus = (n) => { if (n && n.isConnected) n.focus(); };

// Small bottom dialog: title, optional input and hint, action buttons. Returns {setError, setSaving, close}.
export function openDialog(host, { title, hint, input, actions, anchor }) {
  const opener = document.activeElement;
  const sheet = el("div", "sheet");
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.append(el("h2", "", title));
  let field = null;
  if (input) {
    field = el("input");
    field.type = "text";
    field.maxLength = input.max;
    field.value = input.value || "";
    field.setAttribute("aria-label", input.label);
    sheet.append(field);
  }
  if (hint) sheet.append(el("p", "sheet-hint", hint));
  const err = el("p", "sheet-err");
  err.setAttribute("role", "alert");
  const row = el("div", "sheet-actions");
  const buttons = actions.map((a) => {
    const b = btn(a.label, a.kind || "", () => a.onClick(field ? field.value : ""));
    b.disabled = !!a.disabled;
    return b;
  });
  row.append(...buttons);
  sheet.append(err, row);
  host.replaceChildren(sheet);
  host.hidden = false;
  if (anchor) { // a menu by the held key, the key itself lifted above the dimmed screen
    sheet.classList.add("menu");
    const r = anchor.getBoundingClientRect(), lifted = anchor.cloneNode(true);
    lifted.classList.add("lifted");
    lifted.setAttribute("aria-hidden", "true");
    const css = getComputedStyle(anchor); // the copy leaves the tab, and the tab's layout rules with it
    for (const p of ["display", "flexDirection", "alignItems", "justifyContent", "gap", "padding", "textAlign", "font", "borderRadius"]) lifted.style[p] = css[p];
    Object.assign(lifted.style, { left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px` });
    host.append(lifted);
    const h = sheet.offsetHeight;
    sheet.style.left = `${Math.max(8, Math.min(r.left, innerWidth - sheet.offsetWidth - 8))}px`;
    sheet.style.top = `${r.top - h - 10 > 8 ? r.top - h - 10 : Math.min(r.bottom + 10, innerHeight - h - 8)}px`;
    host.onclick = (e) => { if (e.target === host) { host.onclick = null; host.hidden = true; host.replaceChildren(); } };
  } else host.onclick = null;
  (field || buttons.find((b) => !b.disabled) || sheet).focus();
  return {
    setError(t) { err.textContent = t || ""; },
    setSaving(on) { buttons.forEach((b, i) => { b.disabled = on || !!actions[i].disabled; }); },
    close() { host.hidden = true; host.replaceChildren(); restoreFocus(opener); },
  };
}

// Full button editor. Edits `draft` in place of the parent's state: callbacks receive the draft.
export function openEditor(host, { button, isNew, apps, appsLoaded, onSave, onCancel, onMove, onDelete, canMoveEarlier, canMoveLater, needApps, pages = [], scenes = [] }) {
  const opener = document.activeElement;
  let draft = { ...button, steps: button.steps ? button.steps.map((s) => ({ ...s, ...(s.mods ? { mods: [...s.mods] } : {}) })) : [] };
  let curApps = apps, loaded = appsLoaded, saving = false;
  const locked = draft.protected === true;
  const sheet = el("div", "sheet tall");
  sheet.tabIndex = -1;
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.setAttribute("aria-label", isNew ? "New button" : "Edit button");
  const body = el("div", "sheet-body");
  const err = el("p", "sheet-err");
  err.setAttribute("role", "alert");
  const save = btn("Save", "primary", () => onSave(draft));
  const cancel = btn("Cancel", "", onCancel);
  const actions = el("div", "sheet-actions");
  actions.append(cancel, save);
  sheet.append(el("h2", "", isNew ? "New button" : "Edit button"), body, err, actions);

  const field = (title, ...kids) => { const s = el("section", "field"); s.append(el("h3", "", title), ...kids); return s; };
  // Picks update aria-pressed in place: a full render() would drop keyboard focus.
  const pressOnly = (group, on) => group.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === on)));

  function stepEditor(s, i) {
    const k = kindOf(s);
    const card = el("div", "step");
    const head = el("div", "step-head");
    head.append(el("span", "step-kind", KIND_NAMES[k]));
    const n = draft.steps.length;
    const up = btn("", "mini", () => { draft = moveStep(draft, i, -1); render(); }, `Move step ${i + 1} up`);
    const down = btn("", "mini", () => { draft = moveStep(draft, i, 1); render(); }, `Move step ${i + 1} down`);
    const del = btn("", "mini", () => { draft = removeStep(draft, i); render(); }, `Delete step ${i + 1}`);
    up.append(useSvg("i-up"));
    down.append(useSvg("i-down"));
    del.append(useSvg("i-close"));
    up.disabled = i === 0;
    down.disabled = i === n - 1;
    head.append(up, down, del);
    card.append(head);
    if (k === "key") {
      const mods = el("div", "chips wrap");
      for (const m of MODS) {
        const c = btn(capital(m), "chip", () => {
          const set = new Set(s.mods || []);
          set.has(m) ? set.delete(m) : set.add(m);
          s.mods = MODS.filter((x) => set.has(x));
          c.setAttribute("aria-pressed", String(set.has(m)));
        });
        c.setAttribute("aria-pressed", String((s.mods || []).includes(m)));
        mods.append(c);
      }
      card.append(mods, select(KEY_NAMES.map((x) => [x, capital(x)]), s.key, (v) => { s.key = v; }, "Key"));
    } else if (k === "text" || k === "url") {
      const inp = el("input");
      inp.type = k === "url" ? "url" : "text";
      if (k === "text") inp.maxLength = MAX_TEXT;
      inp.value = s[k];
      inp.placeholder = k === "url" ? "https://example.com" : "Text to type";
      inp.setAttribute("aria-label", KIND_NAMES[k]);
      inp.addEventListener("input", () => { s[k] = inp.value; });
      card.append(inp);
    } else if (k === "media") {
      card.append(select(MEDIA_ACTIONS.map((a) => [a, MEDIA_LABELS[a]]), s.media, (v) => { s.media = v; }, "Media action"));
    } else if (k === "wait") {
      const out = el("output", "", `${s.wait} ms`);
      const r = el("input");
      r.type = "range";
      Object.assign(r, { min: 0, max: MAX_WAIT, step: 50 });
      r.value = s.wait;
      r.setAttribute("aria-label", "Wait in milliseconds");
      r.addEventListener("input", () => { s.wait = Number(r.value); out.textContent = `${s.wait} ms`; });
      card.append(out, r);
    } else if (k === "page") {
      card.append(select([["", "Choose a page"], ...pages.map((p) => [p.id, p.name])], s.page, (v) => { s.page = v; }, "Page"));
    } else if (k === "obs") {
      const options = [["record", "Start or stop recording"], ["stream", "Start or stop stream"], ...scenes.map((n) => [`scene:${n}`, `Scene: ${n}`])];
      if (!options.some(([v]) => v === s.obs)) options.push([s.obs, s.obs.replace("scene:", "Scene: ")]);
      card.append(select(options, s.obs, (v) => { s.obs = v; }, "OBS action"));
    } else {
      const sel = el("select", "step-app");
      sel.setAttribute("aria-label", "App");
      fillApps(sel, curApps, loaded, s.app);
      sel.addEventListener("change", () => { s.app = sel.value; });
      sel.dataset.step = String(i);
      card.append(sel);
    }
    return card;
  }

  function render() {
    const top = body.scrollTop;
    const label = el("input");
    label.type = "text";
    label.maxLength = MAX_LABEL;
    label.value = draft.label || "";
    label.setAttribute("aria-label", "Name");
    label.addEventListener("input", () => { draft.label = label.value; });

    const icons = el("div", "icon-grid");
    for (const name of Object.keys(ICONS).filter((x) => x !== "fallback")) {
      const b = btn("", "icon-pick", () => { draft.icon = name; pressOnly(icons, b); }, name);
      b.append(iconSvg(name));
      b.setAttribute("aria-pressed", String(draft.icon === name));
      icons.append(b);
    }
    const swatches = el("div", "swatches");
    for (const c of COLORS) {
      const b = btn("", "swatch", () => { draft.color = c; pressOnly(swatches, b); }, c);
      b.dataset.color = c;
      b.setAttribute("aria-pressed", String((draft.color || "accent") === c));
      swatches.append(b);
    }
    const kids = [field("Name", label), field("Icon", icons), field("Colour", swatches)];
    if (locked) {
      kids.push(field("Steps", el("p", "sheet-hint", "Command (edit in macros.json on the PC)")));
    } else {
      const list = el("div", "steps");
      draft.steps.forEach((s, i) => list.append(stepEditor(s, i)));
      const add = el("div", "chips wrap");
      for (const [k, name] of Object.entries(KIND_NAMES)) add.append(btn(`+ ${name}`, "chip", () => { draft = addStep(draft, k); if (k === "app") needApps(); render(); }));
      kids.push(field("Steps", list, add));
    }
    if (!isNew) {
      const row = el("div", "sheet-actions");
      const earlier = btn("Move earlier", "", () => onMove(-1, draft)), later = btn("Move later", "", () => onMove(1, draft));
      earlier.disabled = !canMoveEarlier;
      later.disabled = !canMoveLater;
      row.append(earlier, later);
      kids.push(field("Position", row), btn("Delete button", "danger", onDelete));
    }
    body.replaceChildren(...kids);
    body.scrollTop = top;
  }

  render();
  host.replaceChildren(sheet);
  host.hidden = false;
  sheet.focus({ preventScroll: true });
  if (!locked && draft.steps.some((s) => "app" in s)) needApps();
  return {
    setError(t) { err.textContent = t || ""; },
    setSaving(on) {
      saving = on;
      save.disabled = on;
      save.textContent = on ? "Saving…" : "Save";
    },
    setApps(list) {
      curApps = list;
      loaded = true;
      body.querySelectorAll(".step-app").forEach((s) => fillApps(s, curApps, loaded, draft.steps[Number(s.dataset.step)].app));
    },
    get saving() { return saving; },
    close() { host.hidden = true; host.replaceChildren(); restoreFocus(opener); },
  };
}
