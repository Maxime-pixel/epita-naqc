# naqc-eval

Client for the EPITA neutral-atom compilation project. Your compiler turns a quantum circuit into a
schedule: every operation of the course machine, timed. With this package you:

- send the schedule to the course server, which checks it against the machine's rules and returns
  two MIMIQ circuits: the ideal one, and the same circuit with the noise your schedule causes;
- simulate both on your own machine and get an analysis of the schedule's speed and accuracy;
- watch the schedule play out, as an animation;
- enter the competition on the course's benchmark circuits.

**Start with [examples/workflow.ipynb](examples/workflow.ipynb)**: it walks through the whole
workflow on GHZ-4, from the circuit to the ranking, with a fixed schedule standing in for your
compiler.

## Install

```sh
pip install git+https://github.com/Maxime-pixel/epita-naqc
```

This installs `mimiqcircuits`, Exaqt (the local MIMIQ simulator) and matplotlib (the ranking
charts). The animations need atomdance, an optional dependency that does not install everywhere
(on Windows, notably):

```sh
pip install "naqc-eval[animation] @ git+https://github.com/Maxime-pixel/epita-naqc"
```

Exporting an animation as a video also needs [ffmpeg](https://ffmpeg.org).

Set `NAQC_TOKEN` to the personal token you received by email, or pass `token=` to every call. The
client talks to the course server, https://naqc-lessons.qperfect.io.

## The machine and the schedule format

The course machine holds atoms in fixed traps, in three zones (storage, interaction, readout), and
moves them with two AODs, `mov1` and `mov2`, that pick atoms up, carry them and set them down. A CZ
pulse entangles the pairs sitting in the interaction zone's traps; rotations fire on any atom; the
readout images the readout zone.

- [docs/schedule-format.md](docs/schedule-format.md): the machine, and the JSON your compiler writes.
- [docs/rules.md](docs/rules.md): every rule the server checks, the machine times and the error
  codes.
- [docs/noise.md](docs/noise.md): the noise your schedule is judged with.
- [docs/examples/](docs/examples/): `bell.json`, a complete schedule to read alongside the format;
  `bell_too_fast.json`, the same with moves too fast, which the server refuses; `ghz4_slow.json`, a correct but
  deliberately slow GHZ-4. `make_examples.py` writes the schedules,
  with helpers you can borrow.
- [docs/benchmarks/](docs/benchmarks/): the 19 circuits of the competition as `.pb` files, the provided
  test cases of the grading, with a table of what each one is.

## Check a schedule

```python
import naqc_eval

# The server checks the schedule against every rule (docs/rules.md) and returns its circuits.
try:
    submission = naqc_eval.submit("schedule.json")
except naqc_eval.ScheduleError as error:
    print(error.messages)       # which rule the schedule breaks, when, and what it involves
    raise

# Computes the ideal distribution exactly from the state vector and samples the noisy circuit, on
# this machine. A fixed seed makes runs comparable when you change your compiler.
results = naqc_eval.simulate(submission, nsamples=2000, seed=1)

# Prints the duration, where the time goes (moves, gates, readout), how parallel the gates and moves
# are, how long qubits sit idle, which noise source costs the most, and the fidelity of the noisy
# outcomes against the sampling threshold, the fidelity a noiseless run reaches 99% of the time.
naqc_eval.report(results)
```

To use another simulator, pass `sampler=f` to `simulate`, where `f(circuit, nsamples, seed)` returns
one bitstring per shot, bit 0 first.

From the command line: `uv run python examples/check_schedule.py docs/examples/bell.json`.

## Decompose a circuit

The machine runs `rx`, `ry`, `rz` and `cz` only. mimiqcircuits already does most of the rewriting:
use its two functions below, and write the one missing step yourself.

```python
import mimiqcircuits as mc

circuit = mc.Circuit.loadproto("docs/benchmarks/ghz4.pb")

# Given: any gate (H, Toffoli, SWAP, QFT...) into GateU, an arbitrary single-qubit gate, and GateCX.
circuit = mc.decompose(circuit)

# Given: each GateU into RZ · RY · RZ. CX gates and measurements are left as they are.
circuit = mc.decompose(circuit, mc.RuleBasis(mc.ZYZRewrite()))

# Your part: replace each GateCX by a GateCZ and single-qubit rotations (rx, ry, rz).
```

Check your rewriting on small circuits: global phases do not matter, relative phases do. The result
is correct but long. Every rotation costs time and error, so simplifying it (merging consecutive
rotations, cancelling the ones that undo each other) is part of the work.

## Time your moves

Of all the machine times, a move's is the hard one to compute: it depends on the distance through a
speed cap and a jerk cap. `naqc_eval.move_time(dx, dy)` gives it, the shortest duration the server
accepts for a `move` or `sweep` with those fields, so that you can focus on the compilation:

```python
naqc_eval.move_time(3, 0)                # 60.202 µs: 3 µm along x
naqc_eval.move_time([3, -1], [42])       # a sweep: one displacement per tone
naqc_eval.move_time(x1 - x0, y1 - y0)    # from (x0, y0) to (x1, y1)
```

[docs/rules.md](docs/rules.md) gives the formula behind it.

## Watch a schedule

`naqc_eval.animate` draws a schedule with [atomdance](https://pypi.org/project/atomdance/): the
zones and traps, the atoms, the AODs carrying them, the gates and the readout, with a Gantt chart of
every device.

```python
scene = naqc_eval.animate("docs/examples/ghz4_slow.json")
viewer = scene.show()              # a window to play, pause and scrub; keep `viewer`, or it closes
scene.seek(1113.7)                 # µs: the first CZ pulse
scene.save_png("first_cz.png")     # the picture at the cursor
scene.export_video("ghz4.mp4", duration=8260.0)    # the first 8260 µs, before the readout; needs ffmpeg
```

It replays the schedule on its own and checks nothing: it also draws a schedule the server would
refuse, and the server's answer is the reference. `src/naqc_eval/animation.py` is a commented example
of atomdance, to start from when you build your own views.

## The competition

The benchmark circuits are in [docs/benchmarks/](docs/benchmarks/), one `.pb` file each, with a table
of what each one is: `warmup` (what `docs/examples/bell.json` does, to try the competition before
your compiler works), then 18 circuits after MQT Bench's, from a Bell pair to Grover search. Load
them from there. `naqc_eval.benchmarks()` gives the same circuits from the server, with how each is
ranked and the shots and seed of the fidelity ranking. Compile them and submit your schedules: the
server keeps one entry per student and benchmark, your latest schedule, and ranks everyone's.

```python
import mimiqcircuits as mc
import naqc_eval

circuit = mc.Circuit.loadproto("docs/benchmarks/qft4.pb")   # one benchmark, from its file
info = naqc_eval.benchmarks()           # name -> Benchmark: its circuit, rankings, shots and seed

# Checked like submit, then the server checks that its gates prepare the benchmark's state. It
# replaces your entry for that benchmark, even if it does worse than the previous one.
standing = naqc_eval.compete("warmup", "docs/examples/bell.json")
print(standing.entry, standing.rank)    # duration and fidelity, and the rank in each ranking

naqc_eval.ranking("warmup", by="duration")      # every entry, best first; yours marked >
naqc_eval.ranking("warmup", by="fidelity")
naqc_eval.ranking("warmup", plot=True)          # drawn: one bar per entry, yours in blue
naqc_eval.standings()                           # your rank in every benchmark, printed and drawn

# Where a schedule would rank, without submitting it. Simulated with the competition's shots and
# seed, your results give exactly the server's fidelity; preview simulates again otherwise.
b = circuits["warmup"]
results = naqc_eval.simulate(naqc_eval.submit("my_schedule.json"), nsamples=b.shots, seed=b.seed)
naqc_eval.preview(results, "warmup")
```

Each benchmark has two rankings:

- by **duration**: the shortest schedule wins;
- by **fidelity**: the highest output fidelity wins, the Hellinger fidelity of the noisy shots
  against the exact ideal distribution, as `report()` shows it, from a fixed number of shots and a
  fixed seed. The largest benchmarks are ranked on duration only, since simulating them at every
  upload would take too long.

`src/naqc_eval/competition.py` gives the exact rules.

From the command line: `examples/compete.py` lists the benchmarks, or submits a schedule and shows
the rankings; `examples/check_schedule.py --benchmark <name>` previews a schedule's rank.

## Server contract

`src/naqc_eval/client.py` documents the request and the response of `submit`; naqc-server's
`server.py` documents every route.

## Development

```sh
uv sync
uv run pytest -q
uv run python docs/examples/make_examples.py     # after a change to the machine or the examples
```
