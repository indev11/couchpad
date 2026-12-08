// A short tick under the finger. Native (Capacitor) haptics in the installed app, vibration where the browser has it.
// iPhone Safari offers neither, so this is silently nothing there.
export function buzz(strong = false) {
  try { if (globalThis.localStorage?.getItem("pcr.haptics") === "0") return; } catch {} // Settings, Vibration
  const native = globalThis.Capacitor?.Plugins?.Haptics;
  if (native) native.impact({ style: strong ? "MEDIUM" : "LIGHT" }).catch(() => {});
  else globalThis.navigator?.vibrate?.(strong ? 15 : 8);
}
