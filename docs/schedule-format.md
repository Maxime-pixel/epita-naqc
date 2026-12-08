# Schedule format

A schedule is the output of your compiler: every operation the machine performs, each with the
instant it starts and how long it takes. It is a JSON file, and `naqc_eval.submit` sends it to the
course server, which replays it on the course machine and checks every rule of the level you ask
for ([rules.md](rules.md)).

[examples/bell.json](examples/bell.json) is a complete, valid schedule: two qubits rotated, entangled
and read out. Read it alongside this page.

## The machine

Every site is a spot of an AOD, a device whose x tones and y tones light a spot at each crossing.
All positions are in µm, all times in µs.

| Device | Kind | Tones at the start | Role |
|---|---|---|---|
| `store` | static | x = 6, 12, 18, 24; y = 30, 36, 42, 48 | storage zone, where qubits start |
| `ent` | static | x = 6, 8, 12, 14, 18, 20, 24, 26; y = 60, 66 | interaction zone: 8 slots of two sites 2 µm apart |
| `read` | static | x = 6, 12, 18, 24; y = 8, 14, 20 | readout zone |
| `mov1`, `mov2` | moving | none (off) | carry atoms between zones |
| `g` | gate | — | fires the single-qubit rotations |

Static AODs never move, but you can drop and add their tones. A moving AOD is off until you turn it
on with tones; it then carries every atom on its spots wherever you move it.

Zones: storage is x 3–27, y 27–51; interaction x 3–29, y 57–69; readout x 3–27, y 5–23.

## The file

```json
{
  "format": "naqc-schedule",
  "version": 1,
  "placement": [[0, 1], [1, 1]],
  "ops": [ ... ]
}
```

- `placement[q]` is the storage spot qubit `q` starts on, as `[x index, y index]` into `store`'s
  tones: `[0, 1]` is the spot at (6, 36). Choosing it is part of your compiler's job. Before your
  schedule starts, the server lights the three static AODs and loads one atom per qubit; that time
  does not count.
- `ops` is the list of operations. Each has `op`, `start` (µs from the start of your schedule) and
  `duration` (µs), plus the fields of its kind below.

## Operations

| `op` | Fields | What it does |
|---|---|---|
| `aod_on` | `aod`, `x`, `y` | Ramps a moving AOD on with these tones. Each spot takes the atom standing there. |
| `aod_off` | `aod` | Ramps an AOD off. Each atom on it goes to the lit spot of another AOD under it; with none, it is lost. |
| `add_tone` | `aod`, `axis` (`"x"` or `"y"`), `at` (a position or a list) | Adds tones, and with them a row or column of spots. |
| `drop_tone` | `aod`, `axis`, `index` (an index or a list) | Drops tones, releasing every atom on their rows or columns. |
| `move` | `aod`, `dx`, `dy` | Moves all the spots of a moving AOD together, by (dx, dy). |
| `sweep` | `aod`, `dx`, `dy` | Moves each tone by its own amount: `dx` has one entry per x tone, `dy` one per y tone. |
| `rx`, `ry`, `rz` | `sites` (a list of `[x, y]`), `theta` (radians) | Rotates the atom on each site by `theta`. |
| `cz` | none | One Rydberg pulse over the whole interaction zone: every two atoms within 3 µm get a CZ. |
| `measure` | none | Images the readout zone and reads every atom in it. Reading destroys the atom. |

`index` counts an AOD's tones on that axis in ascending order, from 0, as they stand just before the
drop. In the example, `store`'s y tones are 30, 36, 42, 48, so index 1 drops the row at y = 36.

## Timing rules

- One device does one thing at a time: two operations on the same AOD must not overlap. `cz` uses
  the Rydberg beam, `measure` the camera, and the rotations the gate AOD `g`.
- Operations on different devices may overlap: that is where a schedule gains speed.
- A duration must be at least what the machine needs ([rules.md](rules.md) gives each one). A longer
  one is allowed.
- When two operations end at the same instant, they take effect in file order.

## Moving an atom between devices

An atom changes device by a **handover**: the new device lights a spot over it while the old one lets
go, both ending at the same instant. Write the two operations with the same `start` and `duration`,
the one taking the atom first:

```json
{"op": "aod_on",    "start": 0.26, "duration": 150, "aod": "mov1", "x": [6, 12], "y": [36]},
{"op": "drop_tone", "start": 0.26, "duration": 150, "aod": "store", "axis": "y", "index": 1}
```

Setting atoms down is the reverse: the static AOD adds the tone under them while the moving AOD turns
off. Dropping a tone releases its whole row or column, so any other atom on it must have been taken
first, or it is lost.

## What the server answers

A malformed file is refused before anything runs, with every problem listed. A well-formed one is
replayed, and each broken rule comes back with its code, its time and what it involves; see
[rules.md](rules.md) for the codes.
