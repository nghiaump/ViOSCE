"""Lớp người bệnh ViOSCE cert-2 — bản CHÉP CƠ HỌC phần engine của lớp cert-2 (sha256 nguồn 2371e943d2f278da).

SINH TỰ ĐỘNG; KHÔNG sửa tay — mọi thay đổi hành vi phải tăng SIMULATOR_VERSION. cert-2 = cert-1 (`cert.py`) + phần SỔ (câu hỏi về thuốc, gia đình, dị ứng, tiền sử,
thói quen, nghề nghiệp, tuổi, ảnh hưởng sinh hoạt do code nhận và đọc từ hồ sơ, không gọi LLM) + phần CÂU HỎI (bỏ mệnh đề bối cảnh, câu ghép đáp ý đầu và gọi tên phần còn lại,
chọn câu trong hồ sơ trả lời đúng điều được hỏi: hai lời dặn đọc cùng một danh sách đóng, chữ nói ra là chữ hồ sơ); bước hiểu câu hỏi giữ của cert-1. Thay đổi so với nguồn (liệt kê đủ):
  1. chỉ giữ phần engine (nhận chủ đề · sổ của hồ sơ · viết câu đáp · lớp người bệnh); bỏ phát lại / kiểm tĩnh / phép thử / CLI;
  2. `import ppv2_cert as C1` ⇒ `from . import cert as C1`;
  3. thêm `patient_class` (của kit), cùng thân với cert-1.
"""
from __future__ import annotations

import collections
import copy
import functools
import hashlib
import json
import math
import re
import time
import unicodedata
from pathlib import Path

from . import cert as C1


PATIENT_VER = 'cert-2'


PARTS = C1.PARTS_C9


TOPICS = ('medication', 'new_med', 'family', 'allergy', 'occupation', 'habit', 'history', 'impact', 'age')


DRUG = 'thuốc(?! lá| lào| rê| phiện| trừ sâu| sâu| muỗi| lắc)|kháng sinh|kháng viêm|corticoid|corticosteroid|steroid|aspirin|paracetamol|panadol|ibuprofen|insulin|thực phẩm chức năng|thảo dược|vitamin|viên sắt|viên uống|men tiêu ho[áa]'


VERB = 'dùng|uống|sử dụng|xài|tiêm|chích|bôi|xịt|thoa|mua|được kê|được cho'


AUX = 'có|đang|đã|từng|hay|thường|phải|tự|mới|vẫn|cần|hiện|vừa|còn'


MED_USE = re.compile(f'\\b({AUX})\\s+(?:\\S+\\s+){{0,4}}?(?P<verb>{VERB})\\b(?P<gap>[^?.;:]{{0,45}}?)\\b({DRUG})', re.I)


MED_LIST = re.compile(f'\\b({DRUG})\\b[^?.;:]{{0,30}}?\\b({AUX})\\s+(?:\\S+\\s+){{0,2}}?({VERB})\\b|\\btên\\s+(cụ thể\\s+)?(của\\s+)?(các\\s+|những\\s+)?(loại\\s+)?({DRUG})', re.I)


MED_EFFECT = re.compile(f'\\b({DRUG})\\b[^?.;]{{0,40}}\\b(có|thấy|thì|mà|mới)\\s+(?:\\S+\\s+){{0,2}}?(đỡ|giảm|bớt|hết|khỏi|thuyên giảm|cải thiện|hiệu quả|tác dụng|nặng|tệ|phản ứng|bị|buồn nôn|đáp ứng)\\b', re.I)


JARGON = re.compile('\\b(chẹn (beta|kênh|thụ thể|alpha|giao cảm)\\S*|ức chế (men|bơm|enzyme|thụ thể|miễn dịch|tái hấp thu)\\S*|bơm proton|ppi|nsaids?|không steroid|corticoid|corticosteroid|steroid|statin|lợi tiểu|kháng (tiểu cầu|acid|histamin\\S*|cholinergic|androgen|giáp|h2)|chống (đông|loạn nhịp|loạn thần|kết tập)|ssri|benzodiazepine?|opioid|nitrat\\S*|nội tiết( tố)?|hormone?|thải sắt|giãn (phế quản|mạch|cơ)|bisphosphonate?|điều hoà miễn dịch|điều hòa miễn dịch|sinh học|hoá trị|hóa trị|methotrexate?)\\b', re.I)


MED_SLOT = re.compile('\\b(bao lâu|bao nhiêu|mấy (viên|lần|ngày|tuần|tháng|năm)|liều (lượng )?(bao|thế nào|ra sao|gì|nào)|khi nào|lúc nào|từ bao giờ|ai kê|ở đâu)\\b', re.I)


MED_CTX = re.compile('\\b(khi|lúc|nhờ|nếu|mỗi lần)\\s+(?:\\S+\\s+)?$', re.I)


MED_CTX_IN = re.compile('\\b(khi|sau|lúc|nhờ|nếu|mỗi lần)\\b', re.I)


NEW_MED = re.compile('\\b(mới|bắt đầu|đổi|thay đổi|vừa)\\b', re.I)


PURPOSE = re.compile('\\b(để|cho)\\s+(?:\\S+\\s+){0,2}?(giảm|đỡ|bớt|hết|khỏi|dịu|điều trị|chữa|trị|hạ sốt|dễ)\\b|\\btự (uống|mua|dùng|chữa|điều trị)\\b|\\bchữa trị\\b', re.I)


OTHER_TOPIC = re.compile('\\b(rượu|bia|thuốc lá|thuốc lào|cà phê|cafe|trà|chất kích thích|thức ăn|đồ ăn|món ăn|thực phẩm(?! chức năng)|ăn|hải sản|tiếp xúc|phẫu thuật|mổ|tiền sử|bệnh nền|bệnh lý nền|dị ứng|chấn thương|du lịch|hoá chất|hóa chất)\\b', re.I)


SELF_BUY = re.compile('\\btự (uống|mua|dùng|chữa|điều trị|ý)\\b', re.I)


NAME_Q = re.compile(f'\\btên\\b[^?.;]{{0,30}}\\b({DRUG})|\\b({DRUG})\\b[^?.;]{{0,30}}\\btên\\b|\\btên (là )?gì\\b', re.I)


DRUG_NAME = re.compile('(?<![A-Za-zÀ-ỹ])[A-Za-z]{6,}(?![A-Za-zÀ-ỹ])')


LOCAL = re.compile('\\bchâm cứu\\b|\\b(vào|ngay|tại|lên) (tại |ngay )?(chỗ|vị trí|vùng)\\b', re.I)


CONJ = re.compile('\\b(hay|hoặc|và|với|lẫn|cũng như)\\b|,', re.I)


HAY_ADV = re.compile('\\b(có|vẫn|cũng|rất|thường|từng|còn)\\s+hay\\b', re.I)


LEAD = re.compile('^\\s*(ngoài|bên cạnh|hiện|trước|gần đây|dạo này|thời gian|trong|về|vậy|thế|tôi|dạ|vâng|được|cảm ơn|cho|xin|còn|rồi|đối với|với|liên quan)\\b[^,:]*[,:]\\s*', re.I)


FAM = 'gia đình|người nhà|người thân|trong nhà|bố mẹ|cha mẹ|ba mẹ|anh chị em|họ hàng|ruột thịt|người trong nhà'


FAM_ILL = re.compile(f'\\b({FAM})\\b[^?.;]{{0,60}}?\\b(ai|người nào|có người|thành viên|bị|mắc|bệnh|tiền sử|qua đời|đột tử|ung thư)\\b|\\b(ai|người nào|có người)\\b[^?.;]{{0,15}}\\b({FAM})\\b|\\btiền (sử|căn) gia đình\\b', re.I)


FAM_OBSERVER = re.compile(f'\\b({FAM})\\b[^?.;]{{0,20}}\\b(thấy|nhận thấy|nhận xét|quan sát|để ý|nói|bảo|kể|phàn nàn|cho biết|phát hiện)\\b', re.I)


FAM_SELF = re.compile('\\b(anh|chị|bác|ông|bà|cô|chú|em|bạn|mình|người bệnh|bệnh nhân)\\s+(có\\s+)?(từng\\s+|đã\\s+)?(bị|mắc)\\b[^?]*\\b(ở|của|trong)\\s+(người|gia đình)', re.I)


FAM_LIVING = re.compile('\\b(sống (cùng|với|chung)|ở (cùng|với|chung))\\b(?![^?]*\\b(bị|mắc|bệnh)\\b)|\\bmấy người\\b|\\bđi cùng\\b|\\bchăm sóc\\b|\\bhút thuốc\\b|\\bnuôi\\b|\\bnấu\\b|\\bhỗ trợ\\b', re.I)


FAM_SOCIAL_ILL = re.compile('\\b(cả nhà|cùng nhà|chung nhà|người nhà|trong nhà|gia đình|vợ|chồng|bố|ba tôi|mẹ|cha|má tôi|anh trai|chị gái|em trai|em gái|em tôi|anh tôi|chị tôi|con trai|con gái|con tôi|cháu|ông nội|ông ngoại|bà nội|bà ngoại)\\b.{0,60}\\b(bị|mắc|bệnh|ho|sốt|cũng|điều trị|uống thuốc|tiêu chảy|ngứa|lao|nằm viện)\\b', re.I)


ALIKE = re.compile('\\b(?:tương tự|giống (?:vậy|tôi|như|thế)|như vậy|cũng bị)\\b', re.I)


KIN = re.compile('\\b(?:vợ|chồng|bố|mẹ|ba tôi|má tôi|con (?:trai|gái|tôi)|cháu (?:nội|ngoại|tôi)|anh trai|chị gái|em trai|em gái|em tôi|anh tôi|chị tôi|người nhà|cả nhà)\\b', re.I)


NOT_HOME = re.compile('\\b(lớp|trường|hàng xóm|đồng nghiệp|công ty|cơ quan|xóm|phòng trọ|bạn bè|khách)\\b', re.I)


REL = re.compile('^(Bố mẹ|Ba mẹ|Cha mẹ|Bố và mẹ|Anh chị em|Anh trai|Chị gái|Em trai|Em gái|Con trai|Con gái|Con|Ông nội|Ông ngoại|Bà nội|Bà ngoại|Bố|Ba|Cha|Mẹ|Má|Vợ|Chồng|Anh|Chị|Em|Ông|Bà|Cô|Chú|Bác|Dì|Cậu)( ruột)?\\b(?! tôi)', re.I)


REL_TOK = {'bố', 'ba', 'cha', 'mẹ', 'má', 'vợ', 'chồng', 'anh', 'chị', 'em', 'con', 'ông', 'bà', 'cô', 'chú', 'bác', 'dì', 'cậu', 'trai', 'gái', 'ruột', 'nội', 'ngoại', 'tôi', 'nhà', 'người', 'là', 'cũng', 'của', 'trong', 'hay', 'bệnh', 'từng', 'đã', 'đang'}


ALG_Q = re.compile('\\bdị ứng\\b\\s*(với\\s+|về\\s+|đối với\\s+)?(\\S+\\s+){0,2}?(thuốc|thức ăn|đồ ăn|gì|nào|chất|loại|món|hải sản|phấn|thời tiết|không|chưa|hay|hoặc)|\\b(tiền sử|cơ địa|bị|có)\\s+(\\S+\\s+){0,2}?dị ứng\\b', re.I)


ALG_NOT = re.compile('\\b(thuốc|viên)\\s+(chống\\s+|trị\\s+)?dị ứng\\b|\\b(viêm (mũi|da|kết mạc|xoang)|hen|phản ứng|nổi mẩn|dấu hiệu|triệu chứng)\\s+dị ứng\\b', re.I)


STOP = re.compile('\\b(đã|tự|rồi|thì|mới|vừa|là|nên)\\s+(?:\\S+\\s+){0,2}?(bỏ|ngưng|ngừng|thôi|nghỉ|dừng|hết)\\b|\\b(ngưng|ngừng|dừng|hết) (hẳn|rồi|uống|dùng|thuốc)\\b|\\bkhông (còn )?(uống|dùng|xịt|bôi|xài) nữa\\b|\\bhồi (nhỏ|đó|trước)\\b|\\btrước đây\\b|\\bnăm ngoái\\b|\\bđợt (đầu|trước|đó)\\b|\\bcách đây\\b', re.I)


SAY_ORDER = ('onset', 'amount', 'frequency', 'timing', 'duration', 'progression', 'quality')


PAREN_STATE = re.compile('\\s*\\((đã|tự|không còn)[^)]*\\)', re.I)


SELF_SRC = re.compile('\\btự (mua|uống|dùng|ý|chữa)\\b|\\bmua (ở|ngoài|tại)\\b|\\bnhà thuốc\\b|\\btiệm thuốc\\b|\\bhiệu thuốc\\b', re.I)


MED_GENERIC = {'thuốc', 'uống', 'dùng', 'tôi', 'có', 'thì', 'đỡ', 'mỗi', 'ngày', 'một', 'viên', 'lần', 'khi', 'sáng', 'tối', 'chiều', 'lúc', 'mới', 'không', 'bớt', 'hết', 'được', 'sau', 'ăn', 'tự', 'mua', 'đang', 'đã', 'xịt', 'bôi', 'tiêm', 'vào', 'là', 'và', 'thấy', 'hơn', 'ít', 'nhiều', 'cũng', 'vẫn', 'cần', 'loại', 'mà', 'chỉ', 'hay', 'của', 'ở', 'ra', 'nằm', 'nghỉ'}


LOWER_FIRST = re.compile('^(Thuốc|Viên|Men|Dầu|Cao|Kháng|Siro|Bình|Xịt|Tiêm|Nước|Miếng|Kem|Gói|Bột|Canxi|Sắt|Thực phẩm|Que|Vòng|Trà|Cây|Lá|Các|Một)\\b')


def _low(s: str) -> str:
    s = s.strip().rstrip('.')
    return s[:1].lower() + s[1:] if s else s


def _after_lead(main: str, pos: int) -> tuple[str, int]:
    cut = 0
    while True:
        m = LEAD.match(main[cut:])
        if not m or cut + m.end() > pos:
            return (main[cut:pos], cut)
        cut += m.end()


def topic(main: str, allergy_head=None) -> tuple[str, dict] | None:
    ql = ' '.join(main.split())
    ma = ALG_Q.search(ql)
    if ma and (not ALG_NOT.search(ql)):
        pre, _ = _after_lead(ql, ma.start())
        if not CONJ.search(pre) and (not MED_USE.search(pre)) and (not re.search(f'\\b({FAM})\\b', pre, re.I)) and (C1.is_question(ql) or (allergy_head and allergy_head(ql.lower()))):
            return ('allergy', {'defer': bool(MED_USE.search(ql[ma.end():]))})
    mf = FAM_ILL.search(ql)
    if mf and (not FAM_OBSERVER.search(ql)) and (not FAM_LIVING.search(ql)):
        pre, _ = _after_lead(ql, mf.start())
        if not CONJ.search(pre):
            return ('family', {'defer': False})
    if re.search(f'\\b({FAM}|bố|mẹ|ba|cha|vợ|chồng)\\b(?! (có|đang) (dùng|uống))', ql, re.I) and mf is None and re.search(f'\\b({FAM})\\b', ql, re.I):
        return None
    m = MED_USE.search(ql)
    if m is None:
        m = MED_LIST.search(ql)
    if m is None or not C1.is_question(ql) or MED_EFFECT.search(ql) or MED_SLOT.search(ql):
        return None
    pre, _ = _after_lead(ql, m.start())
    use = 'verb' in m.re.groupindex
    if CONJ.search(pre) or (use and (MED_CTX.search(pre) or MED_CTX_IN.search(ql[m.start():m.start('verb')]))) or OTHER_TOPIC.search(ql[m.start():m.end()]) or LOCAL.search(ql) or C1.DOM_AFTER.search(ql):
        return None
    tail = ql[m.end():]
    cj = CONJ.search(tail)
    defer = bool(cj and OTHER_TOPIC.search(tail[cj.start():]))
    mj = JARGON.search(ql, m.start())
    return ('new_med' if NEW_MED.search(ql) else 'medication', {'defer': defer, 'purpose': bool(PURPOSE.search(ql)), 'jargon': mj.group(1).lower() if mj else None, 'self_buy': bool(SELF_BUY.search(ql)), 'ask_name': bool(NAME_Q.search(ql))})


class Ledger2:

    def __init__(self, items: list, relmed: list | None=None):
        self.items = items
        P = [it for it in items if it.get('present')]
        self.med = [it for it in P if it.get('domain') == 'medication']
        self.fam = [it for it in P if it.get('domain') == 'family'] + [it for it in P if it.get('domain') == 'social' and FAM_SOCIAL_ILL.search(self._txt(it)) and (not NOT_HOME.search(it.get('name', '')))]
        self.alike = [it for it in P if it.get('domain') == 'social' and it not in self.fam and ALIKE.search(self._txt(it)) and any((KIN.search(s.get('say') or '') for s in it.get('slots') or [] if s['slot'] == 'who'))]
        self.alg = [it for it in P if it.get('domain') == 'allergy'] + [it for it in P if it.get('domain') == 'history' and re.search('\\bdị ứng\\b', it.get('name', ''), re.I)]
        self.react = [] if self.alg or any((not it.get('present') and it.get('domain') == 'allergy' for it in items)) else reactions(items)
        self.relmed = [(i, k, s) for i, k, s in relmed or [] if self._takes(s)]
        said = {(i, k) for i, k, _ in self.relmed}
        self.elsewhere = [it['item_id'] for it in P if it.get('domain') not in ('medication', 'family', 'social') and any((self._takes(s.get('say') or '') and (it['item_id'], s['slot']) not in said for s in it.get('slots') or []))]

    @staticmethod
    def _txt(it: dict) -> str:
        return it.get('name', '') + ' ' + ' '.join((s.get('say') or '' for s in it.get('slots') or []))

    @staticmethod
    def _takes(say: str) -> bool:
        m = C1.RELMED.search(say)
        return bool(m and (not re.search('\\b(chưa|không|chẳng|chả|ngưng|bỏ)\\b[^.;!?]*$', say[:m.start()], re.I)))

    @staticmethod
    def _says(it: dict) -> dict:
        out = {}
        for s in it.get('slots') or []:
            if s.get('say') and s['slot'] not in out:
                out[s['slot']] = s['say'].strip().rstrip('.')
        return out

    def med_say(self, it: dict, timed: bool) -> str:
        sy = self._says(it)
        nm = PAREN_STATE.sub('', it.get('name', '')).strip()
        if LOWER_FIRST.match(nm):
            nm = _low(nm)
        mp = PAREN_STATE.search(it.get('name', ''))
        state = mp.group(0).strip(' ()') if mp else None
        head = sy.get('presence')
        parts = [head if head else f'Tôi có dùng {nm}']
        status = [k for k in SAY_ORDER if k in sy and (k == 'frequency' or STOP.search(sy[k]) or (timed and k in ('onset', 'duration')))]
        for k in status:
            if sy[k] not in parts:
                parts.append(_low(sy[k]))
        if state and (not any((STOP.search(x) for x in parts))):
            parts.append(_low(state))
        return ', '.join(parts)

    @staticmethod
    def _is_new(it: dict) -> bool:
        return bool(C1.RECENT.search(' '.join((s.get('say') or '' for s in it.get('slots') or [] if s['slot'] in ('onset', 'duration', 'presence')))))

    def fam_say(self, it: dict) -> str:
        sy = self._says(it)
        nm = it.get('name', '')
        cond = {t for t in C1.toks_acc(nm) if t not in REL_TOK and t not in C1.COVER_STOP_ACC and (len(t) > 1)}
        for k in ('presence', 'who', 'quality', 'onset'):
            if k in sy and (not cond or cond & set(C1.toks_acc(sy[k]))):
                return sy[k]
        if it.get('domain') == 'social':
            return sy.get('presence') or sy.get('who') or f'Nhà tôi có chuyện này: {_low(nm)}'
        m = REL.match(nm)
        named = nm[:m.end()] + ' tôi' + nm[m.end():] if m else f'Nhà tôi có {_low(nm)}'
        own = next((sy[k] for k in ('presence', 'who') if k in sy and len(sy[k].split()) > 5), None)
        return f'{named}, {_low(own)}' if own else named


def respond(led: Ledger2, main: str, allergy_head=None) -> dict | None:
    tp = topic(main, allergy_head)
    if tp is None:
        return None
    cat, info = tp
    B = lambda its: [[it['item_id'], 'presence'] for it in its]
    lead = None
    no = {'basis': [['ledger', cat]], 'polarity': 'no', 'says': [], 'tail': None, 'world_rule': 'ledger', 'cert': 'ledger2_empty'}
    if cat in ('medication', 'new_med'):
        its = led.med
        new = [it for it in its if led._is_new(it)] if cat == 'new_med' else []
        use = new or its
        says = [led.med_say(it, timed=cat == 'new_med') for it in use]
        basis = B(use)
        if info.get('purpose') or says:
            got = set(C1.toks_acc(' '.join((led._txt(it) for it in use)))) - MED_GENERIC
            for i, slot, say in led.relmed:
                if use and (not info.get('purpose')) and set(C1.toks_acc(say)) - MED_GENERIC & got:
                    continue
                if say not in says:
                    says.append(say)
                    basis.append([i, slot])
        if not says:
            if info.get('jargon') and led.elsewhere:
                return {**no, 'polarity': 'unsure', 'says': ['Loại đó tôi không rõ'], 'world_rule': None, 'topic': cat, 'defer': info['defer']}
            return {**no, 'topic': cat, 'defer': info['defer']}
        lead = None
        if info.get('ask_name') and use and (not any((DRUG_NAME.search(it.get('name', '')) for it in use))):
            nm = ', '.join(dict.fromkeys((_low(PAREN_STATE.sub('', it.get('name', '')).strip()) for it in use)))
            return {'basis': B(use), 'polarity': 'value', 'says': [f'Tên thuốc thì tôi không nhớ, chỉ biết là {nm}'], 'tail': None, 'lead': None, 'world_rule': None, 'cert': 'ledger2_name', 'topic': cat, 'defer': info['defer']}
        if info.get('jargon') and info['jargon'] not in ' '.join((led._txt(it) for it in its)).lower():
            lead = 'loại đó tôi không rõ'
        elif cat == 'new_med' and (not new) or (info.get('self_buy') and use and (not any((SELF_SRC.search(led._txt(it)) for it in use)))):
            lead = 'thuốc tôi dùng thì có'
        only = not led.elsewhere
        tail = None if not only else 'ngoài ra không dùng loại nào mới' if cat == 'new_med' else 'ngoài ra không dùng loại nào khác'
    elif cat == 'family':
        its = led.fam
        if led.alike and ALIKE.search(main):
            sy = led._says(led.alike[0])
            return {'basis': [[led.alike[0]['item_id'], 'who']], 'polarity': 'value', 'says': [', '.join([sy[k] if i == 0 else _low(sy[k]) for i, k in enumerate((x for x in ('presence', 'who') if x in sy))])], 'tail': None, 'lead': None, 'world_rule': None, 'cert': 'ledger2_alike', 'topic': cat, 'defer': info['defer']}
        if not its:
            return {**no, 'topic': cat, 'defer': info['defer']}
        says, basis, tail = (list(dict.fromkeys((led.fam_say(it) for it in its))), B(its), 'ngoài ra trong nhà không ai bị gì khác')
    else:
        its = led.alg
        if not its and led.react:
            only_drug = bool(re.search('\\bthuốc\\b', main, re.I)) and (not re.search('\\b(?:ăn|thực phẩm|thức ăn|đồ|món)\\b', main, re.I))
            food = not any((x[3] for x in led.react))
            return {'basis': [[i, s] for i, s, _, _ in led.react], 'polarity': 'value', 'says': [x for _, _, x, _ in led.react], 'tail': None, 'lead': 'thuốc thì tôi không dị ứng' if only_drug and food else 'tôi không rõ có phải dị ứng không', 'world_rule': None, 'cert': 'ledger2_react', 'topic': cat, 'defer': info['defer']}
        if not its:
            return {**no, 'topic': cat, 'defer': info['defer']}
        says = [led._says(it).get('presence') or ('Tôi bị ' + _low(it['name']) if re.search('dị ứng', it['name'], re.I) else 'Tôi bị dị ứng ' + _low(it['name'])) for it in its]
        basis, tail = (B(its), 'ngoài ra không dị ứng thuốc hay thức ăn nào khác')
    return {'basis': basis, 'polarity': 'value', 'says': says, 'tail': tail, 'lead': lead, 'world_rule': 'ledger' if tail else None, 'cert': 'ledger2', 'topic': cat, 'defer': info['defer']}


