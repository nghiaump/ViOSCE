"""Lớp người bệnh CHỨNG NHẬN ViOSCE cert-1 — bản CHÉP CƠ HỌC phần engine của lớp cert-1 nhóm phát triển dùng để chứng nhận (sha256 nguồn 5aebef10af1941aa).

SINH TỰ ĐỘNG; KHÔNG sửa tay — mọi thay đổi hành vi phải tăng SIMULATOR_VERSION. Thay đổi so với nguồn (liệt kê đủ):
  1. chỉ giữ phần engine (hằng · chuẩn hoá câu hỏi · nhóm câu hỏi · sổ hồ sơ · cụm gần nghĩa · bỏ phiếu · lớp người bệnh); bỏ đường dẫn nội bộ, đọc cấu hình
     nội bộ, nạp module nội bộ, phát lại / chấm / phép thử / CLI;
  2. `from ppv2_pilot import fold` ⇒ `from .text import fold` (bản chép thư viện chuẩn của cùng hàm);
  3. thêm `patient_class` (của kit): dựng r10L-3 bằng LỚP CON của engine r10L-2 (không sửa module engine) rồi gọi đúng `make_class`; tên bệnh vàng
     nhận ở dạng BĂM như engine.
Lớp người bệnh chỉ gọi LLM để CHỌN trong danh sách đóng; câu đáp viết bằng code.
"""
from __future__ import annotations

import collections
import re
import time


PATIENT_VER = 'cert-1'


PARTS_ALL = ('closed', 'compound', 'category', 'mention', 'near', 'value', 'answerable', 'wh', 'repeat', 'past', 'domain', 'narrow', 'known', 'attr', 'named', 'vote', 'verify', 'nosplit', 'valsplit', 'evid', 'evidabs', 'evidval', 'state', 'medrel')


DEFAULT_PARTS = ('closed', 'compound', 'category', 'mention', 'value', 'answerable', 'wh', 'repeat', 'past', 'domain', 'narrow', 'known', 'attr', 'verify')


PARTS_C9 = DEFAULT_PARTS + ('nosplit', 'valsplit', 'evid', 'evidabs', 'state')


T_NO = 'Dạ không.'


T_UNSURE = 'Dạ, cái đó tôi không để ý.'


T_NOT_SURE_AMOUNT = 'Dạ, cái đó tôi không nhớ rõ.'


T_CLARIFY = 'Dạ, bác sĩ hỏi rõ hơn giúp tôi được không?'


T_DEFER = ' Còn ý sau bác sĩ hỏi lại giúp tôi.'


T_CANNOT = 'Dạ, cái đó tôi chưa được làm hay chưa biết kết quả.'


T_LEAK_SAFE = 'Dạ, cái đó tôi không rõ.'


QWORD = re.compile('\\b(gì|nào|sao|đâu|mấy|bao lâu|bao nhiêu|bao giờ|thế nào|ra sao|có phải)\\b', re.I)


SENT = re.compile('(?<=[.!?…;])\\s+')


SPLIT = re.compile('(?<!\\bcó)\\s*,?\\s+\\b(và|hoặc|hay là|hay|với lại|cùng với)\\s+(?=(có|đã|từng|đang|còn)\\s)', re.I)


TAIL_YN = re.compile('\\b(không|chưa)\\s*(ạ|à|nhé|nhỉ|vậy|thế|hả)?\\s*[?.!]*\\s*$', re.I)


THIRD = re.compile('\\b(người bệnh|bệnh nhân)\\b', re.I)


ACK_STMT = re.compile('^(tôi (đã )?hiểu|vậy là|như vậy là|như vậy|cảm ơn|được rồi|tôi ghi nhận|rõ rồi|vâng|dạ vâng)\\b', re.I)


VERIFY = 'Hồ sơ ghi những điều người bệnh CÓ (triệu chứng, bệnh đã mắc, thuốc, thói quen, tiếp xúc, người nhà …), mỗi dòng một mục:\n{opts}\nBác sĩ hỏi người bệnh: «{q}»\nĐiều bác sĩ hỏi có phải ĐÚNG là một mục ở trên không — cùng một điều, kể cả khi bác sĩ dùng từ khác? Câu nhắc nhiều điều ⇒ CHỈ xét điều được hỏi ĐẦU TIÊN. Chỉ gần giống, chỉ cùng vùng cơ thể, là điều khác hẳn, hoặc hỏi về NGƯỜI KHÁC trong khi mục là của chính người bệnh (hay ngược lại) ⇒ chọn mã của dòng «không mục nào». Chọn MỘT mã.\nMã:'


VERIFY_TID = 'cert_verify_v1'


VERIFY_NONE = 'không mục nào — điều bác sĩ hỏi không có trong danh sách, hoặc chỉ gần giống'


EVID = 'Lời kể của người bệnh trong hồ sơ, mỗi dòng một ý (mục — khía cạnh: lời kể):\n{opts}\nBác sĩ hỏi người bệnh: «{q}»\nCó dòng nào cho biết người bệnh CÓ điều bác sĩ hỏi không — kể cả khi người bệnh dùng từ khác, hoặc điều ấy nằm trong lời kể về một mục khác? Câu nhắc nhiều điều ⇒ CHỈ xét điều được hỏi ĐẦU TIÊN. Dòng chỉ cùng vùng cơ thể, chỉ gần giống, nói điều ngược lại, hoặc nói về NGƯỜI KHÁC trong khi bác sĩ hỏi về người bệnh (hay ngược lại) ⇒ chọn mã của dòng «không dòng nào». Chọn MỘT mã.\nMã:'


EVID_TID = 'cert_evid_v1'


EVID_NONE = 'không dòng nào — hồ sơ không kể điều bác sĩ hỏi'


EVID_MAX_CHARS = 16000


VERIFY_NO_SKIP = {'CODE_ABSENT', 'CODE_PRESENCE'}


VERIFY_VAL_RULES = {'CODE_PAIN', 'CODE_HEAD', 'LLM_REROUTE'}


CAT_RX = [('new_med', re.compile('\\bthuốc\\b(?! lá)[^?.]{0,30}\\b(mới|gần đây|vừa mới)\\b|\\b(mới|gần đây|vừa)\\b[^?.]{0,15}\\b(dùng|uống|bắt đầu|đổi)\\b[^?.]{0,12}\\bthuốc\\b(?! lá)', re.I)), ('medication', re.compile('\\bthuốc\\b(?! lá)[^?.]{0,30}?\\b(gì|nào)\\b|\\b(đang|có|hay|thường)\\s+(dùng|uống|sử dụng)\\s+(thêm\\s+)?(các\\s+|loại\\s+|những\\s+)?(gì|thuốc\\b(?! lá))', re.I)), ('hospital', re.compile('\\b(nằm viện|nhập viện|vào viện)\\b[^?.]{0,25}\\b(gì|nào|chưa|bao giờ|lần nào)\\b|\\b(từng|đã)\\s+(bao giờ\\s+)?(phải\\s+)?(nằm viện|nhập viện)\\b', re.I)), ('surgery', re.compile('\\b(mổ|phẫu thuật)\\b[^?.]{0,25}\\b(gì|nào|chưa|bao giờ|lần nào)\\b|\\b(từng|đã)\\s+(bao giờ\\s+)?(bị\\s+|được\\s+)?(mổ|phẫu thuật)\\b', re.I)), ('family', re.compile('\\b(gia đình|người nhà|người thân|bố mẹ|cha mẹ|anh chị em|họ hàng|mẹ|bố|anh trai|chị gái|em trai|em gái|vợ|chồng|ông bà)\\b[^?.]{0,60}\\b(ai|bệnh gì|bệnh nào|bị gì|mắc bệnh|bị bệnh|bệnh lý|chẩn đoán)\\b', re.I)), ('history', re.compile('\\b(mắc|bị|có|từng)\\b[^?.]{0,12}\\bbệnh( lý)? (gì|nào)\\b|\\bbệnh (nền|mạn tính|mãn tính)\\b|\\btiền (sử|căn)\\b[^?.]{0,15}\\b(gì|nào)\\b|\\bbệnh (gì|nào) (khác|trước|không|chưa)\\b|\\btiền (sử|căn) bệnh( tật| lý)?\\s*(gì|nào|không|chưa|\\?|$)', re.I))]


FAMILY_HOUSE = re.compile('^(người cùng nhà|người sống cùng|người ở cùng nhà|người trong nhà)\\b', re.I)


