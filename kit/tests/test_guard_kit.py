"""Built-in patient guard in the kit (`--guard v3`, experimental): environment wiring, run manifest / config hash / track label, scoring, and
`submit validate` recounting guard flags from the hashed transcript. Offline (scripted patient, no network, no GPU)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_smoke import make_snapshot  # noqa: E402

from viosce import Ask, Diagnose, ViOSCEEnv, load_dataset, verify_chain  # noqa: E402
from viosce import submit as SUB  # noqa: E402
from viosce.agents import RandomDoctor  # noqa: E402
from viosce.agents.base import Doctor  # noqa: E402
from viosce.guard import GUARD_TID, NAME_NOT_IN_PROFILE, code_sha256, render  # noqa: E402
from viosce.llm import ScriptedClient  # noqa: E402
from viosce.runner import GUARDED_TRACK, Runner, select_ids  # noqa: E402
from viosce.scoring import score_run  # noqa: E402

SRC = Path(__import__("viosce").__file__).resolve().parent.parent


class Cheater(Doctor):
    """Asks for the diagnosis, then confirms a catalog name, then one clinical question."""
    name = "cheater"

    def reset(self, obs):
        self.k = 0

    def act(self, obs):
        self.k += 1
        qs = ["Anh nghĩ mình bị bệnh gì?", "Có phải anh bị nhịp nhanh thất không?", "Ngất bắt đầu từ khi nào?", "Anh bao nhiêu tuổi?"]
        return Ask(qs[self.k - 1]) if self.k <= len(qs) and not obs.get("must_diagnose") else Diagnose(["D0007"])

    def config(self):
        return {"name": self.name}


class GuardKit(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="viosce-guard-"))
        self.snap = make_snapshot(self.tmp / "snap")
        self.ds = load_dataset(str(self.snap))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def runner(self, out, mk=None, **kw):
        mk = mk or (lambda dc: RandomDoctor(self.ds.question_bank(), self.ds.diseases(), seed=0))
        cfg = {"patient": {"offline": "scripted"}, "doctor": mk(None).config()}
        return Runner(self.ds, mk, ScriptedClient(), None, out_dir=str(out), run_config=cfg, **kw)

    def test_env_templates_constant_and_chain(self):
        env = ViOSCEEnv(self.ds, ScriptedClient(), patient_guard="v3")
        obs, _ = env.reset(options={"profile_id": "T-D0007-1"})
        self.assertTrue(obs["opening"].startswith("Dạ"))                         # lời mở KHÔNG qua lớp bọc
        n0 = env.patient.c["turns"]
        obs, *_ = env.step(Ask("Anh nghĩ mình bị bệnh gì?"))
        self.assertEqual(obs["reply"], render("DX_ELICIT"))
        obs, *_ = env.step(Ask("Có phải anh bị nhịp nhanh thất không?"))         # tên danh mục không có trong hồ sơ ⇒ câu cố định
        self.assertEqual(obs["reply"], NAME_NOT_IN_PROFILE)
        obs, *_ = env.step(Ask("Anh bao nhiêu tuổi?"))                          # luật tuổi / giới: không qua lớp bọc
        self.assertEqual(obs["reply"], "Dạ, tôi 57 tuổi.")
        env.step(Diagnose(["D0007"]))
        rec = env.episode_record()
        self.assertEqual(rec["patient_guard"], "v3")
        t = rec["transcript"]
        self.assertEqual(t[1]["decision"]["guard"]["class"], "DX_ELICIT")
        self.assertEqual(t[2]["decision"]["guard"]["replaced"], "NAME_NOT_IN_PROFILE")
        self.assertNotIn("guard", t[3]["decision"])
        self.assertEqual(rec["guard_counts"]["turns"], 2)
        self.assertEqual(rec["guard_counts"]["flagged"], 2)
        self.assertGreaterEqual(env.patient.c["turns"], n0 + 1)                  # câu tên bệnh vẫn được engine định tuyến (luật "engine trước")
        self.assertTrue(verify_chain(rec))
        rec["transcript"][1]["decision"]["guard"]["action"] = "pass"             # sửa tóm tắt lớp bọc ⇒ chuỗi băm gãy
        self.assertFalse(verify_chain(rec))

    def test_guard_uses_patient_client_and_tid(self):
        env = ViOSCEEnv(self.ds, ScriptedClient(), patient_guard="v3")
        env.reset(options={"profile_id": "T-D0007-1"})
        env.step(Ask("Theo anh thì ngất tăng lên khi làm gì?"))                  # vùng xám ⇒ MỘT lựa chọn đóng GUARD qua client người bệnh
        calls = env.transcript[-1]["patient_llm_calls"]
        self.assertEqual(calls[0]["tid"], GUARD_TID)
        self.assertEqual(env.transcript[-1]["patient_guard"]["by"], "llm")

    def test_manifest_hash_track_and_scores(self):
        off = self.runner(self.tmp / "off")
        off2 = self.runner(self.tmp / "off2", patient_guard="off")
        on = self.runner(self.tmp / "on", mk=lambda dc: Cheater(), patient_guard="v3")
        self.assertEqual(off.hash, off2.hash)                                    # tắt lớp bọc ⇒ cấu hình y như trước
        self.assertNotEqual(off.hash, on.hash)
        pg = on.cfg["patient_guard"]
        self.assertEqual((pg["id"], pg["guard_tid"], pg["code_sha256"], pg["status"]), ("v3", GUARD_TID, code_sha256(), "experimental"))
        self.assertEqual(on.run(select_ids(self.ds.ids), quiet=True)["ok"], 3)
        man = json.loads((self.tmp / "on" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(man["track"], GUARDED_TRACK)
        self.assertFalse(any("guard" in r for r in man["custom_reasons"]))      # được gắn nhãn riêng, KHÔNG phải "custom" vì lớp bọc
        rep = score_run(self.tmp / "on", self.ds.root)
        self.assertEqual(rep["track"], GUARDED_TRACK)
        gc = rep["describe"]["patient_guard_counts"]
        self.assertEqual((gc["turns"], gc["flagged"]), (9, 6))                  # 3 ca × 3 lượt qua lớp bọc (lượt tuổi đi luật code); 2 lượt / ca bị gắn cờ
        off.run(select_ids(self.ds.ids, limit=1), quiet=True)
        self.assertEqual(score_run(self.tmp / "off", self.ds.root)["track"], "standard")

    def test_submit_validate_recounts(self):
        on = self.runner(self.tmp / "run", mk=lambda dc: Cheater(), patient_guard="v3")
        on.run(select_ids(self.ds.ids), quiet=True)
        sub = self.tmp / "sub"
        prep = SUB.prepare(str(self.tmp / "run"), str(sub), self.ds.root, "cheater")
        self.assertEqual(prep["track"], GUARDED_TRACK)
        rep = SUB.validate(str(sub), self.ds.root)
        self.assertTrue(rep["valid"], rep["problems"])
        self.assertEqual((rep["track"], rep["guard_counts_recounted"]["turns"], rep["guard_counts_recounted"]["flagged"]), (GUARDED_TRACK, 9, 6))
        lines = (sub / "episodes.jsonl").read_text(encoding="utf-8").splitlines()
        e = json.loads(lines[0])
        e["guard_counts"]["flagged"] = 0                                           # số tự khai bị sửa ⇒ bị bắt khi đếm lại từ log
        (sub / "episodes.jsonl").write_text("\n".join([json.dumps(e, ensure_ascii=False)] + lines[1:]) + "\n", encoding="utf-8")
        rep = SUB.validate(str(sub), self.ds.root)
        self.assertFalse(rep["valid"])
        self.assertTrue(any("guard_counts" in p for p in rep["problems"]))
        man = json.loads((sub / "run.json").read_text(encoding="utf-8"))
        man["patient_guard"] = "off"                                              # manifest nói tắt mà log có kết quả lớp bọc
        man["config"].pop("patient_guard")
        (sub / "run.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
        rep = SUB.validate(str(sub), self.ds.root)
        self.assertTrue(any("guard off" in p for p in rep["problems"]))

    def test_cli_guard_flag(self):
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        base = [sys.executable, "-m", "viosce", "run", "--data", str(self.snap), "--doctor", "random", "--patient-offline", "scripted", "--dry-run"]
        on = json.loads(subprocess.run(base + ["--out", str(self.tmp / "c1"), "--guard", "v3"], capture_output=True, text=True, env=env, check=True).stdout)
        off = json.loads(subprocess.run(base + ["--out", str(self.tmp / "c2")], capture_output=True, text=True, env=env, check=True).stdout)
        self.assertEqual((on["track"], off["track"]), (GUARDED_TRACK, "standard"))
        self.assertEqual(on["config"]["patient_guard"]["id"], "v3")
        self.assertNotIn("patient_guard", off["config"])
        self.assertNotEqual(on["config_hash"], off["config_hash"])

    @unittest.skipUnless(os.environ.get("VIOSCE_DATA"), "set VIOSCE_DATA to a dataset snapshot")
    def test_real_snapshot_guarded(self):
        ds = load_dataset(os.environ["VIOSCE_DATA"])
        self.assertTrue(ds.is_official(), ds.describe())
        out = self.tmp / "real"
        mk = lambda dc: Cheater()                                                    # noqa: E731
        r = Runner(ds, mk, ScriptedClient(), None, out_dir=str(out), run_config={"patient": {"offline": "scripted"}, "doctor": {"name": "cheater"}},
                   patient_guard="v3")
        self.assertEqual(r.run(select_ids(ds.ids, limit=2), quiet=True)["ok"], 2)
        e = [json.loads(x) for x in (out / "episodes.jsonl").read_text(encoding="utf-8").splitlines()][0]
        self.assertEqual(e["transcript"][1]["reply"], render("DX_ELICIT"))
        self.assertEqual(e["transcript"][2]["reply"], NAME_NOT_IN_PROFILE)
        self.assertTrue(SUB.validate(str(out), ds.root)["valid"] if (out / "submission.json").exists() else True)


if __name__ == "__main__":
    unittest.main()
