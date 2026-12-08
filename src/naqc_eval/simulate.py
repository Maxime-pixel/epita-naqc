"""Sample the ideal and noisy circuits of a submission on this machine."""

from collections import Counter
from dataclasses import dataclass
import random

from .client import Submission


@dataclass
class Results:
    """Measured outcomes of a submission, as bitstrings (bit 0 first) mapped to counts.

    ideal and ideal_repeat sample the same ideal circuit with different seeds: how far apart they are
    is the error due to sampling alone, the floor under which noise cannot be measured.
    """

    submission: Submission
    nsamples: int
    seed: int
    ideal: Counter
    ideal_repeat: Counter
    noisy: Counter


def exaqt_sampler(circuit, nsamples, seed):
    """Sample a MIMIQ circuit with Exaqt, the local MIMIQ simulator. One bitstring per shot."""
    from exaqt import ExaqtQCS

    nbits = circuit.num_bits()
    result = ExaqtQCS().execute(circuit, nsamples=nsamples, seed=seed)
    return [state.to01().ljust(nbits, "0") for state in result.cstates]


def simulate(submission, *, nsamples=1000, seed=None, sampler=exaqt_sampler):
    """Sample the ideal circuit twice and the noisy circuit once, nsamples shots each.

    seed makes the run reproducible (random when None). sampler(circuit, nsamples, seed) returns one
    bitstring per shot; replace it to use another simulator.
    """
    if seed is None:
        seed = random.randrange(2**31)

    def run(circuit, offset):
        return Counter(sampler(circuit, nsamples, seed + offset))

    return Results(submission=submission, nsamples=nsamples, seed=seed,
                   ideal=run(submission.ideal, 0), ideal_repeat=run(submission.ideal, 1),
                   noisy=run(submission.noisy, 2))
