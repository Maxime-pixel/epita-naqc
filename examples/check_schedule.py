"""Check a schedule on the course server, simulate it on this machine and print the analysis.

    uv run python examples/check_schedule.py docs/examples/bell.json --level 3
    uv run python examples/check_schedule.py docs/examples/bell_too_fast.json --level 3
    uv run python examples/check_schedule.py docs/examples/bell.json --level 2 --benchmark warmup

The server address comes from --server, else NAQC_SERVER, else the course server; your
personal token, received by email, from --token, else NAQC_TOKEN.
"""

import argparse
import os
import sys

import naqc_eval

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("schedule", help="the schedule file (docs/schedule-format.md)")
parser.add_argument("--level", type=int, default=1, choices=(1, 2, 3), help="how strictly to check it")
parser.add_argument("--server")
parser.add_argument("--token", default=os.environ.get("NAQC_TOKEN"))
parser.add_argument("--shots", type=int, default=2000, help="samples per simulation")
parser.add_argument("--seed", type=int, default=1, help="fix it to compare two versions of a schedule")
parser.add_argument("--benchmark", help="also show where it would rank for this competition benchmark "
                    "(needs --level 2 or 3)")
args = parser.parse_args()

# 1. The server replays the schedule on the course machine. A broken rule raises ScheduleError,
#    with one message per problem: its code, when it happened and what it involves.
try:
    submission = naqc_eval.submit(args.schedule, args.level, server=args.server, token=args.token)
except naqc_eval.ScheduleError as error:
    print(f"refused at level {args.level}:")
    for message in error.messages:
        print(f"  {message}")
    sys.exit(1)
print(f"accepted at level {args.level}: {len(submission.ideal)} ideal instructions, "
      f"{len(submission.noisy)} noisy ones\n")

# 2. The ideal and noisy circuits are sampled here, with Exaqt.
results = naqc_eval.simulate(submission, nsamples=args.shots, seed=args.seed)

# 3. Where the time goes and where the errors come from.
naqc_eval.report(results)

# 4. Where it would rank in the competition, from these results: nothing is submitted. compete()
#    submits it for real (examples/compete.py).
if args.benchmark:
    print()
    try:
        naqc_eval.preview(results, args.benchmark, server=args.server, token=args.token)
    except naqc_eval.ScheduleError as error:
        print(*error.messages, sep="\n")
    except ValueError as error:     # checked at level 1: the competition needs level 2 or 3
        print(error)
