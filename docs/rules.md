# Rules of the course machine

The server checks a schedule at one of three levels. Every level has the same machine, the same
[schedule format](schedule-format.md) and replays a schedule the same way; a higher level only adds
checks. So a schedule valid at level 3 is valid at levels 1 and 2, and one valid at level 2 is valid
at level 1.

Each rule names the code the server reports when a schedule breaks it.

## Level 1: the rules of the game

| Rule | Code |
|---|---|
| Only the operations of the format exist; rotations take one angle. | refused before running |
| `cz` acts on pairs within 3 µm, in the interaction zone only. | `operation.region`, `operation.distance.*` |
| `measure` reads the readout zone only. | `image.outside_zone` |
| Static AODs (`store`, `ent`, `read`) never move. | `motion.fixed` |
| An AOD is not turned on while it is on, nor off while it is off. | `occ.*` |
| No atom is ever lost, for example by dropping a tone it sits on. | `occ.atom_lost` |
| A rotation targets a site that holds an atom. | `operation.empty_site` |
| Every operation lasts at least its machine time (below). | `timing.*`, `speed` |

Machine times, in µs:

| Operation | Time |
|---|---|
| `aod_on`, `aod_off`, `add_tone`, `drop_tone` | 150 |
| `rx`, `ry`, `rz` by θ | \|θ\| / 2π |
| `cz` | 0.35 |
| `measure` | 20 000 |
| `move`, `sweep` over d µm (the longest distance a spot travels) | 3 d (below) |

A move follows a smooth S-shaped speed curve (constant jerk), whose peak speed is 1.5 times its
average. The peak is capped at 0.5 µm/µs, so a move over d µm takes at least 1.5 d / 0.5 = 3 d µs.

## Level 2: collisions and proximity

Level 1, plus:

| Rule | Code |
|---|---|
| Two lit spots, of any AODs, stay at least 2 µm apart. | `keepout.aodspot_aodspot` |
| Two tones of one AOD stay at least 2 µm apart and never cross. | `tone_separation`, `tone_crossing` |
| Tones stay between 0 and 75 µm. | `tone_range` |
| Everything stays inside x 0–40, y 0–75. | `field_of_view` |
| Two pairs entangled by the same `cz` pulse stay at least 6 µm apart. | `operation.isolation` |
| A `cz` pulse lights no atom it does not entangle (no lone atom in the interaction zone). | `operation.unaddressed` |

The first rule is why the example drops the tones of the interaction slot before carrying atoms
there, and adds them back to set the atoms down.

## Level 3: an aQCess-like machine

Level 2, plus:

| Rule | Code |
|---|---|
| Rotations fire in the storage zone only. | `operation.region` |
| Moves respect aQCess's jerk cap (below). | `jerk` |

A move or sweep over d µm then takes at least

```latex
T(d) = \max\left(3\,d,\ \left(\frac{12\,d}{J}\right)^{1/3}\right)\ \mu s, \qquad J = \frac{12 \times 110}{200^3}\ \mu m/\mu s^3
```

The first term is the speed cap of every level; the second is the jerk cap, the one that matters for
moves under 52 µm: 3 µm takes 60.2 µs, 18 µm 109.4 µs, 110 µm 330 µs.
