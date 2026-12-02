from pcremote.curve import MotionCurve


def test_subpixel_remainder_accumulates():
    c = MotionCurve(1.0, 0.0)
    assert sum(c.apply(0.4, 0)[0] for _ in range(5)) == 2


def test_accel_amplifies_fast_motion():
    assert MotionCurve(1.0, 0.04).apply(20, 0)[0] > 20


def test_gain_scales():
    assert MotionCurve(2.0, 0.0).apply(10, 0) == (20, 0)
