"""Check a neutral-atom schedule on the course server, simulate it locally and analyse the result.

    import naqc_eval

    submission = naqc_eval.submit("schedule.json")      # checked on the server
    results = naqc_eval.simulate(submission, nsamples=2000, seed=1)   # runs on this machine
    naqc_eval.report(results)                        # speed and accuracy analysis

The competition (competition.py): benchmarks() lists the circuits to implement, compete() submits a
schedule for one, ranking() shows where everyone stands, standings() your rank in every benchmark,
preview() where a schedule you simulated would rank, without submitting it.

move_time() gives the shortest duration of a move or sweep: time your moves with it.

animate() draws a schedule with atomdance, to watch it play out: an optional dependency,
pip install "naqc-eval[animation]".
"""

from .animation import animate
from .client import Action, ScheduleError, ServerError, Submission, parse_response, submit
from .competition import Benchmark, Entry, Standing, benchmarks, compete, preview, ranking, standings
from .report import format_report, report
from .simulate import Results, exaqt_sampler, simulate
from .timing import move_time

__all__ = ["Action", "Benchmark", "Entry", "animate", "Results", "ScheduleError", "ServerError", "Standing", "Submission",
           "benchmarks", "compete", "exaqt_sampler", "format_report", "move_time", "parse_response", "preview", "ranking",
           "report", "simulate", "standings", "submit"]