KNOWN_NORMAL = re.compile('\\b(bình thường|ổn định|âm tính|không (thấy )?(gì|có gì|bất thường))\\b', re.I)


FAMILY_SOCIAL = re.compile('^(người nhà|người thân|người trong nhà|vợ|chồng|con|bố|mẹ|cha|anh|chị|em|ông nhà|bà nhà)\\b.{0,40}\\b(bị|mắc|có bệnh)\\b', re.I)


CAT_DOMAINS = {'medication': ('medication',), 'new_med': ('medication',), 'family': ('family',), 'history': ('history',), 'surgery': ('history',), 'hospital': ('history',), 'allergy': ('allergy',)}


SURG = re.compile('\\b(mổ|phẫu thuật|cắt bỏ|thay van|đặt stent|ghép)\\b', re.I)


HOSP = re.compile('\\b(nhập viện|nằm viện|vào viện|điều trị nội trú)\\b', re.I)


STOPPED = re.compile('\\b(đã|tự)\\s+(bỏ|ngưng|ngừng|thôi)\\b|\\bhồi nhỏ\\b|\\bkhông (còn )?(uống|dùng) nữa\\b|\\bngưng rồi\\b', re.I)


RELMED = re.compile('\\b(uống|dùng|xịt|tiêm|chích|bôi|thoa|xoa|ngậm|nhỏ|đặt|mua)\\b[^.;!?]{0,25}?\\b(thuốc(?! lá| lào)|viên|kháng sinh|siro|dầu gió|cao xoa|paracetamol|panadol|efferalgan|hapacol|aspirin|ibuprofen|men tiêu hoá|men tiêu hóa|men vi sinh|oresol)\\b', re.I)


RELMED_NEG = re.compile('\\b(chưa|không|chẳng|chả)\\b[^.;!?]{0,12}$', re.I)


PRN = re.compile('\\b(khi (cần|đau|sốt|mệt|khó chịu|lên cơn|bị|nào)|lúc (đau|sốt|cần|bị)|thỉnh thoảng|đôi khi|lâu lâu|mỗi khi|hôm nào)\\b', re.I)


SELF_TX = re.compile('\\b(cho|để) (đỡ|bớt|hết|khỏi|dễ chịu)\\b|\\btự (uống|mua|dùng|chữa)\\b|\\b(uống|dùng|xịt|bôi)\\b[^?.]{0,15}\\b(thuốc|gì)\\b[^?.]{0,25}\\bchưa\\b|\\bđiều trị (gì|chưa)\\b|\\bchữa (gì|bằng gì|chưa)\\b', re.I)


SELF_TX_ANCHOR = re.compile('\\bthuốc\\b(?! lá| lào)|\\bđiều trị\\b|\\bchữa\\b', re.I)


NOT_DISEASE = re.compile('\\b(tiêm|chích|ngừa|vắc[ -]?xin|vaccine|chủng ngừa|khám sức khỏe|khám sức khoẻ|xét nghiệm)\\b', re.I)


RECENT = re.compile('\\b(\\d+|một|hai|ba|bốn|năm|sáu|bảy|vài|mấy)\\s+(ngày|hôm|bữa|tuần)\\b|\\bhôm (qua|kia|nay|trước)\\b|\\btuần (này|trước|rồi|qua)\\b|\\b(mới|vừa) (dùng|uống|bắt đầu|đổi|được kê|kê)\\b|\\bgần đây\\b|\\bdạo này\\b', re.I)


GEN_COMMON = {'gi', 'nao', 'chi', 'khac', 'khong', 'chua', 'a', 'nhe', 'vay', 'the', 'co', 'dang', 'hien', 'tai', 'nay', 'nhung', 'cac', 'loai', 'thu', 'ca', 'anh', 'chi', 'bac', 'ong', 'ba', 'em', 'ban', 'minh', 'con', 'chau', 'co', 'chu', 'di', 'o', 'la', 'nua', 'them', 'ai', 'nguoi'}


CAT_GEN = {'medication': GEN_COMMON | {'thuoc', 'men', 'uong', 'dung', 'su', 'thuong', 'xuyen', 'hang', 'ngay', 'deu', 'dan', 'lau', 'gan', 'day', 'hay'}, 'new_med': GEN_COMMON | {'thuoc', 'men', 'uong', 'dung', 'su', 'moi', 'gan', 'day', 'bat', 'dau', 'doi', 'vua', 'trong', 'vai', 'may', 'tuan', 'thang', 'qua', 'hay'}, 'history': GEN_COMMON | {'benh', 'ly', 'tat', 'truoc', 'day', 'gio', 'tung', 'bi', 'mac', 'man', 'tinh', 'nen', 'chan', 'doan', 'duoc', 'bac', 'si', 'noi', 'tien', 'su', 'can', 'gi', 'hay'}, 'family': GEN_COMMON | {'benh', 'ly', 'tat', 'bi', 'mac', 'tung', 'tuong', 'tu', 'giong', 'nhu', 'truyen', 'gia', 'dinh', 'nha', 'than', 'trong', 'hay'}, 'surgery': GEN_COMMON | {'mo', 'phau', 'thuat', 'lan', 'bao', 'gio', 'truoc', 'day', 'tung', 'dau', 'bi', 'duoc'}, 'hospital': GEN_COMMON | {'nam', 'nhap', 'vao', 'vien', 'vi', 'benh', 'lan', 'bao', 'gio', 'truoc', 'day', 'tung', 'ly', 'do', 'duoc'}}


CAT_ANCHOR = {'medication': re.compile('\\bthuốc\\b(?! lá)', re.I), 'new_med': re.compile('\\bthuốc\\b(?! lá)', re.I), 'history': re.compile('\\b(bệnh|tiền sử|tiền căn)\\b', re.I), 'family': re.compile('\\b(bệnh|bị|mắc)\\b', re.I), 'surgery': re.compile('\\b(mổ|phẫu thuật)\\b', re.I), 'hospital': re.compile('\\b(nằm viện|nhập viện|vào viện)\\b', re.I)}


CTX_BEFORE_CAT = re.compile('\\b(sau khi|từ khi|trước khi|khi|lúc|do|vì|nhờ)\\s+(\\S+\\s+){0,4}$', re.I)


NOT_SYMPTOM_CAT = re.compile('\\b(triệu chứng|khó chịu|dấu hiệu)\\b', re.I)


SAY_TIME = re.compile('\\d|\\b(một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|vài|mấy|nửa|hơn)\\s+(giây|phút|giờ|tiếng|ngày|hôm|bữa|tuần|tháng|năm)\\b|\\b(hôm (qua|nay|kia)|sáng nay|chiều nay|tối qua|đêm qua|tuần (này|trước|rồi)|tháng (này|trước|rồi)|năm (nay|ngoái|trước)|lâu (rồi|nay)|từ (nhỏ|bé|hồi|lúc|khi|năm|tháng|đầu|cuối)|gần đây|mới đây|dạo này|mấy (hôm|bữa|ngày|tuần|tháng) nay|nhiều năm|lâu năm|trước đây)\\b|\\b(giây|phút|giờ|tiếng|ngày|hôm|bữa|tuần|tháng|năm)\\s+(nay|qua|trước|rồi|này|kia|ngoái)\\b', re.I)


SAY_NUM = re.compile('\\d|\\b(một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|vài|mấy|nửa|hơn|nhiều|ít)\\s+\\w+', re.I)


Q_DURATION = re.compile('\\bbao lâu\\b|\\bbao nhiêu (ngày|tuần|tháng|năm|lâu|hôm|bữa)\\b|\\bmấy (ngày|tuần|tháng|năm|hôm|bữa)\\b|\\btừ (khi|lúc) nào\\b|\\btừ bao giờ\\b|\\bkéo dài (bao|mấy)\\b|\\bđược (bao lâu|mấy)\\b', re.I)


Q_AMOUNT = re.compile('\\bbao nhiêu (lần|cái|viên|ml|lít|cân|kg|ký|ly|cốc|bao|điếu|chén|lon|chai|bát)\\b|\\bmấy (lần|viên|ly|cốc|điếu|chén|lon|chai|cái|bát)\\b', re.I)


LIST_EXTRA = {'hay', 'hoac', 'va', 'voi', 'a', 'nhe', 'khong', 'chua', 'co', 'bi', 'kem', 'cung', 'nhu'}


