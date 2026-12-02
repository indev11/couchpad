// Pure touch -> protocol message logic. No DOM access.
const TAP_MS = 200;
const TAP_PX = 8;
const DRAG_WINDOW_MS = 300;

const centroid = (ts) => ({
  x: ts.reduce((a, p) => a + p.x, 0) / ts.length,
  y: ts.reduce((a, p) => a + p.y, 0) / ts.length,
});

export class GestureEngine {
  constructor({ naturalScroll = true } = {}) {
    this.natural = naturalScroll;
    this.g = null; // active gesture
    this.lastTapEnd = -Infinity;
  }

  // Re-base on the current finger set so a finger-count change never produces a jump.
  _rebase(touches) {
    this.g.prev = touches.length ? centroid(touches) : null;
    this.g.n = touches.length;
  }

  touchStart(touches, t) {
    if (!this.g) {
      this.g = {
        t0: t, max: 0, path: 0, dragging: false, down: false,
        armed: t - this.lastTapEnd < DRAG_WINDOW_MS,
      };
    }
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
    if (g.max > 2 || (g.max === 2 && touches.length === 1)) return [];
    if (touches.length >= 2) return dy ? [{ t: "scroll", dy: this.natural ? dy : -dy }] : [];
    const out = [];
    if (g.armed && !g.down) {
      g.down = true;
      out.push({ t: "button", button: "left", state: "down" });
    }
    if (dx || dy) out.push({ t: "move", dx, dy });
    return out;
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
    if (t - g.t0 < TAP_MS && g.path < TAP_PX && g.max <= 2) {
      if (g.max === 1) this.lastTapEnd = t;
      return [{ t: "click", button: g.max === 1 ? "left" : "right" }];
    }
    return [];
  }
}