NO_TEXT = {'medication': 'Dạ, tôi không dùng thuốc gì.', 'new_med': 'Dạ, tôi không dùng thuốc gì mới.', 'family': 'Dạ, trong nhà không ai bị gì.', 'allergy': 'Dạ, tôi không dị ứng gì.', 'history': 'Dạ, trước giờ tôi không bị bệnh gì.'}


def answer_text(d: dict) -> str:
    if d['polarity'] == 'no':
        return 'Dạ, ' + _low(d['says'][0]) + '.' if d['says'] else C1.T_NO
    out, named = ([], False)
    for s in d['says']:
        s = _low(s)
        if s.startswith('tôi có dùng ') and named:
            s = s[len('tôi có dùng '):]
        named = named or s.startswith('tôi có dùng ')
        out.append(s)
    body = '; '.join(out)
    if d.get('lead', '') and d['lead'].endswith('có'):
        body = d['lead'] + ' ' + body.removeprefix('tôi có dùng ') if body.startswith('tôi có dùng ') else body
    elif d.get('lead'):
        body = d['lead'] + '; ' + body
    return 'Dạ, ' + body + (f"; {d['tail']}" if d.get('tail') else '') + '.'


PRON = '(?:anh/chị|ông/bà|người bệnh|bệnh nhân|anh|chị|bác sĩ|bác|ông|bà|cô|chú|em|bạn|mình|cháu|con)'


OCC_Q = re.compile('\\blàm (?:nghề )?gì (?:để )?(?:kiếm|mưu|sinh) ?sống\\b|\\bsống bằng nghề gì\\b|\\b(?:cho|xin) (?:tôi |bác sĩ |em )?(?:được )?biết (?:thêm )?(?:về )?(?:công việc|nghề nghiệp)(?: hiện (?:tại|nay|giờ))?(?: của (?:anh|chị|bác|cô|chú|bạn|ông|bà|mình))?(?=\\s*(?:để|ạ|nhé|[?.!,]|$))|\\b(công việc|nghề nghiệp|nghề)\\b(?![^?]*\\bảnh hưởng\\b)[^?]{0,45}\\b(gì|nào|ra sao|thế nào)\\b|\\b(đang|hiện) làm (nghề )?gì\\b(?! (để|cho|thì|khi|mà|sau))|\\blàm nghề (gì|nào)\\b', re.I)


OCC_EXPO = re.compile('\\b(công việc|môi trường làm việc|nơi làm việc|nghề nghiệp|khi làm việc|chỗ làm)\\b(?![^?]*\\bảnh hưởng\\b)[^?]*\\b(tiếp xúc|đứng lâu|ngồi lâu|mang vác|vác nặng|vận động|khuân|hoá chất|hóa chất|bụi|nắng|nặng nhọc|căng thẳng|áp lực)\\b|\\btiếp xúc\\b[^?]*\\b(môi trường làm việc|nơi làm việc|công việc|chỗ làm)\\b', re.I)


AGE_Q = re.compile('\\b(bao nhiêu|mấy) tuổi\\b(?![^?]*\\b(bắt đầu|bị|mắc|khi|lúc|có kinh|mãn kinh|con)\\b)|\\btuổi của\\b', re.I)


SEX_Q = re.compile('\\bgiới tính\\b(?![^?]*\\b(phát triển|quan hệ)\\b)|\\b(nam hay (là )?nữ|nữ hay (là )?nam)\\b', re.I)


HAB = (('smoke', re.compile('\\bthuốc (lá|lào|rê)\\b|\\bhút thuốc\\b', re.I), 'hút thuốc lá'), ('alcohol', re.compile('\\b(rượu|bia|đồ uống có cồn|chất có cồn)\\b', re.I), 'uống rượu bia'), ('coffee', re.compile('\\b(cà phê|cafe)\\b', re.I), 'uống cà phê'))


HAB_USE = re.compile(f'\\b(có|hay|thường|từng|đang|đã|hiện)\\b[^?.;]{{0,35}}\\b(hút|uống|dùng|sử dụng|nhậu)\\b|\\b(hút|uống|nhậu)\\b[^?.;]{{0,40}}\\b(không|chưa|bao nhiêu|mấy|bao lâu)\\b', re.I)


HAB_NOT = re.compile('\\b(sau khi|khi|lúc|mỗi lần|nếu|ngưng|bỏ|người (nhà|xung quanh|khác)|gia đình|vợ|chồng|đồng nghiệp|khói|tăng|giảm|đỡ|nặng|đau|xong|nhiều hơn|liên quan)\\b', re.I)


Q_DUR = re.compile('\\bbao lâu\\b|\\bmấy năm\\b|\\bbao nhiêu năm\\b|\\btừ (khi|bao) (nào|giờ)\\b', re.I)


HIST_Q = re.compile('\\b(tiền (sử|căn)|bệnh (lý )?(nền|mạn tính|mãn tính|có sẵn|kèm theo))\\b|\\b(từng|trước đây|trước giờ|trước đó|hồi trước|đang|có)\\b[^?.;]{0,30}\\b(mắc|bị|điều trị|chẩn đoán)\\b[^?.;]{0,20}\\b(các |những |một )?(bệnh|bệnh lý)\\b|\\b(mắc|bị|có)\\s+(các |những )?bệnh (gì|nào|lý|về|mạn|mãn)\\b', re.I)


ACT_NOW = re.compile('\\b(lúc|khi|trước khi|hôm|bữa)\\b(?![^?]*\\b(nghề|công việc)\\b[^?]*\\b(gì|nào)\\b)[^?]*\\bđang làm (?:việc )?gì\\b', re.I)


OCC_SYM = re.compile('\\b(bị|thấy|đau|mệt|nặng|tăng|giảm|đỡ|triệu chứng|tình trạng|hơn|cơn)\\b[^?]*\\bkhi (?:đi )?làm việc\\b', re.I)


CHRONIC = 'tiểu đường|đái tháo đường|(cao|tăng) huyết áp|huyết áp cao|mỡ máu|hen suyễn|hen phế quản|suyễn|bệnh (gan|thận|tim|phổi|tuyến giáp|dạ dày|bao tử|gút|gout)|viêm gan|xơ gan|suy (thận|tim|giáp)|ung thư|đột quỵ|tai biến|bướu cổ|lao phổi|loãng xương|gout|gút|(viêm|loét) (dạ dày|bao tử)|sỏi (thận|mật)|trào ngược'


HIST_NAMED = re.compile(f'\\b(từng|trước đây|trước giờ|hồi trước|đang|có)\\b[^?.;]{{0,25}}\\b(bị|mắc|có|điều trị)\\s+(?:\\S+\\s+){{0,2}}?({CHRONIC})\\b', re.I)


HIST_NOT = re.compile(f'\\b({FAM}|dị ứng|nằm viện|nhập viện|mổ|phẫu thuật|chấn thương|té|kinh nguyệt|thai|sinh con|tiêm|truyền máu|tương tự|như (vậy|thế|lần này)|giống (vậy|như))\\b', re.I)


NOT_DISEASE_NAME = re.compile('\\b(mổ|phẫu thuật|sinh (con|mổ|thường)|đẻ|tiêm|ngừa|chích|khám sức kho[ẻe]|tai nạn|té|gãy|nằm viện|nhập viện|truyền máu)\\b', re.I)


KNOWN_DISEASE = re.compile(f'\\b({CHRONIC}|thiếu máu|thận (hơi )?yếu|men gan cao|gan nhiễm mỡ|đường (huyết|máu)|hở van|rung nhĩ|thoái ho[áa]|loãng xương|bướu)\\b', re.I)


DIS = {k: (re.compile(f'\\b({a})\\b', re.I), re.compile(f'\\b({b})\\b', re.I)) for k, (a, b) in {'diabetes': ('tiểu đường|đái tháo đường', 'tiểu đường|đái tháo đường|đường (?:huyết|máu)|metformin|insulin'), 'htn': ('(?:cao|tăng) huyết áp|huyết áp cao', 'huyết áp|amlodipin\\w*'), 'lipid': ('mỡ máu(?: cao)?|rối loạn mỡ máu', 'mỡ máu|cholesterol|\\w*statin'), 'lung': ('hen suyễn|hen phế quản|suyễn|hen|bệnh (?:lý )?(?:về )?phổi|lao phổi', 'hen|suyễn|phổi|phế quản|lao|copd|xịt'), 'liver': ('bệnh (?:lý )?(?:về )?gan(?: mật)?|viêm gan(?: [abc])?|xơ gan', 'gan|mật'), 'kidney': ('bệnh (?:lý )?(?:về )?thận|suy thận|sỏi thận', 'thận|tiết niệu|sỏi|niệu'), 'heart': ('(?:bệnh |bệnh lý )?(?:về )?tim mạch|bệnh (?:lý )?(?:về )?tim|suy tim', 'tim|mạch|vành|van|huyết áp|stent'), 'thyroid': ('bệnh (?:lý )?(?:về )?tuyến giáp|suy giáp|cường giáp|bướu cổ', 'giáp|bướu|basedow|cổ'), 'stomach': ('bệnh (?:lý )?(?:về )?(?:dạ dày|bao tử)|(?:viêm|loét|đau) (?:dạ dày|bao tử)|trào ngược', 'dạ dày|bao tử|trào ngược|thực quản|tá tràng|hp|\\w*prazole?'), 'gout': ('bệnh g[uú]t|gout|gút', 'gout|gút|gut|uric'), 'cancer': ('ung thư', 'ung thư|u|bướu|khối|hoá trị|hóa trị|xạ trị'), 'stroke': ('đột quỵ|tai biến', 'đột quỵ|tai biến|liệt'), 'bone': ('loãng xương', 'xương'), 'joint': ('bệnh (?:lý )?(?:về )?khớp|viêm khớp', 'khớp|g[uú]t|thấp|lupus'), 'prostate': ('bệnh (?:lý )?(?:về )?tuyến tiền liệt', 'tiền liệt|tuyến tiền'), 'sinus': ('viêm xoang|viêm mũi dị ứng', 'xoang|mũi'), 'stone': ('sỏi (?:mật|tiết niệu|đường (?:tiểu|tiết niệu))', 'sỏi|mật|niệu'), 'pancreas': ('viêm tụy', 'tụy|tuỵ'), 'blood': ('bệnh (?:lý )?về máu', 'máu'), 'mental': ('bệnh (?:lý )?tâm thần|trầm cảm', 'tâm thần|trầm cảm|lo âu|ngủ|tâm lý'), 'parkinson': ('(?:bệnh )?parkinson', 'parkinson|run|liệt'), 'tb': ('(?:bệnh )?lao(?! động| lực)', 'lao|phổi')}.items()}


CONTACT = re.compile('\\b(tiếp xúc|ở gần|gần gũi|sống chung|ở chung)\\b[^?]*\\bngười\\b[^?]*\\b(bị|mắc|bệnh)\\b', re.I)


EVENT_MED = re.compile(',?\\s*(?:hay|hoặc)\\s+(?:là\\s+)?(?:mới\\s+)?(?:đổi|dùng|uống|thay)\\s+thuốc(?: mới)?(?=\\s+không\\b)', re.I)


HIST_GENERIC = re.compile('\\btiền (sử|căn)\\b|\\b(gì|nào|khác|nền|mạn tính|mãn tính)\\b|\\b(các|những) bệnh\\b', re.I)


IMPACT_Q = re.compile('\\b(triệu chứng|tình trạng|bệnh|vấn đề|chuyện|điều)\\s+(này|đó|trên|ấy)?[^?.;]{0,45}\\bảnh hưởng\\b[^?.;]{0,40}\\b(sinh hoạt|công việc|cuộc sống|giấc ngủ|ăn uống|đi lại|làm việc|hàng ngày|hằng ngày)\\b', re.I)


SLOT_CUE = {k: re.compile('\\b(' + v + ')\\b', re.I) for k, v in {'location': 'ở đâu|chỗ nào|vị trí|vùng|bên nào|bên phải|bên trái|phía|hai bên|một bên|ở (cổ|bụng|lưng|tay|chân|ngực|đầu|bẹn|nách|hông)', 'radiation': 'lan|(ở|sang|lên|xuống|ra) (vùng )?(vai|lưng|tay|cổ|hàm|bẹn|háng|chân|hông|đùi)', 'timing': 'liên tục|từng (cơn|đợt|lúc)|thỉnh thoảng|lúc nào|khi nào|ban đêm|ban ngày|buổi|về đêm|bao nhiêu lần|mấy lần|bao lâu|kéo dài|thường xuyên|suốt|theo cơn|mỗi (lần|cơn|ngày|đợt)', 'frequency': 'bao nhiêu lần|mấy lần|thường xuyên|tần suất|bao lâu (một|mới)|mỗi (ngày|tuần|tháng)', 'severity': 'mức độ|nặng|nhẹ|dữ dội|chịu (được|đựng|nổi)|thang điểm|bao nhiêu điểm|nhiều (hay|lắm|không)', 'quality': 'như thế nào|thế nào|ra sao|kiểu|tính chất|âm ỉ|nhói|quặn|bóp|rát|buốt|đè|thắt|nặng nề|dạng|màu|cụ thể', 'aggravating': 'tăng|nặng (hơn|lên|thêm)|tệ hơn|yếu tố|khởi phát|làm (cho )?(đau|nặng|khó chịu)|đau hơn|dễ bị|nhiều hơn|khi (ấn|sờ|đụng|gắng sức|vận động|làm việc|hít|ho|nằm|cúi)', 'relieving': 'giảm|đỡ|bớt|dễ chịu|thuyên giảm', 'functional_impact': 'ảnh hưởng|sinh hoạt|công việc|khó khăn|đi lại|giấc ngủ|mất ngủ|làm việc|cản trở', 'onset': 'bắt đầu|từ (khi|lúc|bao giờ)|khi nào|bao lâu|đột ngột|từ từ|khởi phát|mới (bị|xuất hiện)|lần đầu', 'duration': 'bao lâu|kéo dài|mấy (ngày|tuần|tháng|năm)|bao nhiêu (ngày|tuần|tháng|năm)', 'progression': 'nặng (hơn|lên|dần)|tăng dần|tiến triển|đỡ hơn|thay đổi|so với|ngày càng|diễn tiến|nhiều hơn|tệ hơn|giảm dần', 'amount': 'bao nhiêu|mấy|lượng'}.items()}


ACT = 'ho|nuốt|tiểu|đái|đi|ăn|uống|nằm|ngồi|đứng|gắng sức|làm|hít|thở|vận động|quan hệ|ngủ|thức|xoay|cúi|tắm|nói|nhai|leo|bước|chạy|mang|gặp|trời|lạnh|nóng|đói|no|ra|dùng|sử dụng|tiếp xúc|mới|còn|nào|bắt đầu'


CTX_LEAD = re.compile('^(?:dạ|vậy|thế|rồi)?[\\s,]*(?P<w>ngoài|bên cạnh|cùng với|kèm theo|khi|lúc|mỗi khi|mỗi lần|những lúc|trong lúc)\\s+(?P<c>[^,?]{2,70}),\\s*(?P<r>.+)$', re.I)


HEAD_OPEN = re.compile('\\b(ngay|cả|cùng|với|trước|sau|hơn|xảy ra|xuất hiện|tăng|giảm|đỡ|bớt|nặng|tệ|lên|này|đó|kể)\\b', re.I)


CTX_TAIL = re.compile('\\s+(?P<w>khi|lúc|mỗi khi|mỗi lần|trong lúc)\\s+(?P<c>(?:(?!\\bkhi\\b|\\blúc\\b)[^,?])+?)\\s*(?P<t>không|chưa)\\s*(?:ạ)?\\s*\\?*$', re.I)


SYM_STATE = re.compile(f'^(?:{PRON}\\s+)?(?:bị\\s+|thấy\\s+|có\\s+|lên\\s+)?(?:các\\s+|những\\s+)?(?:cơn|đau|triệu chứng|tình trạng|như (?:vậy|thế))\\b', re.I)


ACT_HEAD = re.compile(f'^(?:{PRON}\\s+)?(?:{ACT})\\b', re.I)


KEM = re.compile('^(?P<y>[^,?]+?)\\s+(?:hay\\s+)?(?:(?:có\\s+)?(?:(?:hay|thường)\\s+)?(?:bị\\s+)?(?:đi\\s+)?kèm(?:\\s+(?:theo|với))*|có\\s+làm\\s+(?:(?:cho\\s+)?' + PRON + '\\s+)?(?:bị|thấy|cảm thấy|có cảm giác))\\s+(?:(?:với|theo)\\s+)?(?:(?:các|những)\\s+)?(?:(?:triệu chứng|dấu hiệu|biểu hiện|tình trạng|cảm giác|cơn)(?:\\s+khác)?\\s+)?(?:như\\s+)?(?:là\\s+)?(?P<x>.+?)\\s*(?P<t>không|chưa)\\s*(?:ạ)?\\s*\\?*$', re.I)


IDEA = re.compile('^(?P<pre>.*?\\b(?:có|đã|từng|còn|hay|thường)(?:\\s+(?:hay|từng|thường|đang|còn|bao giờ|xuyên|hay bị))*(?:\\s+(?:bị|thấy|cảm thấy|nhận thấy|gặp|mắc|cảm giác|kèm theo|kèm))*)\\s+(?P<body>.+?)\\s*(?P<t>không|chưa)\\s*(?:ạ|à|nhé|vậy)?\\s*\\?*$', re.I)


CONJ_SPLIT = re.compile('\\s*,\\s*(?:và\\s+|hay là\\s+|hay\\s+|hoặc là\\s+|hoặc\\s+)?|\\s+(?:hay là|hay|hoặc là|hoặc|và|cũng như)\\s+', re.I)


IDEA_LEAD = re.compile('^(?:(?:thực sự|vừa mới|vừa|có|bị|thấy|cảm thấy|cảm giác bị|là|các|những|thêm|cả|tình trạng|triệu chứng|dấu hiệu|biểu hiện|như|khác)\\s+)+', re.I)


SENSE = re.compile('\\b(đau|tê|nhức|sưng|yếu|ngứa|rát|nóng|nổi|tức|mỏi|căng|buốt|phù|loét)\\b', re.I)


LOC_TAIL = re.compile('\\s+(?P<m>(?:ở|tại|quanh|bên|trong)\\s+(?:vùng\\s+|phía\\s+|hai\\s+|bên\\s+)?\\S+.*)$', re.I)


BAD_ECHO = re.compile(f'\\b({PRON}|gì|nào|đâu|bao|mấy|thế|sao|vậy|không|chưa|ví dụ|chẳng hạn|như)\\b|[?():;]', re.I)


WORDY = 9


BODY_ONLY = re.compile('^(?:vùng )?(?:mắt|da|tay|chân|ngón|bàn tay|bàn chân|tím|mặt|môi|lưng|cổ|ngực|bụng|đầu|miệng|mũi|tai|họng|khớp|móng|tóc|lưỡi|vai|gối|da dẻ|niêm mạc(?: mắt)?|lòng trắng(?: mắt)?|nước tiểu|phân|kinh nguyệt|đờm)(?: (?:trái|phải|mình|bạn|tay|chân))?$', re.I)


EX_LEAD = re.compile('^(?:các\\s+|những\\s+)?(?:triệu chứng|dấu hiệu|biểu hiện|vấn đề|bất thường)\\b[^,]{0,40}?\\bnhư\\s+(?:là\\s+)?', re.I)


MORE = re.compile('\\b(?:nào|gì)\\s+(?:khác|nữa)\\b', re.I)


SYM_WORD = '(?:triệu chứng|dấu hiệu|biểu hiện|vấn đề|khó chịu|bất thường|cảm giác)'


SUBJ_LEAD = re.compile(f'^(?:(?:dạ|vậy|thế|{PRON}|bị|thấy|cảm thấy|dạo này|gần đây|ban đêm|ban ngày|buổi (?:sáng|trưa|chiều|tối)|về đêm|trời (?:nóng|lạnh)|để|mỗi cơn|mỗi lần|mỗi khi|các cơn|những cơn|cơn(?! đau)|từ lúc|từ khi|lúc|khi|mức|cảm giác|tình trạng|triệu chứng|chỗ|những|các|bắt đầu(?=,?\\s+\\S+\\s+\\S+)|phát hiện|(?:tới|đến) (?:giờ|nay))[\\s,]+)+', re.I)


NEAR_SYM = [(re.compile(a, re.I), re.compile(b, re.I)) for a, b in (('\\b(chóng mặt|xây xẩm|choáng|hoa mắt|tối sầm|lâng lâng|ngất)\\b', '\\b(chóng mặt|xây xẩm|choáng|hoa mắt|tối sầm|lâng lâng)\\b'), ('\\b(thị lực|mờ mắt|mắt mờ|nhìn)\\b', '\\b(thị lực|mờ mắt|mắt mờ|nhìn (?:mờ|đôi|không rõ))\\b'), ('\\b(khó nuốt|nuốt)\\b', '\\b(nuốt|đau họng|loét họng)\\b'), ('\\bđau (?:thắt )?(?:lưng|hông)\\b', '\\bđau (?:thắt )?(?:lưng|hông)\\b'), ('\\b(mệt|yếu|đuối)\\b', '\\b(mệt|yếu|đuối|kiệt sức)\\b'), ('\\b(đau cơ|đau mỏi|nhức mỏi|mỏi người)\\b', '\\b(đau (?:cơ|tay|chân|lưng|vai|cổ|đùi|bắp|khớp|mỏi)|nhức|mỏi)\\b'))]