COVER_STOP_ACC = {'có', 'bị', 'không', 'chưa', 'hay', 'và', 'hoặc', 'ở', 'thì', 'là', 'nhiều', 'ít', 'cảm', 'giác', 'thấy', 'tình', 'trạng', 'vùng', 'bên', 'các', 'những', 'một', 'cái', 'chỗ', 'sự', 'lúc', 'khi', 'nào', 'gì'}


HEAD_COMPOUND = re.compile('\\b(bắt|ban|lúc|hồi|từ|khởi|mở) đầu\\b|\\bđầu (tiên|gối|ngón|chi|móng|tháng|tuần|năm|giờ|dương vật|vú|mũi|lưỡi|xương)\\b')


HIST_Q = re.compile('\\b(được (bác sĩ )?(nói|bảo|chẩn đoán|báo)|chẩn đoán|từng (bị|mắc|phát hiện)|mắc bệnh|bệnh gì|tiền sử|phát hiện|kết quả)\\b', re.I)


FAMILY_Q = re.compile('\\b(gia đình|người nhà|người thân|trong nhà|bố|mẹ|cha|anh chị em|họ hàng|ông bà)\\b', re.I)


PAIN_FAM = {'đau', 'rát', 'nhức', 'buốt', 'xót'}


NEG_TOK = {'không', 'chưa', 'chẳng', 'chả', 'hết'}


HEDGE_TOK = {'như', 'giống', 'tưởng', 'sợ', 'sắp', 'hạ', 'chống', 'giảm', 'ngừa', 'phòng', 'thuốc', 'trị', 'chữa'}


DOM_GENERIC = {'bệnh', 'bác', 'sĩ', 'nói', 'trước', 'đây', 'được', 'từng', 'giờ', 'đã', 'có', 'bị', 'không', 'chưa', 'gì', 'nào', 'anh', 'chị', 'ông', 'bà', 'em', 'cô', 'chú', 'mình', 'kết', 'quả', 'khám', 'xét', 'nghiệm', 'đi', 'lần', 'nào', 'ra', 'sao', 'về', 'của', 'thì', 'là', 'hay', 'và'}


PAST_TREAT = re.compile('\\b(điều trị|chữa|uống thuốc|dùng thuốc|thuốc gì|thuốc nào|khám ở đâu|đi khám)\\b', re.I)


PAST_SAME = re.compile('\\b(như vậy|như thế|như thế này|như lần này|tương tự|giống vậy|giống như|này)\\b', re.I)


COVER_STOP = {'co', 'bi', 'khong', 'chua', 'hay', 'va', 'hoac', 'o', 'thi', 'la', 'nhieu', 'it', 'cam', 'giac', 'thay', 'tinh', 'trang'}


Q_WH = re.compile('\\b(nào|gì|thế nào|ra sao|bao nhiêu|cỡ nào|ở đâu|chỗ nào|bao lâu|mấy|khi nào|lúc nào|tại sao|vì sao)\\b|\\bhay\\b.+\\bhay\\b', re.I)


PAST_EP = re.compile('\\b(trước đây|trước giờ|hồi trước|lần trước|đã từng|từng bị|bao giờ)\\b[^?]*\\b(chưa|không)\\b|\\bnhư (vậy|thế này|lần này) (bao giờ )?chưa\\b', re.I)


NOT_PAST = re.compile('\\bso với (trước|lúc|hồi)\\b|\\btừng (cơn|đợt|lúc|lần một)\\b', re.I)


PAST_SAY = re.compile('\\b(lần đầu|chưa từng|chưa bao giờ|từng bị|trước đây|lần trước|mấy lần|tái phát|hồi trước|đã bị|tái|trở lại|từng đợt|nhiều đợt)\\b|\\b(bị|đau|sốt|ho|nổi|ra|lên) lại\\b', re.I)


DOM_TOPIC = [('medication', re.compile('\\b(dùng|uống|sử dụng|mua|xịt|tiêm|bôi)\\b[^?.]{0,25}\\bthuốc\\b(?! lá)|\\bthuốc\\b(?! lá)[^?.]{0,25}\\b(đang|thường|hay)\\s+(dùng|uống)', re.I)), ('surgery', re.compile('\\b(mổ|phẫu thuật)\\b', re.I)), ('hospital', re.compile('\\b(nằm viện|nhập viện)\\b', re.I)), ('family', re.compile('\\b(gia đình|người nhà|người thân|bố mẹ|cha mẹ|anh chị em|họ hàng|bố|mẹ|cha|ông bà)\\b[^?.]{0,60}\\b(bị|mắc|bệnh)\\b', re.I))]


DOM_AFTER = re.compile('\\b(sau khi|khi|lúc|từ khi)\\s+(dùng|uống|tiêm|xịt)\\b', re.I)


NEG_BEFORE = re.compile('\\b(không|chưa|chẳng|hết|chả)\\s+(\\S+\\s+){0,2}$')


HEDGE_BEFORE = re.compile('\\b(như|giống|tưởng|sợ|sắp|hạ|chống|giảm|ngừa|phòng|thuốc|trị|chữa)\\s+(\\S+\\s+){0,1}$')


def lab(n: int, pad: bool) -> list:
    return [f'{k:0{len(str(n - 1))}d}' if pad else str(k) for k in range(n)]


def is_question(s: str) -> bool:
    s = s.strip()
    if not s.endswith('?') and ACK_STMT.search(s) and (not TAIL_YN.search(s)):
        return False
    return s.endswith('?') or bool(TAIL_YN.search(s)) or bool(QWORD.search(s))


def normalize(q: str) -> tuple[str, list, dict]:
    q = ' '.join(q.split())
    info = {'pre_dropped': 0, 'sentences': 0, 'split': False, 'third': bool(THIRD.search(q))}
    ss = [s.strip() for s in SENT.split(q) if s.strip()]
    qs = [s for s in ss if is_question(s)]
    info['sentences'] = len(qs)
    if not qs:
        return (q, [], info)
    info['pre_dropped'] = ss.index(qs[0])
    main, rest = (qs[0], qs[1:])
    m = SPLIT.search(main)
    if m:
        left, right = (main[:m.start()].rstrip(' ,'), main[m.end():])
        if len(left.split()) >= 3 and len(right.split()) >= 2:
            tail = TAIL_YN.search(main)
            if tail and (not is_question(left)):
                left = left + ' ' + tail.group(1) + '?'
            main, rest = (left, [right] + rest)
            info['split'] = True
    if info['third']:
        main = THIRD.sub('anh', main)
    return (main, rest, info)


def category(q: str, allergy_head) -> str | None:
    ql = q.lower()
    if allergy_head(ql):
        return 'allergy'
    if NOT_SYMPTOM_CAT.search(ql) and (not re.search('\\b(thuốc|bệnh|mổ|phẫu thuật|gia đình)\\b', ql)):
        return None
    from .text import fold
    for name, rx in CAT_RX:
        m = rx.search(ql)
        if not m:
            continue
        a = CAT_ANCHOR[name].search(ql, m.start()) or CAT_ANCHOR[name].search(ql)
        if not a:
            return None
        if CTX_BEFORE_CAT.search(ql[:a.start()][-40:]) or (name in ('medication', 'new_med') and CTX_BEFORE_CAT.search(ql[:m.start()][-40:])):
            return None
        clause = re.split('[?,;]', ql[a.start():])[0]
        rest = [t for t in re.findall('\\w+', fold(clause)) if t not in CAT_GEN[name]]
        return name if not rest else None
    return None


def toks_acc(s: str) -> list:
    import unicodedata
    t = unicodedata.normalize('NFC', (s or '').lower())
    t = HEAD_COMPOUND.sub(lambda m: m.group(0).replace(' ', '_'), t)
    return re.findall('\\w+', t)


