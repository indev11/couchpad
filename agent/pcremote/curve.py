import math


class MotionCurve:
    def __init__(self, gain: float, accel: float):
        self.gain, self.accel = gain, accel
        self._rx = self._ry = 0.0  # fractional remainders carried between calls

    def apply(self, dx: float, dy: float) -> tuple[int, int]:
        f = self.gain * (1 + self.accel * math.hypot(dx, dy))
        tx, ty = dx * f + self._rx, dy * f + self._ry
        ox, oy = round(tx), round(ty)
        self._rx, self._ry = tx - ox, ty - oy
        return ox, oy
