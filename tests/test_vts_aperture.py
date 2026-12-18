from modules.vts_motion import eye_aperture


def test_neutral_and_blink():
    for blink in (0, 0.5, 1):
        assert eye_aperture(1, 0, 0, blink) == blink
    assert eye_aperture(1.3, 1, 1, 0) == 0


def test_expression_range():
    assert eye_aperture(1, 0, 0, 1, True, 1) == 0.2
    assert eye_aperture(1, 0, -0.35, 1) == 0.65
    assert eye_aperture(0.2, -1, -1, 1) == 0
    assert eye_aperture(1.3, 1, 1, 1) == 1
