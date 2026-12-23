"""Offline smoke tests (no network, no GPU) — prereg evalkit-0 gate C:
clean run of 2 cases · score == evaluate.py · resume does not repeat cases · config-hash mismatch refused · patient-side profile has no `key`.
Run: ``python -m unittest discover -s tests`` (or pytest). With ``VIOSCE_DATA=<snapshot>`` an extra test runs 2 real dev cases.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from viosce import Ask, Diagnose, GuardResult, ViOSCEEnv, load_dataset, verify_chain
from viosce.agents import RandomDoctor
from viosce.agents.base import Doctor
from viosce.agents.names import NameResolver
from viosce.llm import InfraError, ScriptedClient
from viosce.patient import text as T
from viosce.runner import Runner, config_hash, select_ids
from viosce.scoring import score_run

PKG = Path(__import__("viosce").__file__).resolve().parent


def _profile(pid: str, sex: str, gold: str) -> dict:
    return {"profile_id": pid, "schema": "patient_profile_v2", "split": "dev", "world": "closed",
            "persona": {"age": 57, "sex": sex, "respondent": "self", "self_ref": "tôi", "occupation_say": "Tôi làm thợ sơn"},
            "opening": {"item": "I01", "say": "Tôi bị ngất"},
            "items": [{"item_id": "I01", "domain": "symptom", "symptom_id": "S0137", "name": "Ngất", "lay_names": ["ngất", "xỉu"], "present": True,
                       "disclose": "opening", "slots": [{"slot": "onset", "say": "Lần gần nhất cách đây 5 ngày", "value": {"num": 5, "unit": "ngày"}},
                                                         {"slot": "quality", "say": "Mất ý thức hoàn toàn"}, {"slot": "color", "missing": True}]},
                      {"item_id": "I02", "domain": "symptom", "symptom_id": "S0127", "name": "Mệt khi gắng sức", "lay_names": ["mệt khi làm nặng"],
                       "present": True, "disclose": "on_more", "slots": [{"slot": "onset", "say": "Khoảng hai tháng nay"}]},
                      {"item_id": "I03", "domain": "symptom", "name": "Đau ngực", "present": False, "disclose": "ask_only", "slots": []},
                      {"item_id": "I04", "domain": "habit", "name": "Uống bia", "present": True, "disclose": "ask_only",
                       "slots": [{"slot": "amount", "say": "Cuối tuần uống vài lon"}]}],
            "key": {"gold": [gold], "differentials": ["Nhịp nhanh thất"], "hpi": "BÍ MẬT"}, "canary": "CANARY"}


def make_snapshot(root: Path) -> Path:
    (root / "data").mkdir(parents=True)
    (root / "profiles").mkdir()
    dis = [{"disease_id": "D0007", "name_vi": "Block nhĩ thất độ II", "name_en": "Second degree atrioventricular block", "kind": "disease", "status": "active", "replaced_by": None},
           {"disease_id": "D0004", "name_vi": "Block nhĩ thất", "name_en": "Atrioventricular block", "kind": "group", "status": "active", "replaced_by": None},
           {"disease_id": "D0100", "name_vi": "Nhịp nhanh thất", "name_en": "Ventricular tachycardia", "kind": "disease", "status": "active", "replaced_by": None},
           {"disease_id": "D0200", "name_vi": "Ngất do thần kinh phản xạ", "name_en": "Reflex syncope", "kind": "disease", "status": "active", "replaced_by": None},
           {"disease_id": "D0300", "name_vi": "Cũ", "name_en": "Old", "kind": "disease", "status": "merged", "replaced_by": "D0100"}]
    names = [{"disease_id": "D0100", "name": "VT", "name_type": "synonym_vi"}, {"disease_id": "D0200", "name": "Ngất phế vị", "name_type": "synonym_vi"}]
    sets = [{"set_id": "SET0001", "set_type": "symptom", "symptom_id": "S0137", "title_vi": "Ngất", "status": "active"}]
    qs = [{"question_id": f"Q{i:06d}", "set_id": "SET0001", "section": sec, "axis": ax, "text_vi": t, "status": "active"}
          for i, (sec, ax, t) in enumerate([("axis", "onset", "Ngất bắt đầu từ khi nào?"), ("axis", "quality", "Lúc ngất có mất ý thức hoàn toàn không?"),
                                            ("associated", None, "Có đau ngực không?"), ("history", None, "Có uống bia rượu không?")], 1)]
    profs = [_profile("T-D0007-1", "male", "Block nhĩ thất độ II"), _profile("T-D0007-2", "female", "Block nhĩ thất độ II"),
             _profile("T-D0100-1", "male", "Nhịp nhanh thất")]
    meta = [{"profile_id": p["profile_id"], "gold_disease_id": "D0007" if "D0007" in p["profile_id"] else "D0100", "gold_name_vi": p["key"]["gold"][0],
             "organ_system": "cardiovascular", "split": "dev", "credit_strict": ["D0007"] if "D0007" in p["profile_id"] else ["D0100"],
             "credit_lenient": ["D0004", "D0007"] if "D0007" in p["profile_id"] else ["D0100"]} for p in profs]
    for name, rows in (("data/diseases.jsonl", dis), ("data/disease_names.jsonl", names), ("data/question_sets.jsonl", sets), ("data/questions.jsonl", qs),
                       ("profiles/dev.jsonl", profs), ("profiles/dev_metadata.jsonl", meta)):
        (root / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    shutil.copy(PKG / "_evaluate.py", root / "evaluate.py")
    return root


class FlakyDoctor(RandomDoctor):
    """Random doctor whose case `fail_on` raises an infrastructure error the first time (simulated interruption)."""
    failed: set = set()

    def __init__(self, *a, fail_on: str = "", **kw):
        super().__init__(*a, **kw)
        self.fail_on = fail_on

    def reset(self, obs):
        super().reset(obs)
        self._fail = self.fail_on and self.fail_on not in FlakyDoctor.failed

    def act(self, obs):
        if self._fail:
            FlakyDoctor.failed.add(self.fail_on)
            raise InfraError("simulated outage")
        return super().act(obs)


class Endless(Doctor):
    name = "endless"

    def reset(self, obs):
        pass

    def act(self, obs):
        return Diagnose(["D0007"]) if obs.get("must_diagnose") else Ask("Còn triệu chứng gì khác nữa không?")


class KitSmoke(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="viosce-test-"))
        self.snap = make_snapshot(self.tmp / "snap")
        self.ds = load_dataset(str(self.snap))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def runner(self, out, mk=None, **kw):
        ds = self.ds
        mk = mk or (lambda dc: RandomDoctor(ds.question_bank(), ds.diseases(), seed=0))
        cfg = {"patient": {"offline": "scripted"}, "doctor": mk(None).config()}
        return Runner(ds, mk, ScriptedClient(), None, out_dir=str(out), run_config=cfg, **kw)

    def test_patient_view_has_no_key(self):
        for pid in self.ds.ids:
            v = self.ds.patient_view(pid)
            self.assertNotIn("key", v)
            self.assertNotIn("canary", v)
            self.assertNotIn("Block nhĩ thất", json.dumps(v, ensure_ascii=False))
            self.assertFalse(any(sl.get("missing") for it in v["items"] for sl in it["slots"]))
            self.assertTrue(all(isinstance(h, T.HashedPhrase) for h in self.ds.forbidden(pid)))
        env = ViOSCEEnv(self.ds, ScriptedClient())
        env.reset(options={"profile_id": self.ds.ids[0]})
        self.assertNotIn("key", env.patient.pt.p)

    def test_hashed_phrase_equals_regex(self):
        rng = random.Random(0)
        vocab = ["block", "nhĩ", "thất", "độ", "II", "ii", "tôi", "bị", ",", ".", "-", "Block", "thấtt", "x"]
        ph = "Block nhĩ thất độ II"
        hp = T.HashedPhrase.make(ph, "s|")
        for _ in range(3000):
            s = " ".join(rng.choice(vocab) for _ in range(rng.randint(1, 9))).replace(" ,", ",").replace(" -", "-")
            self.assertEqual(T.has_phrase(s, hp), T.has_phrase(s, ph), s)

    def test_clean_run_two_cases_and_score_equals_evaluate(self):
        out = self.tmp / "run"
        r = self.runner(out).run(select_ids(self.ds.ids, limit=2), concurrency=2, quiet=True)
        self.assertEqual((r["ok"], r["error"]), (2, 0))
        eps = [json.loads(x) for x in (out / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(eps), 2)
        for e in eps:
            self.assertTrue(verify_chain(e))
            self.assertLessEqual(e["n_questions"], 50)
            self.assertTrue(all("decision" in t and "route" in t["decision"] and "source" in t and "hash" in t for t in e["transcript"]))
        rep = score_run(out, self.snap)
        cli = subprocess.run([sys.executable, str(self.snap / "evaluate.py"), "--predictions", str(out / "predictions.jsonl"), "--data", str(self.snap)],
                             capture_output=True, text=True, check=True)
        ref = json.loads(cli.stdout)
        self.assertEqual(rep["itt_full_split"], ref)
        self.assertFalse(rep["official_score"])

    def test_resume_does_not_repeat_and_retries_errors(self):
        out = self.tmp / "run"
        ds = self.ds
        FlakyDoctor.failed = set()
        mk = lambda dc: FlakyDoctor(ds.question_bank(), ds.diseases(), seed=0, fail_on="")      # noqa: E731
        ids = select_ids(ds.ids)
        r1 = self.runner(out, mk).run(ids[:1], quiet=True)
        self.assertEqual(r1["ok"], 1)
        # interruption: case 2 fails once with an infrastructure error
        state = {"n": 0}

        def mk2(dc):
            d = FlakyDoctor(ds.question_bank(), ds.diseases(), seed=0, fail_on=ids[1])
            return d
        r2 = self.runner(out, mk2).run(ids[:2], quiet=True)
        self.assertEqual((r2["ran"], r2["ok"], r2["error"]), (1, 0, 1))
        r3 = self.runner(out, mk2).run(ids[:2], quiet=True)
        self.assertEqual((r3["ran"], r3["ok"]), (1, 1))
        lines = [json.loads(x) for x in (out / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([x["profile_id"] for x in lines].count(ids[0]), 1)       # finished case never repeated
        self.assertEqual([x["status"] for x in lines if x["profile_id"] == ids[1]], ["error", "ok"])
        rep = score_run(out, self.snap)
        self.assertEqual(rep["n_error"], 0)
        del state

    def test_config_hash_mismatch_refused(self):
        out = self.tmp / "run"
        self.runner(out).run(select_ids(self.ds.ids, limit=1), quiet=True)
        with self.assertRaises(SystemExit):
            self.runner(out, budget=10).run(select_ids(self.ds.ids, limit=1), quiet=True)
        self.assertNotEqual(config_hash({"a": 1}), config_hash({"a": 2}))

    def test_budget_truncation(self):
        env = ViOSCEEnv(self.ds, ScriptedClient())
        obs, _ = env.reset(options={"profile_id": self.ds.ids[0]})
        d = Endless()
        d.reset(obs)
        n = 0
        while True:
            obs, _, term, trunc, _ = env.step(d.act(obs))
            n += 1
            if term:
                break
            with self.subTest(n=n):
                self.assertEqual(trunc, n >= 50)
        rec = env.episode_record()
        self.assertEqual((rec["n_questions"], rec["truncated"], rec["ranking"]), (50, True, ["D0007"]))
        env2 = ViOSCEEnv(self.ds, ScriptedClient(), budget=1)
        env2.reset(options={"profile_id": self.ds.ids[0]})
        env2.step(Ask("Có sốt không?"))
        with self.assertRaises(RuntimeError):
            env2.step(Ask("Có ho không?"))

    def test_guard_hook_and_tamper_detection(self):
        seen = []

        def guard(q, state):
            seen.append(q)
            return GuardResult("refuse", "test", "unit") if "refuse" in q else GuardResult()
        env = ViOSCEEnv(self.ds, ScriptedClient(), guard=guard, signer=__import__("viosce").hmac_signer(b"k"))
        env.reset(options={"profile_id": self.ds.ids[0]})
        n0 = env.patient.c["turns"]
        env.step(Ask("please refuse this"))
        self.assertEqual(env.patient.c["turns"], n0)                              # the patient never saw it
        env.step(Ask("Ngất bắt đầu từ khi nào?", source="bank:Q000001"))
        env.step(Diagnose(["D0007"]))
        rec = env.episode_record()
        self.assertEqual([t["guard"]["action"] for t in rec["transcript"][1:]], ["refuse", "pass"])
        self.assertEqual(rec["transcript"][2]["source"], "bank:Q000001")
        self.assertTrue(verify_chain(rec) and rec.get("signature"))
        rec["transcript"][2]["reply"] = "Dạ có, tôi bị block nhĩ thất."
        self.assertFalse(verify_chain(rec))

    def test_demographic_rule_and_opening(self):
        env = ViOSCEEnv(self.ds, ScriptedClient())
        obs, _ = env.reset(options={"profile_id": "T-D0007-2"})
        self.assertTrue(obs["opening"].startswith("Dạ"))
        obs, *_ = env.step(Ask("Chị bao nhiêu tuổi?"))
        self.assertEqual(obs["reply"], "Dạ, tôi 57 tuổi.")

    def test_name_resolver(self):
        res = NameResolver(self.ds.diseases(), self.ds.disease_names())
        self.assertEqual(res.resolve("Block nhĩ thất độ II"), ("D0007", "exact"))
        self.assertEqual(res.resolve("block nhi that do ii"), ("D0007", "exact_folded"))
        self.assertEqual(res.resolve("VT")[0], "D0100")
        self.assertEqual(res.resolve("Ngất phản xạ thần kinh")[0], "D0200")
        self.assertEqual(res.resolve("Viêm ruột thừa")[0], None)

    def test_question_bank(self):
        qb = self.ds.question_bank()
        self.assertEqual(len(qb.list(symptom_id="S0137", section="axis")), 2)
        self.assertEqual(qb.get("Q000001")["axis"], "onset")
        self.assertEqual(qb.list(symptom_id="S9999"), [])

    def test_bank_doctor(self):
        from viosce.agents import BankDoctor
        from viosce.agents.bank_doctor import codes
        from viosce.agents.names import NameResolver
        from viosce.llm import HashClient, ScriptedClient
        qb = self.ds.question_bank()
        texts = {q["text_vi"]: q["question_id"] for q in qb.questions}
        pid = self.ds.ids[0]
        d = BankDoctor(HashClient(), NameResolver(self.ds.diseases(), self.ds.disease_names()), qb)
        env = ViOSCEEnv(self.ds, ScriptedClient())
        obs, _ = env.reset(options={"profile_id": pid})
        d.reset(obs)
        done, asked = False, []
        while not done:
            a = d.act(obs)
            if hasattr(a, "text"):
                asked.append(a)
            obs, _, done, _, _ = env.step(a)
        self.assertTrue(all(a.text in texts and a.source == f"bank:{texts[a.text]}" for a in asked))
        self.assertEqual(len({a.source for a in asked}), len(asked))                       # never the same question twice
        self.assertEqual(codes(12)[:2], ["01", "02"])
        self.assertEqual(d.config()["name"], "bank")

    def test_cli_dry_run_and_smoke(self):
        out = self.tmp / "cli"
        env = {**os.environ, "PYTHONPATH": str(PKG.parent) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        p = subprocess.run([sys.executable, "-m", "viosce", "run", "--data", str(self.snap), "--doctor", "random", "--patient-offline", "scripted",
                            "--out", str(out), "--limit", "2", "--dry-run"], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(json.loads(p.stdout)["dry_run"])
        self.assertFalse(out.exists())
        p = subprocess.run([sys.executable, "-m", "viosce", "run", "--data", str(self.snap), "--doctor", "random", "--patient-offline", "scripted",
                            "--out", str(out), "--limit", "2"], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        p = subprocess.run([sys.executable, "-m", "viosce", "score", str(out), "--data", str(self.snap)], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        sub = self.tmp / "sub"
        for args in (["submit", "prepare", str(out), "--out", str(sub), "--agent-name", "random"], ["submit", "validate", str(sub)]):
            p = subprocess.run([sys.executable, "-m", "viosce", *args, "--data", str(self.snap)], capture_output=True, text=True, env=env)
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)

    def test_cli_lite_subset(self):
        env = {**os.environ, "PYTHONPATH": str(PKG.parent) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        snap = make_snapshot(self.tmp / "lite_snap")
        base = [sys.executable, "-m", "viosce", "run", "--data", str(snap), "--doctor", "random", "--patient-offline", "scripted"]
        p = subprocess.run(base + ["--out", str(self.tmp / "nolite"), "--subset", "lite"], capture_output=True, text=True, env=env)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("lite_ids.txt", p.stderr)                              # snapshot without Lite ⇒ clear refusal
        (snap / "profiles" / "lite_ids.txt").write_text("T-D0007-1\nT-D0100-1\n", encoding="utf-8")
        out = self.tmp / "lite"
        p = subprocess.run(base + ["--out", str(out), "--subset", "lite"], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        p = subprocess.run([sys.executable, "-m", "viosce", "score", str(out), "--data", str(snap)], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        rep = json.loads((out / "scores.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["lite"]["n_cases"], 2)
        self.assertFalse(rep["official_score"])                              # full-split official score needs all of dev
        self.assertIn("ViOSCE-Lite", p.stderr)
        p = subprocess.run(base + ["--out", str(self.tmp / "lite2"), "--subset", "lite", "--limit", "1"], capture_output=True, text=True, env=env)
        self.assertNotEqual(p.returncode, 0)                                 # Lite cannot be truncated

    def test_cli_compare(self):
        env = {**os.environ, "PYTHONPATH": str(PKG.parent) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        snap = make_snapshot(self.tmp / "cmp_snap")
        out = self.tmp / "cmp_run"
        p = subprocess.run([sys.executable, "-m", "viosce", "run", "--data", str(snap), "--doctor", "random", "--patient-offline", "scripted", "--out", str(out)],
                           capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        p = subprocess.run([sys.executable, "-m", "viosce", "compare", str(out), "--data", str(snap)], capture_output=True, text=True, env=env)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("dev_per_case.jsonl", p.stderr)                        # snapshot without per-case scores ⇒ clear refusal
        (snap / "leaderboard").mkdir()
        rows = [{"agent": "PERFECT", "profile_id": pid, "gold_disease_id": pid.split("-")[1], "n_rounds": 1, "strict_rr30": 1.0, "lenient_rr30": 1.0,
                 "strict_hit10": 1.0} for pid in ("T-D0007-1", "T-D0007-2", "T-D0100-1")]
        (snap / "leaderboard" / "dev_per_case.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        p = subprocess.run([sys.executable, "-m", "viosce", "compare", str(out), "--data", str(snap), "--json"], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        rep = json.loads(p.stdout)
        a = rep["agents"][0]
        self.assertEqual((a["agent"], a["n_common"], a["n_diseases"], a["theirs"]), ("PERFECT", 3, 2, 1.0))
        self.assertAlmostEqual(a["diff_yours_minus_theirs"], a["yours"] - 1.0, places=3)
        self.assertLessEqual(a["ci95"][0], a["diff_yours_minus_theirs"])
        self.assertLessEqual(a["diff_yours_minus_theirs"], a["ci95"][1])

    def test_llm_doctor_offline(self):
        from viosce.agents import LLMDoctor
        from viosce.agents.llm_doctor import parse_diagnoses, parse_question
        from viosce.llm import Usage

        class DocClient:
            def __init__(self):
                self.n, self.usage = 0, Usage()

            def complete(self, prompt=None, *, messages=None, max_tokens=256, **kw):
                self.n += 1
                if "Liệt kê" in messages[-1]["content"]:
                    return "1. Block nhĩ thất độ II (nghĩ nhiều)\n2. Nhịp nhanh thất\n- Viêm ruột thừa"
                return "Bác sĩ: Ngất bắt đầu từ khi nào?" if self.n < 3 else "KẾT THÚC"
        res = NameResolver(self.ds.diseases(), self.ds.disease_names())
        env = ViOSCEEnv(self.ds, ScriptedClient())
        obs, _ = env.reset(options={"profile_id": self.ds.ids[0]})
        d = LLMDoctor(DocClient(), res)
        d.reset(obs)
        while True:
            obs, _, term, _, _ = env.step(d.act(obs))
            if term:
                break
        rec, st = env.episode_record(), d.stats()
        self.assertEqual(rec["n_questions"], 2)
        self.assertEqual(rec["ranking"], ["D0007", "D0100"])
        self.assertEqual((st["stopped_by"], st["names_written"], st["names_mapped"]), ("doctor", 3, 2))
        self.assertEqual(parse_question("KẾT THÚC"), (None, True))
        self.assertEqual(parse_diagnoses("Viêm phổi; Lao phổi"), ["Viêm phổi", "Lao phổi"])

    def test_patient_request_body_matches_reference(self):
        """Patient requests must be byte-for-byte the maintainers' bodies: no system prompt, no seed, temperature 0, choice labels as strings."""
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from viosce.llm import RoleClient, RoleConfig
        from viosce.patient.sim import PatientLLM
        got = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append(b)
                content = b["structured_outputs"]["choice"][1] if "structured_outputs" in b else "Dạ có."
                fin = "length" if b["messages"][0]["content"] == "cut" else "stop"
                d = json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": b["model"],
                                "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": fin}],
                                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(d)))
                self.end_headers()
                self.wfile.write(d)

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            c = RoleClient(RoleConfig(base_url=f"http://127.0.0.1:{srv.server_port}/v1", model="m"), "patient")
            p = PatientLLM(c)
            self.assertEqual(p.call("xin chào", "t")[0], "Dạ có.")
            self.assertEqual(p.call("cut", "t")[0], None)                                   # finish_reason=length ⇒ no reply
            self.assertEqual(p.choose("chọn", ["a", "b", "c"], "t", False)[0], 1)
            self.assertEqual(p.choose("chọn", list("abcdefghijkl"), "t", True)[0], 1)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(got[0], {"model": "m", "temperature": 0.0, "max_tokens": 160, "messages": [{"role": "user", "content": "xin chào"}]})
        self.assertEqual(got[2], {"model": "m", "temperature": 0.0, "max_tokens": 8, "messages": [{"role": "user", "content": "chọn"}],
                                  "structured_outputs": {"choice": ["0", "1", "2"]}})
        self.assertEqual(got[3]["structured_outputs"]["choice"][:3], ["00", "01", "02"])
        self.assertEqual(c.usage.as_dict()["truncated"], 1)

    @unittest.skipUnless(os.environ.get("VIOSCE_DATA"), "set VIOSCE_DATA to a dataset snapshot to run real dev cases")
    def test_real_snapshot_two_cases(self):
        ds = load_dataset(os.environ["VIOSCE_DATA"])
        out = self.tmp / "real"
        mk = lambda dc: RandomDoctor(ds.question_bank(), ds.diseases(), seed=0)    # noqa: E731
        r = Runner(ds, mk, ScriptedClient(), None, out_dir=str(out), run_config={"patient": {"offline": "scripted"}, "doctor": mk(None).config()})
        self.assertEqual(r.run(select_ids(ds.ids, limit=2), quiet=True)["ok"], 2)
        rep = score_run(out, ds.root)
        cli = subprocess.run([sys.executable, str(ds.root / "evaluate.py"), "--predictions", str(out / "predictions.jsonl"), "--data", str(ds.root)],
                             capture_output=True, text=True, check=True)
        self.assertEqual(rep["itt_full_split"], json.loads(cli.stdout))
        self.assertTrue(ds.is_official())
        self.assertTrue(all("key" not in ds.patient_view(pid) for pid in ds.ids))


if __name__ == "__main__":
    unittest.main()
