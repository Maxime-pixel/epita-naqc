"""Watch a schedule play out on the course machine, with atomdance.

    import naqc_eval

    scene = naqc_eval.animate("docs/examples/ghz4_slow.json")
    viewer = scene.show()                # a window: play, pause, scrub, zoom; keep `viewer` to keep it open
    scene.seek(1113.7)                   # µs: move the cursor
    scene.save_png("ghz4.png")           # the picture at the cursor
    scene.export_video("ghz4.mp4", duration=8260.0)  # the first 8260 µs as a video (needs ffmpeg)

The scene shows the machine's zones and fixed traps. A moving AOD that holds an atom shows as a
magenta tweezer around it, ramping on at pick-up and off when it sets the atom down. Gates flash the
atoms they act on and outline them (purple: cz, amber: rotations), and the readout flashes its atoms
green before they fade out: reading destroys them. The window's Gantt chart has one lane per moving
AOD, a bar per carry, then the gates and the readout.

It works in two passes over the schedule:

1. Replay: follow the schedule as the course machine would, to know at every operation where each
   atom is and which AOD holds it. This is a model for drawing, not a check: a schedule the server
   refuses may still draw, and an atom the replay cannot hand over fades out as lost. The server's
   answer is the reference.
2. Draw: put each operation on an atomdance Timeline, at the schedule's own start and duration.

Scene time is in µs and positions in µm, as in the schedule. The window and videos play 100 µs per
second: set scene.time_scale for another rate.
"""

import json
from math import inf

import numpy as np

from .client import _read

# The course machine (docs/schedule-format.md): each zone's traps, at the crossings of its x and y
# positions; the moving AODs (off at the start); the zones as (x min, y min, x max, y max); the CZ range.
COLUMNS = [6.0 + 6 * i for i in range(8)]
TRAPS = {
    "storage": (COLUMNS, [36.0 + 6 * j for j in range(6)]),
    "interaction": (sorted(c + d for c in COLUMNS for d in (0.0, 2.0)), [78.0, 84.0]),
    "readout": (COLUMNS, [6.0, 12.0, 18.0, 24.0]),
}
TRAP_SITES = [(x, y) for xs, ys in TRAPS.values() for x in xs for y in ys]
MOVING = ("mov1", "mov2")
ZONES = {"storage": (3.0, 33.0, 51.0, 69.0), "interaction": (3.0, 75.0, 53.0, 87.0),
         "readout": (3.0, 3.0, 51.0, 27.0)}
CZ_RADIUS = 3.0
SAME = 1e-3                 # µm: two positions closer than this are the same spot
ROTATIONS = ("rx", "ry", "rz")

# Sunrise's colours
GATE_2Q = (0.69, 0.49, 1.0)         # purple
GATE_1Q = (1.0, 0.72, 0.30)         # amber
READ = (0.36, 0.89, 0.42)           # green
ATOM = (0.22, 0.62, 0.42)           # a darker green than READ, so the readout flash shows
TWEEZER = (1.0, 0.15, 0.75)         # magenta: the tweezer ring and its Gantt lane
ZONE = {"storage": (0.45, 0.70, 1.0), "interaction": GATE_2Q, "readout": READ}
# Sizes for the closest traps, 2 µm apart in an interaction slot: traps, atoms and tweezers never overlap.
TRAP_R, ATOM_R, TWEEZER_R = 0.8, 0.6, 0.96


# 1. Replay ---------------------------------------------------------------------------------------

