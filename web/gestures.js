// Pure touch -> protocol message logic. No DOM access.
const TAP_MS = 200;
const TAP_PX = 8;
const DRAG_WINDOW_MS = 300;
const LOCK_PX = TAP_PX; // two fingers: movement before deciding between scroll and pinch
const ZOOM_PX = 40; // finger spread per zoom step
const SWIPE_PX = 50; // three fingers

const centroid = (ts) => ({
  x: ts.reduce((a, p) => a + p.x, 0) / ts.length,
  y: ts.reduce((a, p) => a + p.y, 0) / ts.length,
});
const spread = (ts) => (ts.length === 2 ? Math.hypot(ts[0].x - ts[1].x, ts[0].y - ts[1].y) : 0);

export class GestureEngine {
  constructor({ naturalScroll = true } = {}) {
    this.natural = naturalScroll;
    this.g = null; // active gesture
    this.lastTapEnd = -Infinity;
  }

  // Re-base on the current finger set so a finger-count change never produces a jump.
  _rebase(touches) {
    this.g.prev = touches.length ? centroid(touches) : null;
    this.g.spread = spread(touches);
  }

  touchStart(touches, t) {
    if (!this.g) {
      this.g = {
        t0: t, max: 0, path: 0, dragging: false, down: false,
        armed: t - this.lastTapEnd < DRAG_WINDOW_MS,
      };
    }
    if (touches.length > this.g.max) Object.assign(this.g, { sx: 0, sy: 0, dz: 0, mode: null });
    this.g.max = Math.max(this.g.max, touches.length);
    this._rebase(touches);
    return [];
  }

  touchMove(touches, t) {
    const g = this.g;
    if (!g || !touches.length || !g.prev) return [];
    const c = centroid(touches);
    const dx = c.x - g.prev.x, dy = c.y - g.prev.y;
    g.prev = c;
    g.path += Math.hypot(dx, dy);
    if (g.max === 3) return touches.length === 3 ? this._three(dx, dy) : [];
    if (g.max > 3 || (g.max === 2 && touches.length === 1)) return [];
    if (touches.length === 2) return this._two(dx, dy, touches);
    const out = [];
    if (g.armed && !g.down) {
      g.down = true;
      out.push({ t: "button", button: "left", state: "down" });
    }
    if (dx || dy) out.push({ t: "move", dx, dy });
    return out;
  }

  // Two fingers: locked to vertical scroll, sideways scroll or pinch zoom, so they never mix.
  _two(dx, dy, touches) {
    const g = this.g, d = spread(touches);
    g.dz += d - g.spread;
    g.spread = d;
    if (!g.mode) {
      g.sx += dx;
      g.sy += dy;
      if (Math.max(Math.abs(g.sx), Math.abs(g.sy), Math.abs(g.dz)) < LOCK_PX) return [];
      g.mode = Math.abs(g.dz) > Math.hypot(g.sx, g.sy) ? "zoom" : Math.abs(g.sx) > Math.abs(g.sy) ? "x" : "y";
      dx = g.sx; // send what was held back while undecided
      dy = g.sy;
    }
    if (g.mode === "zoom") {
      if (Math.abs(g.dz) < ZOOM_PX) return [];
      const key = g.dz > 0 ? "equals" : "minus";
      g.dz -= Math.sign(g.dz) * ZOOM_PX;
      return [{ t: "key", key, mods: ["ctrl"] }];
    }
    // protocol: positive dy scrolls up, positive dx scrolls right
    if (g.mode === "x") return dx ? [{ t: "scroll", dx: this.natural ? -dx : dx }] : [];
    return dy ? [{ t: "scroll", dy: this.natural ? dy : -dy }] : [];
  }

  // Three-finger swipe, once per gesture: up task view, down desktop, sideways last app.
  _three(dx, dy) {
    const g = this.g;
    g.sx += dx;
    g.sy += dy;
    if (g.mode || Math.hypot(g.sx, g.sy) < SWIPE_PX) return [];
    g.mode = "swipe";
    const [key, mod] = Math.abs(g.sx) > Math.abs(g.sy) ? ["tab", "alt"] : [g.sy < 0 ? "tab" : "d", "win"];
    return [{ t: "key", key, mods: [mod] }];
  }

  // Touch interrupted (touchcancel, app backgrounded): drop the gesture, never click,
  // and release the drag button if one is held.
  cancel() {
    const g = this.g;
    this.g = null;
    return g && g.down ? [{ t: "button", button: "left", state: "up" }] : [];
  }

  touchEnd(touches, t) {
    const g = this.g;
    if (!g) return [];
    if (touches.length) {
      this._rebase(touches);
      return [];
    }
    this.g = null;
    if (g.down) return [{ t: "button", button: "left", state: "up" }];
    if (t - g.t0 < TAP_MS && g.path < TAP_PX && g.max <= 3 && !g.mode) {
      if (g.max === 1) this.lastTapEnd = t;
      return [{ t: "click", button: ["left", "right", "middle"][g.max - 1] }];
    }
    return [];
  }
}