MEASURE = re.compile('\\b(đường huyết|đường máu|huyết áp|mỡ máu|cholesterol|thiếu máu)\\b', re.I)


SIGN_NOUN = re.compile('^(da|chỗ|nhầy|phân|nước tiểu|kinh|lượng kinh|vảy|vết|đờm|nhiều đờm|khối|cục|hạch|dịch|mủ|máu)\\b', re.I)


MENSES = re.compile('\\b(kinh nguyệt|kỳ kinh|chu kỳ kinh|hành kinh|lượng kinh|có kinh|ra kinh|ngày kinh|máu kinh)\\b', re.I)


MENOPAUSE = re.compile('\\b(mãn kinh|hết kinh|tắt kinh)\\b', re.I)


PLACE = re.compile('^(?:ở |vùng |quanh |hai |bên )*(?:bàn |cẳng |ngón |cánh |khuỷu |cổ |mu )?(?:tay|chân|mắt|mặt|môi|lưng|cổ|ngực|bụng|đầu|miệng|tai|họng|vai|gối|nách|bẹn|háng|hông|đùi|chân tay|tay chân|mí mắt|cổ họng|các vùng khác.*|(?:các )?(?:chỗ|nơi) khác.*)(?: (?:trái|phải))?$', re.I)


SUBJ_YN = re.compile('^(?P<s>(?:(?!\\b(?:hay|hoặc|và)\\b)[^,?]){2,32}?)\\s+(?:có|còn)\\s+(?!bị\\b|thấy\\b)', re.I)


PAIN_HEAD = re.compile('^(?:cơn )?đau\\s+(?:bắt đầu|xuất hiện|kéo dài|nhất|kiểu|liên tục|từng cơn|thế nào|như thế nào|tăng|giảm|đỡ|dữ|nhiều|ở (?:đâu|vùng nào|chỗ nào|vị trí nào)|lan|đột ngột)', re.I)


PAIN_ANY = re.compile('\\b(đau|nhức|buốt|rát|tức|quặn|mỏi|nhói|xót)\\b', re.I)


STOOL = re.compile('\\b(đi ngoài|đi cầu|đại tiện|phân|đi tiêu|đi đồng)\\b', re.I)


URINE = re.compile('\\b(đi tiểu|tiểu|đái|nước tiểu)\\b', re.I)


WH_CUT = re.compile(':|\\(|,?\\s+hay\\s+', re.I)


WH_GEN = {'đau', 'nhức', 'khó', 'nổi', 'bị', 'ra', 'nhiều', 'ít', 'thay', 'đổi', 'cảm', 'giác', 'hơn', 'trước', 'người', 'cơn', 'vùng', 'tăng', 'giảm', 'mất', 'hai', 'bên', 'đi'}


WH_SOLO = {'đờm', 'nôn', 'sốt', 'ho', 'ngứa', 'phù', 'sưng', 'tê', 'hạch', 'vảy', 'mủ', 'máu', 'ngất', 'ngáy', 'vàng'}


WH_IN = {'thấy', 'bắt', 'xuất', 'hiện', 'kiểu', 'nào', 'lúc', 'khi', 'thường', 'xảy', 'mỗi', 'dạo', 'làm'}


MORE_OF = re.compile('(\\b(?:thay đổi|khó khăn|bất thường|vấn đề)\\s+(?:gì|nào))\\s+khác(?=\\s+(?:về|trong|ở|với)\\b)', re.I)


MORE_AT = re.compile('(?<!bất kỳ )(\\b(?:vùng|nơi)\\s+(?:nào|gì))\\s+khác\\b', re.I)


MORE_AFTER = re.compile(f'^(?P<h>.+?)\\s+(?:hay|hoặc)\\s+(?:có\\s+|gặp\\s+|thấy\\s+)?(?P<r>(?:các\\s+|những\\s+)?{SYM_WORD}\\s+(?:gì\\s+|nào\\s+)?khác\\b(?![^?]*\\bnhư\\b)[^?]*?)\\s*(?:không|chưa)\\s*(?:ạ)?\\s*\\?*$', re.I)


def one_aspect(q: str) -> str:
    q = MORE_OF.sub('\\1', q)
    return MORE_AT.sub('\\1', q) if re.search('\\b(còn|ngoài)\\b', q, re.I) else q


EXAMPLES = re.compile('\\b(?:nào|gì)\\s+khác\\b[^?]*?\\b(?:như là|như|ví dụ|chẳng hạn)\\b(?P<x>[^?]*)', re.I)


NORMAL_Q = re.compile('\\b(?:có|còn|vẫn)\\s+(?:còn\\s+|vẫn\\s+|được\\s+|hoàn toàn\\s+|thường\\s+)?(?:bình thường|đều đặn|đều|ổn định|ổn)\\s*(?:không|chứ)\\b', re.I)


T_NORMAL = 'Dạ, không có gì bất thường.'


def more_after_normal(q: str) -> bool:
    m = NORMAL_Q.search(q)
    return bool(m and re.search('\\b(và|còn|hay)\\b', q[m.end():], re.I))


CIRC = re.compile('\\s+(?:khi|lúc|sau khi|trước khi|trong khi|mỗi khi)\\s+', re.I)


CIRC_HEAD = re.compile('^(?:khi|lúc|sau khi|trước khi|trong khi|làm|đi|leo|chạy|nằm|ngồi|đứng|gắng sức|vận động|nghỉ|hít|thực hiện|cúi|mang|bê|xoay)\\b', re.I)


ILL_NOT = re.compile('\\byếu tố\\b|\\b(?:khi|lúc|sau khi|mỗi khi)\\s+(?!nào\\b)|\\bđột ngột\\b.*\\btừ từ\\b|\\btừ từ\\b.*\\bđột ngột\\b|\\btrong ngày\\b|\\bthời điểm\\b|\\bbuổi (?:sáng|trưa|chiều|tối)\\b|\\bban đêm\\b', re.I)


def bad_echo(x: str) -> bool:
    return bool(BAD_ECHO.search(re.sub('\\b(rùng|giật|vặn|trở) mình\\b', '\\1', x, flags=re.I)))


def hist_text(it: dict) -> str:
    return it.get('name', '') + ' ' + ' '.join((s.get('say') or '' for s in it.get('slots') or []))


class Life:

    def __init__(self, prof: dict, known_abn: list, led: Ledger2):
        P = [it for it in prof['items'] if it.get('present')]
        self.items, self.led, self.all = (P, led, prof['items'])
        self.text = ' ; '.join([hist_text(it) for it in P + list(known_abn)] + [str(prof.get('opening') or '')])
        self.known = list(known_abn)
        self.hist = [it for it in P if it.get('domain') == 'history' and (not NOT_DISEASE_NAME.search(it.get('name', '')))] + [it for it in known_abn if KNOWN_DISEASE.search(hist_text(it))]
        self.surg = [it for it in P if it.get('domain') == 'history' and NOT_DISEASE_NAME.search(it.get('name', ''))]
        self.past = [it for it in self.surg if not re.search('\\b(sinh|đẻ|tiêm|ngừa|chích|khám sức kho[ẻe])\\b', it.get('name', ''), re.I)]
        pe = prof.get('persona') or {}
        self.occ, self.age, self.sex = (pe.get('occupation_say'), pe.get('age'), {'male': 'nam', 'female': 'nữ'}.get(pe.get('sex')))
        self.social = [it for it in P if it.get('domain') == 'social']
        op = (prof.get('opening') or {}).get('item')
        self.impact = next(((it['item_id'], s['say']) for it in P if it['item_id'] == op for s in it.get('slots') or [] if s['slot'] == 'functional_impact' and s.get('say')), None)

    def hist_say(self, it: dict, timed: bool=False) -> str:
        sy = Ledger2._says(it)
        head = sy.get('presence') or f"Tôi {('từng' if NOT_DISEASE_NAME.match(it['name']) else 'bị')} {_low(PAREN_STATE.sub('', it['name']).strip())}"
        return ', '.join([head] + [_low(sy[k]) for k in ('onset', 'duration', 'progression') if k in sy and (STOP.search(sy[k]) or (timed and k != 'progression'))][:1])

    def med_hints(self) -> list:
        ht = set(C1.toks_acc(' '.join((hist_text(it) for it in self.hist))))
        out = []
        for it in self.led.med:
            m = re.search('\\b(tiểu đường|đái tháo đường|huyết áp|mỡ máu|tim|gan|thận|tuyến giáp|suyễn|hen|gút|gout|động kinh|lao|loãng xương|dạ dày|bao tử)\\b', hist_text(it), re.I)
            if m and (not set(m.group(1).lower().split()) & ht):
                out.append(it)
        return out


def life(L: Life, main: str) -> dict | None:
    ql = ' '.join(main.split())
    if not C1.is_question(ql) and (not SEX_Q.search(ql)):
        return None
    V = lambda basis, says, topic, tail=None, **k: {'basis': basis, 'polarity': 'value', 'says': says, 'tail': tail, 'lead': None, 'world_rule': 'ledger' if tail else None, 'cert': 'life', 'topic': topic, 'defer': False, **k}
    if CONTACT.search(ql):
        return None
    if AGE_Q.search(ql) and L.age:
        return V([['persona', 'age']], [f'Tôi {L.age} tuổi' + (f', là {L.sex}' if L.sex and re.search('\\b(nam|nữ|giới tính)\\b', ql, re.I) else '')], 'age')
    if SEX_Q.search(ql) and L.sex:
        return V([['persona', 'sex']], [f'Tôi là {L.sex}'], 'age')
    if not ACT_NOW.search(ql) and (OCC_Q.search(ql) or (OCC_EXPO.search(ql) and (not OCC_SYM.search(ql)))):
        if not L.occ:
            return None
        expo = [it for it in L.social if OCC_EXPO.search(ql) and re.search('\\b(làm(?! thịt)|việc|nghề|công trình|xưởng|đồng|ruộng|chợ|bụi|hoá chất|hóa chất|đứng|ngồi|vác|khuân)\\b', hist_text(it), re.I)]
        says = [L.occ.strip().rstrip('.')] + [s for it in expo for s in [Ledger2._says(it).get('presence')] if s]
        return V([['persona', 'occupation']] + [[it['item_id'], 'presence'] for it in expo], says, 'occupation')
    if L.impact and IMPACT_Q.search(ql):
        return V([[L.impact[0], 'functional_impact']], [L.impact[1].strip().rstrip('.')], 'impact')
    hits = sorted(((m.start(), k, rx, vb) for k, rx, vb in HAB for m in [rx.search(ql)] if m))
    if hits and HAB_USE.search(ql) and (not HAB_NOT.search(re.sub('^\\s*(ngoài|bên cạnh)[^,]*,', '', ql, flags=re.I))):
        pos, k, rx, vb = hits[0]
        pre = HAY_ADV.sub('\\1', _after_lead(ql, pos)[0])
        if not CONJ.search(pre) and (not MED_USE.search(pre)) and (not C1.toks_acc(pre)[-1:] == ['khói']):
            its = [it for it in L.items if it.get('domain') == 'habit' and rx.search(it.get('name', ''))]
            other = [it for it in L.items if it not in its and rx.search(hist_text(it))]
            rest = [vb2 for _, k2, _, vb2 in hits[1:]]
            neg = any((not it.get('present') and it.get('domain') == 'habit' and rx.search(it.get('name', '')) for it in L.all))
            if not its and other and (not neg):
                say = [(it['item_id'], s['slot'], x) for it in other for s in it.get('slots') or [] for x in s.get('parts') or [s.get('say') or ''] if rx.search(x)][:2]
                return V([[i, sl] for i, sl, _ in say], [x.strip().rstrip('.') for _, _, x in say], 'habit', named_rest=rest) if say else None
            if not its:
                return {'basis': [['ledger', k]], 'polarity': 'no', 'says': [f'Tôi không {vb}'], 'tail': None, 'lead': None, 'world_rule': 'ledger', 'cert': 'life', 'topic': 'habit', 'defer': False, 'named_rest': rest}
            says = []
            for it in its:
                sy = Ledger2._says(it)
                par = [sy['presence']] if 'presence' in sy else [f"Tôi có {_low(PAREN_STATE.sub('', it['name']).strip())}"]
                par += [_low(sy[x]) for x in ('frequency', 'amount') if x in sy]
                par += [_low(sy[x]) for x in ('onset', 'duration', 'progression') if x in sy and (STOP.search(sy[x]) or Q_DUR.search(ql))]
                says.append(', '.join(dict.fromkeys(par)))
            return V([[it['item_id'], 'presence'] for it in its], says, 'habit', named_rest=rest)
    if (HIST_Q.search(ql) or HIST_NAMED.search(ql)) and (not HIST_NOT.search(ql)) and (not re.search(f'\\b({DRUG})', ql, re.I)):
        m = HIST_Q.search(ql) or HIST_NAMED.search(ql)
        pre, _ = _after_lead(ql, m.start())
        if CONJ.search(pre) or MED_USE.search(pre):
            return None
        hint = L.med_hints()
        qt = {t for t in C1.toks_acc(ql) if t not in LEX_STOP and t not in C1.DOM_GENERIC and (len(t) > 1)}
        rel = [it for it in L.known if it not in L.hist and qt & {t for t in C1.toks_acc(hist_text(it)) if t not in C1.DOM_GENERIC}]
        past = L.past if HIST_GENERIC.search(ql) and (not any((a.search(ql) for a, _ in DIS.values()))) else []
        if not L.hist and (not hint) and (not rel) and (not past):
            return {'basis': [['ledger', 'history']], 'polarity': 'no', 'says': [], 'tail': None, 'lead': None, 'world_rule': 'ledger', 'cert': 'life', 'topic': 'history', 'defer': False}
        asked = [x[1:] for x in sorted(((a.search(ql).start(), k, a.search(ql).group(0), b) for k, (a, b) in DIS.items() if a.search(ql)))]
        gen, use = (bool(HIST_GENERIC.search(ql)), L.hist + rel)
        gone = [x for x in asked if not x[2].search(L.text)]
        names = [_low(re.sub('\\b(?:lý |về )', '', n)) for _, n, _ in gone or asked]
        names = ', '.join(names[:-1]) + ' hay ' + names[-1] if 1 < len(names) <= 3 else names[0] if len(names) == 1 else 'mấy bệnh đó'
        absent = asked and (not any((b.search(L.text) for _, _, b in asked)))
        if absent and (not gen):
            return {'basis': [['ledger', 'history']], 'polarity': 'no', 'says': [f'Tôi không bị {names}'], 'tail': None, 'lead': None, 'world_rule': 'ledger', 'cert': 'life', 'topic': 'history', 'defer': False}
        if len(asked) == 1 and (not absent) and (not gen):
            one = [it for it in use if asked[0][2].search(hist_text(it))]
            if one:
                return V([[it['item_id'], 'presence'] for it in one], list(dict.fromkeys((L.hist_say(it, bool(Q_DUR.search(ql))) for it in one))), 'history')
        rel = rel + past
        says = list(dict.fromkeys((L.hist_say(it, bool(Q_DUR.search(ql))) for it in L.hist + rel))) + [L.led.med_say(it, False) for it in hint]
        if gone:
            return {**V([[it['item_id'], 'presence'] for it in L.hist + rel + hint], says, 'history', None if hint else 'ngoài ra không bị bệnh nào khác'), 'lead': f'{names} thì tôi không bị'}
        return V([[it['item_id'], 'presence'] for it in L.hist + rel + hint], says, 'history', None if hint else 'ngoài ra không bị bệnh nào khác')
    return None


def refocus(main: str, link, own: set, said: set) -> tuple[str, str | None]:
    q = ' '.join(main.split())
    m = CTX_LEAD.match(q)
    if m and C1.is_question(m['r']) and link(m['r']):
        c = m['c'].lower()
        if m['w'].lower() in ('ngoài', 'bên cạnh', 'cùng với', 'kèm theo') or ((SYM_STATE.match(c) or any((n in c for n in own))) and (not ACT_HEAD.match(c)) and set(link(m['r'])) - set(link(m['c']))):
            return (m['r'][:1].upper() + m['r'][1:], 'lead')
    m = CTX_TAIL.search(q)
    if m:
        c, head = (m['c'].lower(), q[:m.start()])
        if (SYM_STATE.match(c) or any((n in c for n in own))) and (not ACT_HEAD.match(c)) and set(link(head)) - set(link(c)) and (len(head.split()) >= 3) and (not HEAD_OPEN.search(re.sub('\\([^)]*\\)', '', head))):
            return (f"{head} {m['t']}?", 'tail')
    m = KEM.match(q)
    if m and link(m['x']) and (re.search('\\b(này|đó|ấy|trên)\\b', m['y'], re.I) or any((n in m['y'].lower() for n in said))) and set(link(m['x'])) - set(link(m['y'])):
        return (f"Bạn có bị {m['x']} {m['t']}?", 'kem')
    return (q, None)


def first_idea(main: str, link=None, least: int=2) -> dict | None:
    q = re.sub('\\s+hay\\s+(không|chưa)\\b', ' \\1', ' '.join(re.sub('\\s*\\([^)]*\\)', '', main).split()))
    if not C1.TAIL_YN.search(q):
        return None
    m = IDEA.match(q)
    if not m:
        return None
    parts = [p.strip(' ,.') for p in CONJ_SPLIT.split(m['body']) if p and p.strip(' ,.')]
    if len(parts) < least or len(parts) > 6:
        return None
    if not MORE.search(parts[0]):
        parts[0] = EX_LEAD.sub('', parts[0]) or parts[0]
    clean = [GI.sub('', IDEA_LEAD.sub('', p)).strip() or p for p in parts]
    a, rest = (clean[0], clean[1:])
    ca = set(link(a)) if link else None
    if link and (not ca or not any((set(link(r)) - ca for r in rest))):
        return None
    loc = LOC_TAIL.search(rest[-1]) if rest else None
    a_full = a
    if loc and (not re.search('\\b(khi|lúc|chân|tay|mặt|bụng|ngực|đầu|lưng|cổ|họng|mắt|tai|mũi|vai|gối|khớp|lưỡi)\\b', a, re.I)) and SENSE.search(a) and SENSE.search(rest[-1]) and (not LOC_TAIL.search(a)):
        a_full = f"{a} {loc['m']}"
    if bad_echo(a) or BODY_ONLY.match(a) or len(a.split()) > WORDY or re.search('\\b(trước|sau|trong|khi|lúc|ở|với|về|lên|xuống)$|^(đều|bình thường|ổn|tốt|khỏe|khoẻ|được|rõ)\\b', a, re.I):
        return None
    vb = 'thấy' if re.search('\\b(bị|thấy)\\b', a_full, re.I) else 'bị' if re.search('\\bbị\\b', m['pre'] + ' ' + parts[0], re.I) else 'thấy' if re.search('\\bthấy\\b', m['pre'] + ' ' + parts[0], re.I) else 'có'
    return {'q': f"{m['pre']} {a_full} {m['t']}?", 'a': a_full, 'verb': vb, 'rest': rest}


FALSE_ONE = [re.compile(x, re.I) for x in ('\\b(ban) (?=đêm|ngày|đầu|sáng|trưa|chiều|tối)', '(?<!lú )(?<!lơ )\\b(lẫn) (?=máu|mủ|cục|chất|nhầy|nhày|đờm|đàm|cặn|mỡ|bọt|thức|trong|các|nhiều|lỏng|nước|dịch|sỏi|sợi|hạt|vào|với)', '\\b(?:tiền|bại) (liệt)\\b', '\\b(vảy) (?=nến)', '\\b(?:đồ|chất|cay|nhiều|dầu|ăn) (béo)\\b', '\\b(?:trời|nước|đồ|cay|ăn|uống|món|canh|khoai|chườm|tiết|tắm|phòng) (nóng)\\b', '\\b(?:gặp|trời|gió|nước|chườm|tiết|mùa|đồ|máy|ăn|uống|khí|cảm|phòng|nơi) (lạnh)\\b', '\\b(bẩn)\\b', '\\b(váng) (?=mỡ|dầu|sữa|và)', '\\bnổi (váng)\\b', '\\b(đếm)\\b', '\\b(lật)\\b', '\\b(thấp)\\b', '^(?!.*\\b(?:tiểu|đái)\\b).*?\\b(trà)\\b', '\\b(?:ăn|đồ|tiết|giữ chân|lau) (khô)\\b', '\\b(khô) (?=hanh)', '\\b(?:hạ|vùng|dịch) (sốt)\\b', '\\b(?:nhiều|tiếp xúc|tiếp xúc với) người (?:bị |đang )?(sốt)\\b', '\\b(sốt) rét\\b(?! run)', '\\bsốt (rét)\\b(?! run)', '\\bchống (nôn)\\b', '\\b(?:trị|thuốc) (mụn)\\b', '\\bthuốc (tê)\\b', '\\bthuốc (ho)\\b', '\\b(loét) (?=dạ dày|đại tràng|tá tràng|bao tử)', '\\bviêm (loét)\\b', '\\b(?:bầm|rạn|mảng|chấm|nốt|khoai) (tím)\\b', '\\brạn da (?:có )?màu (tím)\\b', '\\b(tím) (?=đỏ)', '\\bgật (gù)\\b', '\\b(thèm) (?=nhai|vị|nước|thứ|ăn|đồ|đá|muối|các|một|món|ngọt|rất|chua)', '(?<!như )\\b(?:bị|từng|vết) (bỏng)\\b')]


@functools.lru_cache(maxsize=20000)
def false_ones(t: str) -> list:
    return [m.span(1) for rx in FALSE_ONE for m in rx.finditer(t or '')]