class _Machine:
    """What the replay follows: each moving AOD's tones ([x tones, y tones], None when off), and
    each atom's position and what holds it: "trap" or a moving AOD. Atoms are named by their qubit."""

    def __init__(self, placement):
        self.tones = {name: None for name in MOVING}
        xs, ys = TRAPS["storage"]
        self.pos = {q: (xs[i], ys[j]) for q, (i, j) in enumerate(placement)}
        self.holder = {q: "trap" for q in self.pos}
        self.gone = set()                       # read out or lost

    def spot(self, aod, p):
        """The (x index, y index) of the spot of `aod` at position p, or None."""
        if self.tones[aod] is None:
            return None
        xs, ys = self.tones[aod]
        i = next((i for i, x in enumerate(xs) if abs(x - p[0]) < SAME), None)
        j = next((j for j, y in enumerate(ys) if abs(y - p[1]) < SAME), None)
        return None if i is None or j is None else (i, j)

    def alive(self):
        return [q for q in self.pos if q not in self.gone]

    def held(self, aod):
        """The atoms `aod` holds, with their spot: {qubit: (x index, y index)}."""
        return {q: self.spot(aod, self.pos[q]) for q in self.alive() if self.holder[q] == aod}

    def take(self, aod):
        """The new spots of `aod` close on the atoms sitting in traps under them."""
        for q in self.alive():
            if self.holder[q] == "trap" and self.spot(aod, self.pos[q]):
                self.holder[q] = aod

    def release(self, qubits, by):
        """Set atoms down: in an empty trap under each, else on another AOD's spot lit there.
        Returns the ones with neither: lost."""
        lost = []
        for q in qubits:
            p = self.pos[q]
            trap = any(abs(x - p[0]) < SAME and abs(y - p[1]) < SAME for x, y in TRAP_SITES)
            taken = any(self.holder[o] == "trap" and abs(self.pos[o][0] - p[0]) < SAME
                        and abs(self.pos[o][1] - p[1]) < SAME for o in self.alive() if o != q)
            self.holder[q] = "trap" if trap and not taken else \
                next((a for a in MOVING if a != by and self.spot(a, p)), None)
            if self.holder[q] is None:
                self.gone.add(q)
                lost.append(q)
        return lost

    def atoms_in(self, zone):
        x0, y0, x1, y1 = ZONES[zone]
        return [q for q in self.alive() if x0 <= self.pos[q][0] <= x1 and y0 <= self.pos[q][1] <= y1]


def _as_list(value):
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _apply(m, op):
    """Apply an operation's effect, which lands at its end, and return what drawing it needs:
    the atoms a moving AOD picks up or releases, how far each carried atom moves, the atoms a gate
    or the readout acts on, the atoms lost, and every atom's position."""
    kind, aod = op["op"], op.get("aod")
    before, start = dict(m.holder), dict(m.pos)
    out = {"lost": [], "groups": [], "read": [], "moved": {}}
    if kind == "aod_on":                         # each spot picks up the trapped atom under it
        m.tones[aod] = [list(op["x"]), list(op["y"])]
        m.take(aod)
    elif kind == "aod_off":                      # its atoms drop into the traps under them
        held = list(m.held(aod))
        m.tones[aod] = None
        out["lost"] = m.release(held, aod)
    elif kind == "add_tone":                     # a new spot picks up the trapped atom under it
        axis = "xy".index(op["axis"])
        m.tones[aod][axis] = sorted(m.tones[aod][axis] + _as_list(op["at"]))
        m.take(aod)
    elif kind == "drop_tone":                    # releases every atom on the dropped rows or columns
        axis = "xy".index(op["axis"])
        tones = m.tones[aod][axis]
        dropped = [tones[i] for i in _as_list(op["index"])]
        leaving = [q for q in m.held(aod) if any(abs(m.pos[q][axis] - t) < SAME for t in dropped)]
        m.tones[aod][axis] = [t for i, t in enumerate(tones) if i not in _as_list(op["index"])]
        out["lost"] = m.release(leaving, aod)
    elif kind in ("move", "sweep"):              # the tones move, and the atoms on them
        xs, ys = m.tones[aod]
        dx = [op["dx"]] * len(xs) if kind == "move" else op["dx"]
        dy = [op["dy"]] * len(ys) if kind == "move" else op["dy"]
        held = m.held(aod)
        m.tones[aod] = [[x + d for x, d in zip(xs, dx)], [y + d for y, d in zip(ys, dy)]]
        for q, (i, j) in held.items():
            m.pos[q] = (m.tones[aod][0][i], m.tones[aod][1][j])
            out["moved"][q] = (m.pos[q][0] - start[q][0], m.pos[q][1] - start[q][1])
    elif kind in ROTATIONS:                      # one atom per site
        out["groups"] = [[q] for site in op["sites"] for q in m.alive()
                         if abs(m.pos[q][0] - site[0]) < SAME and abs(m.pos[q][1] - site[1]) < SAME]
    elif kind == "cz":                           # every pair within range in the interaction zone
        inside = m.atoms_in("interaction")
        out["groups"] = [[a, b] for k, a in enumerate(inside) for b in inside[k + 1:]
                         if (m.pos[a][0] - m.pos[b][0]) ** 2 + (m.pos[a][1] - m.pos[b][1]) ** 2 <= CZ_RADIUS ** 2]
    elif kind == "measure":                      # reads every atom in the readout zone, destroying it
        out["read"] = m.atoms_in("readout")
        m.gone.update(out["read"])
    # A moving AOD picks an atom up when it takes it over, and releases it when it hands it on.
    out["picked"] = [q for q in m.alive() if m.holder[q] in MOVING and m.holder[q] != before[q]]
    out["released"] = [q for q in before if before[q] in MOVING and (m.holder[q] != before[q] or q in m.gone)]
    out["pos"] = dict(m.pos)
    return out


