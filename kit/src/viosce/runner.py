"""Run a doctor agent over a ViOSCE split: concurrency, append-only ``episodes.jsonl`` (one line per case), resume, config-hash guard, manifest.

Run directory:
  run.json        manifest — kit / simulator / dataset versions, config + config hash, endpoints, model ids, seed, case ids, "custom" reasons,
                track ("standard" | "guarded (experimental)") and the patient guard (id · GUARD_TID · code sha256)
  episodes.jsonl  one JSON line per finished case (status ok | error); a re-run skips cases whose LAST line is ok and retries the others
  predictions.jsonl / scores.json   written by `viosce score`
Changing anything that defines the run (models, decoding, budget, simulator, doctor prompts) changes the config hash ⇒ resuming is refused; use a
new directory.
"""
from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .env import Ask, Diagnose, ViOSCEEnv, canonical
from .llm import InfraError
from .scoring import last_episodes
from .version import DATASET_VERSION, KIT_VERSION, MAX_QUESTIONS, OFFICIAL_PATIENT, SIMULATOR_VERSION


def select_ids(ids: list, order: str = "sorted", ids_file: str | None = None, limit: int | None = None) -> list:
    """``order``: "sorted" or "sha256:<salt>" (ids ordered by sha256(salt + profile_id), e.g. the prereg's fixed subsets)."""
    if ids_file:
        want = [x.strip() for x in Path(ids_file).read_text(encoding="utf-8").split() if x.strip()]
        unknown = [x for x in want if x not in set(ids)]
        if unknown:
            raise SystemExit(f"{len(unknown)} ids not in this split, e.g. {unknown[:3]}")
        out = want
    elif order.startswith("sha256:"):
        salt = order[len("sha256:"):]
        out = sorted(ids, key=lambda p: hashlib.sha256((salt + p).encode("utf-8")).hexdigest())
    else:
        out = sorted(ids)
    return out[:limit] if limit else out


GUARDED_TRACK = "guarded (experimental)"


def patient_guard_config(mode: str | None) -> dict | str:
    """"off", hoặc mô tả lớp bọc (id · GUARD_TID · sha256 mã nguồn guard) — nằm trong cấu hình ⇒ trong băm cấu hình."""
    if not mode:
        return "off"
    from .guard import describe
    d = describe()
    if d["id"] != mode:
        raise ValueError(f"guard {mode!r} is not shipped in this kit (available: {d['id']})")
    return d


def run_track(cfg: dict) -> str:
    """Nhãn bảng: "standard" hoặc "guarded (experimental)" — lớp bọc KHÔNG làm lượt chạy thành "custom", nhưng số được báo riêng."""
    return GUARDED_TRACK if cfg.get("patient_guard") not in (None, "off") else "standard"


def config_hash(cfg: dict) -> str:
    return hashlib.sha256(canonical(cfg).encode("utf-8")).hexdigest()[:16]


def probe_patient_model(client) -> dict:
    """Ask the patient endpoint which weights it serves (vLLM reports the source repo in `root`)."""
    try:
        ms = client._client().models.list()
        for m in ms.data:
            if getattr(m, "id", None) == client.cfg.model:
                return {"id": m.id, "root": getattr(m, "root", None)}
        return {"id": None, "root": None, "served": [getattr(m, "id", None) for m in ms.data]}
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


