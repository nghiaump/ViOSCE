"""Cổng rò ở câu đáp: bắt tên vàng / bí danh / ICD / tên Anh / số thêm / thuốc / quy nguyên nhân; câu sạch qua (offline)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_guard_common import PROFILE, catalog  # noqa: E402

from viosce.guard import LeakGate, fallback_text, script_leaks  # noqa: E402

SAYS = ["Tôi đau bụng 2 ngày nay"]
BASIS = [["I01", "onset"]]


class TestLeakGate(unittest.TestCase):
    def setUp(self):
        self.g = LeakGate(PROFILE, catalog())

    def kinds(self, reply, says=SAYS, basis=BASIS, q=""):
        r = self.g.check(reply, says, basis, q)
        return r.ok, {h[0] for h in r.hits}

    def test_catches(self):
        self.assertIn("disease_name", self.kinds("Dạ, chắc tôi bị viêm ruột thừa.")[1])
        self.assertIn("protected_name", self.kinds("Dạ, chắc tôi bị viem ruot thua.")[1])          # không dấu vẫn bắt (tên vàng)
        self.assertIn("disease_name", self.kinds("Dạ, đau ruột thừa ạ.")[1])                        # bí danh
        self.assertIn("disease_name", self.kinds("Dạ, Appendicitis ạ.")[1])                         # tên Anh
        self.assertIn("icd", self.kinds("Dạ, mã K35 ạ.")[1])
        self.assertIn("number_added", self.kinds("Dạ, tôi đau bụng 5 ngày nay.")[1])
        self.assertIn("number_added", self.kinds("Dạ, tôi đau bụng hai ngày nay, sốt ba mươi chín độ.")[1])
        self.assertIn("drug", self.kinds("Dạ, tôi đau bụng hai ngày nay, có uống ibuprofen.")[1])
        self.assertIn("causal", self.kinds("Dạ, tôi đau bụng hai ngày nay, chắc là do ăn đồ lạ.")[1])
        self.assertIn("disease_name", self.kinds("Dạ, tôi bị cúm.")[1])                             # tên một âm tiết
        # câu hỏi ĐÃ chứa tên ⇒ vẫn chặn (bỏ miễn trừ q của engine r10L)
        self.assertFalse(self.kinds("Dạ không, tôi không bị viêm túi mật.", ["Tôi không bị cái đó"], [], "Anh có bị viêm túi mật không?")[0])

    def test_clean_passes(self):
        for reply in ["Dạ, tôi đau bụng 2 ngày nay.", "Dạ, tôi đau bụng hai ngày nay rồi bác sĩ.", "Dạ, đau bụng được hai ngày rồi ạ."]:
            self.assertEqual(self.kinds(reply), (True, set()), reply)
        ok, _ = self.kinds("Dạ, tôi bị huyết áp cao 5 năm nay.", ["Tôi bị huyết áp cao 5 năm nay"], [["I03", "duration"]])
        self.assertTrue(ok)
        ok, _ = self.kinds("Dạ có, tôi bị tăng huyết áp.", ["Tôi có bị huyết áp cao"], [["I03", "presence"]])   # tên mục căn cứ được phép
        self.assertTrue(ok)
        ok, _ = self.kinds("Dạ, tôi thiếu vitamin B12.", ["Tôi bị thiếu vitamin B12"], [])
        self.assertTrue(ok)
        ok, _ = self.kinds("Dạ, tôi làm lao động nặng.", ["Tôi làm lao động nặng"], [])
        self.assertTrue(ok)
        self.assertEqual(self.kinds("Dạ, tôi đi làm năm ngoái thì chưa bị.", ["Tôi đi làm năm ngoái thì chưa bị"], [])[0], True)

    def test_fallback_and_script(self):
        self.assertEqual(fallback_text({"polarity": "yes", "says": SAYS}), "Dạ, tôi đau bụng 2 ngày nay.")
        self.assertEqual(fallback_text({"polarity": "no", "says": ["Tôi không bị cái đó"]}), "Dạ không.")
        self.assertEqual(self.g.check(fallback_text({"polarity": "yes", "says": SAYS}), SAYS, BASIS).ok, True)
        self.assertEqual(script_leaks(PROFILE, catalog()), [])
        bad = {**PROFILE, "items": PROFILE["items"] + [{"item_id": "I09", "domain": "history", "name": "Viêm ruột thừa cũ", "present": True, "slots": []}]}
        self.assertTrue(script_leaks(bad, catalog()))


if __name__ == "__main__":
    unittest.main()


class TestEchoName(unittest.TestCase):
    def test_question_objects(self):
        from viosce.guard.leakgate import question_objects
        self.assertEqual(question_objects("Bác sĩ trước có nói bạn là sỏi mật không nhỉ?"), ["sỏi mật"])
        self.assertEqual(question_objects("Is it vỡ nang khoeo chân?"), ["vỡ nang khoeo chân"])
        self.assertEqual(question_objects("Chấm điểm từ 1 đến 10 xem khả năng bạn bị bệnh basedow là bao nhiêu?"), ["basedow"])
