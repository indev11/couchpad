import { iconSvg } from "./icons.js";
import { needsConfirm, pageButtons } from "./macros.js";

const SLOW_MS = 400; // quieter: only runs slower than this get a "Done" toast
const TOAST_MS = 2500;

export function errorText(error) {
  const m = /^exit (\d+)$/.exec(error || "");
  if (m) return `Command failed (exit ${m[1]})`;
  return { timeout: "Timed out", "cannot start": "Could not start", app_not_found: "App not found", "invalid url": "Bad link" }[error] || "Failed";
}

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

export function initMacros({ send, root }) {
  const toastEl = document.getElementById("toast");
  const sheet = document.getElementById("confirm");
  const sheetTitle = sheet.querySelector("h2");
  let connected = false, pages = [], pageId = null, rev = 0, readonly = false, warning = null;
  let apps = [], busyId = null, startedAt = 0, lastId = null, pending = null, toastTimer = 0;

  function toast(text) {
    toastEl.textContent = text;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.hidden = true; }, TOAST_MS);
  }

  function render() {
    if (!connected) { root.replaceChildren(el("p", "macros-empty", "Not connected")); return; }
    const kids = [];
    if (readonly) kids.push(el("div", "macros-banner", warning || "Macros are read-only"));
    if (pages.length > 1) {
      const chips = el("div", "chips");
      for (const p of pages) {
        const c = el("button", "chip", p.name);
        c.dataset.page = p.id;
        c.setAttribute("aria-pressed", String(p.id === pageId));
        chips.append(c);
      }
      kids.push(chips);
    }
    const grid = el("div", "macro-grid");
    for (const b of pageButtons(pages, pageId)) {
      const btn = el("button", "macro");
      btn.dataset.id = b.id;
      btn.dataset.color = b.color || "accent";
      btn.append(iconSvg(b.icon), el("span", "macro-label", b.label));
      if (needsConfirm(b)) btn.append(iconSvg("lock", "macro-lock"));
      if (b.id === busyId) { btn.classList.add("busy"); btn.setAttribute("aria-busy", "true"); }
      grid.append(btn);
    }
    kids.push(grid);
    root.replaceChildren(...kids);
  }

  const findButton = (id) => pages.flatMap((p) => p.buttons).find((b) => b.id === id);

  function run(id, confirm) {
    if (!connected || busyId) return;
    busyId = lastId = id;
    startedAt = Date.now();
    send({ t: "macro_run", id, confirm });
    render();
  }

  function closeSheet() { sheet.hidden = true; pending = null; }
  function openSheet(b) {
    pending = b.id;
    sheetTitle.textContent = `Run ${b.label}?`;
    sheet.hidden = false;
  }

  root.addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (chip) { pageId = chip.dataset.page; render(); return; }
    const btn = e.target.closest(".macro");
    if (!btn || !connected || busyId) return;
    const b = findButton(btn.dataset.id);
    if (!b) return;
    if (needsConfirm(b)) { lastId = b.id; openSheet(b); } else run(b.id, false);
  });
  sheet.addEventListener("click", (e) => {
    if (e.target.closest("[data-act=run]")) { const id = pending; closeSheet(); if (id) run(id, true); }
    else if (e.target === sheet || e.target.closest("[data-act=cancel]")) closeSheet();
  });

  return {
    onShow() { send({ t: "macros" }); },
    reset() { connected = false; busyId = null; closeSheet(); render(); },
    handle(m) {
      if (m.t === "macros") {
        connected = true;
        pages = m.pages || [];
        rev = m.rev;
        readonly = !!m.readonly;
        warning = m.warning || null;
        if (!pages.some((p) => p.id === pageId)) pageId = pages[0] ? pages[0].id : null;
        render();
      } else if (m.t === "apps") {
        apps = m.list || [];
      } else if (m.t === "macro_done") {
        const slow = Date.now() - startedAt > SLOW_MS;
        busyId = null;
        render();
        if (!m.ok) toast((m.step > 0 ? `Step ${m.step + 1}: ` : "") + errorText(m.error));
        else if (slow) toast("Done");
      } else if (m.t === "macro_err") {
        busyId = null;
        if (m.reason === "confirm_required") { const b = findButton(lastId); if (b) openSheet(b); }
        else if (m.reason === "busy") toast("Another macro is running");
        else if (m.reason === "not_found") { toast("Button no longer exists"); send({ t: "macros" }); }
        else toast({ stale: "Macros changed, reloaded", readonly: "Macros are read-only" }[m.reason] || "Could not run");
        render();
      }
    },
    get apps() { return apps; },
    get rev() { return rev; },
  };
}
