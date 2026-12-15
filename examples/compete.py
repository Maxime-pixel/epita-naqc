"""Submit a schedule for one of the course's benchmark circuits and show the ranking.

    uv run python examples/compete.py                                        lists the benchmarks
    uv run python examples/compete.py warmup docs/examples/bell.json            level 2, required
    uv run python examples/compete.py warmup docs/examples/bell.json --level 3  level 3, the bonus

The server address comes from --server, else NAQC_SERVER, else the course server; your
personal token, received by email, from --token, else NAQC_TOKEN.
"""

import argparse
import os
import sys

import naqc_eval

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("benchmark", nargs="?", help="the benchmark the schedule implements")
parser.add_argument("schedule", nargs="?", help="the schedule file (docs/schedule-format.md)")
parser.add_argument("--level", type=int, default=2, choices=(2, 3),
                    help="the level it is checked and ranked at: 2 is required, 3 the bonus")
parser.add_argument("--server")
parser.add_argument("--token", default=os.environ.get("NAQC_TOKEN"))
args = parser.parse_args()
where = {"server": args.server, "token": args.token}

# The circuits to implement. Each is a MIMIQ circuit: compile it into a schedule, then submit that.
if not args.schedule:
    for name, b in naqc_eval.benchmarks(**where).items():
        print(f"{name:8} {b.circuit.num_qubits():2} qubits, {len(b.circuit):3} instructions, "
              f"ranked by {' and '.join(b.rankings):21} {b.description}")
    sys.exit(0)

# The server checks the schedule, then checks that it prepares the benchmark's state, measures its
# duration and, for a benchmark ranked by fidelity, simulates it with noise. It then replaces your
# entry for this benchmark, even if the new one does worse.
try:
    standing = naqc_eval.compete(args.benchmark, args.schedule, args.level, **where)
except naqc_eval.ScheduleError as error:
    print(f"refused at level {args.level}:")
    for message in error.messages:
        print(f"  {message}")
    sys.exit(1)
entry, before = standing.entry, standing.previous
print(f"now your entry: {entry.duration_us:.2f} us"
      + ("" if entry.fidelity is None else f", output fidelity {entry.fidelity:.5f}")
      + (f" (it replaces {before.duration_us:.2f} us, checked at level {before.level})" if before else ""))
for by, rank in standing.rank.items():
    print(f"rank {rank} of {standing.entries} by {by}")

# Every entry for this benchmark checked at this level or above, in each ranking; yours is marked >.
for by in standing.rank:
    print()
    naqc_eval.ranking(args.benchmark, args.level, by, **where)
