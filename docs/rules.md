# Rules of the course machine

The server checks every schedule against every rule below, on the machine and in the
[schedule format](schedule-format.md) described there. A schedule that breaks one is refused, with a
message per problem naming the rule's code, when it happened and what it involves.

## Operations

| Rule | Code |
|---|---|
| Only the operations of the format exist; rotations take one angle. | refused before running |
| A schedule has at most 500 operations. | refused before running |
| `cz` acts on pairs within 3 µm, sitting on interaction traps. | `operation.region`, `operation.distance.*` |
| A `cz` pulse lights no atom it does not entangle (no lone atom in the interaction zone). | `operation.unaddressed` |
| Two pairs entangled by the same `cz` pulse stay at least 4 µm apart. | `operation.isolation` |
| `measure` reads the readout zone only. | `image.outside_zone` |
| A rotation targets a site that holds an atom. | `operation.empty_site` |
| An AOD is not turned on while it is on. | `occ.already_on` |
| No atom is ever lost, for example by dropping a tone it sits on. | `occ.atom_lost` |
| Every operation lasts at least its machine time (below). | `timing.*`, `speed`, `jerk` |

The two atoms of an interaction slot are exactly 2 µm apart, within the 3 µm CZ range. Slots are 4 µm
apart, so every slot of a row can fire in the same pulse.

## Collisions and proximity

| Rule | Code |
|---|---|
| Two atoms stay at least 2 µm apart, at every instant of every move. | `keepout.atom_atom` |
| Two lit spots, of any AODs, stay at least 2 µm apart. | `keepout.aodspot_aodspot` |
| Two tones of one AOD stay at least 2 µm apart and never cross. | `tone_separation`, `tone_crossing` |
| Tones stay between 0 and 90 µm. | `tone_range` |
| Everything stays inside x 0–56, y 0–90. | `field_of_view` |

The first rule is why the example steps between the storage columns before carrying atoms up or down:
straight up a column, a carried atom would pass through the atoms waiting there. The two atoms of an
interaction slot are exactly 2 µm apart, which is allowed.

## Machine times

In µs:

| Operation | Time |
|---|---|
| `aod_on`, `aod_off`, `add_tone`, `drop_tone` | 150 |
| `rx`, `ry`, `rz` by θ | \|θ\| / 2π |
| `cz` | 0.35 |
| `measure` | 500 |
| `move`, `sweep` | `naqc_eval.move_time(dx, dy)` (below) |

A longer duration is always allowed.

### Moves

**Time your moves with `naqc_eval.move_time(dx, dy)`**: it returns the shortest duration the server
accepts for a `move` or `sweep` with those fields, rounded up to the nanosecond. For a sweep, pass the
lists of the operation; from position (x0, y0) to (x1, y1), pass `x1 - x0, y1 - y0`.

```python
import naqc_eval

naqc_eval.move_time(3, 0)            # 60.202 µs: 3 µm along x
naqc_eval.move_time(-6, 42)          # 145.094 µs: the larger displacement, 42 µm along y, sets the time
naqc_eval.move_time([3, -1], [0])    # a sweep: its tones move 3 and 1 µm, so 60.202 µs
```

Where the number comes from, if you are curious: a move follows a smooth S-shaped curve
([schedule-format.md](schedule-format.md) gives it), along x and y at once. Its speed and its jerk
(the rate of change of its acceleration) are capped on each axis, as on QPerfect's aQCess machine. With
d the largest displacement along x or y over all the tones (not the diagonal), the move takes at least

$$
T(d) = \max\left(3\,d,\ \left(\frac{12\,d}{J}\right)^{1/3}\right)\ \mu\text{s}, \qquad J = \frac{12 \times 110}{200^3}\ \mu\text{m}/\mu\text{s}^3
$$

The first term is the speed cap: the peak speed, 1.5 d / T, stays under 0.5 µm/µs. The second is the
jerk cap, the one that matters for moves under 52 µm: 3 µm takes 60.2 µs, 18 µm 109.4 µs, 110 µm
330 µs. A move too fast is refused with the code `speed` or `jerk`.
