"""The competition: implement the course's benchmark circuits with the best schedules you can.

    import naqc_eval

    circuits = naqc_eval.benchmarks()            # name -> Benchmark: the MIMIQ circuit to implement
    naqc_eval.compete("ghz4", "ghz4.json")       # checked, measured, replaces your ghz4 entry
    naqc_eval.ranking("ghz4", by="fidelity")     # prints where everyone stands
    naqc_eval.ranking("ghz4", plot=True)         # and draws it, your entry in blue
    naqc_eval.standings()                        # your rank in every benchmark, printed and drawn

    results = naqc_eval.simulate(naqc_eval.submit("ghz4.json"), nsamples=500, seed=1)
    naqc_eval.preview(results, "ghz4")           # where it would rank, without submitting it

A schedule counts for a benchmark when the server accepts it, it measures every qubit,
and its gates prepare the benchmark's state (qubit q of the schedule is qubit q of the circuit, and
is measured into bit q; global phase does not matter).

Each benchmark has two rankings:
- duration: the schedule's length, from its start to the end of its last action; shorter wins;
- fidelity: the output fidelity of its noisy circuit, as report() shows it: the Hellinger fidelity of
  the noisy shots against the exact ideal distribution; higher wins. The server simulates a fixed
  number of shots with a fixed seed (benchmarks() gives them): simulate with the same ones and you
  get exactly the server's number. The largest benchmarks are ranked on duration only.
Ties go to the earlier entry.

You have one entry per benchmark: each schedule you submit replaces the previous one, even if it does
worse.
"""

from dataclasses import dataclass

import mimiqcircuits as mc
import numpy as np

from .client import ScheduleError, ServerError, _call, _circuit, _read
from .report import hellinger
from .simulate import simulate

YOU, OTHERS = "#257de0", "#c4c4c4"   # chart colors: your entry, everyone else's
STATE_FIDELITY = 1 - 1e-6       # the server's threshold for "prepares the benchmark's state"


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
    """An entry of the competition: its duration and output fidelity (None for a benchmark ranked on
    duration only)."""

    duration_us: float
    fidelity: float | None


@dataclass(frozen=True)
class Standing:
    """What compete and preview return: the schedule's entry, the entry it replaces (None for your
    first), its rank in each of the benchmark's rankings ("duration", "fidelity") and the number of
    entries in them."""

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
    return Entry(body["duration_us"], body["fidelity"])


def compete(benchmark, schedule, *, server=None, token=None, timeout=300):
    """Submit a schedule implementing a benchmark circuit. It replaces your entry for that benchmark.

    schedule is a path or JSON content, as for submit. For a benchmark ranked by fidelity the server simulates it, which takes a few seconds.
    Raises ScheduleError when the schedule breaks a rule or does not implement the circuit; your
    entry then stays as it was.
    """
    body = _call("POST", f"/v1/benchmarks/{benchmark}/submit", _read(schedule), server, token, timeout)
    previous = body["previous"]
    return Standing(entry=_entry(body), previous=_entry(previous) if previous else None, rank=body["rank"],
                    entries=body["entries"], messages=body["messages"])


def ranking(benchmark, by="duration", *, server=None, token=None, timeout=60, show=True, plot=False):
    """A ranking of a benchmark, by "duration" or "fidelity": every entry, best first, as a list of
    dicts (rank, name, you, duration_us, fidelity, submitted). Printed unless show is False; your line is marked with >. With plot, also drawn with
    matplotlib: one bar per entry, best at the top, yours in blue."""
    rows = _call("GET", f"/v1/benchmarks/{benchmark}/ranking?by={by}", None, server, token,
                 timeout)["ranking"]
    if show:
        print(f"{benchmark}, by {by}: {len(rows)} entries")
        print(f"     rank  {'name':24} {'duration':>12}  {'fidelity':>8}  submitted (UTC)")
        for r in rows:
            fidelity = "" if r["fidelity"] is None else f"{r['fidelity']:.5f}"
            print(f"  {'>' if r['you'] else ' '} {r['rank']:>4}  {r['name']:24} "
                  f"{r['duration_us']:>9.2f} us  {fidelity:>8}  {r['submitted'][:19]}")
    if plot:
        _plot_ranking(benchmark, by, rows)
    return rows


