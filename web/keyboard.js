// The built-in PC keyboard of the Type tab. A key sends a key press (so shortcuts work); symbols the PC has no key
// name for are sent as typed text.
const key = (k, label = k.toUpperCase(), more = {}) => ({ key: k, label, ...more });
const sym = (s) => ({ text: s, label: s });
const mod = (m, label) => ({ mod: m, label });
const to = (layer, label) => ({ layer, label, wide: 1.5 });
const letters = (s) => [...s].map((c) => key(c, c));

const TOP = [key("esc", "Esc"), key("tab", "Tab"), mod("ctrl", "Ctrl"), mod("win", "Win"), mod("alt", "Alt"), key("delete", "Del", { repeat: true })];
const BACK = key("backspace", "⌫", { repeat: true, wide: 1.5, name: "Backspace" });
const ARROWS = [["left", "←"], ["up", "↑"], ["down", "↓"], ["right", "→"]].map(([k, l]) => key(k, l, { repeat: true, name: k }));
const bottom = (switcher) => [switcher, key("comma", ","), key("space", "Space", { wide: 4 }), key("period", "."), key("enter", "Enter", { wide: 2 })];

export const LAYERS = {
  abc: [TOP, letters("qwertyuiop"), letters("asdfghjkl"), [mod("shift", "Shift"), ...letters("zxcvbnm"), BACK], bottom(to("num", "123")), ARROWS],
  num: [TOP, [..."1234567890"].map((d) => key(d, d)),
    [..."!@#$%^&*()"].map(sym),
    [key("minus", "-"), key("equals", "="), ...[..."/;'[]\\`~"].map(sym)],
    [..."_+?:\"{}|<>"].map(sym),
    [to("fn", "F1–F12"), BACK],
    bottom(to("abc", "ABC"))],
  fn: [TOP,
    [1, 2, 3, 4, 5, 6].map((n) => key(`f${n}`)),
    [7, 8, 9, 10, 11, 12].map((n) => key(`f${n}`)),
    [key("home", "Home"), key("end", "End"), key("pgup", "PgUp"), key("pgdn", "PgDn")],
    [["c", "Copy"], ["x", "Cut"], ["v", "Paste"], ["z", "Undo"], ["a", "All"], ["s", "Save"]].map(([k, l]) => key(k, l, { mods: "ctrl" })),
    bottom(to("abc", "ABC")),
    ARROWS],
};

export function drawKeyboard(root, layer, armed) {
  root.dataset.layer = layer;
  root.replaceChildren(...LAYERS[layer].map((row) => {
    const line = document.createElement("div");
    line.className = "krow";
    line.append(...row.map((k) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = k.label;
      if (k.name) b.setAttribute("aria-label", k.name);
      if (k.wide) b.style.flexGrow = k.wide;
      if (k.key) b.dataset.key = k.key;
      if (k.mods) b.dataset.mods = k.mods;
      if (k.text) b.dataset.text = k.text;
      if (k.layer) b.dataset.layer = k.layer;
      if (k.repeat) b.dataset.repeat = "";
      if (k.mod) { b.dataset.mod = k.mod; b.className = "mod"; b.setAttribute("aria-pressed", String(armed.includes(k.mod))); }
      return b;
    }));
    return line;
  }));
}