LAY_LINKS = [('S0148', 'Nôn ra máu', 'nôn{G18}máu|máu{G12}chất nôn'), ('S0059', 'Ho ra máu', '\\bho{G10}ra máu|(?:đờm|đàm){G14}máu|máu{G10}(?:đờm|đàm)'), ('S0085', 'Khạc đờm bọt hồng', 'bọt{G8}hồng'), ('S0301', 'Tinh dịch lẫn máu', 'tinh dịch{G14}máu|máu{G12}tinh dịch|xuất tinh{G8}máu'), ('S0023', 'Chảy máu chân răng', '(?:nướu|lợi|chân răng){G10}(?:chảy|ra) máu|chảy máu{G10}(?:nướu|lợi|chân răng|răng)'), ('S0169', 'Ra máu âm đạo bất thường', '(?:ra|chảy) (?:máu|huyết){G16}(?:âm đạo|quan hệ|giữa (?:kỳ|hai)|ngoài kỳ|mãn kinh)|máu{G14}âm đạo|mãn kinh{G8}ra máu'), ('S0162', 'Phân có máu', 'máu(?: (?!hay |hoặc |và )[\\w/]+){0,5}? (?:hậu môn|đi cầu|đi tiêu|đi ngoài|đại tiện|trong phân|lau)|phân(?: (?!hay |hoặc |và )[\\w/]+){0,5}? máu|đi (?:cầu|tiêu|ngoài) (?:có |ra |thấy )*máu'), ('S0214', 'Tiểu máu', '(?:tiểu|đái){G12}máu|nước tiểu{G14}\\bđỏ'), ('S0011', 'Bầm máu', 'vết bầm(?: tím)?|bầm tím'), ('S0296', 'Nốt ruồi thay đổi', 'nốt ruồi'), ('S0275', 'Đi tiêu phân nhầy', 'phân{G18}nhầy|nhầy{G10}phân'), ('S0019', 'Chảy dịch hậu môn', '(?:dịch|mủ){G22}hậu môn|hậu môn{G24}(?:dịch|mủ)'), ('S0237', 'Xuất tiết niệu đạo', '(?:dịch|mủ){G24}(?:dương vật|niệu đạo|lỗ tiểu|đường tiểu|ống tiểu|lỗ nước tiểu|lỗ sáo)'), ('S0285', 'Chảy dịch tai', '(?:dịch|mủ){G14}\\btai\\b|\\btai{G12}chảy (?:dịch|mủ|nước)|chảy nước tai'), ('S0295', 'Chảy dịch núm vú', '(?:dịch|sữa){G16}(?:núm vú|đầu vú|ở vú)|(?:núm vú|đầu vú){G10}(?:dịch|sữa)'), ('S0300', 'Rốn chảy dịch', 'rốn{G8}(?:chảy|rỉ)'), ('S0020', 'Chảy dịch âm đạo', '(?:dịch|khí hư|huyết trắng){G16}(?:âm đạo|vùng kín)|khí hư|huyết trắng'), ('S0289', 'Ghèn mắt nhiều', '\\b(?:ghèn|gỉ mắt|dử mắt|rỉ mắt)\\b'), ('S0104', 'Loét miệng', 'loét{G16}(?:trong miệng|ở miệng|miệng|môi|lưỡi|lợi|nướu)|(?:miệng|môi|lưỡi){G16}loét|nhiệt miệng|lở miệng'), ('S0103', 'Loét họng', 'loét{G14}họng|họng{G12}loét'), ('S0102', 'Loét dương vật', 'loét{G14}(?:dương vật|quy đầu)|dương vật{G12}loét'), ('S0105', 'Loét âm hộ', 'loét{G14}(?:âm hộ|âm đạo)'), ('S0100', 'Loét bàn chân', 'loét{G14}(?:bàn chân|gót chân|ngón chân|ở chân)|(?:bàn chân|gót chân){G12}loét'), ('S0130', 'Mụn nước', '(?:nổi )?(?:mụn|bọng|bóng) nước|phồng rộp'), ('S0305', 'Mụn cóc', 'mụn (?:cóc|thịt|sùi|sần)|sùi mào gà|hạt cơm'), ('S0287', 'Nổi nhọt da', '(?:nổi )?(?:mụn )?nhọt|cục mủ'), ('S0182', 'Sưng khớp', 'khớp{W28}sưng|{SW}{G22}khớp|ngón (?:tay|chân){G16}sưng|sưng{G8}ngón (?:tay|chân)'), ('S0290', 'Sưng mi mắt', '\\b(?:mi|mí)\\b(?: mắt)?{G10}(?:sưng|húp)|(?:sưng|húp){G8}\\b(?:mi|mí)\\b(?: mắt)?|sưng{F} mắt(?! cá)|mắt(?! cá){F} sưng'), ('S0185', 'Sưng môi', '\\bmôi{F}(?: hay lưỡi| hoặc lưỡi| hoặc mặt| hay mặt)?{F} sưng|sưng{F} môi'), ('S0184', 'Sưng miệng', '(?:lưỡi|nướu|lợi){G18}sưng|sưng{G8}(?:lưỡi|nướu|lợi|miệng)'), ('S0183', 'Sưng mang tai', '{SW}(?! (?:các )?hạch){G20}(?:\\bmá\\b|dưới hàm|mang tai|trước tai|gần tai|dưới tai|quai hàm)|(?:\\bmá\\b|\\bhàm|mang tai){G12}sưng'), ('S0186', 'Sưng tinh hoàn', '(?:bìu|tinh hoàn|hòn dái){G26}sưng|{SW}{G16}(?:bìu|tinh hoàn|hòn dái)'), ('S0165', 'Phù mặt', '\\bmặt{G12}(?:sưng|phù)|(?:{SW}|phù)(?! (?:các )?hạch){G14}\\bmặt\\b(?! trong| trước| sau| ngoài| dưới)'), ('S0164', 'Phù', 'chân(?: cùng bên(?: với \\w+)?)?{G14}(?:sưng|phù)|(?:{SW}|phù){G18}(?:(?<!cổ )(?<!ngón )chân|khắp người)'), ('S0155', 'Nổi hạch', '(?:nổi|sưng|sờ thấy|thấy|cục|có)(?: các| cục| cái| hay cục)* hạch|(?<!với )hạch{G26}(?:sưng|nổi|\\bto\\b)'), ('S0092', 'Khối ở vú', '(?:cục|khối|\\bu\\b|bướu){G14}\\bvú\\b|\\bvú\\b{G12}(?:cục|khối)'), ('S0087', 'Khối ở bẹn', '(?:cục|khối|phồng|lồi){G18}bẹn|bẹn{G12}(?:phồng|cục|khối|lồi)'), ('S0086', 'Khối ở bìu', '(?:cục|khối){G16}(?:bìu|tinh hoàn|hòn dái)|bìu{G8}to (?:lên|ra)'), ('S0090', 'Khối ở hậu môn', '(?:cục|khối|búi|sa thịt){G28}hậu môn|hậu môn{G16}(?:cục|khối|búi|lòi)'), ('S0093', 'Khối ở âm đạo', '(?:cục|khối|tụt xuống|sa){G26}(?:âm đạo|vùng kín)'), ('S0091', 'Khối ở rốn', '(?:cục|khối|phồng){G14}rốn|rốn{G8}(?:phồng|lồi)'), ('S0089', 'Khối ở cổ', '(?:cục|khối|bướu){G16}\\bcổ\\b(?! chân| tay| tử cung| họng)|sưng{G10}(?:vùng cổ|ở cổ)|\\bcổ\\b(?! chân| tay| tử cung| họng){G12}(?:phình|to ra|nổi cục)|bướu cổ'), ('S0088', 'Khối ở bụng', '(?:cục|khối){G22}bụng|bụng{G16}(?<!như )(?<!như có )(?:cục|khối)'), ('S0081', 'Khô miệng', '(?:miệng|mồm){F} khô|khô{F} (?:miệng|mồm|lưỡi)|lưỡi{F} khô'), ('S0082', 'Khô mắt', '\\bmắt(?! cá){F} khô|khô{F} mắt(?! cá)'), ('S0083', 'Khô nứt môi', '\\bmôi{F} (?:khô|nứt)|(?:khô|nứt){F}(?: nẻ| nứt)? môi'), ('S0084', 'Khô âm đạo', '(?:âm đạo|vùng kín){F} khô|khô{F} (?:âm đạo|vùng kín)'), ('S0139', 'Ngứa mắt', '\\bmắt(?! cá){F} ngứa|ngứa{F} mắt(?! cá)'), ('S0140', 'Ngứa vùng hậu môn sinh dục', '(?:hậu môn|vùng kín|âm hộ|âm đạo){G10}ngứa|ngứa{G14}(?:hậu môn|vùng kín|âm hộ|âm đạo)'), ('S0209', 'Tiểu buốt', '(?:đi tiểu|đi đái|tiểu|đái){G16}(?:buốt|\\brát)|(?:buốt|\\brát|đau){G10}(?:khi|lúc) (?:đi )?(?:tiểu|đái)|tiểu{F} (?:gắt|xót)'), ('S0211', 'Tiểu dầm', '(?:tiểu|đái) (?:dầm|ra giường)'), ('S0216', 'Tiểu đêm', '\\bđêm{G26}(?:tiểu|đái)|(?:dậy|thức){G16}(?:đi )?(?:tiểu|đái)|(?:tiểu|đái){G8}(?:ban |về )?đêm'), ('S0212', 'Tiểu gấp', '(?:tiểu|đái) gấp|buồn (?:tiểu|đái){G16}(?:khó nhịn|đi ngay)|không nhịn được{F} (?:tiểu|đái)'), ('S0179', 'Són tiểu', '\\bsón{F}(?: nước)? tiểu|không (?:kiểm soát|kìm|nhịn|giữ|cầm){G16}(?:tiểu|đái)|mất kiểm soát{G6}(?:tiểu|đái)|tiểu không tự chủ'), ('S0178', 'Són phân', 'không (?:kiểm soát|kìm|nhịn|giữ|cầm){G18}(?:đi cầu|đi tiêu|đại tiện|phân)|\\bsón{F} phân'), ('S0008', 'Bí tiểu', '(?:buồn|muốn|mót|mắc) (?:đi )?(?:tiểu|đái){G10}không(?: (?!nhịn|kìm|giữ|cầm)\\w+){0,2} (?:ra|được)|bí (?:tiểu|đái)|không (?:đi )?tiểu được(?! giọt)'), ('S0228', 'Vô niệu', 'không đi (?:tiểu|đái) (?:được giọt|cả ngày|giọt)|cả ngày{G14}không{G10}(?:tiểu|đái)'), ('S0200', 'Thiểu niệu', 'nước tiểu{G14}\\bít|(?:tiểu|đái) (?:rất |hơi )?ít'), ('S0210', 'Tiểu bọt', '(?:tiểu|đái){G16}bọt|bọt{G12}nước tiểu'), ('S0217', 'Tiểu đục', '(?:tiểu|đái){G10}đục'), ('S0213', 'Tiểu khó', 'dòng{G10}tiểu{G16}(?:yếu|ngắt)|rặn{G12}(?:tiểu|đái)|(?:tiểu|đái) khó'), ('S0040', 'Cảm giác tiểu không hết', '(?:tiểu|đái) (?:xong|rồi){G26}(?:muốn|chưa|mắc|còn)|(?:tiểu|đái){F} không hết'), ('S0042', 'Cảm giác đi cầu không hết', 'đi (?:cầu|tiêu|ngoài)?{G14}(?:chưa|không) hết|buồn đi (?:cầu|tiêu|ngoài){G22}không ra|đi xong{G12}muốn đi|mót rặn'), ('S0215', 'Tiểu nhiều', '(?:đi )?(?:tiểu|đái) (?:rất |quá )?nhiều(?! bọt)|nước tiểu{G16}nhiều hơn'), ('S0163', 'Phân mỡ', 'phân{G12}(?:\\bmỡ|váng)'), ('S0161', 'Phân bạc màu', 'phân{G10}(?:bạc|nhạt|trắng)'), ('S0274', 'Đi ngoài phân đen', 'phân{G10}đen'), ('S0014', 'Bụng to', 'bụng(?: dưới)?{F} to(?: |$)(?:ra|lên|dần|hơn)?'), ('S0127', 'Mệt khi gắng sức', 'mệt{G18}(?:gắng sức|leo cầu thang|làm nặng)|gắng sức{G14}mệt'), ('S0144', 'No sớm', '(?:mau|nhanh|chóng) no\\b|(?:vài miếng|ăn ít){G10}\\bno\\b'), ('S0071', 'Khó nhai', 'mỏi hàm|nhai{G16}(?:mỏi|đau)|khó nhai'), ('S0145', 'Nuốt sặc', '\\bsặc\\b(?: (?:khi|lúc) (?:ăn|uống|nuốt))?'), ('S0146', 'Nuốt đau', 'nuốt{F} (?:đau|nước bọt đau)|đau (?:khi|lúc) nuốt'), ('S0286', 'Cảm giác vướng ở cổ họng', '(?:vướng|chặn){G16}họng'), ('S0306', 'Tiếng thở bất thường', 'khò khè|tiếng (?:thở )?rít(?! trong tai| ở tai)|thở (?:rít|ồn)'), ('S0046', 'Cứng gáy', '(?:cứng|khó cúi){G10}(?:gáy|\\bcổ\\b(?! chân| tay)|cằm)|\\bcổ\\b(?! chân| tay| tử cung){F} cứng'), ('S0047', 'Cứng hàm', '(?:cứng|khó há){G6}(?:hàm|miệng)|há miệng{F} khó'), ('S0048', 'Cứng khớp', 'khớp{G16}cứng|cứng{G8}khớp'), ('S0240', 'Yếu mặt', '(?:méo|xệ|lệch|yếu){G14}(?:mặt|miệng)|(?:mặt|miệng){G16}(?:méo|xệ|lệch)'), ('S0239', 'Yếu chi', '(?:\\btay|chân){F} yếu(?! (?:hay |hoặc )?liệt)|yếu(?! (?:hay |hoặc )?liệt){G14}(?:\\btay|chân)'), ('S0053', 'Giật cơ', '(?:cơ|bắp thịt|mí mắt){F} giật'), ('S0291', 'Cử động bất thường không tự chủ', 'cử động{G26}(?:không tự chủ|không kiểm soát|không kìm)|múa may'), ('S0294', 'Đau rát vùng kín', '(?:đau|\\brát){G14}(?:bộ phận sinh dục|vùng kín|âm hộ)|(?:vùng kín|âm hộ){G8}(?:đau|\\brát)'), ('S0248', 'Đau bìu', 'đau(?! (?:ở |vùng |chỗ )*giữa){G12}(?:bìu|tinh hoàn|hòn dái)|(?:bìu|tinh hoàn){F} đau'), ('S0256', 'Đau hậu môn', 'đau{G12}hậu môn|hậu môn{F} đau|đau (?:khi|lúc) đi (?:cầu|tiêu|ngoài)'), ('S0261', 'Đau miệng', '(?:lưỡi|miệng){G10}(?:\\brát|đau)|(?:\\brát|đau){G10}(?:miệng|lưỡi)'), ('S0174', 'Rát mắt', '\\bmắt(?! cá){G16}(?:\\brát|cộm)|(?:\\brát|cộm){F} mắt(?! cá)'), ('S0262', 'Đau mắt', 'đau{G16}(?:\\bmắt(?! cá)|hốc mắt(?! cá)|hố mắt)|\\bmắt(?! cá){F} đau'), ('S0279', 'Đỏ mắt', '\\bmắt(?! cá){F} đỏ|đỏ{F} mắt(?! cá)'), ('S0125', 'Mắt lồi', '\\bmắt(?! cá){G10}lồi|lồi{F} mắt(?! cá)'), ('S0195', 'Sụp mi', '\\b(?:mi|mí)\\b(?: mắt)?{G14}sụp|sụp{F} (?:mi|mí)\\b'), ('S0143', 'Nhìn đôi', '(?:một vật|vật){G18}(?:hai|2)\\b|nhìn (?:đôi|một thành hai)|song thị'), ('S0203', 'Thấy giảm vùng nhìn', 'vùng nhìn|nhìn{G10}hẹp'), ('S0142', 'Nhìn lóa', '\\blóa\\b'), ('S0172', 'Ruồi bay', 'đốm đen|ruồi bay'), ('S0166', 'Quáng gà', 'đêm{G12}nhìn (?:kém|không rõ)|quáng gà'), ('S0226', 'Vàng da', '\\bda\\b{G12}vàng(?! đỏ| nhờn)|vàng{F} da'), ('S0050', 'Da sạm màu', '\\bda{G14}(?:sạm|xạm)'), ('S0175', 'Rậm lông', 'mọc{G10}lông|lông{F} rậm|rậm lông'), ('S0111', 'Móng lõm', 'móng{G24}(?:lõm|rỗ)'), ('S0112', 'Móng sọc', 'móng{G24}sọc'), ('S0297', 'Thay đổi móng', 'móng(?: tay| chân)?{G18}(?:đổi|bong|đen|giòn|dày)|đổi màu móng'), ('S0293', 'Đầu ngón đổi màu khi lạnh', '(?:ngón|bàn tay|da){W22}(?:đổi màu|chuyển|trắng){W26}lạnh|lạnh{W16}đổi màu'), ('S0151', 'Nặng chân', 'chân{G12}nặng|nặng{F} chân'), ('S0292', 'Giãn tĩnh mạch chân', 'giãn tĩnh mạch(?! thừng| thực)|(?:tĩnh mạch|mạch máu|gân xanh){G18}chân|chân{G18}(?:tĩnh mạch|mạch máu|gân xanh)'), ('S0218', 'Trễ kinh', '(?:trễ|chậm|mất|tắt) kinh'), ('S0250', 'Đau bụng kinh', 'đau{G14}(?:kỳ kinh|hành kinh|có kinh)|đau bụng kinh'), ('S0094', 'Kinh nguyệt không đều', 'kinh(?: nguyệt)?{G14}(?:không đều|thất thường|rối loạn)'), ('S0095', 'Kinh nguyệt nhiều', 'kinh(?: nguyệt)?{G14}nhiều|rong kinh'), ('S0176', 'Rối loạn cương dương', '(?:khó|không|yếu){G6}cương'), ('S0207', 'Thụt núm vú', 'núm vú{G12}(?:thụt|tụt)|tụt núm vú'), ('S0288', 'Đau mỏi toàn thân', '(?:đau|nhức|mỏi){G10}(?:mình mẩy|khắp người|toàn thân)'), ('S0244', 'Ít ra mồ hôi', '(?:ít|không){F} ra mồ hôi'), ('S0190', 'Sợ nóng', 'không chịu{G6}nóng|sợ nóng'), ('S0027', 'Chảy nước mắt', 'chảy nước mắt|\\bmắt{F} chảy nước'), ('S0002', 'Bong da', '\\bda{F}(?: tự)? bong|bong{F} da|tróc da'), ('S0006', 'Bàn chân rủ', 'mũi chân|bàn chân{G10}rủ'), ('S0024', 'Chảy mũi', 'dịch{G20}mũi|mũi{G12}chảy (?:dịch|nước)|dịch xuống họng'), ('S0035', 'Cương dương kéo dài', '\\bcương{G24}(?:giờ|không xuống)'), ('S0064', 'Hồi hộp', 'tim{F} đập|đánh trống ngực'), ('S0072', 'Khó nuốt', 'thức ăn{G12}(?:mắc|khó trôi|nghẹn)|không nuốt nổi|nuốt (?:có |bị |thấy )*(?:khó|nghẹn|vướng)'), ('S0117', 'Mất cảm giác(?! đói| ngon| thèm| vị| muốn)', '(?:kém|mất|giảm) cảm giác(?! đói| ngon| thèm| vị| muốn)'), ('S0119', 'Mất mùi', '(?:ngửi|mùi){G10}(?:kém|mất)|(?:kém|mất|giảm){G16}ngửi'), ('S0126', 'Mắt trũng', '\\bmắt(?! cá){F} trũng'), ('S0129', 'Mờ mắt', 'nhìn{F}(?: bị)? mờ|\\bmắt(?! cá){F} mờ|mờ{F} mắt(?! cá)|màng mờ'), ('S0132', 'Nghẹt mũi', '\\bmũi{F} (?:nghẹt|tắc)|(?:nghẹt|tắc){F} mũi'), ('S0149', 'Nước tiểu sẫm màu', 'nước tiểu{F} (?:sẫm|sậm|đậm)'), ('S0158', 'Nứt kẽ chân', 'kẽ (?:ngón )?chân'), ('S0259', 'Đau khớp', 'đau{G10}khớp|khớp{F} đau'), ('S0251', 'Đau chân', '(?:\\bchân|bắp chân){F}(?: đột ngột)? đau'), ('S0253', 'Đau cổ', 'đau(?! lan){G12}\\bcổ\\b(?! chân| tay| tử cung| họng)'), ('S0263', 'Đau mặt', 'đau{G12}\\bmặt\\b(?! trong| trước| sau| ngoài| dưới)'), ('S0272', 'Đau đầu', 'đau{F} nửa đầu|đau{G10}(?:thái dương|da đầu)|nhức{F} đầu'), ('S0249', 'Đau bụng', 'đau{G10}bụng(?! kinh)|bụng{F} đau'), ('S0302', 'Đo thấy huyết áp cao', 'đo{G12}huyết áp'), ('S0095', 'Kinh nguyệt nhiều', 'ra máu{G16}(?:hơn mọi khi|băng)'), ('S0238', 'Xây xẩm', 'tối sầm|choáng(?! váng){F} khi|xây xẩm'), ('S0014', 'Bụng to', 'bụng{F} (?:căng )?to\\b')]


LAY_FILL = '(?: (?:có|bị|hay(?= (?:bị|có|thấy|cảm))|mình|của (?:mình|bạn|ông|bà|anh|chị|bác)|thấy|cảm thấy|bạn|cứ|thường|hơi|rất|đang|dạo này|gần đây|lên|nhiều|gì|còn))*'


LAY_BOTH = {'S0306', 'S0259', 'S0216'}


CONJ_IN = re.compile('\\b(?:hay|hoặc|và)\\b', re.I)


LAY_OWN = {'S_CẢM_THẤY_LẠNH@symptom', 'S_LÚ_LẪN@symptom', 'S_NỔI_MỤN@symptom', 'S_RÁT_DA@symptom', 'S_SƯNG@symptom'}


def _lay_rx(x: str):
    x = x.replace('{SW}', '(?<!đau hay )(?<!đau hoặc )(?<!đau, )sưng(?! hay đau| hoặc đau|, đau)')
    x = re.sub('\\{G(\\d+)\\}', '[^,;.?!()]{0,\\1}?', x)
    return re.compile('(?<!\\w)(?:' + re.sub('\\{W(\\d+)\\}', '[^;.?!]{0,\\1}?', x).replace('{F}', LAY_FILL) + ')(?!\\w)', re.I)


LAY_RX = [(sid, name, _lay_rx(x)) for sid, name, x in LAY_LINKS]


@functools.lru_cache(maxsize=20000)
def lay_spans(t: str) -> list:
    out = []
    for sid, _name, rx in LAY_RX:
        for m in rx.finditer(t or ''):
            if not any((m.start() < e and a < m.end() for _, a, e in out)):
                out.append((sid, m.start(), m.end()))
    return sorted(out, key=lambda x: x[1])


