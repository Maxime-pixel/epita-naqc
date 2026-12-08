# naqc-eval

Client for the EPITA neutral-atom compilation project. You send the schedule your compiler produced to
the course server, which checks it against the hardware rules and returns two MIMIQ circuits: the
ideal one, and the same circuit with the noise your schedule causes. You simulate both on your own
machine and get an analysis of the schedule's speed and accuracy.

## Install

```sh
pip install git+<repository URL>
```

This installs `mimiqcircuits` and Exaqt, the local MIMIQ simulator.

## Use

```python
import naqc_eval

# The server checks the schedule and returns its circuits. Set NAQC_SERVER and NAQC_TOKEN (your
# group's token) in the environment, or pass server= and token=.
# The second argument is the level of checking, 1 to 3 (docs/rules.md).
try:
    submission = naqc_eval.submit("schedule.json", 1)
except naqc_eval.ScheduleError as error:
    print(error.messages)       # which hardware rule the schedule breaks
    raise

# Samples the ideal circuit twice and the noisy circuit once, on this machine. A fixed seed makes
# runs comparable when you change your compiler.
results = naqc_eval.simulate(submission, nsamples=2000, seed=1)

# Prints the duration, where the time goes (moves, gates, readout), how parallel the gates and moves
# are, how long qubits sit idle, which noise source costs the most, and the fidelity of the noisy
# outcomes compared with the sampling floor.
naqc_eval.report(results)
```

To use another simulator, pass `sampler=f` to `simulate`, where `f(circuit, nsamples, seed)` returns
one bitstring per shot, bit 0 first.

## Writing a schedule

[docs/schedule-format.md](docs/schedule-format.md) describes the machine and the JSON your compiler
writes, and [docs/examples/bell.json](docs/examples/bell.json) is a complete example.
[docs/rules.md](docs/rules.md) lists what each level checks, the machine times and the error codes,
and [docs/noise.md](docs/noise.md) the noise your schedule is judged with.

## Server contract

`naqc_eval/client.py` documents the request and the response the server must follow.

## Development

```sh
uv sync
uv run pytest -q
```
