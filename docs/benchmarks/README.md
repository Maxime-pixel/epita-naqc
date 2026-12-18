# The benchmark circuits

The circuits of the competition, as MIMIQ protobuf files: load one with
`mimiqcircuits.Circuit.loadproto("ghz4.pb")`. They are the circuits `naqc_eval.benchmarks()`
returns, and the provided test cases of the grading.

| File | Qubits | Rankings | Circuit |
|---|---|---|---|
| `warmup.pb` | 2 | duration, fidelity | RX(pi/2) on both qubits, then CZ: what naqc-eval's docs/examples/bell.json does |
| `bell.pb` | 2 | duration, fidelity | Bell pair (\|00> + \|11>)/sqrt(2) |
| `ghz4.pb` | 4 | duration, fidelity | 4-qubit GHZ state |
| `ghz8.pb` | 8 | duration | 8-qubit GHZ state |
| `qft4.pb` | 4 | duration, fidelity | quantum Fourier transform of \|0101>, without the final swaps |
| `grover2.pb` | 2 | duration, fidelity | Grover search on 2 qubits: one iteration finds the marked \|11> |
| `bv4.pb` | 4 | duration, fidelity | Bernstein-Vazirani: 3 data qubits and an ancilla read the secret 101 in one query |
| `wstate3.pb` | 3 | duration, fidelity | W state (\|100> + \|010> + \|001>)/sqrt(3), with a controlled RY |
| `cluster5.pb` | 5 | duration, fidelity | linear cluster state on 5 qubits: H everywhere, then CZ between neighbours |
| `qpe3.pb` | 3 | duration, fidelity | exact phase estimation of P(pi/2): 2 counting qubits read the phase 1/4 |
| `qaoa3.pb` | 3 | duration, fidelity | one QAOA layer for MaxCut on a triangle (RZZ couplings) |
| `realamp4.pb` | 4 | duration, fidelity | RealAmplitudes ansatz: 4 qubits, 2 CX chains, fixed random RY angles |
| `qft3.pb` | 3 | duration, fidelity | quantum Fourier transform of \|100>, without the final swaps |
| `qaoa4.pb` | 4 | duration, fidelity | one QAOA layer for MaxCut on a 4-qubit ring |
| `su2_5.pb` | 5 | duration, fidelity | EfficientSU2 ansatz: 5 qubits, 2 circular CX layers, fixed random RY and RZ angles |
| `random5.pb` | 5 | duration, fidelity | random circuit: 5 qubits, 4 layers of random rotations and 2 CZs each |
| `grover3.pb` | 3 | duration, fidelity | Grover search on 3 qubits, marking \|101>: two Toffoli gates |
| `ghz16.pb` | 16 | duration | 16-qubit GHZ state, prepared in log depth: 4 layers of CX |
| `cluster12.pb` | 12 | duration | linear cluster state on 12 qubits: two layers of parallel CZs |
