"""Easing curves: each maps progress t in [0, 1] to eased progress in [0, 1]."""


def linear(t):
    return t


def ease_in_out(t):
    return t * t * (3.0 - 2.0 * t)          # smoothstep


def ease_out_cubic(t):
    return 1.0 - (1.0 - t) ** 3


def ease_in_cubic(t):
    return t ** 3


def ease_out_quart(t):
    return 1.0 - (1.0 - t) ** 4


def ease_out_expo(t):
    """Very fast start that settles gently - the most 'snappy' of these."""
    return 1.0 if t >= 1.0 else 1.0 - 2.0 ** (-10.0 * t)
