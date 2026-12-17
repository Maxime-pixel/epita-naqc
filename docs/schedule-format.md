# Schedule format

A schedule is the output of your compiler: every operation the machine performs, each with the
instant it starts and how long it takes. It is a JSON file, and `naqc_eval.submit` sends it to the
course server, which replays it on the course machine and checks every rule
([rules.md](rules.md)).

[examples/bell.json](examples/bell.json) is a complete, valid schedule: two qubits rotated, entangled
and read out. Read it alongside this page. [examples/make_examples.py](examples/make_examples.py)
writes it, and the other examples, with a few helpers you can borrow.

## The machine

The machine holds atoms in fixed traps, which are always on, and moves them with AODs: devices whose
x tones and y tones light a spot at each crossing. All positions are in µm, all times in µs. Every
zone uses the same eight columns, x = 6, 12, ..., 48.

| Zone | Area | Traps | Role |
|---|---|---|---|
| storage | x 3–51, y 33–69 | 8 × 6: y = 36, 42, ..., 66; up to 48 qubits | where qubits start, and wait |
| interaction | x 3–53, y 75–87 | two rows (y = 78, 84) of eight slots, each two traps 2 µm apart: x = 6/8, 12/14, ..., 48/50 | where `cz` entangles pairs |
| readout | x 3–51, y 3–27 | 8 × 4: y = 6, 12, 18, 24 | where `measure` reads atoms |

| Device | Role |
|---|---|
| `mov1`, `mov2` | moving AODs: off until you turn them on; they pick atoms up from traps, carry them and set them down |
| `g` | fires the single-qubit rotations; it needs no operation of its own |

## The file

```json
{
  "format": "naqc-schedule",
  "version": 1,
  "placement": [[0, 0], [1, 0]],
  "ops": [
    {"op": "rx", "start": 0.0, "duration": 0.25, "sites": [[6, 36], [12, 36]], "theta": 1.5707963267948966}
  ]
}
```

- `placement[q]` is the storage trap qubit `q` starts in, as `[x index, y index]` into the storage
  columns and rows: `[1, 0]` is the trap at (12, 36). Choosing it is part of your compiler's job.
  Before your schedule starts, the server loads one atom per qubit; that time does not count.
- `ops` is the list of operations (only the first one is shown here), at most 500. Each has `op`,
  `start` (µs from the start of your schedule) and `duration` (µs), plus the fields of its kind below.

## Operations

| `op` | Fields | What it does |
|---|---|---|
| `aod_on` | `aod`, `x`, `y` | Ramps a moving AOD on with these tones. Each spot picks up the atom in the trap under it, if any. |
| `aod_off` | `aod` | Ramps it off. Each atom it carries drops into an empty trap under it; with none, it is lost. |
| `add_tone` | `aod`, `axis` (`"x"` or `"y"`), `at` (a position or a list) | Adds tones, and with them rows or columns of spots, which pick up the atoms in the traps under them. |
| `drop_tone` | `aod`, `axis`, `index` (an index or a list) | Drops tones, setting down every atom on their rows or columns as `aod_off` does. |
| `move` | `aod`, `dx`, `dy` | Moves all the spots of a moving AOD together, by (dx, dy), with the atoms they carry. |
| `sweep` | `aod`, `dx`, `dy` | Moves each tone by its own amount: `dx` has one entry per x tone, `dy` one per y tone. |
| `rx`, `ry`, `rz` | `sites` (a list of `[x, y]`), `theta` (radians) | Rotates the atom on each site by `theta`. |
| `cz` | none | One Rydberg pulse over the interaction zone: every two atoms within 3 µm get a CZ. Both must sit on interaction traps. |
| `measure` | none | Images the readout zone and reads every atom in it. Reading destroys the atom. |

`index` counts an AOD's tones on that axis in ascending order, from 0, as they stand just before the
drop: with x tones 6, 12, index 1 drops the column at x = 12.

For `move` and `sweep` you give only the duration T: the machine sets the trajectory. Every spot
starts and stops at rest, at the same times, along the same S-shaped curve: a spot moving by Δ is at
x₀ + Δ·(3s² − 2s³) at time start + s·T (0 ≤ s ≤ 1). Its speed peaks mid-move at 1.5·Δ/T, its
acceleration goes from +6Δ/T² to −6Δ/T², and its jerk (the rate of change of the acceleration) is
12Δ/T³ throughout. The spot that travels farthest is the fastest. `naqc_eval.move_time(dx, dy)` gives
the shortest T the server accepts ([rules.md](rules.md)): use it to time every move.

## Timing rules

- One device does one thing at a time: two operations on the same AOD must not overlap. `cz` uses
  the Rydberg beam, `measure` the camera, and the rotations the gate AOD `g`.
- Operations on different devices may overlap: that is where a schedule gains speed.
- A duration must be at least what the machine needs ([rules.md](rules.md) gives each one). A longer
  one is allowed.
- When two operations end at the same instant, they take effect in file order.

## Picking atoms up and setting them down

A moving AOD picks atoms up by turning on over their traps, and sets them down by turning off over
empty traps. The example carries its two qubits from storage to an interaction slot this way:

```json
[
  {"op": "aod_on",  "start": 0.25,    "duration": 150,     "aod": "mov1", "x": [6, 12], "y": [36]},
  {"op": "sweep",   "start": 150.25,  "duration": 60.202,  "aod": "mov1", "dx": [3, 3],  "dy": [0]},
  {"op": "sweep",   "start": 210.452, "duration": 145.094, "aod": "mov1", "dx": [0, 0],  "dy": [42]},
  {"op": "sweep",   "start": 355.546, "duration": 60.202,  "aod": "mov1", "dx": [3, -1], "dy": [0]},
  {"op": "aod_off", "start": 415.748, "duration": 150,     "aod": "mov1"}
]
```

`mov1` turns on over the traps (6, 36) and (12, 36) and picks up both qubits. It steps 3 µm right,
between the storage columns, so that it passes no other atom on its way up; climbs to the interaction
row y = 78; brings the two atoms side by side over the slot's traps (12, 78) and (14, 78); and turns
off, setting them down there for the `cz` pulse. Each sweep lasts `naqc_eval.move_time` of its `dx`
and `dy`: 60.202 µs for the 3 µm steps, 145.094 µs for the 42 µm climb.

Every lit spot picks up the atom under it: turn an AOD on only over the atoms you mean to carry.

## What the server answers

A malformed file is refused before anything runs, with every problem listed. A well-formed one is
replayed, and each broken rule comes back with its code, its time and what it involves; see
[rules.md](rules.md) for the codes.
