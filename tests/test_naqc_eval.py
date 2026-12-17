import base64
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import threading

import mimiqcircuits as mc
import pytest

import naqc_eval
from naqc_eval.report import busy_time, error_budget, hellinger, sampling_threshold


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
            ok = b"ok" in body and self.headers["Authorization"] == "Bearer t0k" and self.path == "/v1/evaluate"
            payload = ghz_response() if ok else {"messages": ["AOD rows cross"]}
            self.send_response(200 if ok else 422)
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def do_GET(self):
            if self.path == "/v1/benchmarks":
                ghz3 = mc.Circuit().push(mc.GateH(), 0).push(mc.GateCX(), 0, 1).push(mc.GateCX(), 1, 2)
                for q in range(3):
                    ghz3.push(mc.Measure(), q, q)
                other = mc.Circuit().push(mc.GateX(), 0)          # 3 qubits, another state
                for q in range(3):
                    other.push(mc.Measure(), q, q)
                payload = {"shots": 500, "seed": 4, "benchmarks": [
                    {"name": n, "description": n, "qubits": c.num_qubits(), "rankings": ["duration", "fidelity"],
                     "circuit": b64(c)} for n, c in (("ghz3", ghz3), ("other", other))]}
            else:   # /v1/benchmarks/ghz3/ranking: faster and more faithful, yours, faster but worse
                payload = {"benchmark": "ghz3", "by": "duration", "ranking": [
                    {"rank": 1, "name": "bob", "you": False, "duration_us": 9, "fidelity": 0.1, "submitted": ""},
                    {"rank": 2, "name": "ann", "you": False, "duration_us": 10, "fidelity": 0.99, "submitted": ""},
                    {"rank": 3, "name": "me", "you": True, "duration_us": 20, "fidelity": 0.5, "submitted": ""}]}
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_submit_returns_circuits_and_timeline(server):
    submission = naqc_eval.submit(b"ok schedule", server=server, token="t0k")
    assert submission.ideal.num_qubits() == 3
    assert len(submission.timeline) == 6 and submission.timeline[2].end_us == 11.5


def test_submit_raises_on_rejected_schedule(server):
    with pytest.raises(naqc_eval.ScheduleError) as error:
        naqc_eval.submit(b"bad schedule", server=server, token="t0k")
    assert error.value.messages == ["AOD rows cross"]


def test_simulate_and_report():
    submission = naqc_eval.parse_response(ghz_response())
    results = naqc_eval.simulate(submission, nsamples=2000, seed=7)
    assert results.ideal == pytest.approx({"000": 0.5, "111": 0.5})  # GHZ, exactly
    assert sum(results.noisy.values()) == 2000
    assert hellinger(results.ideal, results.noisy) < sampling_threshold(results.ideal, 2000)
    text = naqc_eval.format_report(results)
    for expected in ("duration                       16.000 µs", "two-qubit gates                     2   in 2 layers",
                     "moves                               2   in 2 layers", "largest source: 2q gate errors"):
        assert expected in text, text


def test_exact_distribution_maps_qubits_to_their_bits():
    from naqc_eval.simulate import exact_distribution

    c = mc.Circuit().push(mc.GateX(), 0).push(mc.GateRY(1.0), 2)
    c.push(mc.Measure(), 2, 0).push(mc.Measure(), 0, 1)        # qubit 2 -> bit 0, qubit 0 -> bit 1
    p1 = __import__("math").sin(0.5) ** 2
    assert exact_distribution(c) == pytest.approx({"01": 1 - p1, "11": p1})


def test_sampling_threshold_is_the_1st_percentile_of_noiseless_runs():
    """Against noiseless sampling: about 1% of runs fall below the threshold."""
    import random

    ideal = {f"{i:03b}": p for i, p in enumerate([0.3, 0.2, 0.15, 0.1, 0.1, 0.08, 0.05, 0.02])}
    shots, rng = 1000, random.Random(5)
    threshold = sampling_threshold(ideal, shots)
    below = sum(hellinger(ideal, Counter(rng.choices(list(ideal), list(ideal.values()), k=shots))) < threshold
                for _ in range(2000))
    assert 0.003 < below / 2000 < 0.025, below
    assert sampling_threshold({"0": 1.0}, 10) == 1.0


def test_helpers():
    assert busy_time([(0, 2), (1, 3), (5, 6)]) == 4
    budget = error_budget(naqc_eval.parse_response(ghz_response()).noisy)
    assert budget["2q gate errors"] == (2, pytest.approx(0.95 ** 2))
    assert budget["readout"] == (3, pytest.approx(0.98 ** 3))
    assert hellinger(Counter(a=1), Counter(b=1)) == 0


