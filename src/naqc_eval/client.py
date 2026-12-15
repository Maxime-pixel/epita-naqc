"""Send a schedule to the course server and get back the circuits to simulate.

The server validates the schedule against the hardware rules, then turns it into two MIMIQ circuits:
the ideal one (the gates and measurements the schedule performs) and the noisy one (the same circuit
with the noise channels the schedule causes: gate errors, atom loss during moves and idle time,
dephasing, state preparation and readout errors).

The schedule is the JSON file described in docs/schedule-format.md, and the level is how strictly
it is checked (docs/rules.md).

Server contract (POST <server>/v1/evaluate?level=<1|2|3>, body = the schedule file as is):

    200 {"messages": [str],
         "ideal_circuit": "<base64 MIMIQ protobuf>",
         "noisy_circuit": "<base64 MIMIQ protobuf>",
         "timeline": [{"name": "CZ", "kind": "2q", "qubits": [0, 1, 2, 3],
                       "start_us": 12.0, "duration_us": 0.25}, ...]}
    422 {"messages": [str]}                     the schedule breaks a hardware rule

kind is one of "1q", "2q", "move", "measure", "other". One timeline entry is one scheduled action: a
global CZ pulse lists its pairs back to back in qubits.
"""

import base64
from dataclasses import dataclass, field, replace
import io
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

import mimiqcircuits as mc

KINDS = ("1q", "2q", "move", "measure", "other")


class ScheduleError(Exception):
    """The server rejected the schedule. messages says which hardware rule it breaks."""

    def __init__(self, messages):
        super().__init__("\n".join(messages) or "schedule rejected")
        self.messages = messages


@dataclass(frozen=True)
class Action:
    """One scheduled action, times in microseconds."""

    name: str
    kind: str
    qubits: tuple[int, ...]
    start_us: float
    duration_us: float

    @property
    def end_us(self):
        return self.start_us + self.duration_us


@dataclass
class Submission:
    """What the server returns for a valid schedule, and the level it was checked at (None when
    unknown, as from parse_response)."""

    ideal: mc.Circuit
    noisy: mc.Circuit
    timeline: list[Action]
    messages: list[str] = field(default_factory=list)
    level: int | None = None


DEFAULT_SERVER = "https://naqc-lessons.qperfect.io"   # the course server


def submit(schedule, level=1, *, server=None, token=None, timeout=120):
    """Validate a schedule on the course server and return its ideal and noisy circuits.

    schedule is a path to the schedule file, or its JSON content as str or bytes; level (1, 2 or 3) is
    how strictly the server checks it, as docs/rules.md describes. server defaults to the
    NAQC_SERVER environment variable, else the course server, and token to NAQC_TOKEN (the personal token you received by
    email). Raises ScheduleError when the schedule breaks a hardware rule.
    """
    _check_level(level)
    body = _call("POST", f"/v1/evaluate?level={level}", _read(schedule), server, token, timeout)
    return replace(parse_response(body), level=level)


class ServerError(Exception):
    """The server could not answer the request: a wrong address, token or benchmark name."""


def _check_level(level):
    if level not in (1, 2, 3):
        raise ValueError(f"level must be 1, 2 or 3, got {level!r}")


def _call(method, path, body, server, token, timeout):
    """The JSON answer of the course server. A 422 raises ScheduleError, other errors ServerError."""
    server = server or os.environ.get("NAQC_SERVER") or DEFAULT_SERVER
    token = token or os.environ.get("NAQC_TOKEN")
    request = urllib.request.Request(f"{server.rstrip('/')}{path}", data=body, method=method,
                                     headers={"Content-Type": "application/octet-stream"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            messages = json.load(error).get("messages", [])
        except ValueError:      # not the course server: it does not answer JSON
            messages = []
        if error.code == 422:
            raise ScheduleError(messages) from None
        raise ServerError(f"{server}{path}: HTTP {error.code} {'; '.join(messages) or error.reason}"
                          + ("" if messages else " (is it the course server?)")) from None


def parse_response(body):
    """The Submission of a 200 response body (parsed JSON)."""
    timeline = [Action(a["name"], a["kind"], tuple(a["qubits"]), float(a["start_us"]), float(a["duration_us"]))
                for a in body["timeline"]]
    unknown = {a.kind for a in timeline} - set(KINDS)
    if unknown:
        raise ValueError(f"unknown action kinds {sorted(unknown)}; expected {KINDS}")
    return Submission(ideal=_circuit(body["ideal_circuit"]), noisy=_circuit(body["noisy_circuit"]),
                      timeline=timeline, messages=list(body.get("messages", [])))


def _read(schedule):
    """The schedule's bytes: given as bytes, as JSON text, or as a path (a missing file raises)."""
    if isinstance(schedule, bytes):
        return schedule
    if isinstance(schedule, str) and schedule.lstrip().startswith("{"):
        return schedule.encode()
    return Path(schedule).read_bytes()


def _circuit(data):
    return mc.Circuit.loadproto(io.BytesIO(base64.b64decode(data)))