def _plot_ranking(benchmark, by, rows):
    import matplotlib.pyplot as plt

    key, unit = {"duration": ("duration_us", "duration (µs), shorter is better"),
                 "fidelity": ("fidelity", "output fidelity, higher is better")}[by]
    fig, ax = plt.subplots(figsize=(7, 0.6 + 0.3 * max(len(rows), 1)), layout="constrained")
    labels = [f"{r['rank']}. {r['name']}" for r in rows]
    ax.barh(labels, [r[key] for r in rows], color=[YOU if r["you"] else OTHERS for r in rows])
    for y, r in enumerate(rows):
        if r["you"]:                    # your value, at the end of your bar
            ax.annotate(f"{r[key]:.2f}" if by == "duration" else f"{r[key]:.4f}", (r[key], y),
                        xytext=(4, 0), textcoords="offset points", va="center")
    ax.invert_yaxis()                   # rank 1 at the top
    ax.set_xlabel(unit)
    ax.set_title(f"{benchmark}: {len(rows)} entries", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    plt.show()


def standings(*, server=None, token=None, timeout=60, show=True, plot=True):
    """Your rank in every benchmark's rankings, as a list of dicts (benchmark, by, rank,
    entries, duration_us, fidelity); rank and your numbers are None where you have no entry. Printed
    unless show is False and drawn with matplotlib unless plot is False: one row per benchmark, the
    grey bar spans its entries and the blue dot is you."""
    rows = []
    for name, b in benchmarks(server=server, token=token, timeout=timeout).items():
        for by in b.rankings:
            board = ranking(name, by, server=server, token=token, timeout=timeout, show=False)
            mine = next((r for r in board if r["you"]), {})
            rows.append({"benchmark": name, "by": by, "rank": mine.get("rank"), "entries": len(board),
                         "duration_us": mine.get("duration_us"), "fidelity": mine.get("fidelity")})
    if show:
        print(f"your standings (rank / entries; - where you have no entry)")
        print(f"  {'benchmark':12} {'by duration':>12} {'by fidelity':>12}")
        for name in dict.fromkeys(r["benchmark"] for r in rows):
            cells = {r["by"]: "-" if r["rank"] is None else f"{r['rank']} / {r['entries']}"
                     for r in rows if r["benchmark"] == name}
            print(f"  {name:12} {cells['duration']:>12} {cells.get('fidelity', ''):>12}")
    if plot:
        _plot_standings(rows)
    return rows


def _plot_standings(rows):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    names = list(dict.fromkeys(r["benchmark"] for r in rows))
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(9, 0.8 + 0.32 * len(names)), layout="constrained")
    for ax, by in zip(axes, ("duration", "fidelity")):
        for y, name in enumerate(names):
            r = next((r for r in rows if r["benchmark"] == name and r["by"] == by), None)
            if r is None:               # not ranked this way
                continue
            ax.plot([1, max(r["entries"], 1)], [y, y], color=OTHERS, linewidth=6, solid_capstyle="round")
            if r["rank"] is not None:
                ax.plot(r["rank"], y, "o", color=YOU, markersize=8)
                ax.annotate(f"{r['rank']}/{r['entries']}", (r["rank"], y), xytext=(8, 0),
                            textcoords="offset points", va="center", fontsize=8)
        ax.set_title(f"by {by}", loc="left")
        ax.set_xlabel("rank (1 is best)")
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlim(0.5, max([r["entries"] for r in rows] + [1]) + 1.5)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_yticks(range(len(names)), names)
    axes[0].invert_yaxis()
    fig.suptitle("Your standings", x=0.01, ha="left")
    plt.show()


def preview(results, benchmark, *, server=None, token=None, timeout=60, show=True):
    """Where a schedule would rank if you submitted it, from what you already have: the Results of
    simulate, or the Submission of submit. Nothing is uploaded: only the ranking is downloaded.

    It runs the server's competition checks on this machine (every qubit measured, the benchmark's
    state prepared) and measures the schedule as the server does. For the fidelity ranking it reuses
    your results when they were simulated with the competition's shots and seed, and simulates again
    with them otherwise. Returns a Standing whose previous is your entry, which submitting would
    replace. Printed unless show is False. Raises ScheduleError when the schedule does not
    implement the benchmark.
    """
    submission = getattr(results, "submission", results)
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

    rows = ranking(benchmark, server=server, token=token, timeout=timeout, show=False)
    mine = next((r for r in rows if r["you"]), None)
    others = [r for r in rows if not r["you"]]
    # Submitted now, it would come after the entries that do as well: they are older.
    rank = {"duration": 1 + sum(1 for r in others if r["duration_us"] <= duration_us)}
    if fidelity is not None:
        rank["fidelity"] = 1 + sum(1 for r in others if r["fidelity"] >= fidelity)
    standing = Standing(entry=Entry(duration_us, fidelity), previous=_entry(mine) if mine else None,
                        rank=rank, entries=len(others) + 1, messages=list(submission.messages))
    if show:
        print(f"{benchmark}: would rank, among {standing.entries} entries,")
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