def replay(schedule):
    """The schedule's operations with what the replay found, (op, found), in the order their effects
    land: by end time, then in file order."""
    m = _Machine(schedule["placement"])
    ops = schedule["ops"]
    order = sorted(range(len(ops)), key=lambda k: (ops[k]["start"] + ops[k]["duration"], k))
    return [(ops[k], _apply(m, ops[k])) for k in order]


def _f32_floor(x):
    """The largest float32 not above x. atomdance compares its float32 cursor with float64 times, so
    an event exactly at the end would be missed by a seek to the end."""
    f = np.float32(x)
    return float(f if f <= x else np.nextafter(f, np.float32(-inf)))


# 2. Draw -----------------------------------------------------------------------------------------

def animate(schedule):
    """An atomdance Scene playing a schedule: a path, JSON text or bytes, or the schedule as a dict.

    scene.show() opens it in a window; scene.seek(µs) and scene.save_png(path) give a picture.
    """
    try:
        from atomdance import Anchor, Gantt, Scene, Timeline
    except ImportError as e:
        raise ImportError('animate needs atomdance, an optional dependency: '
                          'pip install "naqc-eval[animation] @ git+https://github.com/Maxime-pixel/epita-naqc"') from e

    if not isinstance(schedule, dict):
        schedule = json.loads(_read(schedule))
    steps = replay(schedule)

    scene = Scene()
    scene.time_unit = ("µs", 1.0)
    scene.time_scale = 100.0                     # µs played per second: moves last a few seconds
    for name, (x0, y0, x1, y1) in ZONES.items():
        c = ZONE[name]
        scene.add_rect(x0, y0, x1, y1, color=(*c, 0.08))
        scene.add_text(x0, y1 + 0.5, text=name.capitalize(), anchor=Anchor.BOTTOM_LEFT, fill=(*c, 0.9), scale=1.2)
    for x, y in TRAP_SITES:
        scene.add_trap(x, y).set_style(radius=TRAP_R, stroke_width=0.12)

    atoms = {}
    xs, ys = TRAPS["storage"]
    for q, (i, j) in enumerate(schedule["placement"]):
        atoms[q] = scene.add_atom(xs[i], ys[j])
        atoms[q].set_style(color=ATOM, radius=ATOM_R)
        atoms[q].set_label(str(q), color=(0.1, 0.1, 0.12), scale=ATOM_R)

    tl = Timeline()
    gantt = Gantt()                              # a lane per moving AOD used, then gates and readout
    kinds = {op["op"] for op in schedule["ops"]}
    names = [n for n in MOVING if any(op.get("aod") == n for op in schedule["ops"])]
    names += ["Gates"] * bool(kinds & {*ROTATIONS, "cz"}) + ["Readout"] * ("measure" in kinds)
    lanes = {name: gantt.add_lane(name) for name in names}

    def flash(q, color, t, d):
        tl.animate_color(atoms[q], ATOM, color, start=t, duration=d / 2)
        tl.animate_color(atoms[q], color, ATOM, start=t + d / 2, duration=d / 2)

    def outline(group, pos, color, t, d):
        """A box around a pair, a ring around a single atom, for the operation's duration."""
        r, fade = 1.8 * ATOM_R, d / 4
        style = dict(fill=(*color, 0.15), stroke=(*color, 1.0), stroke_width=0.2, time=t, fade=fade)
        if len(group) == 2:
            (x1, y1), (x2, y2) = pos[group[0]], pos[group[1]]
            mark = tl.spawn_shape_rect((min(x1, x2) - r, min(y1, y2) - r), (max(x1, x2) + r, max(y1, y2) + r), **style)
        else:
            mark = tl.spawn_shape_circle(pos[group[0]], r, **style)
        tl.despawn(mark, at=t + d - fade, fade=fade)

    tweezers = {}                                # qubit -> (tweezer, AOD, pick-up time) while carried
    carries = {}                                 # (AOD, pick-up, release) -> qubits: one Gantt bar each

    def release(q, t, d):
        tw, name, picked = tweezers.pop(q)
        tl.animate_intensity(tw, 1.0, 0.0, start=t, duration=d)
        tl.set_visibility(tw, False, at=_f32_floor(t + d))
        carries.setdefault((name, picked, t + d), []).append(q)

    for op, found in steps:                      # in the order their effects land, so pick-ups come first
        kind, t, d = op["op"], float(op["start"]), float(op["duration"])
        pos = found["pos"]
        for q in found["released"]:
            release(q, t, d)
        for q in found["picked"]:                # a tweezer appears around the atom and ramps on
            tw = scene.add_tweezer(*pos[q])
            tw.set_style(radius=TWEEZER_R, color=TWEEZER)
            tw.set_visibility(False)
            tl.set_visibility(tw, True, at=t)
            tl.animate_intensity(tw, 0.0, 1.0, start=t, duration=d)
            tweezers[q] = (tw, op["aod"], t)
        for q, delta in found["moved"].items():  # the atom and its tweezer, on the machine's S-curve
            tl.move(atoms[q], delta, start=t, duration=d)
            tl.move(tweezers[q][0], delta, start=t, duration=d)
        if kind in (*ROTATIONS, "cz"):
            color = GATE_2Q if kind == "cz" else GATE_1Q
            for group in found["groups"]:
                for q in group:
                    flash(q, color, t, d)
                outline(group, pos, color, t, d)
            title = kind if kind == "cz" else f"{kind}({op['theta']:.3g})"
            lanes["Gates"].add_op(t, t + d, title, description=f"{title} on {found['groups']}", fill=color)
        elif kind == "measure":                  # flash, then fade out: reading destroys the atom
            for q in found["read"]:
                flash(q, READ, t, d)
                outline([q], pos, READ, t, d)
                tl.animate_opacity(atoms[q], 1.0, 0.0, start=t + d / 2, duration=d / 2)
                tl.set_visibility(atoms[q], False, at=_f32_floor(t + d))
            lanes["Readout"].add_op(t, t + d, ", ".join(f"q{q}" for q in found["read"]),
                                   description=f"reads {found['read']}", fill=READ)
        for q in found["lost"]:                  # no AOD took the atom over
            tl.animate_opacity(atoms[q], 1.0, 0.0, start=t + d, duration=1.0)
            tl.set_visibility(atoms[q], False, at=t + d + 1.0)

    end = max((o["start"] + o["duration"] for o in schedule["ops"]), default=0.0)
    for q in list(tweezers):                     # still carried at the end
        tw, name, picked = tweezers.pop(q)
        carries.setdefault((name, picked, end), []).append(q)
    for (name, t1, t2), qs in sorted(carries.items()):
        lanes[name].add_op(t1, t2, ", ".join(f"q{q}" for q in sorted(qs)),
                           description=f"{name} carries {sorted(qs)}", fill=TWEEZER)

    # Frame the machine. Before appending: the timeline keeps the camera it was appended with.
    scene.fit_to_content(padding=3.0)
    if steps:
        scene.append(tl)
    scene.set_gantt(gantt)
    return scene
