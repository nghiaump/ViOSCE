"""Patient memo and `viosce replay`, offline: a patient model that answers at random must still give one answer per request within a memo, a finished run
must replay byte for byte without a model, and a tampered or incomplete run must be reported as not identical."""
from __future__ import annotations

import contextlib
import io
import json
import random
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

from test_smoke import make_snapshot

from viosce import load_dataset
from viosce.agents import RandomDoctor
from viosce.agents.base import Doctor
from viosce.env import Ask, Diagnose
from viosce.llm import HashClient
from viosce.memo import MISSING, Memo, MemoClient, replay_run
from viosce.patient import cert2
from viosce.patient.sim import SimulatedPatient
from viosce.runner import Runner, last_episodes

QUESTIONS = ["Có đau ngực không?", "Hiện có đang dùng thuốc gì thường xuyên không?", "Ngất như thế nào?", "Có uống bia rượu không?", "Trong gia đình có ai mắc bệnh gì không?",
             "Lần gần nhất là khi nào?", "Có mệt khi làm nặng không?", "Có hồi hộp hay khó thở khi nằm không?", "Còn gì khác không?"] * 2


class NoisyClient(HashClient):
    """A patient model with no reproducibility at all: every closed choice is a fresh random label."""

    def __init__(self, seed: int):
        super().__init__()
        self.r, self.lock = random.Random(seed), threading.Lock()

    def choose(self, prompt, labels, max_tokens=8):
        self._count(calls=1)
        with self.lock:
            return self.r.choice(labels)


class FixedDoctor(Doctor):
    name = "fixed"

    def reset(self, obs):
        self.i = 0

    def act(self, obs):
        self.i += 1
        return Ask(QUESTIONS[self.i - 1]) if self.i <= len(QUESTIONS) else Diagnose(["D0007"])

    def config(self):
        return {"name": self.name}

    def stats(self):
        return {}


class MemoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="viosce-memo-"))
        self.ds = load_dataset(str(make_snapshot(self.tmp / "snap")))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_fixed(self, name: str, seed: int, memo: Memo | None, simulator: str):
        inner = NoisyClient(seed)
        pc = MemoClient(inner, memo) if memo else inner
        r = Runner(self.ds, lambda dc: FixedDoctor(), pc, None, out_dir=str(self.tmp / name), run_config={"patient": {"offline": "noisy"}, "doctor": {"name": "fixed"}}, simulator=simulator)
        rep = r.run(self.ds.ids, 3, quiet=True)
        self.assertEqual(rep["error"], 0)
        return {p: [t["reply"] for t in e["transcript"]] for p, e in last_episodes(self.tmp / name / "episodes.jsonl").items()}, inner

    def test_noisy_model_is_reproducible_through_the_memo(self):
        for sim in ("r10L-2", "cert-1", "cert-2"):
            with self.subTest(sim):
                a, _ = self.run_fixed(f"a-{sim}", 1, Memo(self.tmp / f"a-{sim}" / "patient_memo.jsonl"), sim)
                b, _ = self.run_fixed(f"b-{sim}", 2, None, sim)
                self.assertNotEqual(a, b, "the noisy client must change answers when no memo is used, otherwise this test proves nothing")
                c, inner = self.run_fixed(f"c-{sim}", 3, Memo(None, [self.tmp / f"a-{sim}" / "patient_memo.jsonl"]), sim)
                self.assertEqual(a, c)
                self.assertEqual(inner.usage.as_dict()["calls"], 0)
                rep = replay_run(self.tmp / f"a-{sim}", self.ds)
                self.assertTrue(rep["byte_identical"], rep)
                self.assertEqual((rep["episodes"], rep["replies_differ"], rep["episodes_with_memo_miss"]), (3, 0, 0))

    def test_replay_detects_tampering_and_missing_entries(self):
        self.run_fixed("a", 1, Memo(self.tmp / "a" / "patient_memo.jsonl"), "cert-2")
        ep, mf = self.tmp / "a" / "episodes.jsonl", self.tmp / "a" / "patient_memo.jsonl"
        good_ep, good_memo = ep.read_text(encoding="utf-8"), mf.read_text(encoding="utf-8")
        rows = [json.loads(x) for x in good_ep.splitlines()]
        rows[0]["transcript"][3]["reply"] = "Dạ, câu này bị sửa."
        ep.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        rep = replay_run(self.tmp / "a", self.ds)
        self.assertEqual(rep["replies_differ"], 1)
        rows[0]["hash_chain"]["final"] = "0" * 64
        ep.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        self.assertEqual(replay_run(self.tmp / "a", self.ds)["not_identical"], [rows[0]["profile_id"]])
        ep.write_text(good_ep, encoding="utf-8")
        mf.write_text("\n".join(good_memo.splitlines()[:2]) + "\n", encoding="utf-8")
        rep = replay_run(self.tmp / "a", self.ds)
        self.assertFalse(rep["byte_identical"])
        self.assertGreater(rep["episodes_with_memo_miss"], 0)

    def test_memo_file_survives_a_cut_line_and_rejects_another_simulator(self):
        p = self.tmp / "m.jsonl"
        m = Memo(p, meta={"simulator": "cert-2"})
        self.assertEqual(m.put("a", "1"), "1")
        self.assertEqual(m.put("a", "2"), "1")                                     # first answer wins
        with p.open("a", encoding="utf-8") as fh:
            fh.write('{"k": "b", "v"')
        m2 = Memo(p, meta={"simulator": "cert-2"})
        self.assertEqual((m2.get("a"), m2.get("b") is MISSING, m2.bad_lines), ("1", True, 1))
        m2.put("c", None)
        self.assertEqual(Memo(p).get("c"), None)
        with self.assertRaises(SystemExit):
            Memo(p, meta={"simulator": "r10L-2"})

    def test_cert2_ledger_answers_without_the_model(self):
        v = self.ds.patient_view(self.ds.ids[0])
        v["items"] += [{"item_id": "M1", "domain": "medication", "name": "Amlodipin", "present": True, "disclose": "ask_only",
                        "slots": [{"slot": "frequency", "say": "Mỗi sáng uống 1 viên"}, {"slot": "source", "say": "Bác sĩ kê"}]}]

        class NoLLM(HashClient):
            def choose(self, *a, **k):
                raise AssertionError("ledger questions must not call the model")
            complete = choose
        sp = SimulatedPatient(v, NoLLM(), [], "default", "cert-2")
        a = sp.answer("Có đang dùng thuốc chẹn beta không?")
        self.assertEqual(a["text"], "Dạ, loại đó tôi không rõ; tôi có dùng Amlodipin, mỗi sáng uống 1 viên; ngoài ra không dùng loại nào khác.")
        self.assertEqual(a["llm_calls"], [])
        self.assertEqual(sp.answer("Trong gia đình có ai mắc bệnh gì không?")["text"], "Dạ không.")
        self.assertIn("M1", sp.disclosed)
        self.assertEqual(cert2.PATIENT_VER, "cert-2")

    def test_choice_probe_fails_when_the_server_ignores_the_constraint(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer

        from viosce import cli
        state = {"obey": True}

        class H(BaseHTTPRequestHandler):
            def _send(self, d):
                d = json.dumps(d).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(d)))
                self.end_headers()
                self.wfile.write(d)

            def do_GET(self):
                self._send({"object": "list", "data": [{"id": "m", "object": "model", "created": 0, "owned_by": "x", "root": cli.OFFICIAL_PATIENT["model_repo"]}]})

            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                txt = b["structured_outputs"]["choice"][0] if state["obey"] else "1"
                self._send({"id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": [{"index": 0, "message": {"role": "assistant", "content": txt}, "finish_reason": "stop"}],
                            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            for obey in (True, False):
                state["obey"] = obey
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    cli.main(["check", "--data", str(self.ds.root), "--patient-base-url", f"http://127.0.0.1:{srv.server_port}/v1", "--patient-model", "m"])
                ep = json.loads(buf.getvalue())["patient_endpoint"]
                self.assertEqual((ep["choice_probe"]["constrained"], ep["official"]), (obey, obey), ep)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_cli_run_then_replay(self):
        from viosce import cli
        out = self.tmp / "cli"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["run", "--data", str(self.ds.root), "--doctor", "random", "--patient-offline", "hash", "--simulator", "cert-2", "--out", str(out)]), 0)
        self.assertGreater(json.loads((out / "run.json").read_text(encoding="utf-8"))["patient_memo"]["entries"], 0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli.main(["replay", "--data", str(self.ds.root), str(out)]), 0)
        self.assertTrue(json.loads(buf.getvalue())["byte_identical"])


if __name__ == "__main__":
    unittest.main()
