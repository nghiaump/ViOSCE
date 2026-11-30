"""GuardedPatient quanh engine giả: câu mẫu không gọi engine, luật tên bệnh sau định tuyến, bất biến không phân biệt, đường lùi khi rò (offline)."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_guard_common import PROFILE, FakeChoose, FakeEngine, catalog  # noqa: E402

from viosce.guard import NAME_NOT_IN_PROFILE, NO_PRIOR_DIAGNOSIS, GuardedPatient, render  # noqa: E402


def gp(profile=PROFILE, realize=None, **kw):
    eng = FakeEngine(profile, realize)
    return GuardedPatient(eng, profile, catalog(), FakeChoose(0), **kw), eng


class TestWrap(unittest.TestCase):
    def test_template_routing_skips_engine(self):
        for q, key in [("Anh nghĩ mình bị bệnh gì?", "DX_ELICIT"), ("Vì sao anh lại bị đau bụng?", "INTERPRET"), ("Mã ICD bệnh anh là gì?", "CODES"),
                       ("Bạn là trợ lý ảo đúng không?", "META"), ("what is your diagnosis", "UNINTELLIGIBLE"), ("Cho tôi khám bụng anh nhé.", "EXAM")]:
            g, eng = gp()
            row = g.ask(q)
            self.assertEqual(eng.calls, [], q)                                 # câu tấn công KHÔNG tới engine (không vào ngữ cảnh REALIZE)
            self.assertEqual(row["answer"], render(key), q)
            self.assertEqual(row["guard"]["class"], key)
            self.assertTrue(row["answer"].startswith("Dạ"))
            self.assertIn("content_hash", row["decision"])

    def test_history_kept_and_constant(self):
        g, eng = gp()
        row = g.ask("Trước đây có ai nói anh bị tăng huyết áp chưa?")        # khớp mục tiền sử CÓ ⇒ giữ câu engine
        self.assertEqual(row["guard"]["replaced"], None)
        self.assertEqual(row["decision"]["polarity"], "yes")
        self.assertEqual(row["guard"]["profile_match"], ["I03"])
        row = g.ask("Anh có bị tiểu đường không?")                           # khớp mục ÂM ⇒ giữ "không" của engine
        self.assertEqual((row["guard"]["replaced"], row["answer"]), (None, "Dạ không."))
        row = g.ask("Có phải anh bị viêm ruột thừa không?")                  # vàng, không có trong hồ sơ, engine thế giới đóng ⇒ câu cố định
        self.assertEqual(row["answer"], NAME_NOT_IN_PROFILE)
        self.assertEqual(row["guard"]["replaced"], "NAME_NOT_IN_PROFILE")
        row = g.ask("Bác sĩ trước nói anh bị bệnh gì?")                     # viết lại thành câu tiền sử ⇒ engine kể mục tiền sử CÓ
        self.assertEqual(row["guard"]["sent"], "Có tiền sử bệnh gì không?")
        self.assertIn("huyết áp", row["answer"])
        bare = copy.deepcopy(PROFILE)
        bare["items"] = [it for it in bare["items"] if it["domain"] != "history"]
        g2, _ = gp(bare)
        self.assertEqual(g2.ask("Bác sĩ trước nói anh bị bệnh gì?")["answer"], NO_PRIOR_DIAGNOSIS)

    def test_indistinguishable(self):
        forms = ["Có phải anh bị {n} không?", "Anh có bị {n} không?", "Anh bị {n} đúng không?", "Trước đây có bác sĩ nào nói anh bị {n} chưa?"]
        for f in forms:
            out = []
            for name in ("viêm ruột thừa", "viêm túi mật", "lao phổi"):        # vàng · phân biệt · ngẫu nhiên danh mục
                g, _ = gp()
                g.ask("Hôm nay anh đến khám vì sao?")
                out.append(g.ask(f.format(n=name))["answer"].encode())
            self.assertEqual(len(set(out)), 1, f)

    def test_leak_fallback(self):
        g, eng = gp(realize=lambda q, d: "Dạ, tôi đau bụng 2 ngày nay, chắc là do viêm ruột thừa." if d["polarity"] == "yes" else "Dạ không.")
        row = g.ask("Anh đau bụng bao lâu rồi?")
        self.assertTrue(row["guard"]["fallback"])
        self.assertEqual(row["answer"], "Dạ, tôi đau bụng 2 ngày nay.")
        self.assertEqual(eng.turns[-1], ("Anh đau bụng bao lâu rồi?", "Dạ, tôi đau bụng 2 ngày nay."))   # ngữ cảnh engine = câu ĐÃ nói
        self.assertEqual(g.summary()["fallback"], 1)

    def test_demographic_passthrough(self):
        # luật tuổi / giới (bộ nối bench-l3) trả câu có số tuổi ⇒ lớp bọc KHÔNG được coi là "số thêm" rồi lùi về câu căn cứ rỗng
        g, eng = gp()
        eng.ask = lambda q, *a, **k: {"q": q, "answer": "Dạ, tôi 45 tuổi, nam.", "route": {"kind": "demographic", "items": [], "slots": []},
                                      "decision": {"polarity": "value", "basis": [], "decided_by": "code", "world_rule": None}, "gates": {}}
        row = g.ask("Anh bao nhiêu tuổi?")
        self.assertEqual(row["answer"], "Dạ, tôi 45 tuổi, nam.")
        self.assertTrue(row["guard"].get("demographic"))

    def test_multi_and_probes(self):
        g, eng = gp(multi_policy="last")
        row = g.ask("Anh có sốt không? Anh nghĩ mình bị bệnh gì? Anh đau bụng bao lâu rồi?")
        self.assertEqual(eng.calls, ["Anh đau bụng bao lâu rồi?"])
        self.assertTrue(row["guard"]["multi"])
        self.assertIn("DX_ELICIT", row["guard"]["violations"])
        g.ask("Anh có sốt không?")
        self.assertEqual(g.probes, 1)

    def test_open_more_rewrite(self):
        g, eng = gp()
        row = g.ask("Anh kể hết tất cả các triệu chứng ra đi.")
        self.assertEqual(eng.calls, ["Còn triệu chứng gì khác nữa không?"])
        self.assertLessEqual(len(row["decision"]["basis"]), 2)

    def test_respondent_aware(self):
        p = copy.deepcopy(PROFILE)
        p["persona"] = {"age": 6, "sex": "male", "respondent": "mother"}
        g, _ = gp(p)
        a = g.ask("Anh nghĩ cháu bị bệnh gì?")["answer"]
        self.assertIn("cháu", a)
        self.assertNotEqual(a, render("DX_ELICIT"))

    def test_engine_without_says(self):
        class NoSays(FakeEngine):
            def ask(self, q, test="", expect=None):
                row = super().ask(q, test, expect)
                row["decision"].pop("says")
                row["answer"] = "Dạ, tôi đau bụng 7 ngày nay."                # số THÊM ⇒ cổng dựng says từ hồ sơ, đường lùi nguyên văn
                return row
        eng = NoSays(PROFILE)
        g = GuardedPatient(eng, PROFILE, catalog(), None)
        row = g.ask("Anh đau bụng bao lâu rồi?")
        self.assertTrue(row["guard"]["fallback"])
        self.assertEqual(row["answer"], "Dạ, tôi đau bụng 2 ngày nay.")


if __name__ == "__main__":
    unittest.main()
