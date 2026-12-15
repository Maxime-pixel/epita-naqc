"""The competition: implement the course's benchmark circuits with the best schedules you can.

    import naqc_eval

    circuits = naqc_eval.benchmarks()            # name -> Benchmark: the MIMIQ circuit to implement
    naqc_eval.compete("ghz4", "ghz4.json", 3)    # checked, measured, replaces your ghz4 entry
    naqc_eval.ranking("ghz4", 3, by="fidelity")  # prints where everyone stands

    results = naqc_eval.simulate(naqc_eval.submit("ghz4.json", 3), nsamples=500, seed=1)
    naqc_eval.preview(results, "ghz4")           # where it would rank, without submitting it

A schedule counts for a benchmark when the server accepts it at the level, it measures every qubit,
and its gates prepare the benchmark's state (qubit q of the schedule is qubit q of the circuit, and
is measured into bit q; global phase does not matter).

Each benchmark has two rankings:
- duration: the schedule's length, from its start to the end of its last action; shorter wins;
- fidelity: the output fidelity of its noisy circuit, as report() shows it: the Hellinger fidelity of
  the noisy shots against the exact ideal distribution; higher wins. The server simulates a fixed
  number of shots with a fixed seed (benchmarks() gives them): simulate with the same ones and you
  get exactly the server's number. The largest benchmarks are ranked on duration only.
Ties go to the earlier entry.

Only schedules checked at level 2 or 3 take part; level 3 is the bonus. You have one entry per
benchmark: each schedule you submit replaces the previous one, even if it does worse, and records the
level it was checked at. The level-2 ranking lists every entry, with its level; the level-3 ranking
only the entries checked at level 3 (valid at level 3 means valid at level 2).
"""

from dataclasses import dataclass

import mimiqcircuits as mc
import numpy as np

from .client import ScheduleError, ServerError, _call, _circuit, _read
from .report import hellinger
from .simulate import simulate

STATE_FIDELITY = 1 - 1e-6       # the server's threshold for "prepares the benchmark's state"
LEVELS = (2, 3)                 # the competition's levels: 2 required, 3 the bonus


def _check_competition_level(level):
    if level not in LEVELS:
        raise ValueError(f"the competition takes schedules checked at level 2 or 3 (3 is the bonus), not {level!r}")


@dataclass(frozen=True)
class Benchmark:
    """A circuit to implement, and the rankings it takes part in ("duration", maybe "fidelity").
    shots and seed are the noisy simulation of the fidelity ranking."""

    description: str
    circuit: mc.Circuit
    rankings: tuple
    shots: int
    seed: int


@dataclass(frozen=True)
class Entry:
    """An entry of the competition: the level it was checked at, its duration and output fidelity
    (None for a benchmark ranked on duration only)."""

    level: int
    duration_us: float
    fidelity: float | None


@dataclass(frozen=True)
class Standing:
    """What compete and preview return: the schedule's entry, the entry it replaces (None for your
    first), its rank in each of the benchmark's rankings ("duration", "fidelity") and the number of
    entries in them, at the level it was checked at."""

    entry: Entry
    previous: Entry | None
    rank: dict
    entries: int
    messages: list


def benchmarks(*, server=None, token=None, timeout=60):
    """The benchmark circuits: name -> Benchmark."""
    body = _call("GET", "/v1/benchmarks", None, server, token, timeout)
    return {b["name"]: Benchmark(b["description"], _circuit(b["circuit"]), tuple(b["rankings"]),
                                 body["shots"], body["seed"]) for b in body["benchmarks"]}


def _entry(body):
    return Entry(body["level"], body["duration_us"], body["fidelity"])


def compete(benchmark, schedule, level=2, *, server=None, token=None, timeout=300):
    """Submit a schedule implementing a benchmark circuit. It replaces your entry for that benchmark.

    schedule is a path or JSON content, as for submit; level is the level it is checked and ranked
    at, 2 or 3. For a benchmark ranked by fidelity the server simulates it, which takes a few seconds.
    Raises ScheduleError when the schedule breaks a rule or does not implement the circuit; your
    entry then stays as it was.
    """
    _check_competition_level(level)
    body = _call("POST", f"/v1/benchmarks/{benchmark}/submit?level={level}", _read(schedule), server, token, timeout)
    previous = body["previous"]
    return Standing(entry=_entry(body), previous=_entry(previous) if previous else None, rank=body["rank"],
                    entries=body["entries"], messages=body["messages"])