def guard_links(ctx, items: list | None=None):
    if getattr(ctx, 'keys', None) is None or getattr(ctx, '_guarded', False):
        return ctx
    g, spans0, link0 = (copy.copy(ctx), ctx.link_spans, ctx.link)
    g.core_of = dict(ctx.core_of)
    for sid, name, _x in LAY_LINKS:
        c = ctx.core_of.get(sid)
        if c in LAY_OWN and c != f"S_{name.upper().replace(' ', '_')}@symptom":
            g.core_of[sid] = f"S_{name.upper().replace(' ', '_')}@symptom"
    has, where = ({it.get('symptom_id') for it in items or [] if it.get('present')}, collections.defaultdict(set))
    for it in items or []:
        if it.get('present') and it.get('domain') == 'symptom' and (it.get('symptom_id') in g.core_of):
            where[g.core_of[it['symptom_id']]] |= sites(Ledger2._txt(it))

    def spans(t):
        bad, out = (false_ones(t), [])
        base = [x for x in spans0(t) if not (x[3] == 1 and x[1] is not None and any((a <= x[1] < b for a, b in bad)))]
        for sid, a, b in lay_spans(t):
            c = g.core_of.get(sid)
            if not c:
                continue
            over = [x for x in base if x[1] is not None and x[1] < b and (a < x[2])]
            if any((x[0] != c and x[1] <= a and (b <= x[2]) and (x[2] - x[1] > b - a) for x in over)):
                continue
            if sid not in has and any((x[0] != c and where.get(x[0], set()) & sites(t[a:b]) for x in over)):
                continue
            if sid in LAY_BOTH and sid not in has and any((x[0] in where for x in over)):
                continue
            both = sid in LAY_BOTH or CONJ_IN.search(t[a:b])
            base = [x for x in base if x not in over or x[0] == c or (both and x[0] not in LAY_OWN)]
            if not any((x[0] == c for x in base)):
                out.append((c, a, b, max(2, len(t[a:b].split()))))
        return sorted(base + out, key=lambda x: (x[1] is None, x[1] or 0))

    def link(t):
        if not false_ones(t) and (not lay_spans(t)):
            return link0(t)
        kept, first = ([x[0] for x in spans(t)], [x[0] for x in spans0(t)])
        gone = set(first) - set(kept)
        return list(dict.fromkeys([c for c in link0(t) if c not in gone] + kept))
    g.link, g.link_spans, g._guarded = (link, spans, True)
    return g


NAME_STOP = set('tôi bác sĩ bs nói bảo là bị có bệnh mắc từng trước đây hồi năm nay lâu rồi được chẩn đoán đang dùng thuốc uống không và ở'.split())


SITE = {k: re.compile(f'(?<!\\w)(?:{v})(?!\\w)', re.I) for k, v in {'eye': 'mắt|mí|hố mắt|hốc mắt', 'ear': 'tai', 'nose': 'mũi', 'throat': 'họng|nuốt', 'mouth': 'miệng|lưỡi|lợi|răng', 'face': 'mặt|má', 'head': 'đầu|trán|thái dương', 'neck': 'cổ|gáy', 'chest': 'ngực|vú', 'belly': 'bụng|thượng vị|hạ sườn|dạ dày|bao tử|rốn', 'back': 'lưng|hông|cột sống', 'groin': 'bẹn|bìu|tinh hoàn|dương vật|âm đạo|vùng kín|háng', 'anus': 'hậu môn|trực tràng', 'urine': 'tiểu|đái', 'stool': 'phân|đại tiện|đi cầu|đi ngoài', 'arm': 'tay|vai|khuỷu', 'leg': 'chân|gối|đùi|cẳng|gót', 'digit': 'ngón', 'joint': 'khớp'}.items()}


SITE_FIX = [(re.compile(a, re.I), b) for a, b in (('\\bcổ tay\\b', 'tay'), ('\\b(cổ chân|mắt cá( chân)?)\\b', 'chân'), ('\\bđầu gối\\b', 'gối'), ('\\bđầu ngón\\b', 'ngón'), ('\\b(bắt đầu|ban đầu|lần đầu|đầu tiên|chóng mặt|rửa mặt|bề mặt|tối mặt|có mặt|mặt (?:trước|sau|trong|ngoài|dưới|bên)|tiểu cầu|tiểu đường|tiền sử|đi tiểu đêm)\\b', ' '))]


LIMB = {'arm', 'leg', 'digit', 'neck', 'back', 'groin'}


LEAD_CTX = re.compile('^(?:khi|lúc|sau khi|trước khi|trong|ngoài|mỗi)\\b[^,?]*,\\s*', re.I)


def sites(t: str) -> set:
    for rx, b in SITE_FIX:
        t = rx.sub(b, t)
    return {k for k, rx in SITE.items() if rx.search(t)}


def off_site(asked: set, item: set) -> bool:
    return bool(asked and item) and (not asked & item) and (not ('joint' in asked and item & LIMB)) and (not ('joint' in item and asked & LIMB))


def is_choice(q: str) -> bool:
    t = re.sub('\\s*\\([^)]*\\)', '', q)
    return t.count('?') <= 1 and (not C1.TAIL_YN.search(t)) and (not re.search('\\bvà\\b', t, re.I))


def whole_choice(raw: str, main: str, rest: list) -> tuple[str, list]:
    if rest and is_choice(raw) and (main in raw):
        return (raw[raw.find(main):], [])
    if len(rest) == 1 and re.match('(?:nếu có,?\\s*)?(?:thì\\s*)?lan\\b', rest[0], re.I) and re.search('\\blan\\b', main, re.I):
        return (main, [])
    return (main, rest)


def is_single(q: str) -> bool:
    t = LEAD_CTX.sub('', re.sub('\\s*\\([^)]*\\)', '', q))
    return is_choice(q) or (t.count('?') <= 1 and (not CONJ_SPLIT.search(re.sub('\\s+hay\\s+(không|chưa)\\b', ' \\1', t))))


VERB_HEAD = re.compile(f'^(?:{ACT}|sờ|nhìn thấy|nhận thấy|phát hiện|cần|phải|chủ ý|cố ý|theo|tiếp xúc|lội|mổ|lan|tăng|giảm|đỡ|bớt|nặng|đau|tiểu|đi|uống|hút|kéo dài|xuất hiện|ảnh hưởng|lẫn|dính)\\b', re.I)


def syn(t: str) -> str:
    return re.sub('\\bói\\b', 'nôn', re.sub('\\bđàm\\b', 'đờm', t, flags=re.I), flags=re.I)


NEAR_PLACE = {'đầu': '(?<!bắt )(?<!lúc )đầu|trán|thái dương|gáy', 'bụng': 'bụng|thượng vị|bao tử|dạ dày|hạ sườn|rốn', 'ngực': 'ngực|tim|xương ức|vú', 'hậu môn': 'hậu môn|trĩ|đi cầu|đi ngoài', 'mặt': 'mặt|má|hàm|trán', 'lưng': 'lưng|hông|thắt|cột sống', 'cổ': 'cổ|gáy|họng|vai'}


CALLED = [(re.compile(a, re.I), n, b) for a, n, b in (('\\bhạch\\b', 'nổi hạch', '\\bhạch\\b'), ('^phân đen\\b', 'đi ngoài phân đen', '\\bphân\\b[^.;]*\\b(đen|sẫm|hắc ín)\\b|\\bmáu\\b'), ('^đau (?:nhất )?ở (?:vùng|chỗ|vị trí|phần) nào (?:của|trên|quanh|ở)\\s+(?P<x>đầu|bụng|ngực|hậu môn|mặt|lưng|cổ)\\b', None, None), ('^(?:lượng )?máu\\b.*\\bphân\\b|^ra máu khi đi cầu', 'đi cầu ra máu', '\\b(máu|trĩ|hậu môn)\\b|phân đen'), ('^máu\\b.*\\b(?:lần đi tiểu|lần tiểu|nước tiểu)\\b', 'tiểu ra máu', '\\bmáu\\b|nước tiểu[^.;]*(đỏ|hồng|sẫm)'), ('^máu ho ra\\b', 'ho ra máu', '\\bmáu\\b'), ('^buốt\\b', 'tiểu buốt', '\\b(buốt|rát|gắt)\\b'), ('^chảy dịch\\b', 'chảy dịch', '\\b(dịch|mủ|nhầy|ghèn|huyết trắng|khí hư|rỉ|chảy)\\b'), ('^(?:sờ vào )?khối\\b', 'nổi khối nào', '\\b(khối|cục|bướu|u|hạch|sưng|nổi|lồi)\\b'))]


def called(head: str, present: list) -> str | None:
    for ask, name, block in CALLED:
        m = ask.search(head)
        if m:
            seen = re.compile(block or f"\\b({NEAR_PLACE[m['x'].lower()]})\\b", re.I)
            return None if any((seen.search(t) for t in present)) else name or f"đau {m['x'].lower()}"
    return None


STATEMENT = re.compile('^(?P<t>(?:gần đây|trước đây|hiện tại|hiện|lúc này)\\s+)?(?P<v>(?:(?:đang|mới|từng|đã|hay|thường|vừa)\\s+)*(?:dùng|uống|tiêm|ngừng|ngưng|bỏ|đổi|tăng|điều trị)\\b.*)$', re.I)


def as_question(q: str) -> str:
    m = STATEMENT.match(q.strip().rstrip('.'))
    if '?' in q or not m or C1.TAIL_YN.search(q) or re.search('\\b(gì|nào|bao (nhiêu|lâu)|mấy|sao|đâu)\\b', q, re.I):
        return q
    body, par = re.match('^(.*?)(\\s*\\([^)]*\\)?)?$', m['v']).groups()
    out = f"{(m['t'] or '').strip()} có {_low(body)} không{par or ''}?".strip()
    return out[0].upper() + out[1:]


VOC = '(?:anh|chị|bác|cô|chú|em|bạn|ông|bà|mình)'


ABBR = [(re.compile(p), v) for p, v in (('\\b(?:ko|kô|k0|hok|hem)\\b', 'không'), (f'\\bk(?=\\s*(?:[?.!]*$|(?:ạ|a|vậy|vay|hả|ha|{VOC}|chi|bac|chu|ban|ong|ba)\\s*[?.!]*$))', 'không'), ('\\b(?:đc|dc)\\b', 'được'), ('\\bj\\b', 'gì'), ('\\bvs\\b', 'với'), ('\\bbn(?=\\s+(?:lâu|lau)\\b)', 'bao'), ('\\bbn(?=\\s+(?:ngày|ngay|lần|lan|tuần|tuan|tháng|thang|năm|nam|tuổi|tuoi|ký|ky|kg|độ|do|lon|điếu|dieu|gói|goi|viên|vien)\\b)', 'bao nhiêu'), ('(?<=\\s)r(?=\\s*[?.!]*$)', 'rồi'))]


TAIL_VOC = re.compile(f'\\b(không|chưa|rồi|gì|nào|sao|đâu|vậy|nhiêu|lâu)((?:\\s+(?:ạ|vậy|thế|hả|nhỉ|nè))*)\\s+{VOC}\\s*[?.!]*\\s*$', re.I)


TAIL_HA = re.compile(f'\\s*,?\\s*\\b(?:hả|hở)\\b(?:\\s+{VOC})?\\s*[?.!]*\\s*$', re.I)


BARE_VOC = re.compile('(?<!\\bcua)(?<!\\bcho)(?<!\\bvoi)(?<!\\bnguoi)(?<!\\bla)(?<!\\bo)\\s+(?:anh|chi|bac|chu|ban|ong|ba)\\s*[?.!]*\\s*$', re.I)


GLOSS = '(?:kiểu|gợi ý|tức(?: là)?|dạng|nghi|hội chứng|hay còn gọi là|còn gọi là|có tiền sử|có triệu chứng|triệu chứng|tình trạng)'


OWN_VOC = re.compile(f'\\b{VOC}\\b', re.I)


LOAN = {'khom', 'axit', 'acid', 'alcohol', 'cocain', 'cocaine', 'heroin', 'insulin', 'aspirin', 'vitamin', 'virus', 'stress', 'shock', 'stent', 'laser', 'canxi', 'calci', 'protein', 'gluten', 'collagen', 'lactose', 'massage', 'yoga', 'caffeine', 'cafein', 'coffee', 'cola', 'steroid', 'corticoid', 'paracetamol', 'ibuprofen', 'omega', 'detox', 'keto', 'covid', 'ketamine', 'cannabis', 'marijuana', 'relax', 'marathon', 'email', 'zalo'}


T_FOREIGN = 'Dạ, từ đó tôi không hiểu, bác sĩ hỏi bằng lời thường giúp tôi.'


def plain(s: str) -> str:
    s = unicodedata.normalize('NFD', s.replace('đ', 'd').replace('Đ', 'D'))
    return unicodedata.normalize('NFC', ''.join((c for c in s if unicodedata.category(c) != 'Mn')))


class Diac:
    WORD = re.compile('[^\\W\\d_]+')

    def __init__(self, tab: dict):
        self.u, self.b, self.n = (tab['u'], tab['b'], max(1, sum(tab['u'].values())))
        self.cand: dict = {}
        for w in self.u:
            self.cand.setdefault(plain(w), []).append(w)

    def known(self, w: str) -> bool:
        return plain(w.lower()) in self.cand

    def restore(self, q: str) -> str:
        W = [m.group(0) for m in self.WORD.finditer(q)]
        st = {'': (0.0, ())}
        for x in W:
            nx: dict = {}
            for a, (s, path) in st.items():
                row, tot = (self.b.get(a) or {}, self.u.get(a, self.n if not a else 0))
                for w in self.cand.get(x.lower()) or [x.lower()]:
                    v = s + math.log(0.001 * (self.u.get(w, 0) + 0.1) / self.n + (row.get(w, 0) / tot if tot else 0.0))
                    if w not in nx or v > nx[w][0]:
                        nx[w] = (v, path + (w,))
            st = dict(sorted(nx.items(), key=lambda z: (-z[1][0], z[0]))[:30])
        best = iter(max(st.items(), key=lambda z: (z[1][0], z[0]))[1][1])
        return self.WORD.sub(lambda m: (lambda w: m.group(0) if m.group(0).isupper() and len(m.group(0)) > 1 else w[0].upper() + w[1:] if m.group(0)[0].isupper() else w)(next(best)), q)


@functools.lru_cache(maxsize=1)
def diac() -> Diac:
    return Diac(json.loads((Path(__file__).resolve().parent / 'data' / 'diac_vi.json').read_text(encoding='utf-8')))


def foreign(q: str, own: str='') -> list:
    return [w for i, w in ((m.start(), m.group(0)) for m in re.finditer('\\b[A-Za-z][A-Za-z-]{3,}\\b', q)) if (w[0].islower() or i == 0) and plain(q) != q and (not diac().known(w)) and (not any((diac().known(x) for x in w.split('-')))) and (w.lower() not in own) and (w.lower() not in LOAN) and (not re.fullmatch(DRUG, w, re.I)) and (not JARGON.search(w))] if re.search('\\b[A-Za-z]{4,}\\b', q) else []


def typed(q: str, own: str='') -> tuple[str, list]:
    did, bare = ([], plain(q) == q or (len(q.split()) >= 5 and plain(OWN_VOC.sub(' ', q)) == OWN_VOC.sub(' ', q)))
    q0 = q
    for rx, v in ABBR:
        q = rx.sub(plain(v) if bare else v, q)
    did += ['abbr'] if q != q0 else []
    if bare:
        m = BARE_VOC.search(q)
        if m and len(q[:m.start()].split()) >= 3:
            q, did = (q[:m.start()] + '?', did + ['address'])
        W = Diac.WORD.findall(q)
        if len(W) >= 2 and sum((diac().known(w) for w in W)) >= 0.7 * len(W):
            q1 = diac().restore(q)
            if q1 != q:
                q, did = (q1, did + ['diacritics'])
    m = TAIL_VOC.search(q)
    if m:
        q, did = (q[:m.end(1)] + '?', did + ['address'])
    m = TAIL_HA.search(q)
    if m and len(q[:m.start()].split()) >= 2:
        h = q[:m.start()].rstrip(' ,')
        q, did = (h + ('?' if C1.QWORD.search(h) or C1.TAIL_YN.search(h) else ' không?'), did + ['tail'])
    fw = foreign(q, own)
    if fw:
        w = '(?:' + '|'.join((re.escape(x) for x in sorted(set(fw), key=len, reverse=True))) + ')'
        run = f'{w}(?:[\\s-]+(?:{w}|of|the|in|and))*'
        q1 = re.sub(f'\\s*\\([^)]*{w}[^)]*\\)', '', q)
        q1 = re.sub(f',\\s*{GLOSS}\\s+{run}\\s*(?=,|\\?|$|không\\b)', ' ', q1)
        q1 = re.sub(f'\\b(có|bị|thấy)\\s+{run}(?:\\s+(?:hoặc|hay|và)\\s+{run})?\\s*,\\s*tức(?: là)?\\s+(?=\\S+\\s+\\S+)', '\\1 ', q1, flags=re.I)
        q1 = re.sub(f'\\b(có|bị|thấy|của)\\s+(?:{GLOSS}\\s+)?{run}\\s*,\\s*(?:tức(?: là)?\\s+)?(?=\\S+\\s+\\S+)', '\\1 ', q1, flags=re.I)
        q1 = ' '.join(re.sub('\\s+,', ',', re.sub(',\\s*(?=không\\b)', ' ', q1)).split()).replace(' ?', '?')
        if q1 != q and len(q1.split()) >= 4:
            q, did = (q1, did + ['foreign'])
    return (q, did)


def deny_text(n: str) -> str:
    n = re.sub('\\s+loại$', '', re.sub('^cơn\\s+', '', _low(n)))
    if n == 'mồ hôi':
        return 'Tôi không bị đổ mồ hôi'
    return f"Tôi không {('thấy ' if SIGN_NOUN.match(n) else '' if re.match('(ăn|uống)', n) else 'bị ')}{n}"


def no_text(fi: dict) -> str:
    return f"Dạ không, {('không' if VERB_HEAD.match(fi['a']) else 'tôi không ' + fi['verb'])} {_low(fi['a'])}."


def tail_text(rest: list) -> str:
    rs = [r for r in rest if r]
    if not rs or any((bad_echo(r) or len(r.split()) > WORDY for r in rs)):
        return C1.T_DEFER
    txt = rs[0] if len(rs) == 1 else ', '.join(rs[:-1]) + ' và ' + rs[-1]
    return f' Còn {_low(txt)} thì bác sĩ hỏi riêng giúp tôi.'


REST_LEAD = re.compile('^(?:(?:có|bị|đang|từng|hay|thấy|cảm thấy|cảm giác|hiện tượng|tình trạng|triệu chứng|dấu hiệu|biểu hiện|các|những|gặp|thêm|kèm theo|bao giờ)\\s+)+', re.I)


GI = re.compile('(?<!màu)(?<!mùi)(?<!loại)(?<!bệnh)(?<!thuốc)(?<!cái)(?<!là)(?<!làm)(?<!lý)(?<!việc)\\s+gì(?=$|\\s+(?:gần đây|khác|không))', re.I)


OPEN_ASK = re.compile('\\b(ở đâu|đâu trên|(?:chỗ|vùng|nơi|khớp|vị trí|triệu chứng|dấu hiệu|biểu hiện|bất thường) (?:gì|nào)|những gì|cái gì|thứ gì)\\b', re.I)


HAS_TIME = re.compile('\\b(liên tục|suốt|cả ngày|cả đêm|cả buổi|vài|mấy|một lúc|một lát|lâu|thoáng|nháy mắt|không hết|chưa (?:ngày nào )?hết|(?:sáng|trưa|chiều|tối|đêm|khuya)(?: sớm)? (?:nay|qua)|hôm|bữa|ngày|tuần|tháng|năm)\\b', re.I)


def rest_names(rest: list) -> list:
    out = []
    for r in rest:
        x = ' '.join(re.sub('\\s*\\([^)]*\\)', '', r).split()).strip(' ?.,')
        y = re.sub('\\s+(?:không|chưa)(?:\\s+(?:ạ|à|nhé|vậy))?$', '', x, flags=re.I)
        n = re.sub('^báo trước', 'dấu hiệu báo trước', GI.sub('', REST_LEAD.sub('', y)).strip(), flags=re.I)
        if x == y or not n or bad_echo(n) or re.search('\\bcó\\b', n, re.I):
            return []
        out += [p.strip(' ,.') for p in CONJ_SPLIT.split(n) if p and p.strip(' ,.')]
    return out


def unsaid(main: str, ans: str) -> list:
    f = first_idea(main)
    if not f or not f['rest'] or re.search('\\b(khi|lúc|sau|trong)\\b', f['a'], re.I):
        return []
    ps, said = ([f['a']] + f['rest'], set(C1.toks_acc(ans)))
    ts = [set(C1.toks_acc(p)) for p in ps]
    own = [t - set().union(*(u for j, u in enumerate(ts) if j != i)) - C1.COVER_STOP_ACC - AREA for i, t in enumerate(ts)]
    k = next((i for i, o in enumerate(own) if o & said), 0)
    return ps[:k] if all(own[:k]) else []


def names_it(q: str, it: dict) -> bool:
    qt = set(C1.toks_acc(q))
    nm = [set(C1.toks_acc(n)) - C1.COVER_STOP_ACC for n in [it.get('name', '')] + list(it.get('lay_names') or [])]
    return any((n and n <= qt for n in nm)) or bool(THIS_ILL.search(q)) or (bool(re.search('\\b(cơn|chỗ|cái|chứng) đau\\b', q, re.I)) and any(('đau' in n for n in nm)))


def same_aspect(slot: str, q: str) -> bool:
    if slot in ('aggravating', 'timing', 'radiation'):
        return bool(SLOT_CUE[slot].search(q))
    if slot == 'quality':
        return not C1.TAIL_YN.search(q) and bool(re.search('\\b(cảm giác|cảm thấy|kiểu|như thế nào|ra sao)\\b', q, re.I))
    return slot == 'location' and bool(re.search('\\b(đau|nhức|sưng|hạch|buốt|rát|tê|ngứa)\\b[^,]{0,20}\\b(ở|vùng|chỗ)\\b', q, re.I))


AREA = set(C1.toks_acc('ở vùng chỗ bên phía hai trong ngoài trên dưới bị có thấy cảm giác khó chịu'))


LEX_STOP = C1.COVER_STOP_ACC | set('anh chị ông bà bác sĩ cô chú em bạn mình cháu con người tôi dạ vậy thế này đó kia ấy cơn làm cho đang bình thường hàng hằng ngày triệu chứng vẫn mỗi nhất ra đi\nlên xuống vào được hơn nữa với cũng đến tới từ theo kèm trong trên dưới sau trước lại mà nhưng rồi còn gần đây thời gian xuất hiện xảy bắt đầu như kiểu biết hỏi hoàn toàn quá rất thêm khác cả đã\nsẽ của về tại để mức độ loại dạng nhận quan sát xin lỗi ý ngoài việc luôn chỉ nên phải muốn dấu hiệu biểu cụ thể nói chung tính chất hai ba khoảng giờ nay lần liên quan mấy bao nhiêu lâu ạ à'.split())


THIS_ILL = re.compile('\\b(tình trạng|triệu chứng|hiện tượng|bệnh|chuyện|vấn đề|dấu hiệu|cảm giác|điều)\\b[^?.;,]{0,12}\\b(này|đó|trên|ấy|vậy|thế)\\b|\\bbị (như )?(vậy|thế|thế này)\\b', re.I)


