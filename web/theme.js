// The six colours. Values live in style.css ([data-theme] blocks); the PC window has the same list.
export const THEMES = ["amber", "ember", "rose", "sage", "lagoon", "linen"];

export const themeId = (name) => (THEMES.includes(name) ? name : THEMES[0]);

export function applyTheme(name) {
  const root = document.documentElement;
  const id = themeId(name);
  root.dataset.theme = id;
  const css = getComputedStyle(root);
  const value = (name) => css.getPropertyValue(name).trim();
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = value("--bg");
  const icon = document.querySelector('link[rel="icon"]'); // the browser tab's logo
  if (icon) icon.href = "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
    + `<rect width="512" height="512" rx="112" fill="${value("--mark-tile")}"/><rect x="96" y="140" width="320" height="232" rx="48" fill="${value("--mark-pad")}"/>`
    + `<circle cx="318" cy="238" r="34" fill="${value("--accent")}"/></svg>`);
  for (const b of document.querySelectorAll("#themes [data-theme]")) b.setAttribute("aria-checked", String(b.dataset.theme === id));
  return id;
}
