# Changelog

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