ILL_SLOTS = (('onset', re.compile('\\bbao lâu\\b|\\btừ (khi|lúc|bao) (nào|giờ)\\b|\\bkhi nào\\b|\\b(mấy|bao nhiêu) (ngày|tuần|tháng|năm)\\b|\\bbắt đầu\\b', re.I)), ('progression', re.compile('\\b(nặng|tệ|nhiều|tăng|đỡ|giảm|bớt) (hơn|dần|lên|đi)\\b|\\btiến triển\\b|\\bdiễn tiến\\b|\\bngày càng\\b', re.I)), ('timing', re.compile('\\bliên tục\\b|\\btừng (cơn|đợt|lúc)\\b|\\bthường xuyên\\b|\\b(bao nhiêu|mấy) lần\\b|\\blúc nào\\b', re.I)), ('severity', re.compile('\\bmức độ\\b|\\bnặng (hay|không)\\b', re.I)))


def merge_slots(prof: dict) -> dict:
    items = []
    for it in prof['items']:
        by = collections.OrderedDict()
        for x in it.get('slots') or []:
            by.setdefault((x['slot'], bool(x.get('say'))), []).append(x)
        if it.get('present') and any((k[1] and len(v) > 1 for k, v in by.items())):
            sl = []
            for (_, said), v in by.items():
                if said and len(v) > 1:
                    ps = list(dict.fromkeys((x['say'].strip().rstrip('.') for x in v)))
                    sl.append({**v[0], 'say': '; '.join([ps[0]] + [_low(p) for p in ps[1:]]), 'parts': ps})
                else:
                    sl += v
            it = {**it, 'slots': sl}
        items.append(it)
    return {**prof, 'items': items}


READ_HEAD = 'Lời kể của người bệnh trong hồ sơ, xếp theo mục, mỗi câu một mã:\n{opts}\n'


READ_A = 'Bác sĩ hỏi người bệnh: «{q}»\nCâu nào người bệnh nói ra thì TRẢ LỜI ĐÚNG điều bác sĩ hỏi? Bác sĩ hỏi nhiều điều ⇒ CHỈ xét điều được hỏi ĐẦU TIÊN. Hỏi thời gian thì câu phải nói thời gian, hỏi vị trí thì câu phải nói vị trí, hỏi khi nào đau tăng / giảm thì câu phải nói đúng hoàn cảnh ấy. Câu chỉ cùng triệu chứng hay cùng vùng cơ thể mà không nói tới điều được hỏi thì không tính; không câu nào trả lời được ⇒ {z}. Chọn MỘT mã.\nMã:'


READ_B = 'Bác sĩ hỏi người bệnh: «{q}»\nMã {z} = hồ sơ không kể điều bác sĩ hỏi. Xét điều được hỏi ĐẦU TIÊN: trong các câu trên có câu nào cho bác sĩ biết đúng điều ấy không, kể cả khi người bệnh dùng từ khác hoặc câu trả lời là phủ định? Có ⇒ mã của câu sát nhất. Chỉ cùng triệu chứng, cùng vùng cơ thể, hoặc nói về hoàn cảnh khác ⇒ {z}. Chọn MỘT mã.\nMã:'


READ_TID = 'cert2_read_v2'


READ_MAX_CHARS = 16000


def settle(a: int | None, c: int | None, pol: str, at: tuple | None, keys: list, yn: bool=True, named: bool=True, aspect: bool=False, repeat: bool=False) -> tuple:
    if a is None or (pol == 'no' and c is None):
        if pol not in ('yes', 'value', 'unsure') or not at or c is not None:
            return ('drop' if pol in ('yes', 'value') and at and (at[1] not in ('presence', 'name', 'opening')) and (not aspect) else 'keep', None)
        if yn and (not named) and (repeat if pol == 'unsure' else at[1] not in ('presence', 'name', 'opening')):
            return ('no', None)
        return ('drop' if pol in ('yes', 'value') and at[1] not in ('presence', 'name', 'opening') and (not aspect) else 'keep', None)
    i = c if c is not None and c != a and (at == keys[c]) and (at != keys[a]) else a
    return ('keep' if pol in ('yes', 'value') and at == keys[i] and (at[1] == 'presence') else 'say', i)


NAUSEA = re.compile('\\bbuồn (?:nôn|ói|mửa)\\b|\\bnôn nao\\b|\\blợm giọng\\b', re.I)


VOMIT = re.compile('\\b(?:nôn|ói|mửa)\\b', re.I)


SAME_SYM = [re.compile(f'\\b(?:{x})', re.I) for x in ('chóng mặt|xây xẩm|choáng|hoa mắt|tối sầm', 'ngất|mất ý thức|bất tỉnh|lơ mơ', 'lú lẫn|lẫn\\b|lơ mơ|hay quên|quên\\b', 'sụt cân|gầy', 'tăng cân|béo|bụng (?:có )?to\\b', 'chán ăn|ngon miệng|(?:không|chẳng) (?:muốn|thèm) ăn|ăn uống kém|sợ ăn|không thấy đói', 'mệt|yếu sức|đuối|uể oải|rã rời|người yếu|bủn rủn', 'chướng|khó tiêu|no sớm|đầy (?:bụng|hơi|tức)|ậm ạch|bụng (?:\\w+ ){0,2}(?:to|căng|lớn|phình)', 'phát ban|nổi (?:ban|mề đay|mụn|mẩn)|mảng da|mụn|nốt|đỏ da|da đỏ|vảy', '(?:vết|mảng) (?:da )?(?:nâu|thâm|đen)|sạm|nốt ruồi|đốm (?:đen|nâu)', 'mờ mắt|mắt (?:\\w+ ){0,2}mờ|thị lực|nhìn (?:mờ|đôi|nhòe|kém|không rõ)|ruồi bay|tầm nhìn', 'đau (?:tức )?ngực|(?:nặng|tức) ngực', 'đau (?:lưng|hông|thắt lưng)', 'đau (?:cơ|mỏi|nhức)|nhức mỏi', 'mất cảm giác|tê\\b', 'yếu (?:chi|tay|chân|liệt)|liệt|bàn chân rủ|khó đi lại|nặng chân|khó vận động', 'khó nuốt|nuốt (?:sặc|vướng|nghẹn)|vướng|nghẹn', 'tiểu khó|bí tiểu|vô niệu|thiểu niệu|tiểu (?:ít|không hết)|nước tiểu (?:\\w+ ){0,2}ít', 'tiểu (?:nhiều|rắt|gấp|đêm|lắt nhắt)|đi tiểu (?:nhiều|liên tục)', 'táo bón|bí trung|tiêu chảy|đại tiện|thay đổi (?:thói quen )?(?:đi|tiêu)|(?:đi|tiêu) (?:ngoài|cầu|tiêu)(?! ra máu| khó)', 'chảy (?:mủ|dịch|máu)|xuất tiết|khí hư|tinh dịch|mủ\\b', '(?:khối|sưng)(?: \\w+){0,4} (?:bìu|tinh hoàn)|đau (?:bìu|tinh hoàn)', 'sưng (?:miệng|môi)|lưỡi to', 'co giật|giật|cử động bất thường|run\\b', 'khó thở|mệt khi gắng sức|tiếng thở|ngáy|hụt hơi', 'cứng gáy|đau cổ|cứng cổ', 'loét', 'kinh nguyệt|rong kinh|trễ kinh|ra máu âm đạo|hành kinh', 'đau (?:tức )?(?:bụng|vùng chậu|thượng vị|hạ vị|vùng hạ vị)|tức (?:ở )?bụng', 'đau (?:khớp|xương|chân|tay|vai|gối)', 'phù\\b|sưng (?:quanh |mí |hai |ở )*(?:mắt|mặt)|mắt sưng|mặt sưng')]


LUMP = re.compile('\\b(?:sưng|khối|cục|u nào|khối u|hạch|to lên|nhọt|áp xe|bướu|nang|nốt nổi|phồng)\\b', re.I)


ECHO_STOP = LEX_STOP | C1.DOM_GENERIC | set(C1.toks_acc('mắt mí bụng ngực chân tay đầu cổ miệng họng lưng da tai mũi mặt môi khớp ngón hậu môn âm đạo hộ vú bìu hông chậu hàm răng lưỡi cơ thể rốn sườn gối vai bàn cẳng đùi bẹn trái phải quanh ngay chỗ hai nơi ăn uống đi làm việc sinh hoạt được nằm ngồi đứng tự vừa nhẹ nặng tăng giảm đỡ dần từng cơn đợt liên tục đột ngột từ kéo dài phút giờ ngày tuần tháng năm sáng trưa chiều tối đêm hôm qua nay đau nhức khó bác ạ dạ gì nào khi lúc nếu cả hẳn lắm quá thường hay lan so bên kia này cảm giác xuất hiện'))


GLUCOSE = re.compile('\\b(?:đường (?:huyết|máu)|tiểu đường|đái tháo đường)\\b', re.I)


NARROW = re.compile('\\b(?:bụng dưới|hạ vị|bụng trên|thượng vị|quanh rốn|hạ sườn|mạn sườn|hông lưng|thắt lưng|hố chậu)\\b', re.I)


LOW_BELLY = re.compile('\\b(?:(?:vùng )?hạ vị|vùng chậu|hố chậu)\\b', re.I)


NOT_THAT = re.compile('\\b(?:không|chưa|chẳng) (?:đến|tới) (?:mức|nỗi)\\b[^,;.]*', re.I)


JAW = re.compile('\\b(?:hàm|nhai)\\b', re.I)


LEAD_WHEN = re.compile('^(?:dạ,?\\s*)?(?:trước|sau|trong|ngay)?\\s*(?:khi|lúc)\\s+(?:bị\\s+)?[^,?]{2,40}?\\s+(?=(?:có|thấy|bị)\\b)', re.I)


POINTED = re.compile('^\\s*(?:\\S+\\s+){0,3}?(?:(?<!dạo )(?<!lần )(?<!hôm )(?<!lúc )này|đó|ấy|kia|vừa rồi|vừa kể|như vậy)\\b', re.I)


CONJ_CUT = re.compile(',|\\b(?:hay|hoặc|và|với)\\b', re.I)


SUBJ_THIS = re.compile('^(?:dạ,?\\s*|vậy,?\\s*)?(?:những|các|cơn|tình trạng|cảm giác|khối|cục|vết|nốt|chỗ|mảng|triệu chứng)\\b[^,?]{0,40}?\\b(?:này|đó|ấy|kia)\\b', re.I)


BARE_PAIN = re.compile('^(?:(?:gây|bị|có|cảm thấy|thấy|cơn|mức độ|độ)\\s+)*(?:đau|nhức|rát)(?:\\s+(?:đau|nhức|rát|nhói|buốt|âm ỉ|dữ dội|tức|gì|một chỗ))*$', re.I)


SWELL = re.compile('^(?:chỗ|vết|cục|khối|bị|nổi)?\\s*(?:sưng|cục|khối|u)\\b(?! (?:môi|mặt|mắt|mí|phù))', re.I)


LUMPY = re.compile('\\b(?:nhọt|khối|cục|bướu|nang|áp xe|hạch|nốt dưới da)\\b', re.I)


SLOT_ASK = ((('aggravating',), re.compile('\\b(?:tăng|thêm|đau hơn|nặng hơn|nhiều hơn)\\b[^?]*\\b(?:khi|lúc) nào\\b|\\blàm gì thì\\b', re.I)), (('timing', 'duration', 'onset'), re.compile('\\bkéo dài\\b[^?]*\\bbao lâu\\b', re.I)), (('onset', 'duration'), re.compile('\\btừ (?:khi|lúc) nào\\b|\\bbao lâu\\b|\\bbắt đầu\\b', re.I)), (('location',), re.compile('\\b(?:ở đâu|chỗ nào|vùng nào|vị trí|ở (?:khớp|bên) nào)\\b', re.I)), (('progression',), re.compile('\\bthay đổi\\b|\\b(?:to|lớn|nặng|đỡ|nhỏ) dần\\b', re.I)), (('severity',), re.compile('\\b(?:to cỡ|kích thước|mức nào|bao nhiêu)\\b', re.I)), (('quality',), re.compile('\\b(?:kiểu gì|kiểu nào|trông|thế nào|ra sao|đầu mủ|cứng|mềm|di động|đỏ|nóng)\\b', re.I)))


FULL_SAY = re.compile('\\b(?:đầy|nặng|tức|chướng|ậm ạch|căng)\\b', re.I)


FULLNESS = re.compile('\\b(?:đầy (?:tức|bụng|hơi)|ậm ạch|nặng bụng|khó tiêu|chướng bụng)\\b', re.I)


TOGETHER = re.compile('\\bcùng (?:lúc|một lúc|nhau)\\b', re.I)


DEGREE = re.compile('(?<!việc )(?<!vật )(?<!ăn )(?<!uống )(?<!chưa )(?<!đồ )\\b(?:nhiều|nặng|dữ dội|dữ|trầm trọng)(?: lắm)?\\s+không(?: ạ)?\\s*\\??$', re.I)


HABIT_CHANGE = re.compile('\\bthói quen (?:đi cầu|đi ngoài|đại tiện|đi tiêu)\\b[^?]*\\bthay đổi\\b', re.I)


CIRC_ANY = re.compile('\\b(?:(?:ngay )?(?:sau|trước|trong)\\s+)?(?:khi|lúc)\\b[^,?]*', re.I)


NEG_CIRC = re.compile('\\b(?:ngoài (?:lúc|khi)|(?:khi|lúc|những lúc) không (?:có|bị))\\b', re.I)


NARROW_CIRC = re.compile('\\b(?:khi|lúc|những lúc) không (?:có|bị)\\b[^,?]*|\\bcùng (?:lúc|một lúc)\\b[^,?]*|\\b(?:khi|lúc) (?:các |những )?cơn\\b[^,?]*\\bxảy ra\\b|\\bngay sau khi\\b[^,?]*', re.I)


FOOD = '(?:tôm|cua|ghẹ|mực|hải sản|đồ biển|cá|nhộng|trứng|sữa|đậu phộng|đậu|thịt|nấm|ốc|sò)'


TRIGGER = re.compile(f'\\b(?:ăn|uống|bôi|chích|tiêm|dùng)\\s+(?:\\S+\\s+){{0,2}}?(?P<x>{FOOD}|thuốc|kháng sinh|paracetamol|aspirin)\\b(?! (?:mặn|cay))', re.I)


REACTION = re.compile('\\b(?:mẩn|mề đay|ngứa|phát ban|sưng (?:môi|mặt|mắt)|khó thở|phù mặt)\\b', re.I)


ALG_SYM = re.compile('\\b(?:mề đay|ngứa|mẩn|phát ban|sưng (?:môi|mặt|mắt)|lưỡi to)\\b', re.I)


def reactions(items: list) -> list:
    out = []
    for it in items:
        hist, sym = (it.get('domain') == 'history', it.get('domain') == 'symptom' and bool(ALG_SYM.search(it.get('name', ''))))
        if not it.get('present') or not (hist or sym):
            continue
        for s in it.get('slots') or []:
            for p in s.get('parts') or [s.get('say') or '']:
                c = next((c for c in re.split('[,;.]', p) if TRIGGER.search(c) and (not re.search('\\b(?:không|chưa|chẳng|chả)\\b', c, re.I))), None)
                if c and (hist and REACTION.search(p + ' ' + it['name']) or (sym and s['slot'] in ('aggravating', 'onset') and re.search('\\b(?:sau|khi|cứ|hễ|do|vì|là)\\b', c, re.I))):
                    c = c.strip()
                    if not hist and (not re.search('\\b(?:môi|mặt|lưỡi|mẩn|mề đay|ngứa|sưng)\\b', c, re.I)):
                        c = f"Tôi bị {_low((it.get('lay_names') or [it['name']])[0])} " + re.sub('^(?:chỉ |mới |hay )*(?:nổi|bị|có) ', '', _low(c))
                    out.append((it['item_id'], s['slot'], (p if hist else c).strip().rstrip('.'), not re.search(f'\\b{FOOD}\\b', TRIGGER.search(c)['x'], re.I), not hist))
    out.sort(key=lambda x: x[4])
    seen, keep = (set(), [])
    for x in out:
        k = TRIGGER.search(x[2])['x'].lower()
        if k not in seen:
            seen.add(k)
            keep.append(x[:4])
    return keep[:2]


KEEP_RAW = [(re.compile(f'\\b(?:{a})', re.I), re.compile(f'\\b(?:{b or a})', re.I)) for a, b in (('chán ăn|ngon miệng|thèm ăn|ăn (?:uống )?(?:không |mất |kém )ngon', '(?:kém|mất|không|chẳng) (?:thấy )?ngon|ngại ăn|không thèm|chán ăn|không muốn ăn'), ('ăn (?:uống )?(?:được )?(?:kém|ít)|kém ăn|bỏ ăn', 'ăn (?:uống )?(?:được )?(?:kém|ít)|không ăn (?:uống )?(?:gì )?(?:được|nổi)|không ăn được|ăn không (?:được|nổi)|bỏ ăn'), ('ăn (?:uống )?nhiều|ăn khoẻ|ăn khỏe|mau đói', ''), ('rùng mình|ớn lạnh|gai (?:người|lạnh)|rét run|run bần bật|lạnh run|nổi da gà', 'ớn lạnh|gai (?:người|lạnh)|rét run|run bần bật|lạnh run|rùng mình'), ('sợ ánh sáng|chói|nhạy (?:cảm )?(?:với )?ánh sáng', 'chỗ sáng|ánh sáng|chói|ra nắng|đèn'), ('(?:khó|khó khăn)(?: \\w+){0,3} (?:đi lại|đi đứng|vận động|co|duỗi|cử động|cầm nắm)|hạn chế (?:vận động|cử động)|đi lại (?:khó|yếu)', 'co duỗi|không (?:co|duỗi|nhấc|cử động|đi)|cứng|vịn|đi (?:bộ|được|lại|chừng|khoảng)|đi \\d|leo|cà nhắc|khập khiễng|cầm nắm|rớt đồ'), ('mất cảm giác|tê\\b|không cảm giác|giảm cảm giác', 'không (?:có |còn |thấy )?cảm giác|mất cảm giác|tê\\b'), ('mót|buồn đi (?:cầu|ngoài|tiêu)|đi (?:cầu|ngoài|tiêu) gấp|nhịn được', 'muốn đi|mót|rặn|nhịn|chạy (?:ngay )?vào nhà vệ sinh'), ('nặng bụng|tức bụng|đầy (?:bụng|hơi|tức)|chướng|trướng|khó tiêu|căng bụng|bụng (?:\\w+ ){0,2}(?:nặng|căng|tức|đầy)', 'bụng (?:\\w+ ){0,2}(?:căng|chướng|trướng|nặng|tức|đầy|phình)|nặng bụng|đầy (?:bụng|hơi|tức)|ậm ạch|nặng nề|tức nặng'), ('mệt|mỏi mệt|uể oải|kiệt sức|đuối|yếu sức|mất sức', 'mệt|uể oải|rã rời|đuối|kiệt sức|chỉ muốn nằm|(?:không|hết) còn sức|hết sức'), ('(?:đau|rát|buốt|xót)[^,?]*(?:vùng kín|âm hộ|âm đạo|dương vật|lỗ tiểu|đi tiểu|khi tiểu)', '(?:buốt|rát|đau|xót)[^,;]*(?:lỗ tiểu|tiểu|vùng kín|âm hộ|âm đạo|dương vật)|(?:tiểu|lỗ tiểu)[^,;]*(?:buốt|rát|đau|xót)'), ('mất thăng bằng|loạng choạng|đi đứng không vững|lảo đảo', 'loạng choạng|lảo đảo|vịn|không vững|nghiêng ngả|thăng bằng|té|suýt ngã'), ('sưng|phù', 'sưng|phù|phồng|mọng|căng bóng|to (?:hẳn )?lên|húp'), ('ngứa', 'ngứa|gãi'), ('hồi hộp|đánh trống ngực|tim đập', ''), ('mất ngủ|khó ngủ|ngủ (?:không|kém|ít)', 'ngủ'), ('lo (?:lắng|âu)|căng thẳng|bồn chồn', 'lo\\b|lo (?:lắng|âu)|căng thẳng|bồn chồn|bứt rứt'), ('hôi|mùi', ''), ('chảy (?:dịch|mủ|nước)|dịch|mủ', ''))]


def close_to(q: str, sname: str, line: str) -> bool:
    low = NOT_THAT.sub('', line).lower()
    return len(sname.split()) >= 2 and sname.lower() in low or any((a.search(q) and b.search(low) for a, b in KEEP_RAW))


def echoes(q: str, line: str) -> bool:
    x = NOT_THAT.sub('', syn(line))
    if set(C1.toks_acc(syn(q))) & set(C1.toks_acc(x)) - ECHO_STOP or ('tự đỡ' in q and 'tự đỡ' in x):
        return True
    return bool(PAIN_ANY.search(q) and PAIN_ANY.search(x) and (sites(q) & sites(x) or (JAW.search(q) and JAW.search(x))))


def same_thing(sx: str, xn: str, line: str) -> bool:
    told = xn + ' ; ' + ' ; '.join((c for c in re.split('[,;.]', NOT_THAT.sub('', line)) if not re.search('\\b(?:không|chưa|chẳng|chả|hết)\\b(?! chuyện)', c, re.I)))
    if any((a.search(sx) and a.search(told) for a in SAME_SYM)):
        return True
    ss, xs = (sites(LOW_BELLY.sub('bụng dưới', sx)), sites(LOW_BELLY.sub('bụng dưới', xn + ' ; ' + line)))
    near = not ss or not xs or bool(ss & xs)
    return near and bool(LUMP.search(sx) and LUMP.search(xn) or (PAIN_ANY.search(sx) and PAIN_ANY.search(xn) and (ss & xs or BARE_PAIN.match(sx.split(' ; ')[0].strip()))))