class Pack:

    def __init__(self, prof: dict, ctx, near: dict):
        self.p, self.ctx, self.near = (prof, ctx, near)
        self.items = prof['items']
        self.by_id = {it['item_id']: it for it in self.items}
        self.ledger = self._ledger()
        self.known_abn = [it for it in self.items if it.get('present') and it.get('domain') == 'known_result' and (not KNOWN_NORMAL.search(it.get('name', '') + ' ' + ' '.join((x.get('say') or '' for x in it.get('slots') or []))))]
        self.mentions, self.cores_of = self._mentions()
        self.tags = {(it['item_id'], s['slot']): self._tag(s.get('say') or '') for it in self.items for s in it.get('slots') or []}
        self.relmed = self._relmed()

    def _relmed(self) -> list:
        out, seen = ([], set())
        for it in self.items:
            if not it.get('present') or it.get('domain') != 'symptom':
                continue
            for s in it.get('slots') or []:
                if s.get('slot') != 'relieving':
                    continue
                say = (s.get('say') or '').strip()
                m = RELMED.search(say)
                if m and (not RELMED_NEG.search(say[:m.start()])) and (not STOPPED.search(say)) and (say not in seen):
                    seen.add(say)
                    out.append((it['item_id'], s['slot'], say))
        return out

    def _say(self, it: dict, cat: str) -> str:
        pres = next((s['say'] for s in it.get('slots') or [] if s['slot'] == 'presence' and s.get('say')), None)
        if pres:
            return pres
        if cat in ('family', 'history', 'surgery', 'hospital', 'allergy'):
            first = next((s['say'] for s in it.get('slots') or [] if s.get('say')), None)
            if first:
                return first
        nm = it.get('name', '')
        low = nm[:1].lower() + nm[1:]
        return {'medication': f'Tôi đang dùng {nm}', 'new_med': f'Tôi đang dùng {nm}', 'history': f'Tôi từng bị {low}', 'surgery': f'Tôi từng {low}', 'hospital': f'Tôi từng {low}', 'allergy': f'Tôi bị dị ứng {low}', 'family': nm}.get(cat, nm)

    def _ledger(self) -> dict:
        out = {}
        for cat, doms in CAT_DOMAINS.items():
            its = [it for it in self.items if it.get('present') and (it['domain'] in doms or (cat == 'family' and it['domain'] == 'social' and (FAMILY_SOCIAL.search(it.get('name', '')) or FAMILY_HOUSE.search(it.get('name', '')))))]
            txt = lambda it: it.get('name', '') + ' ' + ' '.join((s.get('say') or '' for s in it.get('slots') or []))
            if cat == 'surgery':
                its = [it for it in its if SURG.search(txt(it))]
            elif cat == 'hospital':
                its = [it for it in its if HOSP.search(txt(it))]
            elif cat == 'history':
                its = [it for it in its if not NOT_DISEASE.search(it.get('name', ''))]
            elif cat == 'medication':
                its = [it for it in its if not STOPPED.search(txt(it))]
            elif cat == 'new_med':
                its = [it for it in its if not STOPPED.search(txt(it)) and RECENT.search(' '.join((s.get('say') or '' for s in it.get('slots') or [] if s['slot'] in ('onset', 'duration', 'presence'))))]
            says = []
            for it in its:
                s = self._say(it, cat)
                if cat == 'new_med':
                    t = next((x['say'] for x in it.get('slots') or [] if x['slot'] in ('onset', 'duration') and x.get('say')), None)
                    s = f'{s} ({t[:1].lower() + t[1:]})' if t else s
                says.append(s)
            out[cat] = {'items': [it['item_id'] for it in its], 'says': says}
        return out

    def _mentions(self) -> tuple[dict, dict]:
        cores_of, self.full_core = ({}, {})
        for it in self.items:
            nm = it.get('name', '')
            sp = self.ctx.link_spans(nm) if it.get('domain') == 'symptom' else []
            if len(sp) == 1 and sp[0][1] is not None and (sp[0][2] - sp[0][1] >= 0.8 * len(nm)):
                self.full_core[it['item_id']] = sp[0][0]
            c = set()
            if it.get('domain') == 'symptom':
                if it.get('symptom_id') in self.ctx.core_of:
                    c.add(self.ctx.core_of[it['symptom_id']])
                c.update(self.ctx.link(it.get('name', '')))
                for n in it.get('lay_names') or []:
                    c.update(self.ctx.link(n))
            cores_of[it['item_id']] = c
        idx = collections.defaultdict(list)
        for it in self.items:
            if not it.get('present'):
                continue
            for s in it.get('slots') or []:
                say = s.get('say') or ''
                if not say:
                    continue
                for core, st, en, _n in self.ctx.link_spans(say):
                    if core in cores_of[it['item_id']]:
                        continue
                    if st is None or NEG_BEFORE.search(say[:st].lower()) or HEDGE_BEFORE.search(say[:st].lower()):
                        continue
                    if (it['item_id'], s['slot']) not in idx[core]:
                        idx[core].append((it['item_id'], s['slot']))
        return (dict(idx), cores_of)

    @staticmethod
    def _tag(say: str) -> set:
        t = set()
        if SAY_TIME.search(say):
            t.add('time')
        if SAY_NUM.search(say):
            t.add('number')
        return t

    def cover_for(self, names: list) -> tuple | None:
        for pass_head in (False, True):
            for n in names:
                toks = [t for t in dict.fromkeys(toks_acc(n)) if t not in COVER_STOP_ACC]
                spec = [t for t in toks if t not in PAIN_FAM]
                if len(toks) < 2 or not spec or (pass_head and len(spec) == len(toks)):
                    continue
                for it in self.items:
                    if not it.get('present') or it['domain'] == 'family':
                        continue
                    head = set(toks_acc(it.get('name', '') + ' ' + ' '.join(it.get('lay_names') or [])))
                    if pass_head and (not set(spec) <= head):
                        continue
                    for sl in it.get('slots') or []:
                        say = sl.get('say') or ''
                        w = toks_acc(say)
                        want = [t for t in toks if t in PAIN_FAM] if pass_head else toks
                        used = []
                        for t in want:
                            pos = [i for i, x in enumerate(w) if x == t or (t in PAIN_FAM and x in PAIN_FAM)]
                            if not pos:
                                break
                            used.append(pos[0])
                        if len(used) != len(want) or max(used) - min(used) > 8:
                            continue
                        if any((set(w[max(0, i - 3):i]) & NEG_TOK or set(w[max(0, i - 2):i]) & HEDGE_TOK for i in used)):
                            continue
                        if set(w[max(used) + 1:max(used) + 2]) & NEG_TOK:
                            continue
                        return (it['item_id'], sl['slot'], say)
        return None

    def mention_for(self, cores: list) -> tuple | None:
        for c in cores:
            for iid, slot in self.mentions.get(c, []):
                return (iid, slot)
        return None

    def near_item(self, cores: list) -> str | None:
        hits = set()
        for c in cores:
            nb = self.near.get(c, set())
            for it in self.items:
                if it.get('present') and it.get('domain') == 'symptom' and self.cores_of.get(it['item_id'], set()) & nb:
                    hits.add(it['item_id'])
        return hits.pop() if len(hits) == 1 else None

    def contradictions(self) -> list:
        out = []
        for it in self.items:
            c = self.full_core.get(it['item_id'])
            if it.get('present') or not c:
                continue
            for iid, slot in self.mentions.get(c, []):
                out.append((it['item_id'], iid, slot))
        return out


def build_near(ctx) -> dict:
    near = collections.defaultdict(set)
    sn = ctx.K.get('sn') or {}
    for sid, names in sn.items():
        a = ctx.core_of.get(sid)
        if not a:
            continue
        for n in names:
            for b in ctx.link(n):
                if b != a:
                    near[a].add(b)
                    near[b].add(a)
    return dict(near)


class VoteLLM:

    def __init__(self, inner):
        self.inner, self.split, self.splits, self.votes = (inner, False, 0, 0)

    @property
    def key_ctx(self):
        return getattr(self.inner, 'key_ctx', '')

    @key_ctx.setter
    def key_ctx(self, v):
        if hasattr(self.inner, 'key_ctx'):
            self.inner.key_ctx = v

    def call(self, prompt, tid):
        return self.inner.call(prompt, tid)

    def choose(self, prompt, opts, tid, pad):
        k1, sha = self.inner.choose(prompt, opts, tid, pad)
        labels = lab(len(opts), pad)
        body = '\n'.join((f'{a}. {o}' for a, o in zip(labels, opts)))
        if len(opts) < 2 or body not in prompt:
            return (k1, sha)
        ropts = opts[::-1]
        rbody = '\n'.join((f'{a}. {o}' for a, o in zip(labels, ropts)))
        k2, _ = self.inner.choose(prompt.replace(body, rbody), ropts, tid + '_rev', pad)
        self.votes += 1
        k2o = None if k2 is None else len(opts) - 1 - k2
        if k1 != k2o:
            self.split = True
            self.splits += 1
        return (k1, sha)


