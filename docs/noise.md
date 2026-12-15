# The noise model

The server turns a valid schedule into a noisy circuit with the rules below. They are what makes a
schedule accurate or not, so they are what your compiler trades against speed.

| Source | When | Channel | Probability |
|---|---|---|---|
| State preparation | once per qubit, at the start | bit flip (Pauli X) | 0.001 |
| Single-qubit gate | after each rotation | depolarizing | 0.001 |
| CZ | after each CZ | two-qubit depolarizing | 0.005 |
| Transport | each time a move carries an atom | atom loss | 0.00001 |
| Atom lifetime | all the time, on every qubit, busy or idle | atom loss | 1 − exp(−Δt / 10 s) |
| Dephasing | all the time, on every qubit, busy or idle | phase flip (Pauli Z) | (1 − exp(−(t₁² − t₀²) / (5 s)²)) / 2 |
| Readout | after each measurement | bit flip | 0.001 each way |

Time counts from the start of your schedule; loading the qubits beforehand is free. Dephasing grows
with the square of the elapsed time, so a long schedule pays more than proportionally for it.

What this means for a schedule:

- Every CZ costs five times a rotation: remove the ones you can.
- Every microsecond costs every qubit, working or waiting: overlap operations on different devices.
- A move costs little by itself, but it takes time, and time costs every qubit.
- The measurement takes 500 µs, the longest operation. Measure all qubits in one image when you can.

`naqc_eval.report` breaks the total error down by these sources.
