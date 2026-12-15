"""Human-readable analysis of a simulated submission: where the time goes and where the errors come from."""

from collections import defaultdict
from math import log, prod, sqrt
import sys

import mimiqcircuits as mc

# Noise channel -> the error source it models in the server's noise rules.
_SOURCES = ("1q gate errors", "2q gate errors", "atom loss (moves and time)", "dephasing",
            "state preparation", "readout", "other noise")


def report(results, file=None):
    """Print the analysis of simulate()'s results."""
    print(format_report(results), file=file or sys.stdout)


def format_report(results):
    """The analysis printed by report(), as text."""
    submission = results.submission
    timeline = submission.timeline
    lines = []
    out = lines.append
    for message in submission.messages:
        out(f"server: {message}")

    start = min((a.start_us for a in timeline), default=0.0)
    duration = max((a.end_us for a in timeline), default=0.0) - start
    by_kind = defaultdict(list)
    for action in timeline:
        by_kind[action.kind].append(action)

    out("Schedule")
    out(f"  duration                 {duration:12.3f} µs")
    out(f"  actions                  {len(timeline):12d}   "
        + ", ".join(f"{kind} {len(by_kind[kind])}" for kind in ("1q", "2q", "move", "measure", "other")))

    out("Time use (share of the duration with at least one such action running)")
    for kind, label in (("move", "moves"), ("2q", "2q gates"), ("1q", "1q gates"), ("measure", "measurement")):
        busy = busy_time((a.start_us, a.end_us) for a in by_kind[kind])
        out(f"  {label:24} {busy:12.3f} µs  {_share(busy, duration)}")

    out("Gates and moves (a layer = actions starting together)")
    one_q = sum(len(a.qubits) for a in by_kind["1q"])
    two_q = sum(len(a.qubits) // 2 for a in by_kind["2q"])
    _layers(out, "single-qubit gates", one_q, by_kind["1q"])
    _layers(out, "two-qubit gates", two_q, by_kind["2q"])
    _layers(out, "moves", len(by_kind["move"]), by_kind["move"])
    if by_kind["move"]:
        mean = sum(a.duration_us for a in by_kind["move"]) / len(by_kind["move"])
        out(f"  {'mean move duration':24} {mean:12.3f} µs")
    out(f"  {'measurements':24} {sum(len(a.qubits) for a in by_kind['measure']):12d}")

    idle = qubit_idle(timeline, submission.ideal.num_qubits(), start, duration)
    if idle:
        worst = max(idle, key=idle.get)
        out("Qubit idle time (atom loss and dephasing also act on idle atoms)")
        out(f"  {'mean idle share':24} {_share(sum(idle.values()) / len(idle), 1)}")
        out(f"  {'most idle qubit':24} {'q' + str(worst):>12}   {_share(idle[worst], 1)}")

    budget = error_budget(submission.noisy)
    total = prod(p for _, p in budget.values())
    out("Error budget (from the noisy circuit: probability that no error of this kind occurs)")
    for source in _SOURCES:
        if source in budget:
            count, p = budget[source]
            out(f"  {source:28} {count:8d} channels   P(no error) {p:.4f}")
    out(f"  {'all sources':28} {'':17}   P(no error) {total:.4f}   (rough success estimate)")
    if total < 1:
        worst = min(budget, key=lambda s: budget[s][1])
        out(f"  largest source: {worst}, {_share(log(budget[worst][1]) / log(total), 1)} of the total error")

    fidelity = hellinger(results.ideal, results.noisy)
    threshold = sampling_threshold(results.ideal, results.nsamples)
    out(f"Simulation ({results.nsamples} noisy shots, seed {results.seed})")
    out(f"  {'fidelity noisy vs ideal':28} {fidelity:.4f}   (Hellinger fidelity, noisy shots vs exact ideal)")
    out(f"  {'sampling threshold':28} {threshold:.4f}   (a noiseless run reaches it 99% of the time)")
    if fidelity >= threshold:
        out("  within sampling noise: increase nsamples to measure the effect of noise")
    else:
        out("  lowered by the noise")
    out("  top outcomes                ideal     noisy   (ideal: exact, from the state vector)")
    ideal, noisy = results.ideal, results.noisy
    for outcome in sorted(ideal.keys() | noisy.keys(), key=lambda k: (-ideal.get(k, 0), -noisy[k]))[:8]:
        out(f"    {outcome:24} {_share(ideal.get(outcome, 0), 1):>8}  {_share(noisy[outcome], results.nsamples):>8}")
    return "\n".join(lines)


def busy_time(intervals):
    """Length of the union of (start, end) intervals."""
    total, reach = 0.0, None
    for start, end in sorted(intervals):
        if reach is None or start > reach:
            total += end - start
            reach = end
        elif end > reach:
            total += end - reach
            reach = end
    return total


def qubit_idle(timeline, num_qubits, start, duration):
    """Share of the duration each qubit spends in no action, by qubit index."""
    if duration <= 0:
        return {}
    spans = defaultdict(list)
    for action in timeline:
        for qubit in set(action.qubits):
            spans[qubit].append((action.start_us, action.end_us))
    qubits = set(range(num_qubits)) | set(spans)
    return {q: 1 - busy_time(spans[q]) / duration for q in sorted(qubits)}


def error_budget(circuit):
    """Error source -> (number of channels, probability that none of them fires)."""
    budget = {}
    for instruction in circuit:
        op = instruction.get_operation()
        if isinstance(op, mc.Gate) or isinstance(op, mc.Measure):
            continue
        params = [float(p) for p in op.getparams()]
        if isinstance(op, mc.Depolarizing):
            source = "1q gate errors" if op.num_qubits == 1 else "2q gate errors"
        elif isinstance(op, mc.Loss):
            source = "atom loss (moves and time)"
        elif isinstance(op, mc.PauliZ):
            source = "dephasing"
        elif isinstance(op, mc.PauliX):
            source = "state preparation"
        elif isinstance(op, mc.ReadoutErr):
            source, params = "readout", [sum(params) / 2]  # average of the 0->1 and 1->0 flips
        elif params:
            source = "other noise"
        else:
            continue  # barriers and other instructions that carry no error
        count, p = budget.get(source, (0, 1.0))
        budget[source] = (count + 1, p * (1 - params[0]))
    return budget


def sampling_threshold(ideal, shots):
    """The Hellinger fidelity a noiseless run of `shots` shots reaches 99% of the time (its 1st
    percentile), from the exact ideal probabilities alone. For large shot counts,
    8 shots (1 - sqrt(F)) follows a chi-squared law with k - 1 degrees of freedom, k the outcomes of
    non-zero probability, so F = (1 - chi2_0.99(k - 1) / (8 shots))^2. The percentile uses the
    Wilson-Hilferty approximation, as the Sunrise demo does."""
    k = sum(1 for p in ideal.values() if p > 1e-12)
    if k < 2:
        return 1.0                       # one possible outcome: every run gets it
    nu, z = k - 1, 2.3263                # z: the standard normal's 99th percentile
    a = 2 / (9 * nu)
    chi2 = nu * (1 - a + z * sqrt(a)) ** 3
    x = 1 - chi2 / (8 * shots)
    return x * x if x > 0 else 0.0


def hellinger(first, second):
    """Hellinger fidelity of two outcome histograms: 1 when identical, 0 when disjoint."""
    n1, n2 = sum(first.values()), sum(second.values())
    if not n1 or not n2:
        return 0.0
    return sum(sqrt(first[k] / n1 * second.get(k, 0) / n2) for k in first) ** 2


def _layers(out, label, count, actions):
    layers = len({round(a.start_us, 9) for a in actions})
    per = f"in {layers} layers, {count / layers:.1f} per layer" if layers else ""
    out(f"  {label:24} {count:12d}   {per}")


def _share(part, whole):
    return f"{100 * part / whole:5.1f}%" if whole else "    —"