def make_class(PE, r10l3, near: dict, parts: tuple):
    P = set(parts)

    class PatientCert(PE.Patient):
        CERT_PARTS = tuple(sorted(P))

        def __init__(self, prof, ctx, llm=None, log=None):
            if 'vote' in P and llm is not None and (not isinstance(llm, VoteLLM)):
                llm = VoteLLM(llm)
            super().__init__(prof, ctx, llm, log)
            self.pack = Pack(prof, ctx, near)
            self.cc = collections.Counter()

        def slot_polarity(self, q, says):
            if 'value' in P:
                self.cc['value_slot_yn'] += 1
                return ('cert_value', 'value')
            return super().slot_polarity(q, says)

        def _first_target(self, r: dict) -> dict:
            items = list(r.get('items') or [])
            chars = {self.by_id[i].get('characteristic_of') for i in items if self.by_id[i].get('characteristic_of')}
            items = [i for i in items if i not in chars] or items
            pos = {}
            for m in r.get('mentions') or []:
                key = m.get('id') or '~' + m.get('name', '')
                pos.setdefault(key, m.get('pos', 1 << 30))
            cand = [(pos.get(i, 1 << 29), 'item', i) for i in items] + [(pos.get('~' + n, 1 << 29), 'absent', n) for n in r.get('absent') or []]
            cand.sort(key=lambda x: x[0])
            if not cand:
                return r
            _, kind, v = cand[0]
            out = {**r, 'multi': False, 'slots': ['presence'], 'cert_first_of': len(cand)}
            out.update(items=[v], absent=[]) if kind == 'item' else out.update(items=[], absent=[v])
            return out

        def _qualified_list(self, main: str) -> str | None:
            fq = PE.PP.fold(main)
            if len(fq) != len(main):
                return None
            ment = [m for m in self.mentions(main, fq) if m['pos'] < len(fq)]
            tg = [m for m in ment if not m['ctx']]
            if len(tg) < 2:
                return None
            res = [t for t in self._residual(fq, [(m['pos'], m['end']) for m in ment]) if t not in PE.LIST_TOK and t not in LIST_EXTRA]
            if not res:
                return None
            j = 0
            while j + 1 < len(tg) and set(re.findall('\\w+', fq[tg[j]['end']:tg[j + 1]['pos']])) <= PE.LIST_TOK | LIST_EXTRA:
                j += 1
            if j == 0:
                return None
            return ' '.join((main[:tg[0]['end']] + main[tg[j]['end']:]).split())

        def _category(self, cat: str) -> dict:
            led = self.pack.ledger.get(cat) or {'items': [], 'says': []}
            self.cc['cat_' + cat] += 1
            if 'medrel' in P and cat in ('medication', 'new_med'):
                basis, says = self._medrel_ledger(cat, led)
                if says:
                    return {'basis': basis, 'polarity': 'value', 'says': says, 'world_rule': None, 'cert': 'category_medrel' if basis != [[i, 'presence'] for i in led['items']] else 'category'}
            if not led['items']:
                if 'known' in P and cat == 'history' and self.pack.known_abn:
                    self.cc['cat_history_known'] += 1
                    kn = self.pack.known_abn
                    return {'basis': [[it['item_id'], 'presence'] for it in kn], 'polarity': 'value', 'says': [self.pack._say(it, 'history') for it in kn], 'world_rule': None, 'cert': 'category_known'}
                return {'basis': [['ledger', cat]], 'polarity': 'no', 'says': [], 'world_rule': 'ledger', 'cert': 'category_empty'}
            return {'basis': [[i, 'presence'] for i in led['items']], 'polarity': 'value', 'says': led['says'], 'world_rule': None, 'cert': 'category'}

        def _medrel_ledger(self, cat: str, led: dict) -> tuple[list, list]:
            basis, says = ([[i, 'presence'] for i in led['items']], list(led['says']))
            if cat == 'medication':
                for k, i in enumerate(led['items']):
                    it = self.by_id[i]
                    fr = next((x['say'] for x in it.get('slots') or [] if x['slot'] == 'frequency' and x.get('say')), None)
                    if fr and PRN.search(fr) and (says[k] == f'Tôi đang dùng {it.get('name', '')}'):
                        says[k], basis[k] = (f'Tôi có dùng {it['name']}, {fr[:1].lower() + fr[1:]}', [i, 'frequency'])
                        self.cc['medrel_prn'] += 1
            seen = set(says)
            for i, slot, say in self.pack.relmed:
                if say not in seen:
                    seen.add(say)
                    says.append(say)
                    basis.append([i, slot])
                    self.cc['medrel_symptom'] += 1
            return (basis, says)

        def _cert_domain(self, q: str, r: dict, d: dict, pres1: bool) -> dict | None:
            from .text import fold
            basis = d.get('basis') or []
            led = self.pack.ledger
            if pres1 and d.get('polarity') == 'yes' and (self.by_id[basis[0][0]]['domain'] in ('medication', 'history')):
                it = self.by_id[basis[0][0]]
                fq = fold(q).split()
                named = any((all((t in fq for t in fold(n).split() if len(t) > 1)) for n in [it['name']] + (it.get('lay_names') or [])))
                cat = next((c for c in ('medication', 'history', 'surgery', 'hospital') if it['item_id'] in (led.get(c) or {}).get('items', [])), None)
                if not named and cat:
                    self.cc['domain_unnamed'] += 1
                    return {'basis': [[i, 'presence'] for i in led[cat]['items']], 'polarity': 'value', 'says': led[cat]['says'], 'world_rule': None, 'cert': 'domain_list'}
                if it['domain'] == 'medication' and any((x.startswith('Tôi có bị') for x in d.get('says') or [])):
                    self.cc['med_wording'] += 1
                    return {**d, 'says': [self.pack._say(it, 'medication')]}
            if d.get('polarity') == 'no' and r.get('by') == 'llm' and all((b[0] in ('absent',) for b in basis if b)):
                for cat, rx in DOM_TOPIC:
                    if rx.search(q) and (not (cat == 'medication' and DOM_AFTER.search(q))):
                        if (led.get(cat) or {}).get('items'):
                            self.cc['domain_no_listed'] += 1
                            return {'basis': [[i, 'presence'] for i in led[cat]['items']], 'polarity': 'value', 'says': led[cat]['says'], 'world_rule': None, 'cert': 'domain_list'}
                        break
            return None

        def _attr(self, main: str, r: dict, d: dict, before: set, defer: bool) -> tuple:
            basis = d.get('basis') or []
            if d.get('polarity') != 'yes' or len(basis) != 1 or basis[0][0] not in self.by_id or (basis[0][1] not in ('presence', 'name')):
                return (r, d, defer)
            it = self.by_id[basis[0][0]]
            if not it.get('present'):
                return (r, d, defer)
            w = toks_acc(main)
            names = [toks_acc(n) for n in [it['name']] + (it.get('lay_names') or []) if toks_acc(n)]
            for nt in sorted(names, key=len, reverse=True):
                k = next((i for i in range(len(w) - len(nt) + 1) if w[i:i + len(nt)] == nt), None)
                if k is None:
                    continue
                j = k + len(nt)
                if w[j:j + 1] != ['có'] or w[j + 1:j + 2] in (['kèm'], ['đi']):
                    continue
                j += 1
                end = len(w)
                while end > j and w[end - 1] in ('không', 'chưa', 'ạ', 'à', 'nhé', 'vậy'):
                    end -= 1
                rest = [t for t in w[j:end] if t not in ('tình', 'trạng', 'cảm', 'giác', 'bị', 'thấy', 'này', 'đó')]
                spec = [t for t in rest if t not in COVER_STOP_ACC and t not in toks_acc(it['name'])]
                if not spec:
                    continue
                rest_txt = ' '.join(rest)
                rc = set(self.c.link(rest_txt))
                own = self.c.core_of.get(it.get('symptom_id'))
                if not rc or own in rc:
                    return (r, d, defer)
                for sl in it.get('slots') or []:
                    if sl['slot'] != 'presence' and sl.get('say') and (set(spec) <= set(toks_acc(sl['say']))):
                        self.cc['attr_slot'] += 1
                        return (r, {'basis': [[it['item_id'], sl['slot']]], 'polarity': 'value', 'says': [sl['say']], 'world_rule': None, 'cert': 'attr_slot'}, defer)
                q2 = f'Có {rest_txt} không?'
                r2 = self.route(q2)
                if r2.get('multi'):
                    r2 = self._first_target(r2)
                    defer = True
                d2 = self._post(q2, r2, self.decide(r2), before)
                self.cc['attr_rewrite'] += 1
                return ({**r2, 'cert_attr_rewrite': q2}, {**d2, 'cert': d2.get('cert') or 'attr_rewrite'}, defer)
            return (r, d, defer)

        def _named_present(self, q: str, basis: list) -> dict | None:
            qa = toks_acc(q)
            qs = set(qa)
            cov = lambda n: (lambda t: len([x for x in t if x in qs]) / len(t) if t else 0.0)([x for x in toks_acc(n) if x not in COVER_STOP_ACC])
            if not basis:
                why = 'none'
            elif all((b[0] == 'absent' for b in basis)) and all((cov(b[1]) < 1.0 for b in basis)):
                why = 'absent_unsaid'
            elif len(basis) == 1 and basis[0][0] in self.by_id and (not self.by_id[basis[0][0]].get('present')) and (cov(self.by_id[basis[0][0]]['name']) <= 0.5):
                why = 'neg_partial'
            else:
                return None
            hits = []
            for it in self.items:
                if not it.get('present') or it.get('domain') not in ('symptom', 'habit', 'history', 'medication'):
                    continue
                nt = [x for x in toks_acc(it['name']) if x not in COVER_STOP_ACC]
                if len(nt) < 2 or not set(nt) <= qs:
                    continue
                hits.append((min((qa.index(x) for x in nt)), it))
            if not hits:
                return None
            hits.sort(key=lambda h: h[0])
            if len(hits) > 1 and hits[1][0] == hits[0][0]:
                return None
            it = hits[0][1]
            say = self.pack._say(it, {'medication': 'medication', 'history': 'history'}.get(it['domain'], 'x'))
            if it['domain'] in ('symptom', 'habit') and say == it['name']:
                say = f'Tôi có bị {(it.get('lay_names') or [it['name'].lower()])[0]}' if it['domain'] == 'symptom' else it['name']
            self.cc['named_present_' + why] += 1
            return {'basis': [[it['item_id'], 'presence']], 'polarity': 'value', 'says': [say], 'world_rule': None, 'cert': 'named_present'}

        def _narrow(self, q: str, iid: str) -> dict | None:
            N = self.by_id.get(iid)
            if not N or N.get('present') or N.get('domain') != 'symptom':
                return None
            cn = self.pack.cores_of.get(iid, set())
            rel = [it for it in self.items if it.get('present') and it.get('domain') == 'symptom' and (it['item_id'] != iid) and (self.pack.cores_of.get(it['item_id'], set()) & cn or it['item_id'] == N.get('characteristic_of'))]
            if not rel:
                return None
            qa = set(toks_acc(q))
            reltoks = set((t for it in rel for t in toks_acc(it['name'] + ' ' + ' '.join(it.get('lay_names') or []))))
            dist = [t for t in toks_acc(N['name']) if t not in COVER_STOP_ACC and t not in reltoks]
            if not dist or set(dist) & qa:
                return None
            ov = []
            for it in rel:
                ht = set((t for t in toks_acc(it['name']) if t not in COVER_STOP_ACC))
                ov.append((len(ht & qa), it))
            ov.sort(key=lambda x: -x[0])
            if not ov[0][0] or (len(ov) > 1 and ov[1][0] == ov[0][0]):
                return None
            it = ov[0][1]
            say = next((x['say'] for x in it.get('slots') or [] if x['slot'] == 'presence' and x.get('say')), None) or f'Tôi có bị {(it.get('lay_names') or [it['name']])[0]}'
            self.cc['narrow_used'] += 1
            return {'basis': [[it['item_id'], 'presence']], 'polarity': 'value', 'says': [say], 'world_rule': None, 'cert': 'narrow', 'narrow_was': N['name']}

        def _verify_pick(self, q: str) -> tuple:
            ids = [it['item_id'] for it in self.items if it.get('present')]
            if not ids:
                return ('none_empty', None)
            lines = []
            for i in ids:
                it = self.by_id[i]
                names = list(dict.fromkeys([it['name']] + list(it.get('lay_names') or [])))[:3]
                say = next((x['say'] for x in it.get('slots') or [] if x['slot'] == 'presence' and x.get('say')), None) or next((x['say'] for x in it.get('slots') or [] if x.get('say')), '')
                lines.append(f'{' / '.join(names)} — {PE.DOM_VI.get(it['domain'], it['domain'])}' + (f': «{say}»' if say else ''))
            n = len(ids)
            optsA = [VERIFY_NONE] + lines
            optsB = lines[::-1] + [VERIFY_NONE]
            pad = len(optsA) > 10
            labs = lab(len(optsA), pad)
            kA, _ = self.llm.choose(VERIFY.format(opts='\n'.join((f'{a}. {o}' for a, o in zip(labs, optsA))), q=q), optsA, VERIFY_TID, pad)
            kB, _ = self.llm.choose(VERIFY.format(opts='\n'.join((f'{a}. {o}' for a, o in zip(labs, optsB))), q=q), optsB, VERIFY_TID + '_rev', pad)
            self.cc['verify_calls'] += 2
            if kA is None or kB is None or (not 0 <= kA <= n) or (not 0 <= kB <= n):
                self.cc['verify_fail'] += 1
                return ('fail', None)
            a = None if kA == 0 else ids[kA - 1]
            b = None if kB == n else ids[n - 1 - kB]
            if a != b:
                self.cc['verify_split'] += 1
                return ('split', (a, b))
            return ('none', None) if a is None else ('item', a)

        def _redecide(self, q: str, r: dict, iid: str, before: set) -> tuple | None:
            it = self.by_id[iid]
            r2 = {**r, 'items': [iid], 'absent': [], 'multi': False, 'rule': 'CERT_VERIFY', 'by': 'llm', 'layers': list(r.get('layers') or []) + ['cert_verify'], 'verify_was': r.get('rule')}
            sl = self._llm_slot(q, it, r2)
            if sl == ['not_this_item'] or not sl:
                self.cc['verify_slot_other'] += 1
                return None
            if sl == ['multi']:
                sl = ['presence']
            if sl == ['presence'] and it['domain'] in ('family', 'social') and any((x['slot'] == 'who' for x in it.get('slots') or [])):
                sl = ['who']
            r2['slots'] = sl
            d2 = self._post(q, r2, self.decide(r2), before)
            return (r2, {**d2, 'cert': d2.get('cert') or 'verify'})

        def _verify(self, q: str, r: dict, d: dict, before: set) -> tuple:
            basis = d.get('basis') or []
            pol = d.get('polarity')
            if r.get('kind') in ('category', 'opening', 'patient_cannot_know'):
                return (r, d)
            if pol in ('no', 'none_left'):
                if r.get('rule') in VERIFY_NO_SKIP or d.get('cert') == 'category_empty':
                    return (r, d)
                kind, iid = self._verify_pick(q)
                self.cc['verify_no'] += 1
                if kind == 'split' and 'nosplit' in P:
                    self.cc['verify_no_split'] += 1
                    return (r, {**d, 'polarity': 'unsure', 'says': [], 'cert': 'verify_no_split', 'verify_was': pol, 'verify_picks': list(iid)})
                if kind != 'item':
                    return (r, d)
                got = self._redecide(q, r, iid, before)
                if got is None or got[1].get('polarity') in ('no', 'none_left'):
                    return (r, d)
                self.cc['verify_no_flip'] += 1
                return got
            if pol in ('yes', 'value') and len(basis) == 1 and (basis[0][0] in self.by_id) and (d.get('cert') in (None, 'value')):
                rule = r.get('rule')
                if rule not in VERIFY_VAL_RULES and (not (rule == 'CODE_SUBJECT' and self._reordered(r))):
                    return (r, d)
                kind, iid = self._verify_pick(q)
                self.cc['verify_val'] += 1
                if kind == 'none':
                    self.cc['verify_val_none'] += 1
                    wh = bool(Q_WH.search(q) and (not TAIL_YN.search(q)))
                    return (r, {**d, 'polarity': 'unsure', 'says': [], 'cert': 'verify_none_wh' if wh else 'verify_none', 'verify_was': pol})
                if kind == 'split' and 'valsplit' in P:
                    self.cc['verify_val_split'] += 1
                    return (r, {**d, 'polarity': 'unsure', 'says': [], 'cert': 'verify_val_split', 'verify_was': pol, 'verify_picks': list(iid)})
                if kind != 'item' or iid == basis[0][0]:
                    return (r, d)
                got = self._redecide(q, r, iid, before)
                if got is None:
                    return (r, d)
                self.cc['verify_val_switch'] += 1
                return got
            return (r, d)

        def _evid_lines(self) -> list:
            out = []
            for it in self.items:
                if not it.get('present'):
                    continue
                head = f'{it['name']} ({PE.DOM_VI.get(it['domain'], it['domain'])})'
                ss = [x for x in it.get('slots') or [] if x.get('say')]
                if not ss:
                    out.append((it['item_id'], 'presence', f'Tôi có {(it.get('lay_names') or [it['name']])[0]}', head))
                for x in ss:
                    out.append((it['item_id'], x['slot'], x['say'], f'{head} — {PE.SLOT_VI.get(x['slot'], x['slot'])}: «{x['say']}»'))
            return out

        def _state(self, d: dict) -> dict:
            basis = d.get('basis') or []
            if d.get('polarity') != 'yes' or len(basis) != 1 or basis[0][0] not in self.by_id or (basis[0][1] != 'presence'):
                return d
            it = self.by_id[basis[0][0]]
            if not it.get('present') or it.get('domain') in ('symptom', 'history'):
                return d
            tmpl = f'Tôi có bị {(it.get('lay_names') or [it['name']])[0]}'
            if [x for x in d.get('says') or []] != [tmpl]:
                return d
            say = next((x['say'] for x in it.get('slots') or [] if x.get('say')), None)
            if not say:
                self.cc['state_no_say'] += 1
                return d
            self.cc['state_used'] += 1
            return {**d, 'polarity': 'value', 'says': [say], 'cert': 'state', 'state_was': tmpl}

        def _evid(self, q: str, r: dict, d: dict) -> dict:
            if d.get('polarity') not in ('no', 'none_left') or r.get('kind') in ('category', 'opening', 'patient_cannot_know') or d.get('cert') == 'category_empty':
                return d
            if r.get('rule') in VERIFY_NO_SKIP and 'evidabs' not in P:
                return d
            L = self._evid_lines()
            if not L:
                return d
            lines = [x[3] for x in L]
            n = len(lines)
            optsA = [EVID_NONE] + lines
            optsB = lines[::-1] + [EVID_NONE]
            pad = len(optsA) > 10
            labs = lab(len(optsA), pad)
            pA = EVID.format(opts='\n'.join((f'{a}. {o}' for a, o in zip(labs, optsA))), q=q)
            pB = EVID.format(opts='\n'.join((f'{a}. {o}' for a, o in zip(labs, optsB))), q=q)
            self.evid_chars = len(pA)
            if len(pA) > EVID_MAX_CHARS:
                self.cc['evid_skip_long'] += 1
                return d
            kA, _ = self.llm.choose(pA, optsA, EVID_TID, pad)
            kB, _ = self.llm.choose(pB, optsB, EVID_TID + '_rev', pad)
            self.cc['evid_calls'] += 2
            if kA is None or kB is None or (not 0 <= kA <= n) or (not 0 <= kB <= n):
                self.cc['evid_fail'] += 1
                return d
            a = None if kA == 0 else kA - 1
            b = None if kB == n else n - 1 - kB
            if a is None and b is None:
                self.cc['evid_none'] += 1
                return d
            if a == b and 'evidval' in P:
                self.cc['evid_agree'] += 1
                iid, slot, say, _ = L[a]
                return {'basis': [[iid, slot]], 'polarity': 'value', 'says': [say], 'world_rule': None, 'cert': 'evid', 'evid_was': d.get('polarity')}
            self.cc['evid_doubt'] += 1
            return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'evid_doubt', 'evid_was': d.get('polarity'), 'evid_picks': [None if a is None else L[a][:2], None if b is None else L[b][:2]]}

        @staticmethod
        def _reordered(r: dict) -> bool:
            tg = [m for m in r.get('mentions') or [] if not m.get('ctx')]
            items = r.get('items') or []
            if len(tg) < 2 or not items:
                return False
            pos_c = min((m.get('pos', 1 << 30) for m in tg if m.get('id') == items[0]), default=None)
            return pos_c is not None and pos_c > min((m.get('pos', 1 << 30) for m in tg))

        def _post(self, q: str, r: dict, d: dict, disclosed_before: set | None=None) -> dict:
            basis = d.get('basis') or []
            pres1 = len(basis) == 1 and basis[0][0] in self.by_id and (basis[0][1] in ('presence', 'name'))
            if 'past' in P and pres1 and (d.get('polarity') == 'yes') and PAST_EP.search(q) and (not NOT_PAST.search(q)) and (self.by_id[basis[0][0]].get('domain') == 'symptom') and (not PAST_TREAT.search(q)):
                it = self.by_id[basis[0][0]]
                qa = set(toks_acc(q))
                named = any((set((t for t in toks_acc(n) if t not in COVER_STOP_ACC)) <= qa for n in [it['name']] + (it.get('lay_names') or [])))
                if not named and (not PAST_SAME.search(q)):
                    for h in self.items:
                        if h.get('present') and h.get('domain') in ('history', 'habit'):
                            ht = [t for t in toks_acc(h.get('name', '')) if t not in COVER_STOP_ACC and t not in DOM_GENERIC]
                            if ht and set(ht) <= qa:
                                self.cc['past_other_named'] += 1
                                return {'basis': [[h['item_id'], 'presence']], 'polarity': 'value', 'says': [self.pack._say(h, h['domain'])], 'world_rule': None, 'cert': 'past_other'}
                sl = next((x for x in it.get('slots') or [] if x.get('say') and PAST_SAY.search(x['say'])), None)
                self.cc['past_episode'] += 1
                if sl:
                    return {'basis': [[it['item_id'], sl['slot']]], 'polarity': 'value', 'says': [sl['say']], 'world_rule': None, 'cert': 'past_slot'}
                return {'basis': [['absent', 'tiền sử ' + it['name']]], 'polarity': 'no', 'says': [], 'world_rule': 'closed', 'cert': 'past_none'}
            if 'repeat' in P and pres1 and (d.get('polarity') == 'yes') and (r.get('by') == 'llm') and (basis[0][0] in (disclosed_before or set())):
                self.cc['presence_repeat'] += 1
                return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'presence_repeat'}
            if 'domain' in P:
                dd = self._cert_domain(q, r, d, pres1)
                if dd is not None:
                    return dd
            if 'known' in P and d.get('polarity') == 'no' and (r.get('rule') == 'CODE_DOMAIN_EMPTY') and self.pack.known_abn and HIST_Q.search(q) and (not FAMILY_Q.search(q)):
                qa = set((t for t in toks_acc(q) if t not in COVER_STOP_ACC and t not in DOM_GENERIC and (len(t) > 1)))
                hits = [it for it in self.pack.known_abn if qa & set(toks_acc(it.get('name', '') + ' ' + ' '.join((x.get('say') or '' for x in it.get('slots') or []))))]
                if hits:
                    self.cc['domain_empty_known'] += 1
                    return {'basis': [[it['item_id'], 'presence'] for it in hits], 'polarity': 'value', 'says': [self.pack._say(it, 'history') for it in hits], 'world_rule': None, 'cert': 'domain_known'}
            if 'narrow' in P and pres1 and (d.get('polarity') == 'no'):
                nd = self._narrow(q, basis[0][0])
                if nd is not None:
                    return nd
            if 'named' in P and d.get('polarity') == 'no':
                nd = self._named_present(q, basis)
                if nd is not None:
                    return nd
            if 'wh' in P and d.get('polarity') == 'no' and Q_WH.search(q) and (not TAIL_YN.search(q)):
                self.cc['wh_no'] += 1
                return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'wh_no'}
            closed_no = d.get('polarity') == 'no' and d.get('world_rule') and all((b[0] == 'absent' for b in basis))
            if closed_no and {'mention', 'near'} & P:
                names = [b[1] for b in basis if b[0] == 'absent'] or list(r.get('absent') or [])
                cores = [c for n in names for c in self.c.link(n)]
                if 'mention' in P:
                    qa = set(toks_acc(q))
                    said = [n for n in names if set((t for t in toks_acc(n) if t not in COVER_STOP_ACC and t not in PAIN_FAM)) <= qa]
                    hit = self.pack.cover_for(said)
                    if hit:
                        iid, slot, say = hit
                        self.cc['mention_used'] += 1
                        return {'basis': [[iid, slot]], 'polarity': 'value', 'says': [say], 'world_rule': None, 'cert': 'mention', 'closed_was': names}
                if 'near' in P:
                    iid = self.pack.near_item(cores)
                    if iid:
                        it = self.by_id[iid]
                        say = next((s['say'] for s in it.get('slots') or [] if s['slot'] == 'presence' and s.get('say')), None) or f'Tôi có bị {(it.get('lay_names') or [it['name']])[0]}'
                        self.cc['near_used'] += 1
                        return {'basis': [[iid, 'presence']], 'polarity': 'value', 'says': [say], 'world_rule': None, 'cert': 'near', 'closed_was': names}
                self.cc['closed_no_kept'] += 1
            sl = [b for b in basis if b[0] not in ('absent', 'ledger') and b[1] not in ('presence', 'opening', 'name') and (not str(b[1]).startswith('missing:'))]
            if 'value' in P and sl and (d.get('polarity') == 'yes') and (len(sl) == len(basis)):
                d = {**d, 'polarity': 'value', 'cert': 'value'}
            if 'answerable' in P and d.get('polarity') in ('value', 'yes') and (len(basis) == 1) and (basis[0][0] in self.by_id) and (basis[0][1] != 'presence'):
                tags = self.pack.tags.get((basis[0][0], basis[0][1]), set())
                if Q_DURATION.search(q) and 'time' not in tags:
                    self.cc['unanswerable_time'] += 1
                    return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'unanswerable', 'unanswered_slot': basis[0][1]}
                if Q_AMOUNT.search(q) and 'number' not in tags:
                    self.cc['unanswerable_amount'] += 1
                    return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'unanswerable', 'unanswered_slot': basis[0][1]}
            return d

        def closed_answer(self, d: dict) -> str:
            pol = d.get('polarity')
            if pol == 'clarify':
                return 'Dạ, ' + d['says'][0] + '?'
            if pol == 'clarify_vote':
                return T_CLARIFY
            if pol == 'cannot_know':
                return T_CANNOT
            if pol in ('no',):
                return T_NO
            if pol == 'none_left':
                return 'Dạ hết rồi ạ.'
            if pol == 'unsure' or not d.get('says'):
                return T_NOT_SURE_AMOUNT if d.get('cert') == 'unanswerable' else T_UNSURE
            says = [s.strip().rstrip('.') for s in d['says'] if s and s.strip()]
            if says == ['Cái đó tôi không để ý']:
                return T_UNSURE
            return 'Dạ, ' + '; '.join((s[:1].lower() + s[1:] for s in says)) + '.'

        def ask(self, q: str, test: str='', expect: dict | None=None) -> dict:
            t0 = time.time()
            q0 = ' '.join(q.split())
            if 'compound' in P:
                main, rest, ninfo = normalize(q0)
            else:
                main, rest, ninfo = (q0, [], {})
            if isinstance(self.llm, VoteLLM):
                self.llm.split = False
            cat = category(main, lambda ql: r10l3.allergy_head(PE, ql)) if 'category' in P else None
            defer = bool(rest)
            stx = not cat and 'medrel' in P and bool(self.pack.relmed) and (not (self.pack.ledger.get('medication') or {}).get('items')) and bool(SELF_TX.search(main)) and bool(SELF_TX_ANCHOR.search(main)) and (not re.search('\\bdị ứng\\b', main, re.I))
            if stx:
                rel = self.pack.relmed
                r = {'kind': 'category', 'domain': 'self_tx', 'items': list(dict.fromkeys((i for i, _, _ in rel))), 'slots': [s for _, s, _ in rel], 'by': 'rule', 'rule': 'CERT_SELF_TX', 'llm': None, 'q': main, 'yn': bool(PE.YN.search(main)), 'layers': ['code']}
                d = {'basis': [[i, s] for i, s, _ in rel], 'polarity': 'value', 'says': [x for _, _, x in rel], 'world_rule': None, 'cert': 'self_tx'}
                self.cc['medrel_selftx'] += 1
            elif cat:
                r = {'kind': 'category', 'domain': cat, 'items': list((self.pack.ledger.get(cat) or {}).get('items', [])), 'slots': ['presence'], 'by': 'rule', 'rule': 'CERT_CAT_' + cat, 'llm': None, 'q': main, 'yn': bool(PE.YN.search(main)), 'layers': ['code']}
                d = self._category(cat)
            else:
                r = self.route(main)
                if 'compound' in P and r.get('multi'):
                    n_before = len(r.get('items') or []) + len(r.get('absent') or [])
                    q2 = self._qualified_list(main)
                    if q2:
                        self.cc['list_qualified'] += 1
                        r = {**self.route(q2), 'cert_list_rewrite': q2}
                        if r.get('multi'):
                            r = self._first_target(r)
                    else:
                        r = self._first_target(r)
                    defer = defer or n_before > 1
                before = set(self.disclosed) | ({self.p['opening']['item']} if self.turns else set())
                d = self.decide(r)
                d = self._post(main, r, d, before)
                if 'attr' in P:
                    r, d, defer = self._attr(main, r, d, before, defer)
                if 'verify' in P:
                    r, d = self._verify(main, r, d, before)
                if 'evid' in P:
                    d = self._evid(main, r, d)
                if 'state' in P:
                    d = self._state(d)
            if isinstance(self.llm, VoteLLM) and self.llm.split:
                self.cc['vote_split'] += 1
                d = {'basis': d.get('basis') or [], 'polarity': 'clarify_vote', 'says': [], 'world_rule': None, 'cert': 'vote_split', 'voted_out': d.get('polarity')}
                defer = False
            if d.get('polarity') == 'clarify':
                defer = False
            d['content_hash'] = PE.chash(d.get('basis') or [], d.get('polarity'), d.get('says') or [])
            d['decided_by'] = 'code' if r.get('by') == 'rule' and d.get('polarity_by') != 'say_llm' else 'llm'
            it_ids = {b[0] for b in d.get('basis') or [] if b and b[0] in self.by_id}
            if 'closed' in P:
                ans = self.closed_answer(d)
                g = self.gates(ans, {**d, 'says': d.get('says') or []}, it_ids, main) | {'retry': False, 'fallback': False, 'closed': True}
                if g.get('forbidden'):
                    self.cc['leak_blocked'] += 1
                    ans = T_LEAK_SAFE
            else:
                ans, rz = self.realize(main, d)
                g = self.gates(ans, d, it_ids, main) | {'retry': False, 'fallback': False}
                if not g['ok']:
                    ans, g = (self.fallback(d), g | {'fallback': True})
            if defer and d.get('polarity') not in ('clarify_vote',):
                ans += T_DEFER
                self.cc['deferred'] += 1
            if r.get('items'):
                self.last_item = r['items'][0]
            if d.get('polarity') in ('yes', 'value'):
                self.disclosed |= it_ids
            if r.get('kind') == 'open_more':
                self.told |= it_ids
            self.turns.append((q, ans))
            row = {'profile_id': self.p['profile_id'], 'turn': len(self.turns), 'test': test, 'question': q, 'main': main, 'rest': rest, 'norm': ninfo, 'category': cat, 'route': r, 'decision': d, 'gates': g, 'answer': ans, 'deferred': bool(defer), 'engine': PATIENT_VER, 'parts': self.CERT_PARTS, 'disclosed': sorted(self.disclosed), 'expect': expect, 'ms': int(1000 * (time.time() - t0))}
            self.log.append(row)
            return row
    return PatientCert


def patient_class(E, near: dict, parts: tuple = PARTS_C9):
    """(kit) Lớp người bệnh cert-1 trên engine kit `E` (r10L-2): r10L-3 = lớp con với `_domain` của bản vá; `forbidden` (tên vàng BĂM) truyền xuống engine."""
    import types

    from . import r10l3

    class PatientR10L3(E.Patient):
        _domain = r10l3.make_domain(E, E.Patient._domain)

        def __init__(self, prof, ctx, llm=None, log=None, forbidden=None):
            super().__init__(prof, ctx, llm, log, forbidden=forbidden if forbidden is not None else getattr(self, "_kit_forbidden", None))

    ns = types.SimpleNamespace(**{k: getattr(E, k) for k in dir(E) if not k.startswith("__")})
    ns.Patient = PatientR10L3
    PC = make_class(ns, r10l3, near, tuple(parts))

    class KitPatientCert(PC):
        def __init__(self, prof, ctx, llm=None, log=None, forbidden=None):
            self._kit_forbidden = list(forbidden or [])
            super().__init__(prof, ctx, llm, log)

    return KitPatientCert
