import { iconSvg, useSvg } from "./icons.js";
import { MAX_BUTTONS, MAX_PAGES, MAX_LABEL, addPage, applyMacros, buttonCaption, buildSavePayload, canSave, deleteButton, deletePage, draftErrors, keyState, moveButton, moveTo, needsConfirm, newButton, pageButtons, putButton, renamePage, stateText } from "./macros.js";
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

export function initMacros({ send, root, panel, onSide }) { // panel: the OBS controls, shown as one more page
  const toastEl = document.getElementById("toast");
  const sheet = document.getElementById("confirm");
  const sheetTitle = sheet.querySelector("h2");
  let connected = false, pages = [], pageId = null, rev = 0, readonly = false, warning = null;
  const editorHost = document.getElementById("editor"), dialogHost = document.getElementById("dialog");
  let editor = null, dialog = null, inflight = null; // inflight: {ui, selectLast} while a macro_save awaits its reply
  let apps = [], appsLoaded = false, appsAsked = false, busyId = null, startedAt = 0, lastId = null, pending = null, toastTimer = 0;
  let editing = false, live = {}, picker = null; // picker: the open "add a key" list
  let hasObs = false, obs = false; // the PC offers OBS; its page is on screen

  function toast(text) {
    toastEl.textContent = text;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.hidden = true; }, TOAST_MS);
  }

  function render() {
    // A dropped link keeps the last grid on screen, dimmed; taps do nothing until it is back.
    root.classList.toggle("offline", !connected);
    panel.hidden = !obs;
    if (!connected && !pages.length) { root.replaceChildren(el("p", "macros-empty", "Not connected"), panel); return; }
    const kids = [];
    if (readonly && !obs) kids.push(el("div", "macros-banner", warning || "Macros are read-only"));
    if (!obs) kids.push(keys());
    if (hasObs || !readonly || pages.length > 1) kids.push(switcher());
    root.replaceChildren(...kids, panel); // the panel stays in the page: its controls are wired once
  }

  function switcher() {
    const chips = el("div", "chips");
    const chip = (cls, text, on, key, value = "1") => {
      const c = el("button", cls, text);
      c.dataset[key] = value;
      c.setAttribute("aria-pressed", String(on));
      chips.append(c);
      return c;
    };
    for (const p of pages) chip("chip", p.name, !obs && p.id === pageId, "page", p.id);
    if (hasObs) chip("chip", "OBS", obs, "obs");
    if (connected && !readonly && !obs) {
      if (editing && pages.length < MAX_PAGES) {
        const add = chip("chip chip-add", "", false, "addpage");
        add.append(useSvg("i-plus"));
        add.setAttribute("aria-label", "Add page");
      }
      const edit = chip("chip chip-edit", editing ? "Done" : "", editing, "edit");
      if (!editing) { edit.append(useSvg("i-pencil")); edit.setAttribute("aria-label", "Edit keys"); }
    }
    return chips;
  }

  function paint(btn, b) { // the state line changes every poll; the key itself does not
    const state = keyState(b, live), text = stateText(b, live);
    btn.dataset.state = state;
    btn.querySelector(".macro-state").textContent = text;
    btn.setAttribute("aria-label", text ? `${b.label}, ${text.toLowerCase()}` : b.label);
  }

  function keys() {
    const grid = el("div", "macro-grid");
    grid.classList.toggle("editing", editing);
    for (const b of pageButtons(pages, pageId)) {
      const btn = el("button", "macro"), text = el("span", "macro-text");
      btn.dataset.id = b.id;
      btn.dataset.color = b.color || "accent";
      text.append(el("span", "macro-label", b.label), el("span", "macro-state"));
      btn.append(iconSvg(b.icon), text);
      btn.title = buttonCaption(b);
      paint(btn, b);
      if (b.id === busyId) { btn.classList.add("busy"); btn.setAttribute("aria-busy", "true"); }
      grid.append(btn);
    }
    if (connected && !readonly && pageId && totalButtons() < MAX_BUTTONS && (editing || !pageButtons(pages, pageId).length)) {
      const add = el("button", "macro macro-add");
      add.append(useSvg("i-plus"));
      add.dataset.add = "1";
      add.setAttribute("aria-label", "Add button");
      grid.append(add);
    }
    return grid;
  }

  function showObs(on) { obs = on; editing = false; render(); onSide(); }
  function showPage(id) { pageId = id; if (obs) return showObs(false); render(); }
  function turn(step) {
    const i = pages.findIndex((p) => p.id === pageId), next = pages[i + step];
    if (next) showPage(next.id);
  }

  // Add a key in two taps: "+", then the app.
  function addKey() {
    requestApps();
    const sheetEl = el("div", "sheet tall");
    sheetEl.setAttribute("role", "dialog");
    sheetEl.setAttribute("aria-modal", "true");
    const list = el("div", "sheet-body app-list");
    const close = () => { picker = null; dialogHost.hidden = true; dialogHost.replaceChildren(); };
    const row = (text, onClick) => { const b = el("button", "", text); b.type = "button"; b.addEventListener("click", onClick); return b; };
    const fill = () => list.replaceChildren(
      row("Custom key", () => { close(); editButton(newButton(), true); }),
      ...(pages.length < MAX_PAGES ? [row("Folder", () => { close(); askFolder(); })] : []),
      ...(appsLoaded ? apps.map((a) => row(a.name, () => {
        close();
        submit(putButton(pages, pageId, { label: a.name.slice(0, MAX_LABEL), icon: "app", color: "accent", steps: [{ app: a.id }] }), dialogUi);
      })) : [el("p", "sheet-hint", "Loading apps…")]));
    fill();
    sheetEl.append(el("h2", "", "Add a key"), list, row("Cancel", close));
    dialogHost.replaceChildren(sheetEl);
    dialogHost.hidden = false;
    picker = { fill, close };
  }
  function askFolder() {
    const from = pageId;
    askPageName("New folder", "", (name) => {
      const id = `p-${Math.random().toString(36).slice(2, 10)}`;
      const key = { label: name, icon: "folder", color: "accent", steps: [{ page: id }] };
      submit([...putButton(pages, from, key), { id, name, buttons: [] }], dialogUi);
    });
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
      button: b, isNew, apps, appsLoaded, needApps: requestApps, pages, scenes: live.obs?.scenes, canMoveEarlier: i > 0, canMoveLater: i >= 0 && i < list.length - 1,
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
  function keyMenu(b, anchor) {
    dialog = openDialog(dialogHost, {
      title: b.label, anchor,
      actions: [
        { label: "Edit key", onClick: () => editButton(b, false) },
        { label: "Move keys", onClick: () => { closeDialog(); editing = true; render(); } },
        { label: "Delete", kind: "danger", onClick: () => {
          dialog = openDialog(dialogHost, {
            title: `Delete ${b.label}?`,
            actions: [
              { label: "Cancel", onClick: closeDialog },
              { label: "Delete", kind: "danger", onClick: () => submit(deleteButton(pages, pageId, b.id), dialogUi) },
            ],
          });
        } },
      ],
    });
  }
  function pageMenu(id, anchor) {
    const last = pages.length <= 1;
    dialog = openDialog(dialogHost, {
      title: pageName(id), hint: last ? "The only page cannot be deleted" : "", anchor,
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

  // Long-press opens the key or page menu; the release that follows must not also run the button.
  // A sideways swipe turns the page; while editing, a key can be dragged to a new place.
  let press = null, swallowClick = false, touch = null;
  root.addEventListener("pointerdown", (e) => {
    swallowClick = false;
    if (e.target.closest(".macro-grid")) touch = { x: e.clientX, y: e.clientY, key: editing ? e.target.closest(".macro[data-id]") : null };
    const t = readonly || !connected ? null : e.target.closest(".macro[data-id], .chip[data-page]");
    if (!t) return;
    press = { x: e.clientX, y: e.clientY, timer: setTimeout(() => {
      press = null;
      swallowClick = true;
      if (t.dataset.id) { const b = findButton(t.dataset.id); if (b) editing ? editButton(b, false) : keyMenu(b, t); }
      else pageMenu(t.dataset.page, t);
    }, LONG_PRESS_MS) };
  });
  const cancelPress = () => { if (press) { clearTimeout(press.timer); press = null; } };
  root.addEventListener("pointermove", (e) => { if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > MOVE_PX) cancelPress(); });
  root.addEventListener("pointermove", (e) => {
    if (!touch?.key) return;
    const dx = e.clientX - touch.x, dy = e.clientY - touch.y;
    if (!touch.moved && Math.hypot(dx, dy) < MOVE_PX) return;
    if (!touch.moved) { touch.moved = true; touch.key.classList.add("dragging"); root.setPointerCapture(e.pointerId); }
    touch.key.style.transform = `translate(${dx}px, ${dy}px)`;
  });
  root.addEventListener("pointerup", (e) => {
    cancelPress();
    const t = touch;
    touch = null;
    if (!t) return;
    const dx = e.clientX - t.x, dy = e.clientY - t.y;
    if (t.moved) {
      swallowClick = true;
      const over = document.elementFromPoint(e.clientX, e.clientY)?.closest(".macro[data-id]"); // .dragging ignores the pointer
      if (over) submit(moveTo(pages, pageId, t.key.dataset.id, over.dataset.id), dialogUi);
      render();
    } else if (!editing && Math.abs(dx) > 60 && Math.abs(dx) > 2 * Math.abs(dy)) {
      swallowClick = true;
      turn(dx < 0 ? 1 : -1);
    }
  });
  root.addEventListener("pointercancel", () => { cancelPress(); if (touch?.moved) render(); touch = null; });
  root.addEventListener("contextmenu", (e) => e.preventDefault());

  root.addEventListener("click", (e) => {
    if (swallowClick) { swallowClick = false; return; }
    const chip = e.target.closest(".chip");
    if (chip) {
      if (chip.dataset.obs) showObs(true);
      else if (chip.dataset.edit) { editing = !editing; render(); }
      else if (chip.dataset.addpage) { if (connected) askPageName("New page", "", (name) => submit(addPage(pages, name), dialogUi, true)); }
      else showPage(chip.dataset.page);
      return;
    }
    const btn = e.target.closest(".macro");
    if (!btn || !connected) return;
    if (btn.dataset.add) { addKey(); return; }
    const b = findButton(btn.dataset.id);
    if (!b) return;
    if (editing) { editButton(b, false); return; }
    if (b.steps?.length === 1 && b.steps[0].page) { if (pages.some((p) => p.id === b.steps[0].page)) showPage(b.steps[0].page); return; }
    if (busyId) return;
    if (needsConfirm(b)) { lastId = b.id; openSheet(b); } else run(b.id, false);
  });
  sheet.addEventListener("click", (e) => {
    if (e.target.closest("[data-act=run]")) { const id = pending; closeSheet(); if (id) run(id, true); }
    else if (e.target === sheet || e.target.closest("[data-act=cancel]")) closeSheet();
  });
  // A backdrop tap closes dialogs only: on the editor it would silently drop the draft (ESC and Cancel stay).
  dialogHost.addEventListener("click", (e) => { if (e.target === dialogHost) { if (picker) picker.close(); else closeDialog(); } });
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
    onShow() { editing = false; send({ t: "macros" }); render(); },
    setObs(on) { hasObs = on; if (!on && obs) showObs(false); else render(); },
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
        picker?.fill();
        if (editor) editor.setApps(apps);
      } else if (m.t === "deck_state") {
        live = m;
        for (const k of root.querySelectorAll(".macro[data-id]")) { const b = findButton(k.dataset.id); if (b) paint(k, b); }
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
