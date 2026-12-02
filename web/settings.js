// Pure: decide what to do with slider settings when the server's `ok` arrives.
// `stored` is the parsed localStorage value (or null); `server` is {gain, accel} from the PC config.
export function resolveSettings(stored, server) {
  if (stored) return { settings: stored, send: true };
  if (server && typeof server.gain === "number" && typeof server.accel === "number") {
    return { settings: { gain: server.gain, accel: server.accel }, send: false };
  }
  return { settings: null, send: false };
}
