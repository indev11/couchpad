// Pull a bottom sheet down to close it, as on iOS. It presses the sheet's own Cancel or Close button.
const FAR = 90;

export function initSheets(doc = document) {
  let drag = null;
  const closer = (sheet) => sheet.querySelector('[data-act="cancel"], [aria-label="Close"]') ||
    [...sheet.querySelectorAll("button")].find((b) => b.textContent === "Cancel");
  doc.addEventListener("pointerdown", (e) => {
    const sheet = e.target.closest(".sheet:not(.menu)");
    // only from the top strip (bar and title), so lists and sliders keep their own gestures
    if (sheet && e.clientY - sheet.getBoundingClientRect().top < 64 && !e.target.closest("button, input, select")) drag = { sheet, y: e.clientY, dy: 0 };
  });
  doc.addEventListener("pointermove", (e) => {
    if (!drag) return;
    drag.dy = Math.max(0, e.clientY - drag.y);
    drag.sheet.classList.add("dragged");
    drag.sheet.style.transform = `translateY(${drag.dy}px)`;
  });
  const end = () => {
    if (!drag) return;
    const { sheet, dy } = drag;
    drag = null;
    sheet.style.transform = "";
    if (dy > FAR) closer(sheet)?.click();
  };
  doc.addEventListener("pointerup", end);
  doc.addEventListener("pointercancel", end);
}
