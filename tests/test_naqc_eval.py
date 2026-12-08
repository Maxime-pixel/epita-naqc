import base64
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import threading

import mimiqcircuits as mc
import pytest

import naqc_eval
from naqc_eval.report import busy_time, error_budget, hellinger


def b64(circuit):
    buffer = io.BytesIO()
    circuit.saveproto(buffer)
    return base64.b64encode(buffer.getvalue()).decode()


def ghz_response():
    """A server answer for GHZ on 3 qubits: H, then two CZ layers between H gates, then readout."""
    ideal, noisy = mc.Circuit(), mc.Circuit()
    for q in range(3):
        noisy.push(mc.PauliX(0.001), q)
    for c in (ideal, noisy):
        c.push(mc.GateH(), 0)
    noisy.push(mc.Depolarizing1(0.001), 0)
    for a, b in ((0, 1), (1, 2)):
        for c in (ideal, noisy):
            c.push(mc.GateH(), b).push(mc.GateCZ(), a, b).push(mc.GateH(), b)
        noisy.push(mc.Loss(0.01), b).push(mc.Depolarizing2(0.05), a, b)
    for q in range(3):
        for c in (ideal, noisy):
            c.push(mc.Measure(), q, q)
        noisy.push(mc.ReadoutErr(0.01, 0.03), q)
    timeline = [
        {"name": "H", "kind": "1q", "qubits": [0, 1, 2], "start_us": 0, "duration_us": 1},
        {"name": "move", "kind": "move", "qubits": [1], "start_us": 1, "duration_us": 10},
        {"name": "CZ", "kind": "2q", "qubits": [0, 1], "start_us": 11, "duration_us": 0.5},
        {"name": "move", "kind": "move", "qubits": [2], "start_us": 5, "duration_us": 8},
        {"name": "CZ", "kind": "2q", "qubits": [1, 2], "start_us": 13, "duration_us": 0.5},
        {"name": "measure", "kind": "measure", "qubits": [0, 1, 2], "start_us": 14, "duration_us": 2},
    ]
    return {"messages": ["accepted"], "ideal_circuit": b64(ideal), "noisy_circuit": b64(noisy),
            "timeline": timeline}


@pytest.fixture
def server():
    """A stand-in for the course server: accepts a schedule containing "ok", rejects anything else."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            ok = b"ok" in body and self.headers["Authorization"] == "Bearer t0k" and self.path.endswith("level=2")
            payload = ghz_response() if ok else {"messages": ["AOD rows cross"]}
            self.send_response(200 if ok else 422)
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_submit_returns_circuits_and_timeline(server):
    submission = naqc_eval.submit(b"ok schedule", 2, server=server, token="t0k")
    assert submission.ideal.num_qubits() == 3
    assert len(submission.timeline) == 6 and submission.timeline[2].end_us == 11.5


def test_submit_raises_on_rejected_schedule(server):
    with pytest.raises(naqc_eval.ScheduleError) as error:
        naqc_eval.submit(b"bad schedule", 2, server=server, token="t0k")
    assert error.value.messages == ["AOD rows cross"]


def test_simulate_and_report():
    submission = naqc_eval.parse_response(ghz_response())
    results = naqc_eval.simulate(submission, nsamples=2000, seed=7)
    assert set(results.ideal) == {"000", "111"}  # GHZ: only all-zeros or all-ones
    assert hellinger(results.ideal, results.noisy) < hellinger(results.ideal, results.ideal_repeat)
    text = naqc_eval.format_report(results)
    for expected in ("duration                       16.000 µs", "two-qubit gates                     2   in 2 layers",
                     "moves                               2   in 2 layers", "largest source: 2q gate errors"):
        assert expected in text, text


def test_helpers():
    assert busy_time([(0, 2), (1, 3), (5, 6)]) == 4
    budget = error_budget(naqc_eval.parse_response(ghz_response()).noisy)
    assert budget["2q gate errors"] == (2, pytest.approx(0.95 ** 2))
    assert budget["readout"] == (3, pytest.approx(0.98 ** 3))
    assert hellinger(Counter(a=1), Counter(b=1)) == 0
