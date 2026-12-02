"""Load a ViOSCE snapshot (local directory, or the gated HF dataset through `huggingface_hub` if installed).

Separation of what each side may read:
  * the PATIENT receives ``patient_view(profile_id)`` (persona / opening / items, no ``key``) and the gold name only as hashed phrases
    (``forbidden(profile_id)``) for its 'never name the diagnosis' gate;
  * the DOCTOR receives the opening statement only (through the environment) plus the public catalog / question bank;
  * gold labels (``case_metadata``) are read by scoring only.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from .version import DATASET_FILES, DATASET_REPO, DATASET_VERSION


def read_jsonl(p: Path) -> list:
    with Path(p).open(encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with Path(p).open("rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def resolve_root(data: str | None = None, revision: str | None = None) -> Path:
    """Local snapshot dir: ``--data`` · $VIOSCE_DATA · the current directory or ``./ViOSCE`` · the kit's parent directory when the kit is installed
    in place (``pip install -e``) inside the dataset repo; otherwise download from the Hub (requires `huggingface_hub` and an accepted access request)."""
    cands = [data, os.environ.get("VIOSCE_DATA"), os.getcwd(), os.path.join(os.getcwd(), "ViOSCE")]   # 1.1.0: a plain `pip install ./kit` lives in the venv
    here = Path(__file__).resolve()
    cands += [str(p) for p in list(here.parents)[2:5]]                     # <repo>/kit/src/viosce/data.py ⇒ <repo>
    for c in cands:
        if c and (Path(c) / "profiles" / "dev.jsonl").exists() and (Path(c) / "data" / "diseases.jsonl").exists():
            return Path(c).resolve()
    if data and not str(data).startswith("hf://"):
        raise SystemExit(f"no ViOSCE snapshot at {data!r} (expected profiles/dev.jsonl and data/diseases.jsonl)")
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        raise SystemExit("no local snapshot found: pass --data <dir> or `pip install huggingface_hub` (and accept the dataset's access conditions)")
    repo = str(data)[5:] if data and str(data).startswith("hf://") else DATASET_REPO
    p = snapshot_download(repo_id=repo, repo_type="dataset", revision=revision,
                          allow_patterns=["profiles/*.jsonl", "profiles/*.txt", "leaderboard/*.jsonl", "data/*.jsonl", "evaluate.py", "SHA256SUMS", "README.md", "LICENSE"])
    return Path(p)


class Dataset:
    def __init__(self, root: Path, split: str = "dev"):
        self.root, self.split = Path(root), split
        prof = self.root / "profiles" / f"{split}.jsonl"
        if not prof.exists():
            raise SystemExit(f"split {split!r} is not in this snapshot (held-out splits are run by the maintainers)")
        self._profiles = {p["profile_id"]: p for p in read_jsonl(prof)}
        self._meta = {m["profile_id"]: m for m in read_jsonl(self.root / "profiles" / f"{split}_metadata.jsonl")}
        self.ids = sorted(self._profiles)
        self._diseases = None
        self._names = None
        self._bank = None

    # ── verification ────────────────────────────────────────────────
    def verify(self) -> dict:
        out = {}
        for rel, want in DATASET_FILES.items():
            p = self.root / rel
            out[rel] = "missing" if not p.exists() else ("ok" if sha256_file(p) == want else "differs")
        return out

    def is_official(self) -> bool:
        return all(v == "ok" for v in self.verify().values())

    def describe(self) -> dict:
        v = self.verify()
        return {"dataset_version_expected": DATASET_VERSION, "split": self.split, "n_profiles": len(self.ids),
                "files_ok": all(x == "ok" for x in v.values()), "files": v}

    # ── patient side ────────────────────────────────────────────────
    def patient_view(self, pid: str) -> dict:
        from .patient.sim import patient_view
        return patient_view(self._profiles[pid])

    def forbidden(self, pid: str) -> list:
        from .patient.sim import forbidden_phrases
        m = self._meta.get(pid) or {}
        return forbidden_phrases([m.get("gold_name_vi") or ""], pid)

    # ── doctor side (public) ────────────────────────────────────────
    def opening_hint(self, pid: str) -> dict:
        return {"profile_id": pid}

    def diseases(self) -> dict:
        if self._diseases is None:
            self._diseases = {d["disease_id"]: d for d in read_jsonl(self.root / "data" / "diseases.jsonl")}
        return self._diseases

    def disease_names(self) -> list:
        if self._names is None:
            self._names = read_jsonl(self.root / "data" / "disease_names.jsonl")
        return self._names

    def guard_catalog(self):
        """Danh mục cho lớp bọc chống gian lận (tên bệnh, tên triệu chứng) — chỉ dữ liệu công khai, không đọc nhãn."""
        if getattr(self, "_guard_cat", None) is None:
            from .guard import Catalog
            self._guard_cat = Catalog.from_kb_dir(self.root / "data")
        return self._guard_cat

    def question_bank(self) -> "QuestionBank":
        if self._bank is None:
            self._bank = QuestionBank(self.root)
        return self._bank

    # ── scoring side ────────────────────────────────────────────────
    def metadata(self, pid: str) -> dict:
        return self._meta[pid]


class QuestionBank:
    """Read-only access to the ViOSCE question bank (``question_sets`` + ``questions``). Agents may ask bank questions or free text — the patient
    only ever sees the text, so both are treated identically; pass ``Ask(text, source=f"bank:{question_id}")`` to log where a question came from."""

    def __init__(self, root: Path, include_inactive: bool = False):
        self.sets = {s["set_id"]: s for s in read_jsonl(Path(root) / "data" / "question_sets.jsonl")}
        qs = read_jsonl(Path(root) / "data" / "questions.jsonl")
        self._all = {q["question_id"]: q for q in qs}
        self.questions = [q for q in qs if include_inactive or q.get("status", "active") == "active"]
        self._by_set: dict = {}
        for q in self.questions:
            self._by_set.setdefault(q["set_id"], []).append(q)
        self._set_of_symptom = {s["symptom_id"]: sid for sid, s in self.sets.items() if s.get("set_type") == "symptom" and s.get("symptom_id")
                                and (include_inactive or s.get("status", "active") == "active")}

    def get(self, question_id: str) -> dict | None:
        return self._all.get(question_id)

    def set_for_symptom(self, symptom_id: str) -> dict | None:
        sid = self._set_of_symptom.get(symptom_id)
        return self.sets.get(sid) if sid else None

    def list(self, symptom_id: str | None = None, set_id: str | None = None, axis: str | None = None, section: str | None = None) -> list[dict]:
        if symptom_id is not None:
            set_id = self._set_of_symptom.get(symptom_id)
            if set_id is None:
                return []
        pool = self._by_set.get(set_id, []) if set_id is not None else self.questions
        return [q for q in pool if (axis is None or q.get("axis") == axis) and (section is None or q.get("section") == section)]

    def general_sets(self) -> list[dict]:
        return [s for s in self.sets.values() if s.get("set_type") != "symptom" and s.get("status", "active") == "active"]


def load_dataset(data: str | None = None, split: str = "dev", revision: str | None = None) -> Dataset:
    return Dataset(resolve_root(data, revision), split)