def test_preview_ranks_a_simulated_schedule_without_submitting(server):
    submission = naqc_eval.submit(b"ok schedule", server=server, token="t0k")
    results = naqc_eval.simulate(submission, nsamples=500, seed=4)     # the competition's shots and seed
    standing = naqc_eval.preview(results, "ghz3", server=server, token="t0k", show=False)
    assert standing.entry == naqc_eval.Entry(16, hellinger(results.ideal, results.noisy))
    # 16 us: behind bob (9) and ann (10); fidelity about 0.85: behind ann (0.99), ahead of bob (0.1)
    assert standing.rank == {"duration": 3, "fidelity": 2} and standing.entries == 3
    assert standing.previous == naqc_eval.Entry(20, 0.5)          # yours, which it would replace
    other_seed = naqc_eval.simulate(submission, nsamples=500, seed=5)  # simulated again with seed 4
    assert naqc_eval.preview(other_seed, "ghz3", server=server, token="t0k", show=False) == standing
    with pytest.raises(naqc_eval.ScheduleError, match="another state"):
        naqc_eval.preview(submission, "other", server=server, token="t0k", show=False)


def test_animate_follows_the_schedule():
    """Atoms ride the AOD that holds them, gates find their atoms, and the readout removes them."""
    from naqc_eval.animation import replay

    schedule = json.load(open("docs/examples/ghz4_slow.json"))
    scene = naqc_eval.animate(schedule)
    atoms = scene.atoms()
    first_cz = next(op for op in schedule["ops"] if op["op"] == "cz")
    mid_cz = first_cz["start"] + first_cz["duration"] / 2
    read_at = next(op["start"] for op in schedule["ops"] if op["op"] == "measure")

    def at(t, q):
        scene.seek(t)
        return tuple(round(v, 6) for v in scene.get_atom_position(atoms[q]._id)[:2])

    assert at(0.0, 2) == (18.0, 36.0)                                   # its storage trap (placement [2, 0])
    assert (at(mid_cz, 0), at(mid_cz, 1)) == ((12.0, 78.0), (14.0, 78.0))   # the first CZ pair, in a slot
    assert at(read_at, 3) == (24.0, 24.0)                               # in a readout trap
    scene.seek(mid_cz)                                                  # mid-pulse: the pair flashes purple
    assert [round(c, 2) for c in atoms[0].color[:3]] == [0.69, 0.49, 1.0]
    steps = replay(schedule)
    assert [found["groups"] for op, found in steps if op["op"] == "cz"] == [[[0, 1]], [[1, 2]], [[2, 3]]]
    assert all(not found["lost"] for _, found in steps)
    # every atom is set down in a readout trap before the measurement: nothing is carried while read
    released = sorted(q for op, found in steps if op["op"] == "aod_off" for q in found["released"]
                      if op["start"] + op["duration"] <= read_at and found["pos"][q][1] == 24.0)
    assert released == [0, 1, 2, 3]

    # the animation ends with the schedule
    for name in ("bell", "ghz4_slow"):
        example = json.load(open(f"docs/examples/{name}.json"))
        drawn = naqc_eval.animate(example)
        assert drawn.timeline_duration == pytest.approx(max(o["start"] + o["duration"] for o in example["ops"]))

    # the Bell example sets its pair down in an interaction slot for the pulse, then reads it out
    bell = json.load(open("docs/examples/bell.json"))
    cz = next(op for op in bell["ops"] if op["op"] == "cz")
    drawn = naqc_eval.animate(bell)
    drawn.seek(cz["start"])
    assert [tuple(drawn.get_atom_position(a._id)[:2]) for a in drawn.atoms()] == [(12.0, 78.0), (14.0, 78.0)]
    steps = replay(bell)
    assert [found["read"] for op, found in steps if op["op"] == "measure"] == [[0, 1]]


def test_standings_gives_your_rank_in_every_ranking(monkeypatch):
    import matplotlib

    matplotlib.use("Agg")
    from naqc_eval import competition

    monkeypatch.setattr(competition, "benchmarks", lambda **_: {
        "small": competition.Benchmark("", None, ("duration", "fidelity"), 500, 1),
        "big": competition.Benchmark("", None, ("duration",), 500, 1)})
    boards = {"small": [{"rank": 1, "you": False, "duration_us": 1.0, "fidelity": 0.9, "name": "a"},
                        {"rank": 2, "you": True, "duration_us": 2.0, "fidelity": 0.8, "name": "me"}],
              "big": [{"rank": 1, "you": False, "duration_us": 5.0, "fidelity": None, "name": "a"}]}
    monkeypatch.setattr(competition, "ranking", lambda name, *a, **k: boards[name])
    rows = naqc_eval.standings(show=False)
    assert [(r["benchmark"], r["by"], r["rank"], r["entries"]) for r in rows] == [
        ("small", "duration", 2, 2), ("small", "fidelity", 2, 2), ("big", "duration", None, 1)]


def test_move_time():
    """The values docs/rules.md quotes; the server's own test checks move_time against tweezersim."""
    assert naqc_eval.move_time(3) == naqc_eval.move_time(0, -3) == 60.202
    assert naqc_eval.move_time(18) == 109.394 and naqc_eval.move_time(110) == 330.0
    assert naqc_eval.move_time(-6, 42) == naqc_eval.move_time(42)          # the larger axis sets the time
    assert naqc_eval.move_time([3, -1], [0]) == naqc_eval.move_time(3)     # a sweep: its farthest tone
    assert naqc_eval.move_time(0, 0) == 0.0