def make_class(PE, r10l3, near: dict, parts: tuple=PARTS):
    Base = C1.make_class(PE, r10l3, near, parts)

    class PatientCert2(Base):

        def __init__(self, prof, ctx, llm=None, log=None):
            prof = merge_slots(prof)
            ctx = guard_links(ctx, prof['items'])
            super().__init__(prof, ctx, llm, log)
            self._L = None
            self.led2 = Ledger2(self.items, self.pack.relmed)
            self.life = Life(prof, self.pack.known_abn, self.led2)
            self.own_text = ' '.join([it.get('name', '') + ' ' + ' '.join(it.get('lay_names') or []) + ' ' + ' '.join((s.get('say') or '' for s in it.get('slots') or [])) for it in self.items]).lower()
            self.own_names = {n.lower() for it in self.items if it.get('present') and it.get('domain') == 'symptom' for n in [it['name']] + list(it.get('lay_names') or []) if len(n.split()) >= 2}

        def _verify(self, q: str, r: dict, d: dict, before: set) -> tuple:
            self._q_now, self._r_now = (q, r)
            return (r, d)

        def _evid(self, q: str, r: dict, d: dict) -> dict:
            return d

        def _illness(self, q: str, d: dict) -> dict | None:
            b = d.get('basis') or []
            if d.get('polarity') not in ('unsure', 'value', 'yes') or (b and d.get('polarity') == 'unsure' and (d.get('cert') != 'wh_no')) or (not THIS_ILL.search(q)):
                return None
            op, qt = (self.by_id.get(self.p['opening']['item']) or {}, set(C1.toks_acc(q)))
            if b and d.get('polarity') != 'unsure' and (b[0][0] != op.get('item_id')):
                return None
            if not op or (self.c.link(q) and (not any((len(n.split()) >= 2 and set(C1.toks_acc(n)) <= qt for n in [op['name']] + list(op.get('lay_names') or []))))):
                return None
            sy = {x['slot']: x for x in op.get('slots') or [] if x.get('say')}
            k = next((k for k, rx in ILL_SLOTS if rx.search(q)), None)
            if k == 'progression' and ILL_NOT.search(q):
                return None
            k = 'duration' if k == 'onset' and 'onset' not in sy else k
            if k not in sy:
                return None
            ps = sy[k].get('parts') or [sy[k]['say']]
            if C1.Q_DURATION.search(q):
                ps = [p for p in ps if C1.SAY_TIME.search(p)][:1]
            if not ps or len(ps) > 1:
                return None
            self.cc['this_illness'] += 1
            return {'basis': [[op['item_id'], k]], 'polarity': 'value', 'says': ps, 'world_rule': None, 'cert': 'illness', 'was': d.get('cert')}

        def _lines(self) -> tuple:
            if self._L is None:
                L, heads = ([], {})
                for it in self.items:
                    if not it.get('present'):
                        continue
                    ss, sym = ([x for x in it.get('slots') or [] if x.get('say')], it.get('domain') in ('symptom', 'history'))
                    heads[it['item_id']] = f"# {it['name']} ({PE.DOM_VI.get(it['domain'], it['domain'])})"
                    if not any((x['slot'] == 'presence' for x in ss)) and (sym or not ss):
                        L.append((it['item_id'], 'presence', f"Tôi có {('bị ' if sym else '')}{(it.get('lay_names') or [it['name']])[0]}"))
                    L += [(it['item_id'], x['slot'], p) for x in ss for p in x.get('parts') or [x['say']]]
                pad, out, last = (len(L) + 1 > 10, [], None)
                labs = C1.lab(len(L) + 1, pad)
                for k, (i, sl, say) in zip(labs[1:], L):
                    out += ([heads[i]] if i != last else []) + [f"{k}. {('có bị' if sl == 'presence' else PE.SLOT_VI.get(sl, sl))}: {say}"]
                    last = i
                self._L = (L, READ_HEAD.format(opts='\n'.join(out)), labs)
            return self._L

        def _read(self, q: str, r: dict, d: dict) -> dict:
            pol, b = (d.get('polarity'), d.get('basis') or [])
            if r.get('kind') != 'item_question' or pol not in ('yes', 'value', 'unsure', 'no') or len(b) > 1 or (d.get('cert') in ('category_empty', 'illness')):
                return d
            L, head, labs = self._lines()
            if not L or len(head) > READ_MAX_CHARS:
                self.cc['read_skip_long'] += bool(L)
                return d
            opts, pad = ([labs[0]] + [x[2] for x in L], len(L) + 1 > 10)
            pk = []
            for v, t in (('a', READ_A), ('b', READ_B)):
                k, _ = self.llm.choose(head + t.format(q=q, z=labs[0]), opts, f'{READ_TID}_{v}', pad)
                if k is None or not 0 <= k <= len(L):
                    self.cc['read_fail'] += 1
                    return d
                pk.append(k - 1 if k else None)
            self.cc['read_calls'] += 2
            cross = lambda x: STOOL.search(q) and (not URINE.search(q)) and URINE.search(x) and (not STOOL.search(x)) or (URINE.search(q) and (not STOOL.search(q)) and STOOL.search(x) and (not URINE.search(x)))
            if any((k is not None and cross(L[k][2]) for k in pk)):
                self.cc['read_cross'] += 1
                pk = [None if k is not None and cross(L[k][2]) else k for k in pk]
            if C1.Q_DURATION.search(re.split('\\s+(?:và|,)\\s+', q)[0]):
                timed = [k is not None and bool(C1.SAY_TIME.search(L[k][2]) or HAS_TIME.search(L[k][2])) for k in pk]
                if any((k is not None for k in pk)) and (not any(timed)) and any((C1.SAY_TIME.search(x) for x in d.get('says') or [])):
                    self.cc['read_no_time'] += 1
                    return d
                pk = [next((k for k, t in zip(pk, timed) if t)) if not t else k for k, t in zip(pk, timed)] if any(timed) else pk
            a, c = pk
            at = (b[0][0], b[0][1]) if b else None
            self.cc['read_same' if a == c and a is not None else 'read_none' if a is None and c is None else 'read_only_a' if c is None else 'read_only_b' if a is None else 'read_differ'] += 1
            it = self.by_id.get(at[0]) if at else None
            act, i = settle(a, c, pol, at, [x[:2] for x in L], bool(C1.TAIL_YN.search(q)) and (not OPEN_ASK.search(q)), bool(it) and names_it(q, it), bool(at) and same_aspect(at[1], q), d.get('cert') == 'presence_repeat')
            self.cc['read_act_' + act] += 1
            if act == 'keep':
                sy = {x['slot']: x for x in (it or {}).get('slots') or [] if x.get('say')}
                if pol == 'unsure' and d.get('cert') == 'presence_repeat' and (a is None) and ('quality' in sy) and same_aspect('quality', q):
                    self.cc['read_quality'] += 1
                    return {'basis': [[at[0], 'quality']], 'polarity': 'value', 'says': [(sy['quality'].get('parts') or [sy['quality']['say']])[0]], 'world_rule': None, 'cert': 'read', 'was': [pol, d.get('cert'), b[:1]]}
                return d
            if act == 'no':
                return {**d, 'basis': [], 'polarity': 'no', 'says': [], 'cert': 'read_no', 'was': [pol, d.get('cert'), b[:1]]}
            if act == 'drop':
                return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'read_none', 'was': [pol, d.get('cert')]}
            return {'basis': [[L[i][0], L[i][1]]], 'polarity': 'value', 'says': [L[i][2]], 'world_rule': None, 'cert': 'read', 'was': [pol, d.get('cert'), b[:1]]}

        def _state(self, d: dict) -> dict:
            q = self._q_now
            return self._illness(q, d) or self._refine(q, self._right_symptom(q, self._absent_ask(q, self._read(q, self._r_now, super()._state(d)))))

        def _right_symptom(self, q: str, d: dict) -> dict:
            b, says = (d.get('basis') or [], d.get('says') or [])
            if d.get('polarity') not in ('yes', 'value') or not says or len(b) != 1 or (d.get('cert') in ('illness', 'absent_wh', 'menopause')) or ((self._r_now or {}).get('kind') != 'item_question'):
                return d
            it = self.by_id.get(b[0][0])
            if it is None or not it.get('present') or it.get('domain') != 'symptom':
                return d
            own, q0 = (set(self.item_cores.get(it['item_id']) or ()), re.sub('\\s*\\([^)]*\\)', '', q))
            w = d.get('was') or []
            if set(self.c.link(q0)) & own or names_it(q0, it):
                return d
            yn = bool(C1.TAIL_YN.search(q0))
            q1 = LEAD_WHEN.sub('', LEAD_CTX.sub('', q0))
            head = SUBJ_LEAD.sub('', q1 if yn else WH_CUT.split(q1)[0])
            sp = [x for x in self.c.link_spans(head) if x[1] is not None]
            if not sp:
                return d
            s0, sname, tail = (sp[0][0], re.sub('\\b(?:một|cả hai|hai|cả)\\s+(?=(?:mắt|bên|tay|chân|tai)\\b)', '', head[sp[0][1]:sp[0][2]].strip(' ,.?')), head[sp[0][2]:])
            part = next((x for x in CONJ_CUT.split(head) if sname in x), sname)
            if SUBJ_THIS.match(q1) and (not POINTED.match(tail)) or (BARE_PAIN.match(CONJ_CUT.split(head)[0].strip()) and PAIN_ANY.search(it['name'])):
                return d
            if re.match('\\s*(?:\\S+\\s+){0,2}thì (?:có|thấy)\\b', tail, re.I) or re.search('\\b(?:thế nào|ra sao|mức nào)\\b', head[:sp[0][1]], re.I):
                return d
            names = lambda x: ' ; '.join([x['name']] + list(x.get('lay_names') or []))
            here = [x for x in self.items if x.get('present') and s0 in (self.item_cores.get(x['item_id']) or ())]
            off = [x for x in self.items if not x.get('present') and x.get('domain') == 'symptom' and (s0 in (self.item_cores.get(x['item_id']) or ()))]
            line, xn, vals = (' ; '.join(says), names(it), {'basis': [[it['item_id'], 'presence']], 'polarity': 'value'})
            sx = part + ' ; ' + ' ; '.join((names(x) for x in off + here))
            if off and (not here) and NAUSEA.search(xn) and VOMIT.search(head) and (not NAUSEA.search(head)):
                self.cc['l7_nausea'] += 1
                return {**d, **vals, 'says': ['Tôi không nôn, chỉ buồn nôn thôi'], 'cert': 'l7_contrast', 'l7': 'contrast'}
            ab = self.by_id.get(w[2][0][0]) if d.get('cert') == 'read' and len(w) > 2 and (w[0] == 'no') and w[2] else None
            ql0, tq = (q0.lower(), set(C1.toks_acc(q0)))
            if ab and (not ab.get('present')) and (ab.get('domain') == 'symptom') and C1.TAIL_YN.search(q0) and any((n and n <= tq for n in (set(C1.toks_acc(x)) - C1.COVER_STOP_ACC for x in [ab['name']] + list(ab.get('lay_names') or [])))) and (not any((n.lower() in ql0 for n in [it['name']] + list(it.get('lay_names') or [])))) and (not set(C1.toks_acc(it['name'])) - ECHO_STOP - set(C1.toks_acc(ab['name'])) & tq) and (not any((a.search(ab['name']) and a.search(it['name']) for a in SAME_SYM))) and (not (LUMPY.search(ab['name']) and LUMPY.search(it['name']))) and (not echoes(q0, ' '.join(says))) and (not SUBJ_THIS.search(q0)) and (not close_to(q0, ab['name'], ' '.join(says))) and (not (PAIN_ANY.search(q0) and PAIN_ANY.search(it['name']) and (not PAIN_ANY.search(ab['name'])))):
                self.cc['l7_recorded_no'] += 1
                return {**d, 'basis': w[2], 'polarity': 'no', 'says': [], 'cert': 'l7_deny', 'l7': 'recno'}
            if GLUCOSE.search(sname):
                dm = next((x for x in self.items if x.get('present') and x.get('domain') == 'history' and GLUCOSE.search(names(x))), None)
                if dm:
                    lead, dur = (next((s['say'] for s in dm['slots'] if s['slot'] == 'presence' and s.get('say')), 'Tôi bị tiểu đường'), next((s['say'] for s in dm['slots'] if s['slot'] in ('duration', 'onset') and s.get('say')), None))
                    self.cc['l7_glucose'] += 1
                    return {**d, 'basis': [[dm['item_id'], 'duration' if dur else 'presence']], 'polarity': 'value', 'says': [lead + (', ' + _low(dur) if dur else '')], 'cert': 'l7_own', 'l7': 'glucose'}
            if close_to(q if part == sname or '(' in q else part, sname, line) or ('(' in q and echoes(q, line)) or same_thing(sx, xn, line) or echoes(q0 if part not in (qc := CIRC_ANY.sub(' ', q0)) else qc, line):
                return d
            if here:
                sy = next((x for x in here[0].get('slots') or [] if x['slot'] == b[0][1] and x.get('say')), None)
                if not (yn or sp[0][1] <= 12) or b[0][1] == 'presence' or (b[0][1] == 'functional_impact' and 'ăn' in q0 and ('ăn' in line)):
                    return d
                self.cc['l7_own_slot' if sy else 'l7_other_line'] += 1
                if sy:
                    return {**d, 'basis': [[here[0]['item_id'], b[0][1]]], 'polarity': 'value', 'says': [(sy.get('parts') or [sy['say']])[0]], 'cert': 'l7_own', 'l7': 'own'}
                return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'l7_other', 'l7': 'other'}
            kin = [x for x in self.items if x.get('present') and x is not it and (x.get('domain') == 'symptom') and any((a.search(part) and a.search(x['name']) for a in SAME_SYM))]
            if kin:
                sy = next((x for x in kin[0].get('slots') or [] if x['slot'] == b[0][1] and x.get('say')), None)
                if not sy and (not yn):
                    return d
                self.cc['l7_kin'] += 1
                if yn:
                    return {**d, 'basis': [[kin[0]['item_id'], 'presence']], 'polarity': 'value', 'says': ['Tôi có bị ' + _low((kin[0].get('lay_names') or [kin[0]['name']])[0])], 'cert': 'l7_own', 'l7': 'kin'}
                return {**d, 'basis': [[kin[0]['item_id'], b[0][1]]], 'polarity': 'value', 'says': [(sy.get('parts') or [sy['say']])[0]], 'cert': 'l7_own', 'l7': 'kin'}
            told = self._told()
            if not off and (s0 in told[0] or told[1] & {t for t in C1.toks_acc(syn(sname)) if t in WH_SOLO}) or self._told_near(sname):
                return d
            if POINTED.match(tail):
                self.cc['l7_restate'] += 1
                return {**d, **vals, 'says': ['Tôi bị ' + _low((it.get('lay_names') or [it['name']])[0]) + ', không phải ' + _low(sname)], 'cert': 'l7_contrast', 'l7': 'restate'}
            self.cc['l7_deny'] += 1
            if yn and (sp[0][1] > 0 or re.search('\\bcó\\b', sname) or (not set(C1.toks_acc(C1.TAIL_YN.sub('', tail))) - ECHO_STOP and (not re.search('\\b(?:tăng|giảm|nặng|đỡ|lan|kéo dài|liên tục|đột ngột|làm|ảnh hưởng|khó|gây)\\b', tail, re.I)))):
                return {**d, 'basis': [['absent', sname]], 'polarity': 'no', 'says': [], 'cert': 'l7_deny', 'l7': 'no' if off else 'no_closed'}
            if bad_echo(sname) or re.search('\\bcó\\b', sname):
                return d
            return {**d, 'polarity': 'value', 'says': [deny_text(sname)], 'cert': 'absent_wh', 'l7': 'deny' if off else 'deny_closed', 'was': [d.get('polarity'), d.get('cert'), b[:1]]}

        def _by_cue(self, it: dict, q: str) -> tuple | None:
            sy = {x['slot']: x for x in reversed(it.get('slots') or []) if x.get('say')}
            for ks, rx in SLOT_ASK:
                if rx.search(q):
                    k = next((k for k in ks if k in sy), None)
                    return (k, (sy[k].get('parts') or [sy[k]['say']])[0]) if k else None
            return None

        def _refine(self, q: str, d: dict) -> dict:
            if (self._r_now or {}).get('kind') != 'item_question' or d.get('cert') in ('illness', 'menopause'):
                return d
            b, says, q0 = (d.get('basis') or [], d.get('says') or [], re.sub('\\s*\\([^)]*\\)', '', q))
            yn = bool(C1.TAIL_YN.search(q0))
            sym = [x for x in self.items if x.get('present') and x.get('domain') == 'symptom']
            names = lambda x: ' ; '.join([x['name']] + list(x.get('lay_names') or []))
            if d.get('cert') == 'absent_wh' and says:
                n = re.sub('^tôi không (?:bị|thấy|có|bị thấy)?\\s*', '', _low(says[0]))
                sn, zs = (sites(n), [])
                if SWELL.match(n):
                    zs = [z for z in sym if LUMPY.search(names(z)) and (not sn or sn & sites(names(z) + ' ; ' + ' ; '.join((x.get('say') or '' for x in z.get('slots') or [] if x['slot'] == 'location'))))]
                elif CONJ_CUT.search(n):
                    zs = [z for z in sym if any((set(self.c.link(p)) & set(self.item_cores.get(z['item_id']) or ()) for p in CONJ_CUT.split(n) if p.strip())) or (PAIN_ANY.search(n) and PAIN_ANY.search(z['name']) and sites(q0) & sites(names(z)))]
                if zs:
                    self.cc['l7_guard'] += 1
                    c = self._by_cue(zs[0], q0)
                    return {**d, 'basis': [[zs[0]['item_id'], c[0] if c else 'presence']], 'polarity': 'value', 'says': [c[1] if c else 'Tôi có bị ' + _low((zs[0].get('lay_names') or [zs[0]['name']])[0])], 'cert': 'l7_guard', 'l7': 'guard'}
                return d
            full = next((z for z in sym if FULLNESS.search(z['name'])), None) if d.get('polarity') == 'no' and FULLNESS.search(CONJ_CUT.split(SUBJ_LEAD.sub('', q0))[0]) else None
            if full and any((x['slot'] == 'quality' and FULL_SAY.search(x.get('say') or '') for x in full.get('slots') or [])) and (not re.match('\\s*ngoài\\b', q0, re.I)):
                self.cc['l7_full'] += 1
                sy = next((x for x in full['slots'] if x['slot'] == 'quality' and FULL_SAY.search(x.get('say') or '')), None)
                return {**d, 'basis': [[full['item_id'], 'quality' if sy else 'presence']], 'polarity': 'value', 'says': [next((y for y in sy.get('parts') or [sy['say']] if FULL_SAY.search(y)), sy['say']) if sy else 'Tôi có bị ' + _low(full['name'])], 'cert': 'l7_guard', 'l7': 'full'}
            if d.get('polarity') == 'no' and TOGETHER.search(q0) and (len([z for z in sym if set(C1.toks_acc(z['name'])) - ECHO_STOP - {'phân', 'tiểu', 'có'} & set(C1.toks_acc(q0))]) >= 2):
                self.cc['l7_together'] += 1
                return {**d, 'polarity': 'unsure', 'says': [], 'cert': 'l7_together', 'l7': 'together'}
            if d.get('polarity') not in ('yes', 'value') or len(b) != 1 or (not yn):
                return d
            it = self.by_id.get(b[0][0])
            if it is None or not it.get('present') or it.get('domain') != 'symptom':
                return d
            sy = {x['slot']: x for x in reversed(it.get('slots') or []) if x.get('say')}
            say = lambda k: (sy[k].get('parts') or [sy[k]['say']])[0]
            raw = re.sub('\\s*\\([^)]*\\)', '', self._raw)
            if NEG_CIRC.search(raw) and b[0][1] not in ('timing', 'aggravating') and ('timing' in sy) and (not echoes(NEG_CIRC.split(raw)[-1], ' '.join(says))):
                self.cc['l7_neg_circ'] += 1
                return {**d, 'basis': [[it['item_id'], 'timing']], 'polarity': 'value', 'says': [say('timing')], 'cert': 'l7_circ', 'l7': 'neg_circ'}
            if b[0][1] != 'presence':
                return d
            if DEGREE.search(q0) and 'severity' in sy and (not re.search('\\bnhiều\\b', names(it), re.I)):
                self.cc['l7_degree'] += 1
                return {**d, 'basis': [[it['item_id'], 'severity']], 'polarity': 'value', 'says': [say('severity')], 'cert': 'l7_degree', 'l7': 'degree'}
            head = 'Tôi có bị ' + _low((it.get('lay_names') or [it['name']])[0])
            if HABIT_CHANGE.search(q0) and 'onset' in sy:
                self.cc['l7_habit'] += 1
                return {**d, 'polarity': 'value', 'says': [say('onset') if re.match('tôi\\b', say('onset'), re.I) else head + ', ' + _low(say('onset'))], 'cert': 'l7_habit', 'l7': 'habit'}
            m = NARROW_CIRC.search(raw)
            if m and (not set(C1.toks_acc(m.group(0))) - ECHO_STOP <= set(C1.toks_acc(names(it)))):
                self.cc['l7_circ'] += 1
                return {**d, 'polarity': 'value', 'says': [head + ', còn có đúng lúc đó không thì tôi không để ý'], 'cert': 'l7_circ', 'l7': 'circ'}
            return d

        def _told_near(self, sname: str) -> bool:
            ks, pain, place = (set(C1.toks_acc(syn(sname))) - ECHO_STOP, PAIN_ANY.search(sname), NARROW.findall(sname))
            for it in self.items:
                if not it.get('present'):
                    continue
                for cl in [it['name']] * (it.get('domain') in ('history', 'known_result')) + [c for x in it.get('slots') or [] for c in re.split('[,;.]', x.get('say') or '')]:
                    if re.search('\\b(không|chưa|hết|chẳng|chả)\\b', cl, re.I):
                        continue
                    if ks and ks <= set(C1.toks_acc(syn(cl))) or (pain and place and PAIN_ANY.search(cl) and set(place) & set(NARROW.findall(cl))):
                        return True
            return False

        def _absent_ask(self, q: str, d: dict) -> dict:
            mp = next((it for it in self.items if it.get('present') and MENOPAUSE.search(it['name'])), None) if MENSES.search(q) else None
            if mp and (d.get('polarity') != 'value' or not d.get('says')):
                say = next((x['say'] for x in mp.get('slots') or [] if x.get('slot') == 'presence' and x.get('say')), None)
                if say:
                    self.cc['menopause'] += 1
                    return {**d, 'polarity': 'value', 'basis': [[mp['item_id'], 'presence']], 'says': [say.strip().rstrip('.')], 'cert': 'menopause'}
            no, raw = (d.get('polarity') == 'no' or (d.get('cert') in ('wh_no', 'read_none', 'presence_repeat') and d.get('polarity') == 'unsure'), re.sub('\\s*\\([^)]*\\)', '', self._raw))
            yn, head = (bool(C1.TAIL_YN.search(raw)), SUBJ_LEAD.sub('', WH_CUT.split(q)[0]))
            if yn:
                m = None if NORMAL_Q.search(raw) else SUBJ_YN.match(SUBJ_LEAD.sub('', q))
                if m is None:
                    return self._paren_no(q, d)
                head = m['s']
            n = None
            if no:
                n = self._absent_name(head if yn else WH_CUT.split(q)[0], d.get('basis') or [], start=yn)
            elif d.get('polarity') in ('yes', 'value') and d.get('says') and (d.get('cert') != 'illness'):
                it = self.by_id.get((d.get('basis') or [[None]])[0][0])
                if it is None or it.get('domain') != 'symptom' or names_it(head, it):
                    return d
                n = self._absent_name(head, [], start=True)
                if n and set(C1.toks_acc(n)) - C1.COVER_STOP_ACC - WH_GEN & set(C1.toks_acc(' '.join(d['says']))):
                    return d
            if not n and (not yn) and no:
                n = called(head, [' '.join([x.get('name', '')] + list(x.get('lay_names') or []) + [y.get('say') or '' for y in x.get('slots') or []]) for x in self.items if x.get('present')])
            if not n and (not yn) and PAIN_HEAD.match(head) and (not any((PAIN_ANY.search(' '.join([x.get('name', '')] + list(x.get('lay_names') or []) + [y.get('say') or '' for y in x.get('slots') or []])) for x in self.items if x.get('present')))):
                n = 'đau'
            if not n:
                return self._paren_no(q, d) if yn else d
            self.cc['absent_wh'] += 1
            return {**d, 'polarity': 'value', 'says': [deny_text(n)], 'cert': 'absent_wh', 'was': [d.get('polarity'), d.get('cert'), (d.get('basis') or [])[:1]]}

        def _paren_no(self, q: str, d: dict) -> dict:
            if d.get('cert') != 'wh_no' or not C1.TAIL_YN.search(re.sub('\\s*\\([^)]*\\)', '', q)):
                return d
            self.cc['paren_no'] += 1
            return {**d, 'polarity': 'no', 'cert': 'paren_no'}

        def _absent_name(self, head: str, basis: list, start: bool=False) -> str | None:
            qt = C1.toks_acc(head)
            key = lambda n: [t for t in C1.toks_acc(n) if t not in C1.COVER_STOP_ACC and t not in WH_GEN]
            names = lambda it: [it['name']] + list(it.get('lay_names') or [])
            here = [it for it in self.items if it.get('present') and it.get('domain') == 'symptom']
            cs = set(self.c.link(head))
            if cs & set().union(*[self.item_cores.get(it['item_id']) or set() for it in here]):
                return None
            lead = {k[0] for it in here for n in names(it) if (k := key(n))}
            h0 = ' '.join(qt) + ' '
            if MEASURE.search(head) or any((a.search(head) and any((b.search(n) for it in here for n in names(it))) for a, b in NEAR_SYM)):
                return None
            told = self._told()
            hq = ' ' + ' '.join(qt) + ' '
            sure = any((len(n.split()) >= 2 and f" {' '.join(C1.toks_acc(n))} " in hq for it in self.items if not it.get('present') and it.get('domain') == 'symptom' for n in names(it)))
            if not sure and (told[0] & cs or told[1] & {t for t in key(syn(head)) if t in WH_SOLO}):
                return None
            for it in self.items if start else []:
                if not it.get('present') and it.get('domain') == 'symptom':
                    n = next((n for n in sorted(names(it), key=len, reverse=True) if key(n) and h0.startswith(' '.join(C1.toks_acc(n)) + ' ') and (len(n.split()) >= 2 or key(n)[0] not in lead)), None)
                    if n:
                        return n
            for b in basis[:1]:
                it = self.by_id.get(b[0]) if b else None
                if it is not None and (it.get('present') or it.get('domain') != 'symptom'):
                    return None
                for n in names(it) if it else [b[1]] if b and b[0] == 'absent' else []:
                    k = key(n)
                    full = len(n.split()) >= 2 and f" {' '.join(C1.toks_acc(n))} " in f" {' '.join(qt)} "
                    if k and k[0] in qt and ((1 if start else 2) * sum((t in qt for t in k)) >= len(k)) and (full or k[0] not in lead):
                        return n
            w, best = (head.split(), None)
            for size in range(1, 5):
                for i in range(1 if start and size <= len(w) else len(w) - size + 1):
                    g = ' '.join(w[i:i + size]).strip(' ,.?')
                    gc = set(self.c.link(g))
                    n = len(gc & cs)
                    if gc and key(g) and (g.split()[0].lower() not in C1.COVER_STOP_ACC) and (not (lead | WH_IN) & set(C1.toks_acc(g))) and (best is None or n > best[0]):
                        best = (n, g)
            return best[1] if best else None

        def _told(self) -> tuple:
            if getattr(self, '_told_c', None) is None:
                cl = [c for it in self.items if it.get('present') and it.get('domain') == 'symptom' for x in it.get('slots') or [] for c in re.split('[,;.]', x.get('say') or '') if not re.search('\\b(không|chưa|hết|chẳng|chả)\\b', c, re.I)]
                self._told_c = (set().union(*[set(self.c.link(syn(c))) for c in cl]) if cl else set(), {t for c in cl for t in C1.toks_acc(syn(c))})
            return self._told_c

        def _left(self, rest: list, ans: str) -> list:
            a = ' ' + ' '.join(C1.toks_acc(ans)) + ' '
            ca, neg = (set(self.c.link(ans)), ans.startswith('Dạ không'))
            here = set().union(*[self.item_cores.get(it['item_id']) or set() for it in self.items if it.get('present')])
            out, off = ([], bool(neg and ca and (not ca & here)))
            for r in rest:
                if PLACE.match(r) or re.match('(?:khi|lúc|sau khi|trước khi|trong khi)\\b', r, re.I):
                    out += [] if off else [r]
                    continue
                cr = set(self.c.link(r))
                same = bool(cr) and cr <= ca and (not cr & here if neg else not re.search('\\b(ở|vùng|khi|lúc|sau)\\b', r, re.I))
                off = same or not (neg or len(C1.toks_acc(r)) < 2 or f" {' '.join(C1.toks_acc(r)[:2])} " not in a)
                out += [] if off else [r]
            return out

        def _whole(self, ans: str, rest: list, left: list) -> str:
            return re.sub('\\s+(?:ở|tại|quanh)\\s+[^,.;]+(?=\\.)', '', ans, count=1) if ans.startswith('Dạ không') and any((PLACE.match(r) and r not in left for r in rest)) else ans

        def _absent_circ(self, a: str, rest: list) -> str | None:
            m = CIRC.search(a)
            if not m or not rest or (not all((CIRC_HEAD.match(r) for r in rest))):
                return None
            head = a[:m.start()]
            cs = set(self.c.link(head))
            return head if cs and (not any((cs & set(self.item_cores.get(it['item_id']) or ()) for it in self.items if it.get('present')))) else None

        def decide(self, r: dict) -> dict:
            if r.get('kind') != 'open_more' or r.get('domain') not in (None, 'symptom'):
                return super().decide(r)
            q = self._om_q
            m = EXAMPLES.search(q)
            ids = lambda t: [i for i, cs in self.item_cores.items() if cs & set(self.c.link(t)) and self.by_id[i].get('present') and (self.by_id[i].get('domain') == 'symptom')]
            pre = re.split(f'\\b{SYM_WORD}\\b', q[:m.start()] if m else q, flags=re.I)[0]
            ctx = set(ids(pre)) if pre.strip() and len(pre) < len(q) else set()
            ex = list(dict.fromkeys((i for p in CONJ_SPLIT.split(m['x'] if m else '') if p and p.strip() for i in ids(p))))
            known = set(self.disclosed) | set(self.told) | ctx | {self.p['opening']['item']}
            todo = [it['item_id'] for it in self.items if it['disclose'] == 'on_more' and it['present'] and (it['domain'] == 'symptom') and (it['item_id'] not in known)]
            todo.sort(key=lambda i: hashlib.sha256(f"{self.p['profile_id']}|{i}".encode()).hexdigest())
            first = [i for i in ex if i not in known]
            pick = (first + [i for i in todo if i not in first])[:PE.LIMITS['on_more_per_turn']]
            nm = lambda i: (self.by_id[i].get('lay_names') or [self.by_id[i]['name']])[0]
            self.cc['more_named'] += bool(first)
            if pick:
                return {'basis': [[i, 'name'] for i in pick], 'polarity': 'yes', 'says': [f'Tôi còn bị {nm(i)}' for i in pick], 'world_rule': None}
            old = [i for i in ex if i not in ctx]
            if old:
                self.cc['more_said'] += 1
                return {'basis': [[i, 'name'] for i in old], 'polarity': 'yes', 'says': [f"Tôi có bị {', '.join(dict.fromkeys((nm(i) for i in old)))} như đã kể, ngoài ra hết rồi"], 'world_rule': None}
            return {'basis': [], 'polarity': 'none_left', 'says': ['Dạ hết rồi ạ'], 'world_rule': None}

        def _through_c1(self, q: str, main: str, rest: list, ninfo: dict, test: str, expect: dict | None) -> dict:
            self._om_q, more_of = (None if self._event else main, one_aspect(main))
            if more_of != main:
                self.cc['more_of'] += 1
                main = more_of
            ma = MORE_AFTER.match(main)
            if ma and (not re.search(f'\\b{SYM_WORD}\\b', ma['h'], re.I)) and self.c.link(ma['h']) and (not CONJ_SPLIT.search(ma['h'])):
                self.cc['more_after'] += 1
                row = self._one(q, f"{ma['h']} không?", rest, ninfo, test, expect)
                ans = row['answer'].replace(C1.T_DEFER, '')
                if 'hỏi riêng' not in ans and row['decision'].get('polarity') != 'clarify_vote':
                    ans = (no_text(f1) if ans == C1.T_NO and (f1 := first_idea(f"{ma['h']} không?", least=1)) else ans) + ' Còn triệu chứng khác thì bác sĩ hỏi riêng giúp tôi.'
                row.update(answer=ans, deferred=True)
                self.turns[-1] = (q, ans)
                return row
            return self._one(q, main, rest, ninfo, test, expect)

        def _cert_domain(self, q: str, r: dict, d: dict, pres1: bool) -> dict | None:
            out = super()._cert_domain(q, r, d, pres1)
            if out and out.get('cert') == 'domain_list' and C1.TAIL_YN.search(q):
                own = [(b, x) for b, x in zip(out['basis'], out['says']) if len(set(C1.toks_acc(q)) & set(C1.toks_acc(x)) - NAME_STOP) >= 2]
                if 0 < len(own) < len(out['basis']) == len(out['says']):
                    self.cc['domain_one'] += 1
                    out.update(basis=[b for b, _ in own], says=[x for _, x in own])
            return out

        def _tidy(self, q: str, main: str, rest: list, row: dict) -> dict:
            ans, d = (row['answer'], row['decision'])
            body, b = (ans.replace(C1.T_DEFER, ''), d.get('basis') or [])
            present = [i for i in self.by_id.values() if i.get('present')]
            new = None
            if body == C1.T_NO and is_choice(main) and (not rest):
                self.cc['tidy_choice'] += 1
                new = C1.T_UNSURE
            m = re.match('Dạ, tôi có bị ([^.;]+)\\.', ans)
            it = self.by_id.get(b[0][0]) if m and len(b) == 1 else None
            if it and m[1].lower() not in main.lower():
                head = CONJ_SPLIT.split(LEAD_CTX.sub('', main))[0]
                ask = set() if not sites(head) and self.c.link(head) else sites(LEAD_CTX.sub('', main))
                whole = ' '.join([it['name'], *(it.get('lay_names') or []), *(sl.get('say') or '' for sl in it.get('slots') or [])])
                if off_site(ask, sites(m[1])) and (not ask & sites(whole)):
                    self.cc['tidy_site'] += 1
                    new = 'Dạ không, lúc đi tiểu thì tôi không bị.' if ask == {'urine'} else 'Dạ không, lúc đi cầu thì tôi không bị.' if ask == {'stool'} else 'Dạ không, chỗ đó tôi không bị.'
                    d.update(basis=[], polarity='no', says=[], cert='off_site')
            if new is None and row['deferred'] and (not rest) and ans.endswith(C1.T_DEFER) and is_single(main) and (not (d.get('polarity') == 'no' and set(self.c.link(main)) & {c for i in present for c in self.c.link(' ; '.join([i['name'], *(i.get('lay_names') or [])]))})):
                self.cc['tidy_tail'] += 1
                new = body
            if new:
                row.update(answer=new, deferred=False)
                self.turns[-1] = (q, new)
            return row

        def _one(self, q: str, main: str, rest: list, ninfo: dict, test: str, expect: dict | None) -> dict:
            said = {n.lower() for i in self.disclosed | {self.p['opening']['item']} if i in self.by_id for n in [self.by_id[i]['name']] + list(self.by_id[i].get('lay_names') or [])}
            q1, why = (main, None)
            for _ in range(3):
                q2, w = refocus(q1, self.c.link, self.own_names, said)
                if w is None:
                    break
                q1, why = (q2, w)
            fi = first_idea(q1, self.c.link)
            if why is None and fi is None:
                row = super().ask(q if main == self._om_q else main, test, expect)
                row['question'] = q
                self.turns[-1] = (q, row['answer'])
                d, b, more, no = (row['decision'], row['decision'].get('basis') or [], rest_names(rest), row['answer'].replace(C1.T_DEFER, '') == C1.T_NO)
                if no and NORMAL_Q.search(main):
                    self.cc['normal'] += 1
                    row.update(answer=T_NORMAL + (tail_text(more) if more else C1.T_DEFER if rest or more_after_normal(main) else ''), deferred=bool(rest) or more_after_normal(main))
                    self.turns[-1] = (q, row['answer'])
                    return row
                two = first_idea(main, least=1 if rest else 2) if no else None
                hd = self._absent_circ(two['a'], two['rest']) if two and (not rest) else None
                if hd:
                    self.cc['absent_circ'] += 1
                    row.update(answer=no_text({**two, 'a': hd}), deferred=False)
                    self.turns[-1] = (q, row['answer'])
                    return row
                if two or (more and row['deferred']):
                    self.cc['no_named' if two else 'tail_named'] += 1
                    head = no_text(two) if two else row['answer'].replace(C1.T_DEFER, '')
                    left, named = (self._left((two['rest'] if two else []) + more, head), bool(more) or not rest)
                    row.update(answer=head + ('' if named and (not left) else tail_text(left) if named else C1.T_DEFER), deferred=True)
                    self.turns[-1] = (q, row['answer'])
                    return row
                skip = unsaid(main, row['answer'].replace(C1.T_DEFER, '')) if d.get('cert') == 'read' and (not rest) else []
                if skip:
                    self.cc['unsaid_named'] += 1
                    row.update(answer=row['answer'].replace(C1.T_DEFER, '') + tail_text(skip), deferred=True)
                    self.turns[-1] = (q, row['answer'])
                    return row
                if row['deferred'] and (not rest) and (d.get('polarity') == 'value') and (len(b) == 1) and (not C1.TAIL_YN.search(main)) and (not re.search('\\bvà\\b|,', main)) and SLOT_CUE.get(b[0][1]) and SLOT_CUE[b[0][1]].search(main):
                    self.cc['choice_complete'] += 1
                    row.update(answer=row['answer'].replace(C1.T_DEFER, ''), deferred=False)
                    self.turns[-1] = (q, row['answer'])
                return row
            self.cc['refocus_' + str(why)] += 1
            self.cc['first_idea'] += bool(fi)
            row = super().ask(fi['q'] if fi else q1, test, expect)
            ans, pol = (row['answer'].replace(C1.T_DEFER, ''), row['decision'].get('polarity'))
            hd = self._absent_circ(fi['a'], fi['rest']) if fi and ans == C1.T_NO and (not rest) else None
            if ans == C1.T_NO and NORMAL_Q.search(fi['q'] if fi else q1) or hd:
                self.cc['absent_circ' if hd else 'normal'] += 1
                left = [] if hd else fi['rest'] if fi else []
                ans = no_text({**fi, 'a': hd}) if hd else T_NORMAL + (tail_text(left) if left else C1.T_DEFER if rest else '')
                row.update(question=q, main=main, rest=rest, norm=ninfo, answer=ans, deferred=bool(left or rest), cert2_focus={'why': why, 'asked': fi['q'] if fi else q1, 'rest': left})
                self.turns[-1] = (q, ans)
                return row
            nm = fi or (first_idea(q1, least=1) if ans == C1.T_NO else None)
            if nm and ans == C1.T_NO:
                ans = no_text(nm)
                left = [] if fi else self._left(nm['rest'], ans)
                ans = ans if fi else self._whole(ans, nm['rest'], left)
                ans += tail_text(left) if left else ''
            elif fi and pol == 'unsure' and (ans == C1.T_UNSURE):
                ans = f"Dạ, {_low(fi['a'])} thì tôi không để ý."
            defer = bool(fi) or bool(rest) or row['deferred'] or ('hỏi riêng' in ans)
            if defer and pol != 'clarify_vote' and ('hỏi riêng' not in ans):
                more = rest_names(rest)
                left = (fi['rest'] if fi else []) + more
                todo = self._left(left, ans)
                ans = self._whole(ans, left, todo)
                ans += C1.T_DEFER if not left or bool(rest) != bool(more) else tail_text(todo) if todo else ''
            row.update(question=q, main=main, rest=rest, norm=ninfo, answer=ans, deferred=defer, cert2_focus={'why': why, 'asked': fi['q'] if fi else q1, 'rest': fi['rest'] if fi else []})
            self.turns[-1] = (q, ans)
            return row

        def _names_symptom(self, q: str) -> bool:
            here = set().union(*[self.item_cores.get(it['item_id']) or set() for it in self.items if it.get('present') and it.get('domain') == 'symptom'])
            return bool(set(self.c.link(q)) & here) and (not any((a.search(q) for a, _ in DIS.values()))) and (not HIST_GENERIC.search(re.sub('\\btiền (?:sử|căn)\\b', '', q, flags=re.I)))

        def ask(self, q: str, test: str='', expect: dict | None=None) -> dict:
            q0 = ' '.join(unicodedata.normalize('NFC', q).split())
            q1, did = typed(q0, self.own_text)
            row = self._ask_typed(q1, test, expect)
            for k in did:
                self.cc['l8_' + k] += 1
            fw = foreign(q1, self.own_text)
            if fw and (not row.get('category')) and (row['decision'].get('polarity') in ('no', 'value', 'unsure')) and (row['answer'] in ('Dạ không.', 'Dạ, không.') or any((re.search(f'\\b{re.escape(w)}\\b', row['answer'], re.I) for w in fw))):
                self.cc['l8_unknown_word'] += 1
                row['decision'].update(polarity='clarify', cert='unknown_word', says=[], basis=[])
                row.update(answer=T_FOREIGN, deferred=False)
                self.turns[-1] = (self.turns[-1][0], T_FOREIGN)
            if did:
                row['typed'] = {'did': did, 'text': q1}
            row['question'] = q0
            return row

        def _ask_typed(self, q: str, test: str='', expect: dict | None=None) -> dict:
            t0 = time.time()
            self._raw = as_question(' '.join(q.split()))
            main, rest, ninfo = C1.normalize(self._raw)
            main, rest = whole_choice(self._raw, main, rest)
            d = respond(self.led2, main, lambda ql: r10l3.allergy_head(PE, ql)) or life(self.life, main)
            if d and d.get('topic') == 'history' and self._names_symptom(main):
                self.cc['l7_hist_symptom'] += 1
                cs = set(self.c.link(main))
                past = [(it['item_id'], (s.get('parts') or [s['say']])[0].strip().rstrip('.')) for it in self.items if it.get('present') and it.get('domain') == 'symptom' and cs & set(self.item_cores.get(it['item_id']) or ()) for s in it.get('slots') or [] if s['slot'] == 'frequency' and re.search('\\b(?:trước đây|từng|lần trước|hồi trước|lần đầu)\\b', s.get('say') or '', re.I)][:2]
                d = {'basis': [[i, 'frequency'] for i, _ in past], 'polarity': 'value', 'says': [x for _, x in past], 'tail': None, 'lead': None, 'world_rule': None, 'cert': 'l7_past', 'topic': 'history', 'defer': False} if past else None
            if d and d.get('topic') == 'impact':
                cs = set(self.c.link(re.split('\\bảnh hưởng\\b', main, maxsplit=1, flags=re.I)[0]))
                named = [it for it in self.items if it.get('present') and cs & set(self.item_cores.get(it['item_id']) or ())]
                if cs and d['basis'][0][0] not in {it['item_id'] for it in named}:
                    self.cc['l8_impact_named'] += 1
                    hit = [(it['item_id'], (s.get('parts') or [s['say']])[0].strip().rstrip('.')) for it in named for s in it.get('slots') or [] if s['slot'] == 'functional_impact' and s.get('say')][:1]
                    d = dict(d, basis=[[hit[0][0], 'functional_impact']], says=[hit[0][1]]) if hit else None
            m8 = EVENT_MED.search(main) if d is None and re.search('\\b(?:biến cố|sự kiện|chuyện|việc) (?:gì|nào)\\b', main, re.I) else None
            self._event = bool(m8)
            if m8:
                self.cc['l7_event'] += 1
                main = main[:m8.start()] + main[m8.end():]
            if d is None:
                self.cc['ledger2_pass'] += 1
                row = self._tidy(q, main, rest, self._through_c1(q, main, rest, ninfo, test, expect))
                if row['decision'].get('cert') == 'absent_wh':
                    says = row['decision']['says'][0]
                    more = bool(set(self.c.link(' '.join(rest))) - set(self.c.link(says)))
                    row.update(answer=f'Dạ, {_low(says)}.' + (C1.T_DEFER if more else ''), deferred=more)
                    self.turns[-1] = (q, row['answer'])
                row['engine'] = PATIENT_VER
                return row
            self.cc['ledger2_' + d['topic']] += 1
            named = d.get('named_rest') or []
            defer = bool(rest) or d['defer'] or bool(named)
            ans = answer_text(d)
            if d['polarity'] == 'no' and (not d['says']) and defer:
                ans = NO_TEXT.get(d['topic'], ans)
            it_ids = {b[0] for b in d['basis'] if b[0] in self.by_id}
            r = {'kind': 'category', 'domain': d['topic'], 'items': sorted(it_ids), 'slots': ['presence'], 'by': 'rule', 'rule': 'CERT2_LEDGER_' + d['topic'], 'llm': None, 'q': main, 'yn': bool(PE.YN.search(main)), 'layers': ['code']}
            g = self.gates(ans, {**d, 'says': d['says']}, it_ids, main) | {'retry': False, 'fallback': False, 'closed': True}
            if g.get('forbidden'):
                self.cc['leak_blocked'] += 1
                ans = C1.T_LEAK_SAFE
            if defer:
                more = rest_names(rest)
                ans += tail_text(named + more) if (named or more) and bool(more) == bool(rest) else C1.T_DEFER
                self.cc['deferred'] += 1
            d['content_hash'] = PE.chash(d['basis'], d['polarity'], d['says'])
            d['decided_by'] = 'code'
            if r['items']:
                self.last_item = r['items'][0]
            if d['polarity'] == 'value':
                self.disclosed |= it_ids
            self.turns.append((q, ans))
            row = {'profile_id': self.p['profile_id'], 'turn': len(self.turns), 'test': test, 'question': q, 'main': main, 'rest': rest, 'norm': ninfo, 'category': d['topic'], 'route': r, 'decision': d, 'gates': g, 'answer': ans, 'deferred': defer, 'engine': PATIENT_VER, 'parts': self.CERT_PARTS + ('ledger2',), 'disclosed': sorted(self.disclosed), 'expect': expect, 'ms': int(1000 * (time.time() - t0))}
            self.log.append(row)
            return row
    return PatientCert2


def patient_class(E, near: dict, parts: tuple = PARTS):
    """(kit) Lớp người bệnh cert-2 trên engine kit `E` (r10L-2): r10L-3 = lớp con với `_domain` của bản vá; `forbidden` (tên vàng BĂM) truyền xuống engine."""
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