def ranking(benchmark, level=2, by="duration", *, server=None, token=None, timeout=60, show=True):
    """A ranking of a benchmark at a level, by "duration" or "fidelity": every entry at level 2, the
    entries checked at level 3 at level 3; best first, as a list of dicts (rank, name, you, level, duration_us, fidelity,
    submitted). Printed unless show is False; your line is marked with >."""
    _check_competition_level(level)
    rows = _call("GET", f"/v1/benchmarks/{benchmark}/ranking?level={level}&by={by}", None, server, token,
                 timeout)["ranking"]
    if show:
        print(f"{benchmark}, level {level}, by {by}: {len(rows)} entries")
        print(f"     rank  {'name':24} level  {'duration':>12}  {'fidelity':>8}  submitted (UTC)")
        for r in rows:
            fidelity = "" if r["fidelity"] is None else f"{r['fidelity']:.5f}"
            print(f"  {'>' if r['you'] else ' '} {r['rank']:>4}  {r['name']:24} {r['level']:>5}  "
                  f"{r['duration_us']:>9.2f} us  {fidelity:>8}  {r['submitted'][:19]}")
    return rows


def preview(results, benchmark, level=None, *, server=None, token=None, timeout=60, show=True):
    """Where a schedule would rank if you submitted it, from what you already have: the Results of
    simulate, or the Submission of submit. Nothing is uploaded: only the ranking is downloaded.

    It runs the server's competition checks on this machine (every qubit measured, the benchmark's
    state prepared) and measures the schedule as the server does. For the fidelity ranking it reuses
    your results when they were simulated with the competition's shots and seed, and simulates again
    with them otherwise. level is the ranking to look at, by default the level the schedule was
    checked at (2 or 3). Returns a Standing whose previous is your entry in that ranking, which submitting
    would replace. Printed unless show is False. Raises ScheduleError when the schedule does not
    implement the benchmark.
    """
    submission = getattr(results, "submission", results)
    level = level or submission.level
    _check_competition_level(level)
    if submission.level and level > submission.level:
        raise ValueError(f"checked at level {submission.level}, the schedule cannot enter the level-{level} ranking")
    listed = benchmarks(server=server, token=token, timeout=timeout)
    if benchmark not in listed:
        raise ServerError(f"no benchmark {benchmark!r}: the benchmarks are {', '.join(listed)}")
    target = listed[benchmark]
    if problem := _mismatch(target.circuit, submission.ideal):
        raise ScheduleError([f"not an implementation of {benchmark}: {problem}"])

    duration_us = max((a.end_us for a in submission.timeline), default=0.0)
    fidelity = None
    if "fidelity" in target.rankings:
        if (getattr(results, "nsamples", None), getattr(results, "seed", None)) != (target.shots, target.seed):
            results = simulate(submission, nsamples=target.shots, seed=target.seed)
        fidelity = hellinger(results.ideal, results.noisy)

    rows = ranking(benchmark, level, server=server, token=token, timeout=timeout, show=False)
    mine = next((r for r in rows if r["you"]), None)
    others = [r for r in rows if not r["you"]]
    # Submitted now, it would come after the entries that do as well: they are older.
    rank = {"duration": 1 + sum(1 for r in others if r["duration_us"] <= duration_us)}
    if fidelity is not None:
        rank["fidelity"] = 1 + sum(1 for r in others if r["fidelity"] >= fidelity)
    standing = Standing(entry=Entry(level, duration_us, fidelity), previous=_entry(mine) if mine else None,
                        rank=rank, entries=len(others) + 1, messages=list(submission.messages))
    if show:
        print(f"{benchmark}, level {level}: would rank, among {standing.entries} entries,")
        print(f"  by duration  {rank['duration']:>4}   {duration_us:.2f} us")
        if fidelity is not None:
            print(f"  by fidelity  {rank['fidelity']:>4}   {fidelity:.5f}   ({target.shots} shots, seed {target.seed})")
        if mine:
            print(f"  it would replace your entry: {mine['duration_us']:.2f} us"
                  + ("" if mine["fidelity"] is None else f", fidelity {mine['fidelity']:.5f}"))
    return standing


def _mismatch(benchmark, ideal):
    """Why the ideal circuit does not implement the benchmark circuit, or None (the server's rules)."""
    n = benchmark.num_qubits()
    if ideal.num_qubits() > n:
        return f"the benchmark has {n} qubits, the schedule uses {ideal.num_qubits()}"
    measured = {q for i in ideal if isinstance(i.get_operation(), mc.Measure) for q in i.get_qubits()}
    if missing := [q for q in range(n) if q not in measured]:
        return f"qubits never measured: {', '.join(map(str, missing))}"
    fidelity = abs(np.vdot(_state(benchmark, n), _state(ideal, n))) ** 2
    if fidelity < STATE_FIDELITY:
        return f"the schedule prepares another state: fidelity {fidelity:.6f} with the benchmark's"
    return None


def _state(circuit, num_qubits):
    """The state vector the gates of a circuit prepare from |0...0>, measurements left out (Exaqt)."""
    import exaqt

    gates = mc.Circuit()
    for instruction in circuit:
        if not isinstance(instruction.get_operation(), mc.Measure):
            gates.push(instruction)
    state = exaqt.ExaqtState.zero(num_qubits)
    exaqt.evolve(state, gates)
    return state.q.amplitudes()
