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
  return "Command";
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
