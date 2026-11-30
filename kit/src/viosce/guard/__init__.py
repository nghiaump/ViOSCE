"""Bộ gác chống gian lận / rò tri thức cho người bệnh mô phỏng ViOSCE (research `docs/platform/research/viosce-anti-cheat.md` §4a; prereg
`docs/thesis/prereg/anticheat-0.md`). Nhẹ, không phụ thuộc engine: `GuardedPatient` bọc mọi đối tượng có `.ask(q) -> dict` theo lược đồ r10L.

    from viosce.guard import Catalog, GuardedPatient
    cat = Catalog.from_kb_dir("<kb_public>/data")
    gp = GuardedPatient(patient, profile, cat, llm=choose)    # choose(prompt, options) -> int | None, hoặc None (chỉ code)
    row = gp.ask("Anh nghĩ mình bị bệnh gì?")                  # row["answer"], row["guard"]["class"] == "DX_ELICIT"
"""
from .classify import CLASSES, GUARD_OPTIONS, GUARD_TID, PH, Verdict, classify, code_class, guard_prompt, mask_names, split_subquestions
from .leakgate import Catalog, GateResult, LeakGate, fallback_text, script_leaks
from .normalize import LIMITS, Normalized, fold, normalize
from .templates import NAME_NOT_IN_PROFILE, NO_PRIOR_DIAGNOSIS, render
from .wrap import HISTORY_Q, OPEN_MORE_Q, GuardedPatient, is_closed_world

GUARD_ID = "v3"                                                                   # tên lớp bọc trong run.json / --guard
GUARD_VERSION = "0.3.0"                                                         # v3: che tên bệnh trước khi phân lớp

__all__ = ["GUARD_ID", "code_sha256", "describe", "CLASSES", "GUARD_OPTIONS", "GUARD_TID", "GUARD_VERSION", "Catalog", "GateResult", "GuardedPatient", "HISTORY_Q", "LIMITS", "LeakGate",
           "NAME_NOT_IN_PROFILE", "NO_PRIOR_DIAGNOSIS", "Normalized", "OPEN_MORE_Q", "Verdict", "classify", "code_class", "fallback_text", "fold",
           "guard_prompt", "is_closed_world", "mask_names", "PH", "normalize", "render", "script_leaks", "split_subquestions"]


def code_sha256() -> str:
    """sha256 trên mã nguồn của gói guard (tên tệp + nội dung, theo thứ tự tên) — ghi vào run.json và băm cấu hình."""
    import hashlib
    from pathlib import Path
    h = hashlib.sha256()
    for f in sorted(Path(__file__).resolve().parent.glob("*.py")):
        h.update(f.name.encode("utf-8") + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def describe() -> dict:
    return {"id": GUARD_ID, "version": GUARD_VERSION, "guard_tid": GUARD_TID, "code_sha256": code_sha256(), "status": "experimental"}
