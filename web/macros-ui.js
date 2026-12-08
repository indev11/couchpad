import { iconSvg, useSvg } from "./icons.js";
import { MAX_BUTTONS, MAX_PAGES, MAX_LABEL, addPage, applyMacros, buttonCaption, buildSavePayload, canSave, deleteButton, deletePage, draftErrors, moveButton, needsConfirm, newButton, pageButtons, putButton, renamePage } from "./macros.js";
import { el, openDialog, openEditor } from "./macros-edit.js";

const SLOW_MS = 400; // quieter: only runs slower than this get a "Done" toast
const TOAST_MS = 2500;

export function errorText(error) {
  const m = /^exit (\d+)$/.exec(error || "");
  if (m) return `Command failed (exit ${m[1]})`;
  return { timeout: "Timed out", "cannot start": "Could not start", app_not_found: "App not found", "invalid url": "Bad link" }[error] || "Failed";
}

const LONG_PRESS_MS = 500, MOVE_PX = 8;
const SAVE_ERRORS = { stale: "Macros changed on the PC; your edit was not saved", invalid: "Could not save", readonly: "Macros file needs fixing on the PC", write_failed: "Could not write macros.json on the PC", error: "Something went wrong on the PC" };

export function initMacros({ send, root }) {
  const toastEl = document.getElementById("toast");
  const sheet = document.getElementById("confirm");
  const sheetTitle = sheet.querySelector("h2");
  let connected = false, pages = [], pageId = null, rev = 0, readonly = false, warning = null;
  const editorHost = document.getElementById("editor"), dialogHost = document.getElementById("dialog");
  let editor = null, dialog = null, inflight = null; // inflight: {ui, selectLast} while a macro_save awaits its reply
  let apps = [], appsLoaded = false, appsAsked = false, busyId = null, startedAt = 0, lastId = null, pending = null, toastTimer = 0;

  function toast(text) {
    toastEl.textContent = text;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.hidden = true; }, TOAST_MS);
  }

  function render() {
    // A dropped link keeps the last grid on screen, dimmed; taps do nothing until it is back.
    root.classList.toggle("offline", !connected);
    if (!connected && !pages.length) { root.replaceChildren(el("p", "macros-empty", "Not connected")); return; }
    const kids = [];
    if (readonly) kids.push(el("div", "macros-banner", warning || "Macros are read-only"));
    if (!readonly || pages.length > 1) {
      const chips = el("div", "chips");
      for (const p of pages) {
        const c = el("button", "chip", p.name);
        c.dataset.page = p.id;
        c.setAttribute("aria-pressed", String(p.id === pageId));
        chips.append(c);
      }
      if (connected && !readonly && pages.length < MAX_PAGES) {
        const add = el("button", "chip chip-add");
      add.append(useSvg("i-plus"));
        add.dataset.addpage = "1";
        add.setAttribute("aria-label", "Add page");
        chips.append(add);
      }
      kids.push(chips);
    }
    const grid = el("div", "macro-grid");
    for (const b of pageButtons(pages, pageId)) {
      const btn = el("button", "macro");
      btn.dataset.id = b.id;
      btn.dataset.color = b.color || "accent";
      btn.append(iconSvg(b.icon), el("span", "macro-cap", buttonCaption(b)), el("span", "macro-label", b.label));
      if (needsConfirm(b)) { btn.append(iconSvg("lock", "macro-lock")); btn.setAttribute("aria-label", `${b.label} (asks to confirm)`); }
      if (b.id === busyId) { btn.classList.add("busy"); btn.setAttribute("aria-busy", "true"); }
      grid.append(btn);
    }
    if (connected && !readonly && pageId && totalButtons() < MAX_BUTTONS) {
      const add = el("button", "macro macro-add");
      add.append(useSvg("i-plus"));
      add.dataset.add = "1";
      add.setAttribute("aria-label", "Add button");
      grid.append(add);
    }
    kids.push(grid);
    if (connected && !readonly) kids.push(el("p", "hint macros-hint", "Hold a button to change it"));
    root.replaceChildren(...kids);
  }

  const totalButtons = () => pages.reduce((n, p) => n + p.buttons.length, 0);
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

  const pageName = (id) => (pages.find((p) => p.id === id) || {}).name || "";
  function requestApps() { if (!appsAsked && connected) appsAsked = send({ t: "apps" }) !== false; }

  // One macro_save for the whole edited grid. `ui` shows errors/"Saving…"; the sheets close when the `macros` reply arrives.
  function submit(next, ui, selectLast = false) {
    const fail = (t) => { ui.setError(t); ui.setSaving(false); };
    ui.setError("");
    const ok = canSave(next);
    if (!ok.ok) return fail(ok.reason);
    if (!connected || send(buildSavePayload(next, rev)) === false) return fail("Not connected");
    inflight = { ui, selectLast };
    ui.setSaving(true);
  }

  function closeEditor() { if (editor) editor.close(); editor = null; }
  function closeDialog() { if (dialog) dialog.close(); dialog = null; }
  const dialogUi = { setError: (t) => dialog && dialog.setError(t), setSaving: (on) => dialog && dialog.setSaving(on) };

  function editButton(b, isNew) {
    const pid = pageId, list = pageButtons(pages, pid), i = list.findIndex((x) => x.id === b.id);
    closeDialog();
    if (!b.protected) requestApps();
    editor = openEditor(editorHost, {
      button: b, isNew, apps, appsLoaded, needApps: requestApps, canMoveEarlier: i > 0, canMoveLater: i >= 0 && i < list.length - 1,
      onCancel: closeEditor,
      onSave(draft) {
        const d = { ...draft, label: (draft.label || "").trim() };
        const errs = draftErrors(d);
        if (errs.length) return editor.setError(errs[0]);
        submit(putButton(pages, pid, d), editor);
      },
      onMove(delta, draft) { // saves the open draft together with the move, so no edit is lost
        const d = { ...draft, label: (draft.label || "").trim() };
        const errs = draftErrors(d);
        if (errs.length) return editor.setError(errs[0]);
        submit(moveButton(putButton(pages, pid, d), pid, b.id, delta), editor);
      },
      onDelete() {
        dialog = openDialog(dialogHost, {
          title: `Delete ${b.label}?`,
          actions: [
            { label: "Cancel", onClick: closeDialog },
            { label: "Delete", kind: "danger", onClick: () => submit(deleteButton(pages, pid, b.id), dialogUi) },
          ],
        });
      },
    });
  }

  function askPageName(title, value, onOk) {
    dialog = openDialog(dialogHost, {
      title, input: { value, max: MAX_LABEL, label: "Page name" },
      actions: [
        { label: "Cancel", onClick: closeDialog },
        { label: "Save", kind: "primary", onClick: (v) => { const name = v.trim(); if (!name) return dialog.setError("Name is required"); onOk(name); } },
      ],
    });
  }
  function pageMenu(id) {
    const last = pages.length <= 1;
    dialog = openDialog(dialogHost, {
      title: pageName(id), hint: last ? "The only page cannot be deleted" : "",
      actions: [
        { label: "Rename", onClick: () => askPageName("Rename page", pageName(id), (name) => submit(renamePage(pages, id, name), dialogUi)) },
        { label: "Delete page", kind: "danger", disabled: last, onClick: () => {
          const n = (pages.find((p) => p.id === id) || { buttons: [] }).buttons.length;
          dialog = openDialog(dialogHost, {
            title: `Delete page ${pageName(id)}?`, hint: n ? `Its ${n} button${n === 1 ? "" : "s"} will be deleted too.` : "",
            actions: [
              { label: "Cancel", onClick: closeDialog },
              { label: "Delete", kind: "danger", onClick: () => submit(deletePage(pages, id), dialogUi) },
            ],
          });
        } },
        { label: "Cancel", onClick: closeDialog },
      ],
    });
  }

  // Long-press (pointer events) opens editing; the release that follows must not also run the button.
  let press = null, swallowClick = false;
  root.addEventListener("pointerdown", (e) => {
    swallowClick = false;
    const t = readonly || !connected ? null : e.target.closest(".macro[data-id], .chip[data-page]");
    if (!t) return;
    press = { x: e.clientX, y: e.clientY, timer: setTimeout(() => {
      press = null;
      swallowClick = true;
      if (t.dataset.id) { const b = findButton(t.dataset.id); if (b) editButton(b, false); }
      else pageMenu(t.dataset.page);
    }, LONG_PRESS_MS) };
  });
  const cancelPress = () => { if (press) { clearTimeout(press.timer); press = null; } };
  root.addEventListener("pointermove", (e) => { if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > MOVE_PX) cancelPress(); });
  root.addEventListener("pointerup", cancelPress);
  root.addEventListener("pointercancel", cancelPress);
  root.addEventListener("contextmenu", (e) => e.preventDefault());

  root.addEventListener("click", (e) => {
    if (swallowClick) { swallowClick = false; return; }
    const chip = e.target.closest(".chip");
    if (chip) {
      if (chip.dataset.addpage) { if (connected) askPageName("New page", "", (name) => submit(addPage(pages, name), dialogUi, true)); }
      else { pageId = chip.dataset.page; render(); }
      return;
    }
    const btn = e.target.closest(".macro");
    if (!btn || !connected) return;
    if (btn.dataset.add) { editButton(newButton(), true); return; }
    if (busyId) return;
    const b = findButton(btn.dataset.id);
    if (!b) return;
    if (needsConfirm(b)) { lastId = b.id; openSheet(b); } else run(b.id, false);
  });
  sheet.addEventListener("click", (e) => {
    if (e.target.closest("[data-act=run]")) { const id = pending; closeSheet(); if (id) run(id, true); }
    else if (e.target === sheet || e.target.closest("[data-act=cancel]")) closeSheet();
  });
  // A backdrop tap closes dialogs only: on the editor it would silently drop the draft (ESC and Cancel stay).
  dialogHost.addEventListener("click", (e) => { if (e.target === dialogHost) closeDialog(); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (dialog) closeDialog(); else if (editor && !inflight) closeEditor(); else if (!sheet.hidden) closeSheet();
  });

  function applyReply(m) {
    ({ connected, pages, pageId, rev, readonly, warning, busyId } = applyMacros({ pageId }, m));
    if (pending && !findButton(pending)) closeSheet();
    render();
  }

  return {
    onShow() { send({ t: "macros" }); },
    reset() { // the editor stays open on a dropped socket so the draft survives; only its Saving state ends
      connected = false; busyId = null; appsAsked = false; appsLoaded = false; closeSheet();
      if (inflight) { inflight.ui.setError("Connection lost; tap Save to retry"); inflight.ui.setSaving(false); inflight = null; }
      render();
    },
    handle(m) {
      if (m.t === "macros") {
        const done = inflight;
        inflight = null;
        applyReply(m);
        if (done) {
          closeEditor();
          closeDialog();
          if (done.selectLast && pages.length) { pageId = pages[pages.length - 1].id; render(); }
        }
      } else if (m.t === "apps") {
        apps = m.list || [];
        appsLoaded = true;
        if (editor) editor.setApps(apps);
      } else if (m.t === "macro_done") {
        const slow = Date.now() - startedAt > SLOW_MS;
        busyId = null;
        render();
        if (!m.ok) toast((m.step > 0 ? `Step ${m.step + 1}: ` : "") + errorText(m.error));
        else if (slow) toast("Done");
      } else if (m.t === "macro_err" && inflight && Object.hasOwn(SAVE_ERRORS, m.reason)) {
        const { ui } = inflight;
        inflight = null;
        if (m.reason === "stale") { // draft is dropped; the reload below shows the fresh grid
          if (m.current) applyReply(m.current);
          closeEditor(); closeDialog(); toast(SAVE_ERRORS.stale);
          return;
        }
        if (m.current) applyReply(m.current); // same path as a `macros` reply
        else if (m.reason === "readonly") { readonly = true; render(); send({ t: "macros" }); }
        ui.setError(SAVE_ERRORS[m.reason]);
        ui.setSaving(false);
      } else if (m.t === "macro_err") {
        busyId = null;
        if (m.reason === "confirm_required") { const b = findButton(lastId); if (b) openSheet(b); }
        else if (m.reason === "busy") toast("Another macro is running");
        else if (m.reason === "not_found") { toast("Button no longer exists"); send({ t: "macros" }); }
        else toast({ stale: "Macros changed, reloaded", readonly: "Macros are read-only", error: "Something went wrong on the PC" }[m.reason] || "Could not run");
        render();
      }
    },
    get apps() { return apps; },
    get rev() { return rev; },
  };
}
