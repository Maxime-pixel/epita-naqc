# Changelog

## v0.2.2 (2026-12-18)

- `docs/benchmarks/`: the 19 competition circuits as `.pb` files, with a table of what each one is.
  The README and the workflow notebook load circuits from there; `docs/examples/ghz4.pb`, the same
  file, is gone.
- The documentation no longer mentions `NAQC_SERVER`: the course server is the default, and only
  `NAQC_TOKEN` needs setting.

## v0.2.1 (2026-12-18)

- README and workflow notebook: how to decompose a circuit with mimiqcircuits (`decompose`, then
  `ZYZRewrite`); replacing CX by CZ and rotations is left to the students.

## v0.2.0 (2026-12-17)

- **One validation instead of three levels.** The server checks every schedule against one set of
  rules (`docs/rules.md`): the former level 2's, plus the jerk cap on moves; rotations fire
  anywhere. `submit`, `compete`, `ranking`, `standings` and `preview` take no level, and
  `Submission` and `Entry` have no `level` field: `submit(path)`, `ranking(benchmark, by)`. The
  competition has one ranking per benchmark and criterion.
- `move_time(dx, dy)`: the shortest duration the server accepts for a move or sweep, to time moves
  without computing them. `docs/rules.md` explains it: d is the largest displacement along x or y,
  not the diagonal. The examples are timed with it.
- `docs/schedule-format.md`: `aod_off` sets atoms down into traps only; handing them to the other
  AOD's spots breaks the 2 µm spot separation.
- `standings`: your rank in every benchmark's rankings, printed and drawn with matplotlib;
  `ranking(..., plot=True)` draws a ranking, your entry highlighted. matplotlib is a dependency.
- atomdance is optional, `pip install "naqc-eval[animation]"`: it does not install everywhere.
  `examples/workflow.ipynb` leaves the animation commented out, with the instructions.
- A schedule may have up to 500 operations, instead of 200.

## v0.1.1 (2026-12-15)

- The README points to `naqc_eval.benchmarks()` for the list of benchmarks.
- CI mirrors `main` and the version tags to the public repository on GitHub.

## v0.1.0 (2026-12-15)

- The course server, https://naqc-lessons.qperfect.io, is the default: `NAQC_SERVER` is only
  needed for another one.
- `submit`, `simulate` and `report`: send a schedule to the course server, sample its ideal and noisy
  circuits locally with Exaqt, and print a speed and accuracy analysis.
- Schedule format (`docs/schedule-format.md`), the rules of the three levels (`docs/rules.md`) and a
  complete example (`docs/examples/bell.json`); `submit` takes the level.
- The noise model (`docs/noise.md`).
- `animate`: the schedule played out on the course machine with atomdance, with a Gantt chart.
- The competition: `benchmarks`, `preview`, `compete` and `ranking`.
- `examples/workflow.ipynb`, from a circuit to the ranking; `examples/check_schedule.py` and
  `examples/compete.py`; the example schedules of `docs/examples/` and the script writing them.
- A schedule has at most 200 operations (`docs/schedule-format.md`, `docs/rules.md`).
- The competition's fidelity ranking simulates 500 shots; `benchmarks()` gives the shots and seed.
- `mimiqcircuits` and `mimiq-exaqt` are pinned to the course server's versions (0.32.0 and 0.6.0), so
  that `simulate` with the competition's shots and seed gives the server's fidelity exactly. The
  lockfile resolves from PyPI.
