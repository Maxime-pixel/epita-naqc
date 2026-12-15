"""Simulate the ideal and noisy circuits of a submission on this machine."""

from collections import Counter
from dataclasses import dataclass
import random

import mimiqcircuits as mc
import numpy as np

from .client import Submission


@dataclass
class Results:
    """Outcomes of a submission, as bitstrings (bit 0 first): ideal holds the exact probabilities of
    the ideal circuit, from its state vector, and noisy the counts of nsamples shots of the noisy
    one."""

    submission: Submission
    nsamples: int
    seed: int
    ideal: dict
    noisy: Counter


def exaqt_sampler(circuit, nsamples, seed):
    """Sample a MIMIQ circuit with Exaqt, the local MIMIQ simulator. One bitstring per shot."""
    from exaqt import ExaqtQCS

    nbits = circuit.num_bits()
    result = ExaqtQCS().execute(circuit, nsamples=nsamples, seed=seed)
    return [state.to01().ljust(nbits, "0") for state in result.cstates]


def exact_distribution(circuit):
    """Exact outcome probabilities of a noiseless circuit whose measurements all come last, from
    its state vector (Exaqt). Outcomes with probability under 1e-12 are left out."""
    import exaqt

    unitary, measured = mc.Circuit(), {}    # measured: bit -> the qubit read into it
    for instruction in circuit:
        op = instruction.get_operation()
        if isinstance(op, mc.Measure):
            (q,), (b,) = instruction.get_qubits(), instruction.get_bits()
            measured[b] = q
        elif measured.keys() and set(instruction.get_qubits()) & set(measured.values()):
            raise ValueError("a gate acts on a qubit after its measurement: no exact distribution")
        else:
            unitary.push(instruction)
    state = exaqt.ExaqtState.zero(circuit.num_qubits())
    exaqt.evolve(state, unitary)
    probabilities = np.abs(state.q.amplitudes()) ** 2
    index = np.arange(len(probabilities))
    outcome = np.zeros(len(probabilities), dtype=np.int64)
    for bit, qubit in measured.items():    # basis index bit q is qubit q
        outcome |= ((index >> qubit) & 1) << bit
    nbits = circuit.num_bits()
    return {"".join(str(k >> b & 1) for b in range(nbits)): float(p)
            for k, p in enumerate(np.bincount(outcome, weights=probabilities)) if p > 1e-12}


def simulate(submission, *, nsamples=1000, seed=None, sampler=exaqt_sampler):
    """The exact distribution of the ideal circuit, and nsamples shots of the noisy one.

    seed makes the run reproducible (random when None). sampler(circuit, nsamples, seed) returns one
    bitstring per shot; replace it to use another simulator. The exact distribution always uses
    Exaqt's state vector.
    """
    if seed is None:
        seed = random.randrange(2**31)
    return Results(submission=submission, nsamples=nsamples, seed=seed,
                   ideal=exact_distribution(submission.ideal),
                   noisy=Counter(sampler(submission.noisy, nsamples, seed)))
