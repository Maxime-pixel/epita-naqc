"""How long a move takes on the course machine: the shortest duration the server accepts.

    import naqc_eval

    naqc_eval.move_time(3, 0)                    # 60.202 us: 3 um along x
    naqc_eval.move_time(-6, 42)                  # a move by (dx, dy): the larger one, 42 um, sets the time
    naqc_eval.move_time([3, -1], [42])           # a sweep: each tone moves by its own amount

A move follows the S-shaped curve of docs/schedule-format.md, along x and y at once. Its speed and its
jerk (the rate of change of its acceleration) are capped separately on each axis: the time depends
on d, the largest displacement along x or y over all the tones, not on the diagonal. A move over
d um takes at least

    T(d) = max(3 d, (12 d / J)^(1/3)) us,       J = 12 * 110 / 200^3 um/us^3

The first term is the speed cap (0.5 um/us at the peak, which is 1.5 d / T); the second, the jerk
cap of aQCess, that of a 110 um move in 200 us, is the one that matters under 52 um. move_time rounds
T up to the nanosecond, the server's resolution. Any longer duration is accepted too.
"""

import math

SPEED = 3.0                     # us per um: a peak speed of 0.5 um/us is 1.5 d / T
JERK = 12 * 110 / 200**3        # um/us^3: aQCess's cap, that of a 110 um move in 200 us


def move_time(dx, dy=0.0):
    """The shortest duration (us) the server accepts for a move or a sweep. dx and dy are the
    operation's fields: one displacement each for a move, one per tone for a sweep (a number or a
    list each). From position (x0, y0) to (x1, y1): move_time(x1 - x0, y1 - y0).
    """
    d = max(abs(v) for v in [*_values(dx), *_values(dy), 0.0])
    t = max(SPEED * d, (12 * d / JERK) ** (1 / 3))
    return math.ceil(round(t * 1000, 6)) / 1000     # up to the ns; round() absorbs float noise


def _values(v):
    return v if isinstance(v, (list, tuple)) else [v]