class Runner:
    def __init__(self, dataset, doctor_factory, patient_client, doctor_client=None, *, out_dir: str, run_config: dict, budget: int = MAX_QUESTIONS,
                 guard=None, signer=None, variant: str = "default", demographics_preamble: bool = False, seed: int = 0, endpoints: dict | None = None,
                 patient_guard: str | None = None, simulator: str | None = None):
        if patient_guard not in (None, "off", "v3"):
            raise ValueError(f"patient_guard must be off or v3, got {patient_guard!r}")
        self.patient_guard = None if patient_guard in (None, "off") else patient_guard
        self.ds, self.mk_doctor, self.pc, self.dc = dataset, doctor_factory, patient_client, doctor_client
        self.out, self.budget, self.guard, self.signer, self.variant = Path(out_dir), budget, guard, signer, variant
        self.demo, self.seed, self.endpoints = demographics_preamble, seed, endpoints or {}
        self.simulator = simulator or SIMULATOR_VERSION      # 2.0.0-rc (16/12): người bệnh cert-1 chọn bằng --simulator; mặc định giữ ⇒ băm cấu hình lượt cũ không đổi
        self.cfg = {"kit_version": KIT_VERSION, "simulator_version": self.simulator, "simulator_variant": variant,
                    "dataset_version": DATASET_VERSION, "dataset_files_ok": dataset.is_official(), "split": dataset.split, "budget": budget,
                    "demographics_preamble": demographics_preamble, "seed": seed, "guard": getattr(guard, "__name__", None) if guard else "pass",
                    **run_config}
        if self.patient_guard:                                   # chỉ khi BẬT ⇒ băm cấu hình của lượt chạy không bọc giữ nguyên như kit trước
            self.cfg["patient_guard"] = patient_guard_config(self.patient_guard)
        self.hash = config_hash(self.cfg)
        self.lock = threading.Lock()

    def custom_reasons(self, probe: dict | None) -> list:
        r = []
        if not self.cfg["dataset_files_ok"]:
            r.append("dataset files differ from the pinned snapshot")
        if self.simulator != SIMULATOR_VERSION:
            r.append(f"simulator {self.simulator}")
        if self.variant != OFFICIAL_PATIENT["simulator_variant"]:
            r.append(f"simulator variant {self.variant}")
        if self.budget != MAX_QUESTIONS:
            r.append(f"budget {self.budget}")
        if self.demo:
            r.append("demographics preamble")
        p = self.cfg.get("patient") or {}
        if p.get("offline"):
            r.append("offline patient (smoke test)")
        elif probe is not None and probe.get("root") != OFFICIAL_PATIENT["model_repo"]:
            r.append(f"patient model {probe.get('root') or probe.get('id') or 'unknown'} (official: {OFFICIAL_PATIENT['model_repo']})")
        if p.get("temperature", 0.0) != 0.0:
            r.append("patient temperature ≠ 0")
        if self.guard is not None:
            r.append("non-default guard")
        return r

    def manifest(self, case_ids: list, probe: dict | None) -> dict:
        mp = self.out / "run.json"
        old = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else None
        if old and old.get("config_hash") != self.hash:
            diff = {k: (old.get("config", {}).get(k), self.cfg.get(k)) for k in set(old.get("config", {})) | set(self.cfg)
                    if old.get("config", {}).get(k) != self.cfg.get(k)}
            raise SystemExit(f"refusing to resume {self.out}: config hash {old.get('config_hash')} ≠ {self.hash}; changed: {json.dumps(diff, ensure_ascii=False)[:600]}"
                             "\nUse a new --out directory.")
        ids = list(dict.fromkeys((old or {}).get("case_ids", []) + list(case_ids)))
        m = {"kit_version": KIT_VERSION, "simulator_version": self.simulator, "dataset_version": DATASET_VERSION, "config_hash": self.hash,
             "track": run_track(self.cfg), "patient_guard": self.cfg.get("patient_guard", "off"),
             "config": self.cfg, "patient": {**(self.cfg.get("patient") or {}), "served": probe, "official": OFFICIAL_PATIENT},
             "doctor": self.cfg.get("doctor"), "endpoints": self.endpoints, "case_ids": ids,
             "custom_reasons": sorted(set((old or {}).get("custom_reasons", []) + self.custom_reasons(probe))),
             "created": (old or {}).get("created") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        self.out.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return m

    def _append(self, rec: dict):
        with self.lock, (self.out / "episodes.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def run_case(self, pid: str) -> dict:
        pc = self.pc.child()
        dc = self.dc.child() if self.dc is not None else None
        doctor = self.mk_doctor(dc)
        env = ViOSCEEnv(self.ds, pc, self.budget, self.guard, self.signer, self.variant, self.hash, self.demo, patient_guard=self.patient_guard,
                        simulator=self.simulator)
        t0, rec, protocol_violations = time.time(), None, 0
        try:
            obs, _ = env.reset(seed=self.seed, options={"profile_id": pid})
            doctor.reset(obs)
            while True:
                a = doctor.act(obs)
                if obs.get("must_diagnose") and not isinstance(a, Diagnose):
                    protocol_violations += 1
                    a = Diagnose([])
                if not isinstance(a, (Ask, Diagnose)):
                    raise TypeError(f"doctor returned {type(a).__name__}")
                obs, _r, term, _trunc, _info = env.step(a)
                if term:
                    break
            rec = {**env.episode_record(), "status": "ok"}
        except InfraError as e:
            rec = {**(env.episode_record() if env.patient else {"profile_id": pid}), "status": "error", "error_kind": "infra", "error": str(e)[:500]}
        except Exception as e:  # noqa: BLE001
            rec = {**(env.episode_record() if env.patient else {"profile_id": pid}), "status": "error", "error_kind": "exception",
                   "error": f"{type(e).__name__}: {e}"[:500], "traceback": traceback.format_exc()[-2000:]}
        rec.update({"profile_id": pid, "doctor": doctor.name, "doctor_stats": doctor.stats(), "protocol_violations": protocol_violations,
                    "usage": {"doctor": dc.usage.as_dict() if dc is not None else {}, "patient": pc.usage.as_dict()},
                    "patient_choice_mode": getattr(pc, "choice_mode", None), "seconds": round(time.time() - t0, 2), "kit_version": KIT_VERSION})
        self._append(rec)
        return rec

    def run(self, case_ids: list, concurrency: int = 4, probe: dict | None = None, quiet: bool = False) -> dict:
        self.manifest(case_ids, probe)
        done = {pid for pid, e in last_episodes(self.out / "episodes.jsonl").items() if e.get("status") == "ok"}
        todo = [p for p in case_ids if p not in done]
        n_ok = n_err = 0
        if not quiet:
            print(f"[viosce] {len(case_ids)} cases · {len(done & set(case_ids))} already done · {len(todo)} to run · config {self.hash}", file=sys.stderr)
        with ThreadPoolExecutor(max(1, concurrency)) as ex:
            futs = {ex.submit(self.run_case, p): p for p in todo}
            for i, f in enumerate(as_completed(futs), 1):
                r = f.result()
                n_ok += r["status"] == "ok"
                n_err += r["status"] != "ok"
                if not quiet:
                    print(f"[viosce] {i}/{len(todo)} {r['profile_id']} {r['status']} q={r.get('n_questions')} {r.get('error', '')[:120]}", file=sys.stderr)
        modes = {getattr(self.pc, "choice_mode", None)}
        if modes - {"structured_outputs", "offline"}:
            m = json.loads((self.out / "run.json").read_text(encoding="utf-8"))
            m["custom_reasons"] = sorted(set(m["custom_reasons"]) | {f"patient choice decoding fell back to {self.pc.choice_mode}"})
            (self.out / "run.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return {"ran": len(todo), "ok": n_ok, "error": n_err, "config_hash": self.hash}
