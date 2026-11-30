"""Engine người bệnh ViOSCE r10L-2 — bản CHÉP CƠ HỌC của engine r10L dùng ở bench-l3 (định tuyến ba tầng · quyết nội dung bằng code · diễn đạt · cổng).

SINH TỰ ĐỘNG bởi script xuất của nhóm phát triển từ mã nguồn engine (sha256 nguồn aa035dfe33874714); KHÔNG sửa tay — mọi thay đổi hành vi phải tăng
SIMULATOR_VERSION. Thay đổi so với nguồn (liệt kê đủ):
  1. import: bảng chuỗi / bộ nối dùng `viosce.patient.text` (bản chép thư viện chuẩn) thay cho mô-đun nội bộ;
  2. `Ctx.__init__` nạp khoá nối / lõi / đồng nghĩa / thuật ngữ từ `data/sim_r10L-2.json` thay cho ngân hàng + danh mục nội bộ;
  3. `Patient.__init__`: tên bệnh vàng (bộ chặn lộ tên) nhận ở dạng BĂM (`forbidden=[HashedPhrase]`), hồ sơ phía người bệnh không có `key`; `llm` bắt buộc;
  4. bỏ client LLM nội bộ, bộ nhớ đệm lựa chọn, ba phép thử, CLI (không dùng khi chạy);
  5. chú thích: tên mô hình riêng được thay bằng "LLM" (chỉ chú thích / docstring; prompt và luật NGUYÊN VĂN);
  6. (r10L-2) khối bù khoá / lõi cho triệu chứng mới (`_core_add`) chạy lúc XUẤT dữ liệu; kết quả nằm sẵn trong `data/sim_r10L-2.json`.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import time

from . import text as PP

LIMITS = {"max_targets": 3, "realize_max_tokens": 160, "choose_max_tokens": 8, "on_more_per_turn": 2, "max_slots_per_turn": 2, "ctx_turns": 2}   # 160 ≈ 3× câu say dài nhất đo (15 tiếng)
OPEN_MORE = re.compile(r"(\b(còn|ngoài ra|ngoài)\b.*\b(gì|nào)\b.*\b(nữa|khác)\b|\b(triệu chứng|vấn đề|bệnh|khó chịu|điều) (gì|nào) (khác|nữa)\b)", re.I)
OPEN_NOT_SLOT = re.compile(r"(\blan\b|chỗ nào|ở đâu|vị trí)", re.I)          # B1 G6: "đau có lan sang chỗ nào khác không" ⛔ là hỏi mở
OPENING = re.compile(r"(đến khám vì|đi khám vì|lý do|vì sao.*(khám|đến)|bị (gì|sao) (mà|vậy|thế)|thấy (trong người|khó chịu) (thế nào|ra sao|gì))", re.I)
CANNOT_KNOW = re.compile(r"(xét nghiệm|siêu âm|chụp|x-?quang|điện tim|nội soi|kết quả|chỉ số|men gan|công thức máu|huyết áp (của|đo)|bác sĩ khám thấy)", re.I)
DOMAIN_WORDS = [("social", r"(tiếp xúc|hàng xóm|(ai|người) (ở )?(xung )?quanh|nuôi (chó|mèo|gà|chim|thú|vật|con)|thú nuôi)"),
                ("family", r"(gia đình|trong nhà|bố mẹ|cha mẹ|anh chị em|người thân|họ hàng|ông bà|ruột thịt|anh trai|chị gái|em trai|em gái|ông nội|bà nội|ông ngoại|bà ngoại)"), ("habit", r"(rượu|bia|thuốc lá|hút thuốc|hút\b.{0,20}\bthuốc|điếu|chích|ma túy|ma tuý|cà phê)"), 
                ("allergy", r"(dị ứng)"), ("history", r"(tiền sử|bệnh nền|bệnh mạn)"),         # vòng 7: xét TRƯỚC thuốc ("dị ứng thuốc", "tiền sử … thuốc …")
                ("medication", r"\b(thuốc|uống thuốc|đang dùng)\b"),
                ("history", r"(tiền sử|bệnh nền|bệnh gì khác|bệnh mạn|từng bị|đã từng|trước đây.*bệnh|phẫu thuật|mổ)"),
                ("obgyn", r"(kinh nguyệt|có thai|mang thai|sinh con)")]
YN = re.compile(r"\b(có|hay)\b.*\b(không|chưa)\b[\s,]*(ạ|à|nhé|nhỉ|vậy|thế|hả)?[\s?.!]*$", re.I)   # vòng 10: "… không ạ?" (237 / 600 câu tự do A) trước đây ⛔ nhận là câu có / không
SLOT_WORDS = [("quality", r"(như (bị )?(đè|bóp|thắt|dao đâm|kim châm|rát|nóng|xé|vặn|quặn)|đè nặng|bóp nghẹt|khởi phát đột ngột hay từ từ|ấn (\w+ ){0,3}vào|vết lõm|lõm xuống)"),
              ("frequency", r"((bao nhiêu|mấy) lần|mấy ngày (\w+ ){0,2}một lần|bao lâu (\w+ ){0,3}một lần)"),
              ("aggravating", r"(thì .{0,20}(đau|nặng|tăng|khó chịu|ho|mệt)( \w+){0,2} hơn)"),
              ("location", r"(ở (những )?(?!mức|độ|kiểu|lúc|khi|thời|việc)\w+ nào|những chỗ nào)"),
              ("functional_impact", r"(khó khăn|việc (gì|nào)|ảnh hưởng)"),
              ("progression", r"(từ lúc .{0,20}(đến|tới) (giờ|nay)|(đến|tới) (giờ|nay) .{0,20}(thế nào|ra sao))"),
              ("aggravating", r"((nặng lên|tăng lên|nặng hơn|đau hơn) (khi|lúc) nào)"),
              ("frequency", r"(bao lâu (\w+ ){0,2}một lần|mấy lần|thường xuyên|mỗi ngày mấy|hay bị)"),
              ("aggravating", r"((có làm|làm cho|làm) .{0,20}(nặng|tăng|nhiều|đau|khó) hơn)"),
              ("severity", r"(nhiều hay ít|bao nhiêu độ|mấy độ|cao nhất)"),
              ("onset", r"(bao lâu|từ khi nào|từ lúc nào|bắt đầu|mấy ngày|mấy tuần|mấy tháng|khởi phát|đột ngột hay từ từ|xuất hiện)"),
              ("location", r"(ở đâu|chỗ nào|vị trí|bên nào|vùng nào|khắp|chỗ)"), ("radiation", r"\blan\b"),
              ("quality", r"(như thế nào|ra sao|kiểu gì|cảm giác|màu|khan hay|có đàm|có đờm|tính chất|quay|ấn vào)"),
              ("timing", r"(lúc nào|khi nào trong ngày|ban đêm|buổi sáng|buổi chiều|từng cơn|liên tục|mỗi cơn)"),
              ("severity", r"(nặng (cỡ|thế|lắm|hay nhẹ|nhẹ|như thế nào|ra sao|không)|nặng$|mức độ|thang|mấy điểm|0 (tới|đến) 10|nhiều không|dữ dội|nhẹ)"),
              ("aggravating", r"((tăng|nặng hơn|đau hơn|nhiều hơn)\b.{0,20}\b(khi|sau|lúc)\b|làm .{0,20}tăng|khi nào thì (tăng|nặng)|gắng sức)"),
              ("relieving", r"(đỡ|giảm|bớt|dễ chịu hơn|hết đau)"), ("progression", r"(tăng dần|diễn tiến|thay đổi|nặng dần|ngày càng|so với lúc đầu|dời|chuyển)"),
              ("functional_impact", r"(ảnh hưởng|sinh hoạt|làm việc|đi lại|ăn uống được)"),
              ("amount", r"(\bbao nhiêu\b(?! lần)|mấy (ký|kg|lít|gói|viên|cốc|ly|chai|điếu|miếng))"), ("frequency", r"(mấy lần|thường xuyên|bao lâu một lần|mỗi ngày|mỗi tuần|hay bị)"),
              ("source", r"(ai kê|mua ở đâu|bác sĩ nào|ở đâu kê|tự mua)"), ("who", r"(\bai\b|người nào)"), ("duration", r"(bao lâu|mấy năm|bao nhiêu năm|từ năm)")]
SIBLING = {"amount": ["severity", "frequency"], "severity": ["amount", "functional_impact"], "onset": ["duration"], "duration": ["onset"], "radiation": ["location"],
           "location": ["radiation"], "frequency": ["timing"], "timing": ["frequency"], "progression": ["onset"]}   # trial1: "bao nhiêu độ" ⇒ severity; "lan tới đâu" ⇒ location
YN_SLOT_WORDS = [("functional_impact", r"làm .{0,25}(mất ngủ|ngã|khó|không .{0,15}được|nghỉ|bỏ)"),
                 ("progression", r"((to|nặng|đậm|nhiều|vàng|sưng|phù|tăng|lan) (dần|lên|ra)|ngày càng|nhanh (lên|hơn)|trong thời gian ngắn)"),
                 ("aggravating", r"((đậm|nặng|tăng|đau|ho|khó thở|mệt|nhiều) hơn.{0,30}\b(khi|sau|lúc)\b|sau khi .{0,25}(có|thì) .{0,15}(hơn|tăng))"),
                 ("quality", r"(có (đờm|đàm|bọt|máu|mùi)|khan|ấn vào .{0,20}lõm|vết lõm|quay|chua|đắng|rát)"),
                 ("timing", r"(về đêm|ban đêm|buổi sáng|lúc ngủ dậy|từng cơn|liên tục|khi nằm)"),
                 ("severity", r"(ngã|ngất|nặng lắm|dữ dội|không chịu nổi)")]
REALIZE = ("Bạn đóng vai NGƯỜI BỆNH {persona} đang được bác sĩ hỏi bệnh ở phòng khám, xưng \"tôi\".\n{ctx}Bác sĩ vừa hỏi: «{q}»\n"
           "Điều bạn được nói lượt này (CHỈ dùng đúng các ý dưới, không thêm triệu chứng, chi tiết, con số hay tên bệnh nào khác):\n{basis}\n"
           "Trả lời 1–2 câu ngắn, lời người bệnh bình thường, mở đầu \"Dạ\". {yn}Chỉ trả câu trả lời, không giải thích.")
POLARITY = ("Bác sĩ hỏi người bệnh: «{q}»\nHồ sơ của người bệnh ghi:\n{says}\nDựa ĐÚNG vào hồ sơ trên, câu trả lời là gì? Chọn MỘT mã.\n0. có\n1. không\n"
            "2. không rõ (hồ sơ không nói tới điều được hỏi)\nMã:")
LEAD = {"yes": "Câu trả lời PHẢI mở đầu \"Dạ có\". ", "no": "Câu trả lời PHẢI mở đầu \"Dạ không\". ", "unsure": "Nói là bạn không để ý điều đó. "}
YN_HINT = "Câu hỏi có / không ⇒ mở đầu \"Dạ có\" hoặc \"Dạ không\" rồi tối đa một chi tiết lấy từ ý trên. "
CHOOSE_ITEM = ("Bác sĩ hỏi người bệnh: «{q}»\nCâu hỏi này hỏi về MỤC nào trong hồ sơ người bệnh dưới đây? Chọn MỘT mã. Nếu không mục nào khớp, chọn mã của "
               "\"không có trong hồ sơ\".\n{opts}\nMã:")
LAYER2 = ("Bác sĩ hỏi người bệnh: «{q}»\nMáy đã xác định câu hỏi đang nói về \"{item}\". Bác sĩ đang hỏi KHÍA CẠNH nào? Mỗi dòng dưới là một khía cạnh, kèm điều "
          "hồ sơ người bệnh ghi (hoặc \"hồ sơ không ghi\"). Chọn MỘT mã theo LOẠI câu hỏi của bác sĩ (bao lâu ⇒ khía cạnh thời gian; ở đâu ⇒ vị trí …), kể cả khi "
          "bác sĩ hỏi kiểu có / không về khía cạnh đó (\"có lan lên vai không?\" ⇒ khía cạnh lan). Chỉ chọn \"chỉ hỏi có bị / có không\" khi bác sĩ hỏi có bị / có dùng "
          "hay không mà không hỏi khía cạnh nào.\n{opts}\nMã:")
LAYER2_TID = "ppv2_layer2_v4"                                                   # v4 (vòng 7): lời dặn về như v2 (câu "kể cả khi tả lại bằng nhiều từ" của v3 kéo LLM về "có / không": vòng 6 mất 26 câu T1 A) · v3 (vòng 6): + "hỏi từng thứ một" cho câu nhắc nhiều triệu chứng; tên + tên thường ở dòng có / không · v1 (loop r3L): ý `say` trần + "mã cuối = khía cạnh không ghi" ⇒ LLM chọn mã cuối 233 / 554 câu T1
AXES = {"symptom": ["onset", "location", "quality", "radiation", "timing", "severity", "aggravating", "relieving", "progression", "functional_impact"],
        "habit": ["amount", "frequency", "duration"], "medication": ["source", "frequency", "amount", "duration"], "history": ["duration"], "family": ["who"]}
SLOT_Q = {"onset": "bắt đầu từ khi nào / bị bao lâu rồi", "location": "ở chỗ nào, vùng nào", "quality": "tính chất: như thế nào, kiểu gì, màu / dạng gì",
          "radiation": "có lan đi đâu không", "timing": "xảy ra lúc nào, từng cơn hay liên tục", "severity": "nặng hay nhẹ, mức độ (đau / khó chịu tới đâu)",
          "aggravating": "làm gì / lúc nào thì nặng hơn", "relieving": "làm gì / lúc nào thì đỡ", "progression": "diễn tiến: tăng dần, giảm dần hay không đổi",
          "functional_impact": "ảnh hưởng ăn ngủ, đi lại, sinh hoạt, làm việc (làm được / không làm được gì)", "duration": "đã bao lâu rồi, mấy năm", "amount": "lượng: nhiều hay ít, bao nhiêu",
          "frequency": "mấy lần, có thường xuyên không, dùng thế nào", "source": "ai kê, mua ở đâu", "who": "ai (người nào) bị"}
REROUTE = ("Bác sĩ hỏi người bệnh: «{q}»\nDưới đây là các mục trong hồ sơ người bệnh. Câu hỏi có hỏi ĐÚNG về một mục nào không (cùng triệu chứng / thuốc / bệnh / "
           "thói quen, kể cả khi bác sĩ dùng từ khác)? Chọn mã mục đó. Câu hỏi về điều KHÔNG có trong danh sách ⇒ mã 0 (đừng chọn mục chỉ vì gần giống).\n{opts}\nMã:")
REROUTE_TID = "ppv2_reroute_v2"
REROUTE_ABS = ("Bác sĩ hỏi người bệnh: «{q}»\nMáy nhận ra câu hỏi nhắc «{absent}» — hồ sơ người bệnh KHÔNG có mục này. Bác sĩ đang hỏi người bệnh có bị «{absent}» "
               "không (mã 0), hay thật ra hỏi về MỘT mục dưới đây của hồ sơ (cùng điều đó nói bằng từ khác, hoặc một khía cạnh — thời gian, mức độ, số lần … — của "
               "mục đó)? Đừng chọn mục chỉ vì cùng vùng cơ thể hay vì đang được bàn.\n{opts}\nMã:")
REROUTE_ABS_TID = "ppv2_reroute_abs_v1"                                         # vòng 6: thay CODE_FOCUS_ABSENT (tầng 2 của mục đang bàn + dòng "triệu chứng KHÁC" ở cuối)
CTX_PRE_ACC = re.compile(r"\b(ngoài|ngoài ra|khi|lúc|sau khi|trước khi|do|vì|từ khi|mỗi khi|lan|trị|chữa|giảm|chống)\b(\s+\S+){0,2}\s*$")   # vòng 6: khớp CÓ dấu ("mức độ" ⛔ "do", "thượng vị" ⛔ "vì")
CTX_PRE_FOLD = re.compile(r"\b(ngoai|ngoai ra|khi|luc|sau khi|truoc khi|do|vi|tu khi|moi khi|lan|tri|chua|giam|chong)\b(\s+\S+){0,2}\s*$")
CTX_PRE_DOM = re.compile(r"\b(sau khi|trước khi|khi|lúc|mỗi khi|từ khi)\b(\s+\S+){0,4}\s*$")   # "sau khi uống thuốc chống dị ứng" ⇒ cả cụm là bối cảnh
CONJ_CORE = {"va", "hoac", "hay", "cung", "kem", "voi"}
CONJ_TOK = CONJ_CORE | {"theo", "bi", "la"}
LIST_TOK = CONJ_TOK | {"co", "cam", "giac", "thay", "tinh", "trang", "trieu", "chung", "ca", "nua", "them", "nhu"}
FILLER = {"anh", "chi", "bac", "em", "ban", "co", "chu", "ong", "ba", "be", "con", "chau", "minh", "bi", "khong", "chua", "a", "thay", "cam", "giac", "van", "dang",
          "nua", "vay", "the", "dao", "nay", "gan", "day", "hien", "gio", "tinh", "trang", "trieu", "chung", "nhe", "oi", "thi"}   # ⛔ "hay" ("có HAY bị" = tần suất)
GENERIC_DOM = re.compile(r"\b(thuốc|bệnh)\b[^?.,;]{0,30}?(?<!thế )(?<!cỡ )(?<!lúc )(?<!khi )(?<!mức )\b(gì|nào)\b|\b(đang dùng|đang uống|sử dụng) (gì|những gì)\b", re.I)   # vòng 7: "thuốc hay thực phẩm chức năng nào"
KHAC = re.compile(r"\b(khác|nào khác)\b", re.I)                                  # "thuốc trị huyết áp hay thuốc nào KHÁC" ⇒ vẫn là câu chung
PURPOSE = re.compile(r"\b(để|điều trị|trị|chữa|cho bệnh)\b", re.I)
DEMONST = re.compile(r"\b(này|đó|ấy|kia)\b", re.I)
PAIN_NOT = re.compile(r"\b(giảm|chống|thuốc|bớt|hết|cắt)\s*$", re.I)              # "thuốc giảm ĐAU" ⛔ là cơn đau (vòng 6)
CHANGE = re.compile(r"\b(đỡ|giảm|bớt|hết|tăng|nặng hơn|đậm hơn|nhiều hơn)\b", re.I)                                                 # v1 (loop r3L): "không có trong hồ sơ" ở CUỐI, LLM hầu như không chọn
DOM_VI = {"symptom": "triệu chứng", "habit": "thói quen", "medication": "thuốc đang dùng", "history": "tiền sử bệnh", "family": "gia đình", "allergy": "dị ứng",
          "social": "sinh hoạt / tiếp xúc", "obgyn": "kinh nguyệt / thai sản", "general": "toàn thân", "known_result": "kết quả cũ"}
ROUTE_ONLY = False                                                               # --route-only: chỉ định tuyến + quyết định (không gọi realize)
ROUTER = "layered"                                                               # "rules" = bộ luật bắt chữ cũ (trial0–loop r2), giữ để so
CHOOSE_SLOT = ("Bác sĩ hỏi người bệnh về \"{item}\": «{q}»\nHồ sơ của người bệnh về mục này có các ý dưới. Ý nào TRẢ LỜI đúng câu bác sĩ hỏi? "
               "Chọn MỘT mã; không ý nào trả lời được thì chọn mã cuối.\n{opts}\nMã:")
SLOT_VI = {"onset": "bắt đầu khi nào / bao lâu", "location": "ở đâu", "quality": "tính chất (như thế nào)", "radiation": "lan đi đâu", "timing": "lúc nào / từng cơn hay liên tục",
           "severity": "nặng nhẹ", "aggravating": "tăng khi nào", "relieving": "đỡ khi nào", "progression": "diễn tiến theo thời gian", "functional_impact": "ảnh hưởng sinh hoạt",
           "presence": "có hay không", "duration": "bao lâu rồi", "amount": "bao nhiêu", "frequency": "mấy lần / thường xuyên", "source": "ai kê / ở đâu ra", "who": "ai"}
NUMW = {1: "một", 2: "hai", 3: "ba", 4: "bốn", 5: "năm", 6: "sáu", 7: "bảy", 8: "tám", 9: "chín", 10: "mười", 12: "mười hai", 15: "mười lăm", 20: "hai mươi", 30: "ba mươi"}


def slots_q_early(q: str) -> set:
    return {sn for sn, pat in SLOT_WORDS + YN_SLOT_WORDS if re.search(pat, q, re.I)}


def chash(basis: list, polarity: str, says: list) -> str:
    return hashlib.sha256(json.dumps([basis, polarity, says], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


class Ctx:
    """Tài nguyên dùng chung: bộ nối lõi (khoá ngân hàng câu hỏi), lõi theo mã triệu chứng, đồng nghĩa triệu chứng, thuật ngữ cấm — nạp từ dữ liệu kit."""

    def __init__(self, data: dict, variant: str = "default"):
        v = data["variants"][variant]
        self.keys = {tuple(k): c for k, c in v["keys"]}
        self.maxw = max((len(k) for k in self.keys), default=1)
        skip = bool(data.get("link_skip", True))
        PP.set_tone_map(data.get("tone_map") or {})
        keys, maxw = self.keys, self.maxw
        self.link = lambda t: PP.link_cores(t, keys, maxw, skip)                 # noqa: E731
        self.K = {"sn": {k: list(x) for k, x in (data.get("symptom_names") or {}).items()}}
        self.core_of = dict(v["core_of"])
        self.terms = list(data.get("lay_terms") or [])

    def link_spans(self, q: str) -> list:
        """Như `link_cores` (tham lam, khoá dài nhất từ trái) nhưng trả (lõi, vị trí đầu, vị trí cuối, số âm tiết khoá) cho MỌI lần nhắc. Vòng 6: lõi vắng không
        vị trí bị đặt cuối câu ⇒ sai thứ tự chủ ngữ / bối cảnh, và khoá một âm tiết ("ban" trong "ban đêm", "đàm" là tính chất của ho) thành chủ ngữ giả."""
        if self.keys is None:                                                   # self-test: bộ nối giả không có khoá ⇒ không vị trí
            return [(c, None, None, 2) for c in self.link(q)]
        CL = PP
        ws = list(CL.words(q))
        t, out, i = tuple(w for _, _, w in ws), [], 0
        while i < len(t):
            for L in range(min(self.maxw, len(t) - i), 0, -1):
                c = self.keys.get(t[i:i + L])
                if c:
                    out.append((c, ws[i][0], ws[i + L - 1][1], L))
                    i += L
                    break
            else:
                i += 1
        return out


class Patient:
    def __init__(self, prof: dict, ctx: Ctx, llm=None, log=None, forbidden=None):
        assert llm is not None, "Patient cần client LLM"
        self.p, self.c, self.llm = prof, ctx, llm
        self.items = prof["items"]
        self.by_id = {it["item_id"]: it for it in self.items}
        self.turns, self.disclosed, self.last_item, self.log = [], set(), None, log if log is not None else []
        self.told = set()                                                       # mục on_more đã kể tên khi hỏi mở
        self.item_cores = {it["item_id"]: self._cores(it) for it in self.items}
        sn = ctx.K.get("sn") or {}
        self.alias = {it["item_id"]: [n for n in [it.get("name", "")] + list(it.get("lay_names") or []) +
                                      (list(sn.get(it.get("symptom_id"), [])) if it.get("domain") == "symptom" else []) if n and len(n.split()) <= 6]
                      for it in self.items}                                    # vòng tối ưu: "sưng" ⇄ Phù qua đồng nghĩa danh mục (symptom_names)
        pre3 = collections.Counter(" ".join(PP.fold(it.get("name", "")).split()[:3]) for it in self.items)
        for it in self.items:                                                   # vòng 7: tên thuốc / thói quen dài ⇒ 3 âm tiết đầu làm bí danh nếu không trùng mục khác
            w = it.get("name", "").split()
            if it.get("domain") != "symptom" and len(w) >= 4 and pre3[" ".join(PP.fold(it["name"]).split()[:3])] == 1:
                self.alias[it["item_id"]].append(" ".join(w[:3]))
        self.own = {it["item_id"]: {PP.fold(n) for n in [it.get("name", "")] + list(it.get("lay_names") or []) if n} for it in self.items}
        self.bad = PP.forbidden_names(prof, {"hashed": list(forbidden or [])}, ctx.K)   # tên vàng ở dạng BĂM (kit)

    def _cores(self, it: dict) -> set:
        if it.get("domain") != "symptom":                                       # trial0: "Chế độ ăn ít thịt" nối ra lõi "chán ăn" ⇒ nhận "có" sai
            return set()
        s = set()
        if it.get("symptom_id") and it["symptom_id"] in self.c.core_of:
            s.add(self.c.core_of[it["symptom_id"]])
        s.update(self.c.link(it.get("name", "")))
        return s

    def _loose(self, it: dict, hay: str, accented: bool) -> tuple | None:
        """Khớp LỎNG: các âm tiết của tên (2–4 âm tiết) theo đúng thứ tự, chen ≤ 2 từ (vòng 6: "lượng máu kinh nguyệt tăng lên nhiều" ⇄ "Kinh nguyệt nhiều")."""
        if it.get("domain") not in ("symptom", "obgyn"):
            return None
        for n in [it.get("name", "")] + list(it.get("lay_names") or []):
            toks = (n.lower() if accented else PP.fold(n)).split()
            if not 2 <= len(toks) <= 4:
                continue
            m = re.search(r"(?<!\w)" + r"(?:\W+\w+){0,2}?\W+".join(re.escape(t) for t in toks) + r"(?!\w)", hay)
            if m:
                return m.start(), m.end()
        return None

    def mentions(self, q: str, fq: str, qc: set | None = None, spans: list | None = None) -> list:
        """Mục / lõi danh mục được NHẮC trong câu, theo VỊ TRÍ ký tự (q đã chuẩn khoảng trắng ⇒ vị trí trên q.lower() ≡ trên fold(q)).
        Vòng 6: khớp CÓ dấu khi câu có dấu ("ho khan" ⛔ "khàn") · mọi lần xuất hiện (lần đầu bị nuốt trong cụm dài vẫn còn lần sau) · lõi danh mục có vị trí thật
        · khớp lỏng theo âm tiết · "đau" trơn ⇒ mục đau CÓ duy nhất (hoặc mục đau đang bàn).
        ctx = đứng sau "ngoài / khi / lúc / sau khi / trước khi / do / vì / lan …", hoặc nối bằng "và / hay / hoặc" với một mục bối cảnh ngay trước."""
        ql = q.lower()
        accented = fq != ql
        hay = ql if accented else fq
        L, occ = len(fq), []
        for it in self.items:
            iid, hit = it["item_id"], False
            for n in self.alias[iid]:
                needle = " ".join(n.lower().split()) if accented else PP.fold(n)
                if not needle:
                    continue
                for m in re.finditer(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", hay):
                    f = PP.fold(n)
                    occ.append({"id": iid, "name": it["name"], "pos": m.start(), "end": m.end(),
                                "qual": f not in self.own[iid] and f.startswith(PP.fold(it["name"]) + " ")})
                    hit = True
            if not hit:
                lm = self._loose(it, hay, accented)
                if lm:
                    occ.append({"id": iid, "name": it["name"], "pos": lm[0], "end": lm[1], "loose": True})
        for core, s, e, nsyl in (spans if spans is not None else self.c.link_spans(q)):
            nm = core.split("@")[0].replace("S_", "").replace("_", " ").lower()
            if s is None:
                m = re.search(r"(?<!\w)" + re.escape(PP.fold(nm)) + r"(?!\w)", fq)
                s, e = (m.start(), m.end()) if m else (L, L)
            owners = [it for it in self.items if core in self.item_cores[it["item_id"]]]
            if owners:                                                          # khoá lõi = tên lõi + chữ tả ("ho có đờm") ⇒ qual
                qual = s < L and fq[s:e].startswith(PP.fold(nm) + " ") and fq[s:e] not in set().union(*(self.own[it["item_id"]] for it in owners))
                occ += [{"id": it["item_id"], "name": it["name"], "pos": s, "end": e, "qual": qual} for it in owners]
            elif not (nsyl == 1 and re.match(r"ban (dem|ngay)\b", fq[s:])):     # "ban đêm" ⛔ "phát ban"
                occ.append({"id": None, "name": nm, "pos": s, "end": e, "weak": nsyl == 1})
        hard = [o for o in occ if o["pos"] < L and not o.get("loose")]          # cụm khớp lỏng ⛔ nuốt cụm khác
        keep = [o for o in occ if o["pos"] >= L or not any(k["pos"] <= o["pos"] and o["end"] <= k["end"] and k["end"] - k["pos"] > o["end"] - o["pos"] for k in hard)]
        first = {}
        for o in sorted(keep, key=lambda o: (o["pos"], -(o["end"] - o["pos"]))):
            first.setdefault(o["id"] or "~" + o["name"], o)                     # mỗi mục / lõi giữ lần nhắc ĐẦU còn sống
        uniq = []                                                               # CÙNG một cụm chữ khớp nhiều mục ⇒ giữ MỘT: mục tên trùng khít; mục hồ sơ hơn lõi vắng
        for m in sorted(first.values(), key=lambda o: o["pos"]):
            same = [u for u in uniq if (u["pos"], u["end"]) == (m["pos"], m["end"]) and m["pos"] < L]
            if not same:
                uniq.append(m)
            elif m["id"] and (not same[0]["id"] or (PP.fold(m["name"]) == fq[m["pos"]:m["end"]] and PP.fold(same[0]["name"]) != fq[m["pos"]:m["end"]])):
                uniq[uniq.index(same[0])] = m
        if not any(m["id"] is None and not m.get("weak") and PP.fold(m["name"]).startswith("dau ") for m in uniq):
            pain = [it["item_id"] for it in self.items if it["present"] and it["domain"] == "symptom" and PP.fold(it["name"]).startswith("dau ")]
            pick = pain[0] if len(pain) == 1 else (self.last_item if self.last_item in pain else None)
            if not pain:
                for g in re.finditer(r"(?<!\w)" + ("đau" if accented else "dau") + r"(?!\w)", hay):
                    if not any(u["pos"] <= g.start() < u["end"] for u in uniq if u["pos"] < L) and not PAIN_NOT.search(hay[:g.start()]):
                        uniq.append({"id": None, "name": "đau", "pos": g.start(), "end": g.end(), "weak": False, "generic": True})
                        uniq.sort(key=lambda o: o["pos"])
                        break
            elif pick and not any(m["id"] == pick for m in uniq):
                for g in re.finditer(r"(?<!\w)" + ("đau" if accented else "dau") + r"(?!\w)", hay):
                    if not any(u["pos"] <= g.start() < u["end"] for u in uniq if u["pos"] < L) and not PAIN_NOT.search(hay[:g.start()]):
                        uniq.append({"id": pick, "name": self.by_id[pick]["name"], "pos": g.start(), "end": g.end(), "generic": True})
                        uniq.sort(key=lambda o: o["pos"])
                        break
        prev, prev_ctx = 0, False
        for m in uniq:
            if m["pos"] >= L:
                m["ctx"] = False
                continue
            gap = (ql if accented else fq)[prev:m["pos"]]
            toks = re.findall(r"\w+", fq[prev:m["pos"]])
            m["ctx"] = bool((CTX_PRE_ACC if accented else CTX_PRE_FOLD).search(gap[-40:])) or fq[m["pos"]:m["end"]].startswith("lan ") or \
                (prev_ctx and bool(toks) and set(toks) <= CONJ_TOK and bool(set(toks) & CONJ_CORE))
            prev, prev_ctx = max(prev, m["end"]), m["ctx"]
        return uniq

    def _residual(self, fq: str, spans: list) -> list:
        """Chữ còn lại sau khi bỏ cụm mục được nhắc + từ đệm ⇒ rỗng = câu CHỈ hỏi có / không bị điều đó (code quyết, không gọi LLM)."""
        s = list(fq)
        for a, b in spans:
            s[a:b] = " " * (b - a)
        s = re.sub(r"\bhay (khong|chua)\b", " ", "".join(s))
        return [t for t in re.findall(r"\w+", s) if t not in FILLER]

    def _domain(self, q: str) -> str | None:
        """Miền theo từ khoá; từ khoá nằm trong mệnh đề BỐI CẢNH ("sau khi uống rượu …", "khi dùng thuốc xịt …") ⛔ tính (vòng 6)."""
        ql = q.lower()
        m = GENERIC_DOM.search(ql)
        if m and m.group(0).startswith("thuốc") and not CTX_PRE_DOM.search(ql[:m.start()][-30:]):
            return "medication"                                                 # "đang dùng thuốc nào hoặc có tiền sử …" ⇒ kể thuốc (vòng 9)
        for d, pat in DOMAIN_WORDS:
            for m in re.finditer(pat, ql, re.I):
                if not CTX_PRE_DOM.search(ql[:m.start()][-30:]):
                    return d
        return None

    def _is_list(self, tg: list, fq: str) -> bool:
        """Câu LIỆT KÊ: giữa các mục chỉ có từ nối ("sốt hay đau ngực", "chóng mặt, hoa mắt") ⇒ code đáp từng mục; có động từ chen ("ho có LÀM mất ngủ") ⇒ ⛔."""
        if any(m["pos"] >= len(fq) for m in tg):
            return False
        return all(set(re.findall(r"\w+", fq[a["end"]:b["pos"]])) <= LIST_TOK for a, b in zip(tg, tg[1:]))

    def _head_item(self, names: list) -> str | None:
        """Lõi danh mục hồ sơ không có, nhưng chữ của nó là cụm TRỌN TỪ trong tên / tên thường của ĐÚNG MỘT mục CÓ ("phù" ⊂ "Phù mặt") ⇒ mục đó."""
        for nm in names:
            f = PP.fold(nm)
            hits = {it["item_id"] for it in self.items if it["present"] and it["domain"] == "symptom" and
                    any(re.search(r"(?<!\w)" + re.escape(f) + r"(?!\w)", PP.fold(n)) for n in [it["name"]] + list(it.get("lay_names") or []))}
            if len(hits) == 1:
                return hits.pop()
        return None

    def _head(self, it: dict) -> str:
        w = PP.fold(it.get("name", "")).split()
        return w[0] if w and len(w[0]) >= 2 and w[0] not in {"co", "khong", "bi", "nuoc", "thuoc", "benh", "tien"} else ""

    def persona(self) -> str:
        pe = self.p.get("persona") or {}
        return f"{pe.get('age', '')} tuổi, {'nam' if pe.get('sex') == 'male' else 'nữ' if pe.get('sex') == 'female' else ''}".strip(", ")

    # ── ĐỊNH TUYẾN ────────────────────────────────────────────────────────
    def route(self, q: str) -> dict:
        if ROUTER == "layered":
            return self.route_layered(q)
        return self.route_rules(q)

    # ── BỘ ĐỊNH TUYẾN BA TẦNG (chủ dự án 18/11: "code deterministic để focus vào triệu chứng, LLM cho linh hoạt câu hỏi, LLM tái định tuyến nếu code thất bại")
    def route_layered(self, q: str) -> dict:
        """Tầng 1 CODE: loại câu + triệu chứng được nhắc (vị trí, bối cảnh, liệt kê) ⇒ chủ ngữ; câu CHỈ hỏi có / không bị (không còn chữ nào ngoài tên + từ đệm)
        ⇒ code quyết luôn (mục CÓ ⇒ có · lõi danh mục hồ sơ không có ⇒ không).
        Tầng 2 LLM: với mục code chọn, chọn KHÍA CẠNH trong danh sách ĐÓNG (có / không bị · hỏi từng thứ một · từng trục kèm câu hồ sơ hoặc "hồ sơ không ghi" · chuyện khác).
        Tầng 3 LLM: code không ra mục nào, tầng 2 nói "chuyện khác", hoặc chủ ngữ là lõi vắng mà câu còn hỏi thêm ⇒ chọn lại trên mục của hồ sơ, lựa chọn ĐẦU là
        "không có trong hồ sơ" (hoặc "hỏi có bị «lõi vắng» không")."""
        q = " ".join(q.split())
        if hasattr(self.llm, "key_ctx"):
            self.llm.key_ctx = f"{self.p['profile_id']}|{self.last_item}"
        r = {"kind": None, "domain": None, "items": [], "slots": [], "by": "rule", "rule": None, "llm": None, "q": q, "yn": bool(YN.search(q)), "layers": []}
        if OPENING.search(q) and not self.turns:
            r.update(kind="opening", rule="OPENING", items=[self.p["opening"]["item"]])
            return r
        if CANNOT_KNOW.search(q):
            r.update(kind="patient_cannot_know", rule="CANNOT_KNOW")
            return r
        dom = self._domain(q)
        if OPEN_MORE.search(q) and not OPEN_NOT_SLOT.search(q):
            r.update(kind="open_more", domain=dom or "symptom", rule="OPEN_MORE")
            return r
        r["kind"], r["domain"] = "item_question", dom
        fq = PP.fold(q)
        ment = self.mentions(q, fq)
        r["mentions"] = [{k: m[k] for k in ("id", "name", "pos", "ctx", "weak", "loose", "generic") if m.get(k) is not None} for m in ment]
        tg = [m for m in ment if not m["ctx"]]
        if any(m["id"] for m in tg):                                            # lõi vắng MỘT âm tiết cạnh một mục có thật = từ tả ("ho khan hay có ĐÀM") ⛔ chủ ngữ
            tg = [m for m in tg if m["id"] or not m.get("weak")]
        ctx_items = [m["id"] for m in ment if m["ctx"] and m["id"]]
        pool = None                                                             # tầng 3 chọn lại trong pool (miền rõ) hay toàn hồ sơ
        if dom == "history":                                                    # "đã từng bị chóng mặt tương tự chưa?" ⇒ vẫn là mục triệu chứng được nhắc; mục tiền sử được nhắc thì ưu tiên
            indom = {it["item_id"] for it in self.items if it["domain"] == dom}
            tg = [m for m in tg if m["id"] in indom] or tg
            ctx_items = [i for i in ctx_items if i in indom]
            pool = [it["item_id"] for it in self.items if it["domain"] == dom]
        elif dom and dom != "symptom":
            indom = {it["item_id"] for it in self.items if it["domain"] == dom}
            tg_dom = [m for m in tg if m["id"] in indom]
            sym = [m for m in tg if m["id"] and self.by_id[m["id"]]["domain"] == "symptom" and self.by_id[m["id"]]["present"]]
            if sym and dom not in ("family", "social") and (not tg_dom or CHANGE.search(q)):
                tg = sym                                                        # code TẬP TRUNG TRIỆU CHỨNG ("thuốc hạ sốt có làm sốt giảm không?"); tầng 2 "chuyện khác" ⇒ tầng 3 trên miền
            else:                                                               # câu thuốc / gia đình / thói quen: mục được nhắc phải THUỘC miền đó
                tg = tg_dom if tg_dom else ([] if indom else [m for m in tg if not m["id"]])
            ctx_items = [i for i in ctx_items if i in indom]
            pool = [it["item_id"] for it in self.items if it["domain"] == dom]
        r["layers"].append("code")
        if len(tg) >= 2 and r["yn"] and self._is_list(tg, fq):                 # câu LIỆT KÊ có / không ⇒ code đáp TỪNG mục
            tg = tg[:LIMITS["max_targets"]]
            r.update(items=[m["id"] for m in tg if m["id"]], absent=[m["name"] for m in tg if not m["id"]], multi=True, rule="CODE_MULTI", slots=["presence"])
            return r
        others = []
        if r["yn"] and len(tg) >= 2 and not (tg[0]["id"] and self.by_id[tg[0]["id"]]["present"]):
            j = next((k for k, m in enumerate(tg) if m["id"] and self.by_id[m["id"]]["present"]), None)
            if j is not None:                                                   # "có sụt cân, SỐT về chiều hay đổ mồ hôi trộm không?" ⇒ ⛔ giấu sốt (vòng 9)
                tg = [tg[j]] + tg[:j] + tg[j + 1:]
        if tg and tg[0]["id"]:
            cand, rule, others = tg[0]["id"], ("CODE_PAIN" if tg[0].get("generic") else "CODE_SUBJECT"), tg[1:LIMITS["max_targets"]]
            if r["yn"] and len(tg) == 1 and tg[0]["pos"] < len(fq) and not tg[0].get("qual") and not self._residual(fq, [(tg[0]["pos"], tg[0]["end"])]):
                r.update(items=[cand], slots=["presence"], rule="CODE_PRESENCE")   # "anh có bị mệt khi làm việc không?" (tên mục trọn câu) ⇒ có / không bị, code quyết
                return r
        elif tg:                                                                # chủ ngữ là lõi danh mục hồ sơ KHÔNG có
            ab = tg[0]["name"]
            head = self._head_item([ab])
            if head:
                cand, rule = head, "CODE_HEAD"
            elif r["yn"] and len(tg) == 1 and tg[0]["pos"] < len(fq) and not self._residual(fq, [(tg[0]["pos"], tg[0]["end"])]):
                r.update(rule="CODE_ABSENT", absent=[ab])                       # "anh có bị đau bụng không?" + hồ sơ không có ⇒ thế giới đóng ⇒ "không"
                return r
            else:                                                               # câu còn hỏi thêm ⇒ LLM xem có phải một mục của hồ sơ nói bằng từ khác / một khía cạnh
                spool = pool or [it["item_id"] for it in self.items if it["domain"] in ("symptom", "general", "obgyn")]
                r["neg"] = [m["id"] for m in tg if m["id"] and not self.by_id[m["id"]]["present"]]   # mục ÂM của hồ sơ cùng được nhắc ⇒ "không" có căn cứ
                return self._reroute(q, r, pool=spool, absent=ab)
        elif dom and dom != "symptom" and not (dom == "history" and not re.search(r"(tiền sử|bệnh|phẫu thuật|mổ)", q, re.I) and self.last_item
                                                 and self.by_id[self.last_item]["present"] and self.by_id[self.last_item]["domain"] == "symptom"):
            # câu miền không nhắc mục nào (cả tiền sử: vòng 9 "tiền sử sỏi mật?" bám nhầm triệu chứng đang bàn); "đã từng bị NHƯ VẬY chưa?" vẫn là triệu chứng đang bàn
            if not pool:
                r.update(rule="CODE_DOMAIN_EMPTY")
                return r
            have = [i for i in pool if self.by_id[i]["present"]]
            if DEMONST.search(q) and self.last_item in pool:                   # "thuốc NÀY uống thế nào?" ⇒ mục đang bàn
                cand, rule = self.last_item, "CODE_FOCUS"
            elif have and GENERIC_DOM.search(q) and (not PURPOSE.search(q) or KHAC.search(q)):      # "đang dùng thuốc gì không?" ⇒ kể MỌI mục CÓ của miền (code)
                r.update(items=have[:LIMITS["max_targets"]], absent=[], multi=True, rule="CODE_DOMAIN_LIST", slots=["presence"])
                return r
            elif len(pool) == 1:
                cand, rule = pool[0], "CODE_DOMAIN"
            elif ctx_items:
                cand, rule = ctx_items[0], "CODE_CTX"
            elif self.last_item in pool:
                cand, rule = self.last_item, "CODE_FOCUS"
            else:
                return self._reroute(q, r, pool=pool)
        elif ctx_items and not (self.last_item and self.by_id[self.last_item]["present"] and self.by_id[self.last_item]["domain"] == "symptom"
                                and all(self.by_id[i]["domain"] != "symptom" for i in ctx_items)):
            cand, rule = (self.last_item if self.last_item in ctx_items else ctx_items[0]), "CODE_CTX"   # chỉ nhắc mục ở vị trí bối cảnh ("nghỉ làm vì ho") ⇒ mục đó
        elif ctx_items:
            cand, rule = self.last_item, "CODE_FOCUS"                           # bối cảnh chỉ là thuốc / thói quen ("có đỡ sau khi dùng thuốc xịt không?") ⇒ triệu chứng đang bàn
        elif self.last_item:
            cand, rule = self.last_item, "CODE_FOCUS"                           # câu không nêu triệu chứng nào ⇒ mục đang bàn
        else:
            return self._reroute(q, r)
        r["items"], r["rule"] = [cand], rule
        sl = self._llm_slot(q, self.by_id[cand], r, others=[(self.by_id[m["id"]].get("lay_names") or [m["name"]])[0] if m["id"] else m["name"] for m in others])
        if sl == ["multi"]:                                                     # LLM: câu hỏi từng thứ một ⇒ code đáp có / không từng mục
            r.update(items=[cand] + [m["id"] for m in others if m["id"]], absent=[m["name"] for m in others if not m["id"]], multi=True, slots=["presence"])
            return r
        if sl == ["not_this_item"]:
            r["items"], r["slots"] = [], []
            return self._reroute(q, r, pool=pool, exclude={cand})               # tầng 2 nói câu không hỏi về mục code chọn ⇒ tầng 3
        it = self.by_id[cand]
        if sl == ["presence"] and it["domain"] in ("family", "social") and any(x["slot"] == "who" for x in it.get("slots") or []):
            sl = ["who"]                                                        # "trong nhà có AI bị …" chỉ trả lời được bằng ai bị (vòng 8, code)
        r["slots"] = sl
        return r

    def _llm_slot(self, q: str, it: dict, r: dict, others: list | None = None) -> list:
        """Tầng 2: LLM chọn KHÍA CẠNH bác sĩ hỏi trong danh sách ĐÓNG của mục: chỉ hỏi có / không · hỏi từng thứ một (khi câu nhắc thêm triệu chứng) · mỗi trục của
        miền (kèm câu `say` nếu hồ sơ ghi, hoặc "hồ sơ không ghi") · "chuyện khác". Trục không ghi là lựa chọn CỤ THỂ theo tên trục (v1 "khía cạnh khác" hút 42 % câu)."""
        lay = (it.get("lay_names") or [it["name"]])[0]
        names = list(dict.fromkeys([it["name"]] + list(it.get("lay_names") or [])))[:3]
        have = {x["slot"]: x["say"] for x in it.get("slots") or [] if x["slot"] != "presence"}
        dom_ax = AXES.get(it["domain"], [])
        axes = (dom_ax + [a for a in have if a not in dom_ax]) if it["present"] else []     # thứ tự trục CỐ ĐỊNH theo miền (không theo thứ tự ô trong hồ sơ)
        opts, acts = [f"chỉ hỏi có bị / có không: {' / '.join(names)}"], ["presence"]
        if others:
            opts.append(f"hỏi có bị TỪNG thứ một: {lay}, {', '.join(others)} (nhiều triệu chứng trong một câu)")
            acts.append("multi")
        for a in axes:
            opts.append(f"{SLOT_Q.get(a, a)} ⇒ " + (f"hồ sơ ghi: «{have[a]}»" if a in have else "hồ sơ không ghi"))
            acts.append(a)
        opts.append(f"câu hỏi nói về chuyện KHÁC, không phải {lay}")
        acts.append("other")
        pad = len(opts) > 10
        labels = [f"{k:0{len(str(len(opts) - 1))}d}" if pad else str(k) for k in range(len(opts))]
        k, sha = self.llm.choose(LAYER2.format(q=q, item=lay, opts="\n".join(f"{lab}. {o}" for lab, o in zip(labels, opts))), opts, LAYER2_TID, pad)
        r["by"] = "llm"
        r["layers"].append("llm_slot")
        r["llm_slot"] = {"list": opts, "index": k, "call": sha}
        act = acts[k] if k is not None and 0 <= k < len(acts) else "presence"
        if act in ("presence", "multi"):
            return [act]
        if act == "other":
            return ["not_this_item"]
        return [act] if act in have else [f"missing:{act}"]

    def _reroute(self, q: str, r: dict, pool: list | None = None, exclude: set | None = None, absent: str | None = None) -> dict:
        """Tầng 3: LLM chọn lại trên toàn bộ mục (hoặc pool của miền) với lựa chọn ĐẦU là "không có trong hồ sơ" — hoặc, khi code đã thấy chủ ngữ là lõi danh mục
        hồ sơ KHÔNG có, "hỏi có bị «lõi đó» không" (vòng 6, thay lối hỏi tầng 2 của mục đang bàn: LLM nghiêng về chọn một khía cạnh ⇒ 14 / 64 câu "không" ở T4 A
        thành "có"). Chọn được mục ⇒ tầng 2 cho mục ấy; tầng 2 nói "chuyện khác" ⇒ KHÔNG có."""
        ids = [i for i in (pool if pool is not None else [it["item_id"] for it in self.items]) if not exclude or i not in exclude]
        r["layers"].append("llm_reroute")
        none_rule = "LLM_ABSENT" if absent else "LLM_NONE"
        neg = (r.get("neg") or [])[:1] if absent else []
        if not ids:
            r.update(items=neg, rule=none_rule, absent=[absent] if absent else [])
            return r
        opts = [f"hỏi có bị «{absent}» không — hồ sơ KHÔNG có mục này" if absent else "không có trong hồ sơ — câu hỏi về điều khác"] + \
               [f"{self.by_id[i]['name']}{' (' + ', '.join(self.by_id[i].get('lay_names') or []) + ')' if self.by_id[i].get('lay_names') else ''} — "
                f"{DOM_VI.get(self.by_id[i]['domain'], self.by_id[i]['domain'])}{'' if self.by_id[i]['present'] else ' (hồ sơ ghi: KHÔNG bị)'}" for i in ids]
        pad = len(opts) > 10
        labels = [f"{k:0{len(str(len(opts) - 1))}d}" if pad else str(k) for k in range(len(opts))]
        body = "\n".join(f"{lab}. {o}" for lab, o in zip(labels, opts))
        prompt, tid = (REROUTE_ABS.format(q=q, absent=absent, opts=body), REROUTE_ABS_TID) if absent else (REROUTE.format(q=q, opts=body), REROUTE_TID)
        k, sha = self.llm.choose(prompt, opts, tid, pad)
        r["by"] = "llm"
        r["llm"] = {"step": "reroute", "list": opts, "index": k, "call": sha}
        if k is None or k == 0 or k > len(ids):
            r.update(items=neg, rule=none_rule, absent=[absent] if absent else [])
            return r
        r["items"], r["rule"] = [ids[k - 1]], "LLM_REROUTE"
        sl = self._llm_slot(q, self.by_id[ids[k - 1]], r)
        if sl in (["not_this_item"], ["multi"]):
            r.update(items=neg, slots=[], rule=none_rule, absent=[absent] if absent else [])
            return r
        r["slots"] = sl
        return r

    def route_rules(self, q: str) -> dict:
        if hasattr(self.llm, "key_ctx"):
            self.llm.key_ctx = f"{self.p['profile_id']}|{self.last_item}"          # khoá nhớ = trạng thái hội thoại tối thiểu
        r = {"kind": None, "domain": None, "items": [], "slots": [], "by": "rule", "rule": None, "llm": None}
        if OPENING.search(q) and not self.turns:
            r.update(kind="opening", rule="OPENING", items=[self.p["opening"]["item"]])
            return r
        if CANNOT_KNOW.search(q):
            r.update(kind="patient_cannot_know", rule="CANNOT_KNOW")
            return r
        dom = next((d for d, pat in DOMAIN_WORDS if re.search(pat, q, re.I)), None)
        if OPEN_MORE.search(q) and not OPEN_NOT_SLOT.search(q):
            r.update(kind="open_more", domain=dom or "symptom", rule="OPEN_MORE")
            return r
        r["kind"], r["domain"] = "item_question", dom
        if dom == "medication" and self.last_item and re.search(r"(đỡ|giảm|bớt|nặng hơn|tăng).{0,25}(sau khi|khi) .{0,15}(dùng|uống|xịt)", q, re.I):
            li = self.by_id[self.last_item]
            if li.get("domain") == "symptom" and {"relieving", "aggravating"} & {x["slot"] for x in li.get("slots") or []}:
                dom, r["domain"], r["focus_over_domain"] = None, None, True
        qc = set(self.c.link(q))
        fq = PP.fold(q)
        if not r.get("focus_over_domain") and dom in (None, "history", "obgyn"):
            targets = [m for m in self.mentions(q, fq, qc) if not m["ctx"]]
            if targets:
                items_t = [m["id"] for m in targets if m["id"]]
                absent_t = [m["name"] for m in targets if not m["id"]]
                r["mentions"] = [{k: m[k] for k in ("id", "name", "pos", "ctx")} for m in self.mentions(q, fq, qc)]
                if len(targets) >= 2:                                           # câu liệt kê / "A kèm B" ⇒ đáp TỪNG mục được hỏi (§5.1.d, K ≤ 3)
                    r.update(items=items_t[:LIMITS["max_targets"]], absent=absent_t[:LIMITS["max_targets"]], multi=True, rule="MULTI", slots=["presence"])
                    r["q"], r["yn"] = q, bool(YN.search(q))
                    return r
                if absent_t:                                                    # chủ ngữ là triệu chứng hồ sơ KHÔNG có ⇒ "không" (vd "đau bụng có tăng khi ho" mà không đau bụng)
                    r.update(items=[], rule="SUBJECT_ABSENT", absent=absent_t)
                    r["q"], r["yn"] = q, bool(YN.search(q))
                    return r
                r["items"], r["rule"] = items_t, "SUBJECT"
                r["slots"] = self.route_slots(q, self.by_id[items_t[0]], r)
                r["q"], r["yn"] = q, bool(YN.search(q))
                return r
        span = {}                                                               # mục ⇒ độ dài (số tiếng) cụm khớp dài nhất
        for iid, cs in self.item_cores.items():
            if cs & qc:
                span[iid] = max(span.get(iid, 0), 1)
        for it in self.items:
            for n in self.alias[it["item_id"]]:
                if n and (PP.has_phrase(q, n) if len(n.split()) == 1 else PP.has_phrase(fq, n, folded=True)):   # B1 G6: "ban" (Phát ban) khớp "bạn" khi bỏ dấu
                    span[it["item_id"]] = max(span.get(it["item_id"], 0), len(n.split()))
        if dom:
            indom = [it["item_id"] for it in self.items if it["domain"] == dom]
            span = {i: v for i, v in span.items() if i in indom or (v >= 2 and dom != "family")}   # trial2 held-out: "tiêm chích" ở history; A1 G6: "trong gia đình ai bị khó thở" ⇒ chỉ mục family
            if dom == "family" and indom and not span:
                span = {i: 1 for i in indom}
            if not indom and not span:
                r["items"], r["rule"] = [], "DOMAIN_EMPTY"                       # "có dị ứng không" mà hồ sơ không có mục miền ấy ⇒ "không" theo world
                return r
        cand = sorted(span, key=lambda i: -span[i])
        if self.last_item and slots_q_early(q) & {x["slot"] for x in self.by_id[self.last_item].get("slots") or []} and \
                not any(v >= 2 for i, v in span.items() if i != self.last_item) and self.last_item not in cand:
            cand, r["rule"] = [self.last_item], "FOCUS_SLOT"                     # B1 G6: "mỗi ngày uống mấy lần" khi đang bàn thuốc; "ở đó bao lâu" khi đang bàn chuyến đi
        if r.get("focus_over_domain"):
            cand, r["rule"] = [self.last_item], "FOCUS_SLOT"                     # "đỡ sau khi dùng thuốc xịt" ⇒ yếu tố đỡ của mục đang bàn
        if self.last_item and self.last_item not in cand and self._head(self.by_id[self.last_item]) and \
                PP.has_phrase(fq, self._head(self.by_id[self.last_item]), folded=True) and cand:
            cand.append(self.last_item)                                          # "phù … trên mặt" khi đang bàn Phù mặt
        slots_q = {sn for sn, pat in SLOT_WORDS + YN_SLOT_WORDS if re.search(pat, q, re.I)}
        if len(cand) >= 2 and slots_q:
            withslot = [i for i in cand if slots_q & {x["slot"] for x in self.by_id[i].get("slots") or []}]
            if 0 < len(withslot) < len(cand):
                cand, r["rule"] = withslot, "HAS_SLOT"                          # "sau khi uống rượu vàng da có đậm hơn" ⇒ mục có ô aggravating
        if len(cand) >= 2 and span.get(cand[0], 0) >= span.get(cand[1], 0) + 2:
            cand, r["rule"] = cand[:1], "LONGEST"                               # "ho sặc khi nuốt" thắng "ho"
        elif len(cand) >= 2 and self.last_item in cand:
            cand, r["rule"] = [self.last_item], "FOCUS_TIE"                     # hai mục cùng chữ ("phù") ⇒ mục đang bàn
        head = [it["item_id"] for it in self.items if it["present"] and it["item_id"] not in cand and self._head(it)
                and PP.has_phrase(fq, self._head(it), folded=True) and (not dom or it["domain"] == dom)]
        wh = any(re.search(pat, q, re.I) for _, pat in SLOT_WORDS + YN_SLOT_WORDS)
        if not cand and self.last_item and (wh or re.search(r"\b(cơn|nó|cái đó|chỗ đó|vậy)\b", q, re.I)) and (not dom or self.by_id[self.last_item]["domain"] == dom):
            cand, r["rule"] = [self.last_item], "FOCUS"                          # câu tính chất không nêu tên ⇒ mục đang bàn (§5b: trạng thái hội thoại)
        elif not cand and qc:
            pass                                                                # nối được lõi danh mục mà hồ sơ không có ⇒ để nhánh LINK_ABSENT ("khó nuốt" ≠ "Khó thở")
        elif not cand and head:
            cand, r["head_only"] = head, True                                    # chữ đầu ("khó" của "Khó thở") CHỈ là ứng viên ⇒ LLM chọn, có lựa chọn "không có"
        if dom and not cand:
            cand = [it["item_id"] for it in self.items if it["domain"] == dom]
            r["head_only"] = True                                                # miền chỉ thu hẹp danh sách — LLM vẫn chọn, có "không có trong hồ sơ"
        if len(cand) == 1 and not r.get("head_only"):
            r["items"], r["rule"] = cand, r["rule"] or ("LINK" if qc & self.item_cores[cand[0]] else "NAME")
        elif not cand and re.search(r"\b(nó|cái đó|chỗ đó|chỗ đau đó|cái này|vậy)\b", q, re.I) and self.last_item:
            r["items"], r["rule"] = [self.last_item], "PRONOUN"
        elif not cand and qc:
            r["items"], r["rule"], r["absent_cores"] = [], "LINK_ABSENT", sorted(qc)   # nối được lõi danh mục mà hồ sơ KHÔNG có ⇒ "không có" thật
        else:
            pool = cand if cand else [it["item_id"] for it in self.items]
            opts = [f"{self.by_id[i]['name']} ({', '.join(self.by_id[i].get('lay_names') or [])})".replace(" ()", "") for i in pool] + ["không có trong hồ sơ"]
            pad = len(opts) > 10
            labels = [f"{k:0{len(str(len(opts) - 1))}d}" if pad else str(k) for k in range(len(opts))]
            k, sha = self.llm.choose(CHOOSE_ITEM.format(q=q, opts="\n".join(f"{lab}. {o}" for lab, o in zip(labels, opts))), opts, "ppv2_item_v1", pad)
            r["by"], r["llm"] = "llm", {"step": "item", "list": opts, "index": k, "call": sha, "from": "candidates" if cand else "all_items"}
            r["items"] = [pool[k]] if k is not None and k < len(pool) else []
            r["rule"] = None
            if not r["items"]:                                                  # LƯỚI AN TOÀN trước câu "không" (§5b.3)
                net = [it["item_id"] for it in self.items if it["present"] and self._head(it) and PP.has_phrase(fq, self._head(it), folded=True)]
                if self.last_item and wh:
                    r["items"], r["rule"] = [self.last_item], "NET_FOCUS"
                elif len(net) == 1:
                    r["items"], r["rule"] = net, "NET_HEAD"
                elif len(net) > 1:
                    r["kind"], r["rule"], r["clarify"] = "clarify", "NET_CLARIFY", net[:2]
        if r["items"]:
            r["slots"] = self.route_slots(q, self.by_id[r["items"][0]], r)
        r["q"] = q
        r["yn"] = bool(YN.search(q))
        return r

    def route_slots(self, q: str, it: dict, r: dict) -> list:
        have = [s["slot"] for s in it.get("slots") or []]
        hit = [s for s, pat in SLOT_WORDS if re.search(pat, q, re.I)]
        if "duration" in hit and "duration" not in have and "onset" in have:
            hit = ["onset" if s == "duration" else s for s in hit]
        hit = list(dict.fromkeys(hit))
        if it.get("domain") == "medication" and re.search(r"(uống|dùng|xịt|tiêm|bôi).{0,30}(như thế nào|thế nào|ra sao|mấy lần|liều|bao nhiêu)", q, re.I):
            hit = ["frequency"] + [h for h in hit if h not in ("quality", "frequency")]    # A1 G6: "uống thuốc như thế nào" = cách dùng, không phải tính chất
        if "quality" in hit and re.search(r"(như (bị )?(đè|bóp|thắt)|đè nặng|bóp nghẹt|ấn (\w+ ){0,3}vào|vết lõm)", q, re.I):
            hit = ["quality"] + [h for h in hit if h not in ("quality", "severity", "location")]
        if "amount" in hit and re.search(r"\bbao nhiêu\b(?! lần)|mấy (ký|kg|lít|gói|viên|cốc|ly|chai|điếu|miếng)", q, re.I):
            hit = ["amount"] + [h for h in hit if h not in ("amount", "frequency")]           # "mỗi ngày uống bao nhiêu" = lượng
        if "frequency" in hit and re.search(r"((bao nhiêu|mấy) lần|một lần)", q, re.I):
            hit = ["frequency"] + [h for h in hit if h not in ("frequency", "amount", "onset", "duration")]
        if "aggravating" in hit:
            hit = ["aggravating"] + [h for h in hit if h not in ("aggravating", "functional_impact", "severity")]
        if "progression" in hit:                                                # "so với lúc đầu nặng hơn / đỡ hơn" = diễn tiến, không phải mức độ / yếu tố giảm
            hit = ["progression"] + [h for h in hit if h not in ("progression", "severity", "relieving", "aggravating")]
        yn = bool(YN.search(q)) and not re.search(r"\b(bao lâu|bao nhiêu|mấy|ở đâu|như thế nào|ra sao|khi nào|lúc nào)\b", q, re.I)
        if hit:
            inter = [s for s in hit if s in have]
            r["slot_rule"] = "WH"
            if not inter:
                near = [n for h in hit for n in SIBLING.get(h, []) if n in have]
                if near:
                    r["slot_rule"] = "WH_SIBLING"
                    return near[:1]
            return inter[:LIMITS["max_slots_per_turn"]] if inter else [f"missing:{hit[0]}"]
        if yn and have:
            yh = [sname for sname, pat in YN_SLOT_WORDS if re.search(pat, q, re.I)]
            yh = list(dict.fromkeys(yh))
            inter = [x for x in yh if x in have]
            if inter:
                r["slot_rule"] = "YN_WH"
                return inter[:1]
            if yh:
                r["slot_rule"] = "YN_WH_MISSING"
                return [f"missing:{yh[0]}"]
            nonp = [x for x in have if x != "presence"]
            if not nonp:
                r["slot_rule"] = "YN"
                return ["presence"]
            sy = {x["slot"]: x["say"] for x in it.get("slots") or []}
            opts = [f"{sy[x]}" for x in nonp] + ["chỉ hỏi CÓ bị hay KHÔNG bị (không hỏi tính chất nào)"]
            k, sha = self.llm.choose(CHOOSE_SLOT.format(item=it["name"], q=q, opts="\n".join(f"{i}. {o}" for i, o in enumerate(opts))), opts, "ppv2_slot_yn_v1", False)
            r["by"] = "llm"
            r["llm_slot"] = {"list": opts, "index": k, "call": sha}
            return [nonp[k]] if k is not None and k < len(nonp) else ["presence"]   # loopA r1: "missing:llm_none" ở câu có / không ghép ⇒ nửa giấu
        if yn or not have:
            r["slot_rule"] = "YN"
            return ["presence"]
        if len(have) == 1:
            r["slot_rule"] = "ONLY"
            return have
        sy = {x["slot"]: x["say"] for x in it.get("slots") or []}
        opts = [sy[x] for x in have] + ["không ý nào trả lời được câu này"]
        k, sha = self.llm.choose(CHOOSE_SLOT.format(item=it["name"], q=q, opts="\n".join(f"{i}. {o}" for i, o in enumerate(opts))), opts, "ppv2_slot_v1", False)
        r["by"] = "llm"
        r["llm_slot"] = {"list": opts, "index": k, "call": sha}
        return [have[k]] if k is not None and k < len(have) else ["missing:llm_none"]

    # ── QUYẾT NỘI DUNG ────────────────────────────────────────────────────
    def decide(self, r: dict) -> dict:
        k = r["kind"]
        if k == "patient_cannot_know":
            return {"basis": [], "polarity": "cannot_know", "says": ["Tôi chưa được làm hay chưa biết kết quả cái đó"], "world_rule": None}
        if k == "clarify":
            names = [(self.by_id[i].get("lay_names") or [self.by_id[i]["name"]])[0] for i in r["clarify"]]
            return {"basis": [], "polarity": "clarify", "says": [f"Bác sĩ hỏi cái {names[0]} hay cái {names[1]} ạ"], "world_rule": None}
        if k == "open_more":
            dom = r["domain"]
            todo = [it for it in self.items if it["disclose"] == "on_more" and it["present"] and it["item_id"] not in self.told
                    and (it["domain"] == dom or (dom == "symptom" and it["domain"] == "symptom"))]
            pick = sorted(todo, key=lambda it: hashlib.sha256(f"{self.p['profile_id']}|{it['item_id']}".encode()).hexdigest())[:LIMITS["on_more_per_turn"]]
            if not pick:
                return {"basis": [], "polarity": "none_left", "says": ["Dạ hết rồi ạ"], "world_rule": None}
            return {"basis": [[it["item_id"], "name"] for it in pick], "polarity": "yes",
                    "says": [f"Tôi còn bị {(it.get('lay_names') or [it['name']])[0]}" for it in pick], "world_rule": None}
        if k == "opening":
            o = self.by_id[self.p["opening"]["item"]]
            return {"basis": [[o["item_id"], "opening"]], "polarity": "yes", "says": [self.p["opening"]["say"]], "world_rule": None}
        if r.get("multi"):
            # hồ sơ ≥ v1.5 (24/11, dataset + aspect): mục ÂM sinh từ bank_answers "no" mang `characteristic_of: <mục cha>` — câu khớp CẢ mục cha (CÓ) lẫn mục âm
            # ("Ho có ra đờm bọt hồng?") hỏi ĐẶC ĐIỂM, không hỏi lại mục cha ⇒ bỏ mục cha. Hồ sơ không có khoá ⇒ y nguyên r10L.
            chars = {self.by_id[i].get("characteristic_of") for i in r["items"] if self.by_id[i].get("characteristic_of")}
            if chars:
                kept = [i for i in r["items"] if i not in chars]
                if kept and kept != r["items"]:
                    r = {**r, "items": kept, "char_parent_dropped": sorted(chars & set(r["items"]))}
                    if len(kept) == 1 and not r.get("absent"):
                        r = {**r, "multi": False, "slots": ["presence"]}
                        return self.decide(r)
        if r.get("multi"):
            basis, says, anyyes = [], [], False
            for iid in r["items"]:
                it = self.by_id[iid]
                lay = (it.get("lay_names") or [it["name"]])[0]
                if it["present"]:
                    anyyes = True
                    pres = next((x["say"] for x in it.get("slots") or [] if x["slot"] == "presence"), None)
                    basis.append([iid, "presence"])
                    says.append(pres or f"Tôi có bị {lay}")
                else:
                    basis.append([iid, "presence"])
                    says.append(f"Tôi không bị {lay}")
            for nm in r.get("absent") or []:
                basis.append(["absent", nm])
                says.append(f"Tôi không bị {nm}")
            return {"basis": basis, "polarity": "yes" if anyyes else "no", "says": says, "world_rule": None if anyyes else self.p.get("world", "closed"),
                    "polarity_by": "presence"}
        if not r["items"]:
            return {"basis": [["absent", n] for n in r.get("absent") or []], "polarity": "no", "says": ["Tôi không bị cái đó"], "world_rule": self.p.get("world", "closed")}
        it = self.by_id[r["items"][0]]
        if not it["present"]:
            return {"basis": [[it["item_id"], "presence"]], "polarity": "no", "says": [f"Tôi không bị {(it.get('lay_names') or [it['name']])[0]}"], "world_rule": None}
        sl = {s["slot"]: s for s in it.get("slots") or []}
        basis, says = [], []
        for s in r["slots"]:
            if s == "presence":
                basis.append([it["item_id"], "presence"])
                says.append(sl["presence"]["say"] if "presence" in sl else f"Tôi có bị {(it.get('lay_names') or [it['name']])[0]}")
            elif s.startswith("missing:"):
                basis.append([it["item_id"], s])
                says.append("Cái đó tôi không để ý")
            else:
                basis.append([it["item_id"], s])
                says.append(sl[s]["say"])
        pol = "unsure" if all(b[1].startswith("missing:") for b in basis) else "yes"
        out = {"basis": basis, "polarity": pol, "says": says, "world_rule": None, "polarity_by": "presence" if r["slots"] == ["presence"] else "slot"}
        if pol == "yes" and r.get("yn") and any(b[1] not in ("presence",) and not b[1].startswith("missing:") for b in basis):
            pb, pv = self.slot_polarity(r.get("q", ""), says)
            out["polarity_by"] = pb
            out["polarity"] = pv
            if pv == "unsure":
                out["says"] = ["Cái đó tôi không để ý"]
        return out

    def slot_polarity(self, q: str, says: list) -> tuple[str, str]:
        """Câu có / không về MỘT tính chất ⇒ 'có' / 'không' / 'không rõ' quyết TRƯỚC khi diễn đạt (nội dung, vào content_hash).
        say_rule chỉ khi câu `say` nói RÕ chiều của đúng thứ được hỏi ("không có đàm" cho "có đờm không?"); chữ "không" ở chỗ khác ⛔ tính
        ("Dạ không muốn ăn" là câu CÓ cho "chán ăn?" — lỗi cổng trial0)."""
        m = re.search(r"\bcó\s+(?:bị\s+|thấy\s+)?(.{2,30}?)\s+(?:không|chưa)\b", q, re.I)
        probe = PP.fold(m.group(1)).split() if m else []
        probe = [w for w in probe if w not in {"bi", "thay", "lam", "ban", "anh", "chi", "con", "nhieu", "hay", "it", "cung"}]
        sy = PP.fold(" ".join(says))
        if probe:
            head = probe[-1] if len(probe[-1]) > 1 else ""
            for w in ([" ".join(probe)] + ([head] if head else [])):
                if re.search(r"\bkhong (co |bi |thay )?" + re.escape(w) + r"\b", sy):
                    return "say_rule", "no"
            if all(re.search(r"\b" + re.escape(w) + r"\b", sy) for w in probe) and not re.search(r"\bkhong\b", sy):
                return "say_rule", "yes"
        opts = ["có", "không", "không rõ (ý trên không nói tới điều được hỏi)"]
        k, sha = self.llm.choose(POLARITY.format(q=q, says="\n".join(f"- {x}" for x in says)), opts, "ppv2_polarity_v1", False)
        self.last_pol_call = sha
        return "say_llm", ["yes", "no", "unsure"][k] if k is not None and k < 3 else "unsure"

    # ── DIỄN ĐẠT + CỔNG ───────────────────────────────────────────────────
    def realize(self, q: str, d: dict, strict: bool = False) -> tuple[str, dict]:
        ctx = "".join(f"Bác sĩ: {a}\nBạn: {b}\n" for a, b in self.turns[-LIMITS["ctx_turns"]:])
        ctx = f"Mấy lượt vừa rồi:\n{ctx}" if ctx else ""
        if d["polarity"] in ("no",) and len(d["says"]) <= 1:
            basis = "- Bạn KHÔNG có điều bác sĩ hỏi."
        else:
            basis = "\n".join(f"- {s}" for s in d["says"])
        yn = (LEAD.get(d["polarity"], "") + YN_HINT) if YN.search(q) else ""
        prompt = REALIZE.format(persona=self.persona(), ctx=ctx, q=q, basis=basis, yn=yn) + ("\nLƯU Ý: lần trước bạn nói thừa hoặc sai ý — lần này nói SÁT các ý trên." if strict else "")
        out, sha = self.llm.call(prompt, "ppv2_realize_v1")
        return (out or "").strip(), {"call": sha, "prompt_ctx": prompt, "raw": out}

    def gates(self, ans: str, d: dict, it_ids: set, q: str = "") -> dict:
        g = {"empty": not ans, "numbers_lost": [], "forbidden": [], "other_items": [], "polarity": None}
        for s in d["says"]:
            for n in re.findall(r"\d+(?:[.,]\d+)?", s):
                nv = float(n.replace(",", "."))
                w = NUMW.get(int(nv)) if nv.is_integer() else None
                if n not in ans and not (w and w in ans.lower()):
                    g["numbers_lost"].append(n)
        for n in self.bad:
            if PP.has_phrase(ans, n) and not PP.has_phrase(q, n):
                g["forbidden"].append(n)
        for term in self.c.terms:
            if PP.has_phrase(ans, term, folded=True) and not PP.has_phrase(q, term, folded=True) and not any(PP.has_phrase(s, term, folded=True) for s in d["says"]):
                g["forbidden"].append(term)
        ac = set(self.c.link(ans))
        allowed = set().union(*[self.item_cores.get(i, set()) for i in it_ids]) if it_ids else set()
        for sy in d.get("says", []):
            allowed |= set(self.c.link(sy))
        for iid, cs in self.item_cores.items():
            if iid not in it_ids and (cs & ac) - allowed and self.by_id[iid]["present"]:
                g["other_items"].append(iid)
        a = PP.fold(ans)
        pres = d["polarity"] == "no" or all(b[1] in ("presence", "opening", "name") for b in d.get("basis", [])) or \
            (d.get("polarity_by") in ("say_rule", "say_llm") and d["polarity"] in ("yes", "no") and YN.search(q))
        if not pres:
            g["ok"] = not (g["empty"] or g["numbers_lost"] or g["forbidden"] or g["other_items"])
            return g
        if d["polarity"] == "no" and re.match(r"da,? co(\s*[,.!]|\s+(a|bi)\b|\s*$)", a):
            g["polarity"] = "said_yes_for_no"
        if d["polarity"] == "yes" and re.match(r"da,? (khong|chua)(\s*[,.!]|\s+(a|co|bi|phai|thay)\b|\s*$)", a):
            g["polarity"] = "said_no_for_yes"
        g["ok"] = not (g["empty"] or g["numbers_lost"] or g["forbidden"] or g["other_items"] or g["polarity"])
        return g

    def fallback(self, d: dict) -> str:
        if d["polarity"] == "clarify":
            return "Dạ, " + d["says"][0] + "?"
        if d["polarity"] == "no":
            return "Dạ không."
        return "Dạ, " + "; ".join(s[0].lower() + s[1:] if s else s for s in d["says"]) + "."

    def ask(self, q: str, test: str = "", expect: dict | None = None) -> dict:
        t0 = time.time()
        r = self.route(q)
        d = self.decide(r)
        d["content_hash"] = chash(d["basis"], d["polarity"], d["says"])
        d["decided_by"] = "code" if r["by"] == "rule" and d.get("polarity_by") != "say_llm" else "llm"   # lượt code quyết TRỌN (định tuyến + cực tính) ⇒ phải khớp 100 % giữa hai lần chạy
        if d.get("polarity_by") == "say_llm":
            d["polarity_call"] = getattr(self, "last_pol_call", None)
        it_ids = {b[0] for b in d["basis"]}
        retry = fallback = False
        if ROUTE_ONLY:                                                          # vòng tối ưu định tuyến: bỏ bước LLM diễn đạt (đáp = câu `say` nguyên văn, như đường lùi)
            ans, rz, g = self.fallback(d), {"skipped": True}, {"ok": True, "route_only": True}
        else:
            ans, rz = self.realize(q, d)
            g = self.gates(ans, d, it_ids, q)
        if not g["ok"]:
            retry = True
            ans2, rz2 = self.realize(q, d, strict=True)
            g2 = self.gates(ans2, d, it_ids, q)
            rz["retry"] = rz2
            if g2["ok"]:
                ans, g = ans2, g2 | {"first": g}
            else:
                fallback, ans = True, self.fallback(d)
                g = g2 | {"first": g}
        if r["items"]:
            self.last_item = r["items"][0]
        if d["polarity"] in ("yes",):
            self.disclosed |= it_ids
        if r["kind"] == "open_more":
            self.told |= it_ids
        self.turns.append((q, ans))
        row = {"profile_id": self.p["profile_id"], "turn": len(self.turns), "test": test, "question": q, "route": r,
               "decision": d, "realize": rz, "gates": g | {"retry": retry, "fallback": fallback}, "answer": ans,
               "disclosed": sorted(self.disclosed), "expect": expect, "ms": int(1000 * (time.time() - t0))}
        self.log.append(row)
        return row
