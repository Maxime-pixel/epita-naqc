"""Write the example schedules of docs/examples: bell.json, bell_too_fast.json and ghz4_slow.json.

    uv run python docs/examples/make_examples.py

Qubits start in storage row y = 36. To entangle two of them, mov1 picks them up from their traps,
carries them between the storage columns to an interaction slot, and sets them down in its two
traps for the CZ pulse. At the end, mov1 carries the atoms down to the readout traps.

bell.json carries both atoms of a pair together. ghz4_slow.json is correct but slow on purpose:
it does everything one atom at a time, which leaves a compiler plenty to win. Both time every move
with naqc_eval.move_time. bell_too_fast.json is bell.json timed with the speed cap alone: the server
refuses its moves for breaking the jerk cap.
"""

import json
import math

import naqc_eval
from pathlib import Path

HERE = Path(__file__).resolve().parent
X, ROW = [6.0 + 6 * i for i in range(8)], 36.0   # storage columns, and the row the qubits start on
SLOT_ROW, READ_ROW = 78.0, 24.0  # the interaction row used, the readout row read


class Schedule:
    def __init__(self, num_qubits, timing=naqc_eval.move_time):
        """timing(dx, dy): the duration of each move; by default the shortest the server accepts."""
        self.ops, self.t, self.timing = [], 0.0, timing
        self.placement = [[q, 0] for q in range(num_qubits)]
        self.tones = None        # mov1's [x tones, y tones] while on

    def step(self, duration, *parts):
        """Operations that start together and last `duration`."""
        for op, fields in parts:
            self.ops.append({"op": op, "start": round(self.t, 6), "duration": duration, **fields})
        self.t = round(self.t + duration, 6)

    def rotate(self, gate, theta, qubits):
        sites = [[X[q], ROW] for q in qubits]
        self.step(round(abs(theta) / (2 * math.pi), 6), (gate, {"sites": sites, "theta": theta}))

    def h(self, q):              # H = RY(pi/2) RZ(pi), up to a global phase
        self.rotate("rz", math.pi, [q])
        self.rotate("ry", math.pi / 2, [q])

    def pick(self, xs, y):       # mov1's spots close on the atoms in the traps under them
        self.step(150, ("aod_on", {"aod": "mov1", "x": xs, "y": [y]}))
        self.tones = [list(xs), y]

    def put(self):               # mov1 goes dark: its atoms drop into the traps under them
        self.step(150, ("aod_off", {"aod": "mov1"}))

    def go(self, xs, y):
        """Sweep mov1's tones to x tones xs and its y tone to y, in one straight move."""
        dx = [b - a for a, b in zip(self.tones[0], xs)]
        dy = y - self.tones[1]
        self.step(self.timing(dx, dy), ("sweep", {"aod": "mov1", "dx": dx, "dy": [dy]}))
        self.tones = [list(xs), y]

    def cz(self, a, b):
        """CZ on the neighbours a and b = a + 1: up between the columns to the slot above b,
        set down, pulse, picked up again, and back to their storage traps the same way."""
        xs = [X[a], X[b]]
        aside = [X[a] + 3, X[b] + 3]          # between the storage columns, clear of their atoms
        slot = [X[b], X[b] + 2]
        self.pick(xs, ROW)
        for target in ((aside, ROW), (aside, SLOT_ROW), (slot, SLOT_ROW)):
            self.go(*target)
        self.put()
        self.step(0.36, ("cz", {}))
        self.pick(slot, SLOT_ROW)
        for target in ((aside, SLOT_ROW), (aside, ROW), (xs, ROW)):
            self.go(*target)
        self.put()

    def carry(self, x, path):
        """One atom alone: picked up at (x, ROW), taken through `path` [(x, y), ...], set down."""
        self.pick([x], ROW)
        for xs, y in path:
            self.go([xs], y)
        self.put()

    def cz_one_by_one(self, a, b):
        """CZ on the neighbours a and b = a + 1, carrying one atom per trip: a to the left trap of the
        slot above b, then b to its right trap; after the pulse, each back to storage the same way."""
        slot = [X[b], X[b] + 2]
        ways = {q: [(X[q] + 3, ROW), (X[q] + 3, SLOT_ROW), (to, SLOT_ROW)] for q, to in zip((a, b), slot)}
        for q in (a, b):
            self.carry(X[q], ways[q])
        self.step(0.36, ("cz", {}))
        for q, at in zip((a, b), slot):
            self.pick([at], SLOT_ROW)
            for x, y in [*reversed(ways[q][:-1]), (X[q], ROW)]:
                self.go([x], y)
            self.put()

    def read(self, qubits, together=True):
        """The atoms straight down to the readout row below them, together or one per trip, set
        down, and imaged."""
        for group in [list(qubits)] if together else [[q] for q in qubits]:
            xs = [X[q] for q in group]
            self.pick(xs, ROW)
            self.go(xs, READ_ROW)
            self.put()
        self.step(500, ("measure", {}))

    def write(self, name):
        schedule = {"format": "naqc-schedule", "version": 1, "placement": self.placement, "ops": self.ops}
        (HERE / f"{name}.json").write_text(json.dumps(schedule, indent=1) + "\n")


def speed_cap_only(dx, dy):
    """3 d us, d the largest displacement: the speed cap alone, too fast for the jerk cap."""
    return 3 * max(abs(v) for v in [*dx, dy])


def bell(timing=naqc_eval.move_time):
    """warmup: RX(pi/2) on both qubits, then a CZ."""
    s = Schedule(2, timing)
    s.rotate("rx", math.pi / 2, [0, 1])
    s.cz(0, 1)
    s.read([0, 1])
    return s


def ghz4():
    """GHZ-4, one CX(k, k + 1) = H CZ H at a time, one atom at a time: correct, and slow on purpose."""
    s = Schedule(4)
    for q in range(4):
        s.rotate("ry", math.pi / 2, [q])      # H on |0>, one qubit after the other
    for k in range(3):
        s.cz_one_by_one(k, k + 1)
        s.h(k + 1)
    s.read(range(4), together=False)
    return s


if __name__ == "__main__":
    bell().write("bell")
    bell(speed_cap_only).write("bell_too_fast")
    ghz4().write("ghz4_slow")
