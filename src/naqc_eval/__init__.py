"""Check a neutral-atom schedule on the course server, simulate it locally and analyse the result.

    import naqc_eval

    submission = naqc_eval.submit("schedule.json", 1)   # checked at level 1 on the server
    results = naqc_eval.simulate(submission, nsamples=2000, seed=1)   # runs on this machine
    naqc_eval.report(results)                        # speed and accuracy analysis
"""

from .client import Action, ScheduleError, Submission, parse_response, submit
from .report import format_report, report
from .simulate import Results, exaqt_sampler, simulate

__all__ = ["Action", "Results", "ScheduleError", "Submission", "exaqt_sampler", "format_report",
           "parse_response", "report", "simulate", "submit"]
