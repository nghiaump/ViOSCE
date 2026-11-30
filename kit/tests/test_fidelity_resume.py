"""fidelity.replay resumes from <out>.partial and writes the same output as an uninterrupted run."""
import json

import viosce.fidelity as F


class _Client:
    def child(self):
        return self


class _DS:
    def patient_view(self, pid):
        return pid

    def forbidden(self, pid):
        return []


def test_replay_resume(tmp_path, monkeypatch):
    calls = []

    class SP:
        def __init__(self, view, client, forb, variant):
            self.pid = view

        def answer(self, q):
            calls.append((self.pid, q))
            return {"kind": "x", "text": f"{self.pid}:{q}", "route": {}, "decision": {}}

    monkeypatch.setattr(F, "SimulatedPatient", SP)
    rp = tmp_path / "rp.jsonl"
    rp.write_text("".join(json.dumps({"profile_id": f"P{i}", "family": "f", "questions": ["a", "b"]}) + "\n" for i in range(3)))
    full = tmp_path / "full.jsonl"
    F.replay(str(rp), _DS(), _Client(), str(full), concurrency=1)
    out = tmp_path / "res.jsonl"
    part = tmp_path / "res.jsonl.partial"
    first = (tmp_path / "full.jsonl.partial").read_text().splitlines()[0]
    part.write_text(first + "\n")
    calls.clear()
    F.replay(str(rp), _DS(), _Client(), str(out), concurrency=1)
    assert len(calls) == 4                     # one of three conversations skipped
    assert out.read_text() == full.read_text()
