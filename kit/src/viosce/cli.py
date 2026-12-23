"""`viosce` command line: check · run · score · compare · fidelity · submit."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .version import DATASET_VERSION, HOSTED_PATIENT, KIT_VERSION, MAX_QUESTIONS, OFFICIAL_PATIENT, SIMULATOR_FILES, SIMULATOR_VERSION

PKG = Path(__file__).resolve().parent


def _p(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def _role(a, role: str):
    from .llm import RoleClient, RoleConfig
    url, model = getattr(a, f"{role}_base_url"), getattr(a, f"{role}_model")
    # 1.1.0: the patient never falls back to $OPENAI_API_KEY (a doctor's API key must not be sent to a patient endpoint)
    key = getattr(a, f"{role}_api_key", None) or os.environ.get(f"VIOSCE_{role.upper()}_API_KEY") or \
        (os.environ.get("OPENAI_API_KEY") if role == "doctor" else None) or "EMPTY"
    extra = json.loads(getattr(a, f"{role}_extra_body", None) or "{}")
    seed = getattr(a, f"{role}_seed", None)
    return RoleClient(RoleConfig(base_url=url, model=model, api_key=key, temperature=getattr(a, f"{role}_temperature", 0.0), seed=seed,
                                 timeout=a.timeout, extra_body=extra, token_param=getattr(a, f"{role}_token_param", None) or "max_tokens"), role)


def _hosted(a) -> None:
    """--patient-hosted: the official patient hosted by the maintainers (key: VIOSCE_PATIENT_API_KEY, from the ViOSCE Playground Space)."""
    if getattr(a, "patient_hosted", False):
        a.patient_base_url = a.patient_base_url or HOSTED_PATIENT["base_url"]
        a.patient_model = a.patient_model or HOSTED_PATIENT["model"]
        if not (a.patient_api_key or os.environ.get("VIOSCE_PATIENT_API_KEY")):
            raise SystemExit(f"--patient-hosted needs a patient API key: get one at {HOSTED_PATIENT['keys']} and set VIOSCE_PATIENT_API_KEY")


def _patient_client(a):
    from .llm import HashClient, ScriptedClient
    if getattr(a, "patient_offline", None):
        return {"scripted": ScriptedClient, "hash": HashClient}[a.patient_offline](), {"offline": a.patient_offline}
    _hosted(a)
    if not (a.patient_base_url and a.patient_model):
        raise SystemExit("set --patient-base-url and --patient-model (official patient: see README), or --patient-offline for a smoke test")
    c = _role(a, "patient")
    return c, {**c.cfg.public(), "choice_decoding": "structured_outputs"}


def cmd_check(a) -> int:
    from .data import load_dataset, sha256_file
    ds = load_dataset(a.data, a.split)
    sim = {rel: ("ok" if sha256_file(PKG / rel) == want else "differs") for rel, want in SIMULATOR_FILES.items()}
    from .patient import sim as S
    S.context("default")
    rep = {"kit_version": KIT_VERSION, "simulator_version": SIMULATOR_VERSION, "dataset_version": DATASET_VERSION, "dataset_root": str(ds.root),
           "dataset": ds.describe(), "simulator_files": sim, "official_patient": OFFICIAL_PATIENT}
    ok = rep["dataset"]["files_ok"] and all(v == "ok" for v in sim.values())
    _hosted(a)
    if a.patient_base_url:
        from .runner import probe_patient_model
        c = _role(a, "patient")
        rep["patient_endpoint"] = probe_patient_model(c)
        try:
            # The prompt invites the free answer "1"; the allowed labels are two codes that no free answer contains. A label in the reply therefore proves
            # that the server enforces the constraint; a server that silently ignores the field returns "1" (out of the list). The hosted patient only
            # accepts labels listed in the prompt and is known to enforce them, so it gets the plain form.
            labels = ["0", "1"] if a.patient_base_url.rstrip("/") == HOSTED_PATIENT["base_url"] else ["QX", "ZK"]
            got = c.choose("Chọn mã 1.\n0. không\n1. có\nMã:", labels)
            rep["patient_endpoint"]["choice_probe"] = {"answer": got, "mode": c.choice_mode, "constrained": c.choice_mode == "structured_outputs" and got in labels}
        except Exception as e:  # noqa: BLE001
            rep["patient_endpoint"]["choice_probe"] = {"error": f"{type(e).__name__}: {e}"[:300]}
        rep["patient_endpoint"]["official"] = rep["patient_endpoint"].get("root") == OFFICIAL_PATIENT["model_repo"] and \
            rep["patient_endpoint"].get("choice_probe", {}).get("constrained", False)
    rep["ok"] = ok
    _p(rep)
    return 0 if ok else 1


def _doctor_factory(a, ds):
    from .agents import BankDoctor, LLMDoctor, NoQuestionDoctor, RandomDoctor
    from .agents.names import NameResolver
    if a.doctor == "random":
        bank, dis = ds.question_bank(), ds.diseases()
        return (lambda dc: RandomDoctor(bank, dis, seed=a.seed)), None
    if not (a.doctor_base_url and a.doctor_model):
        raise SystemExit("set --doctor-base-url and --doctor-model for the LLM doctor")
    dc = _role(a, "doctor")
    res = NameResolver(ds.diseases(), ds.disease_names())
    if a.doctor == "no-question":
        return (lambda c: NoQuestionDoctor(c, res)), dc
    if a.doctor == "bank":
        bank = ds.question_bank()
        return (lambda c: BankDoctor(c, res, bank, decide_tokens=a.doctor_decide_tokens)), dc
    return (lambda c: LLMDoctor(c, res, ask_tokens=a.doctor_ask_tokens, decide_tokens=a.doctor_decide_tokens)), dc


def cmd_run(a) -> int:
    from .data import load_dataset
    from .runner import Runner, probe_patient_model, select_ids
    ds = load_dataset(a.data, a.split)
    if a.subset == "lite":                                                    # ViOSCE-Lite 100 (dataset ≥ 0.11): fixed subset of dev shipped in the snapshot
        if a.split != "dev" or a.ids_file or a.limit:
            raise SystemExit("--subset lite works on --split dev only, without --ids-file / --limit")
        lf = Path(ds.root) / "profiles" / "lite_ids.txt"
        if not lf.exists():
            raise SystemExit("this snapshot has no profiles/lite_ids.txt (ViOSCE-Lite ships with dataset 0.11 and later)")
        a.ids_file = str(lf)
    ids = select_ids(ds.ids, a.order, a.ids_file, a.limit)
    if a.doctor_no_seed:
        a.doctor_seed = None                                                 # some hosted APIs reject `seed`
    elif a.doctor_seed is None:
        a.doctor_seed = a.seed
    pc, pcfg = _patient_client(a)
    mk, dc = _doctor_factory(a, ds)
    dcfg = mk(dc).config()
    endpoints = {"patient": a.patient_base_url, "doctor": a.doctor_base_url}
    r = Runner(ds, mk, pc, dc, out_dir=a.out, run_config={"patient": pcfg, "doctor": dcfg}, budget=a.budget, variant=a.variant,
               demographics_preamble=a.demographics_preamble, seed=a.seed, endpoints=endpoints, patient_guard=a.guard, simulator=a.simulator)
    if a.dry_run:
        from .runner import run_track
        _p({"dry_run": True, "cases": len(ids), "first_cases": ids[:5], "config_hash": r.hash, "track": run_track(r.cfg), "config": r.cfg,
            "endpoints": endpoints, "out": a.out})
        return 0
    probe = None if pcfg.get("offline") else probe_patient_model(pc)
    if a.no_patient_memo:
        _p(r.run(ids, a.concurrency, probe))
        return 0
    from .memo import Memo, MemoClient
    meta = {"simulator": r.simulator, "patient_model": (probe or {}).get("root") or pcfg.get("offline")}
    shipped = Path(ds.root) / "simulator" / f"memo_{r.simulator}.jsonl.gz"        # answers recorded by the maintainers (2.0.0+), if this snapshot has them
    official = (probe or {}).get("root") == OFFICIAL_PATIENT["model_repo"]
    memo = Memo(Path(a.out) / "patient_memo.jsonl", [*([shipped] if official and shipped.exists() else []), *a.patient_memo], meta)
    r.pc = MemoClient(pc, memo)
    rep = r.run(ids, a.concurrency, probe)
    mp = Path(a.out) / "run.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    m["patient_memo"] = memo.stats()
    mp.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    _p({**rep, "patient_memo": memo.stats()})
    return 0


def cmd_replay(a) -> int:
    from .data import load_dataset
    from .memo import replay_run
    man = json.loads((Path(a.run_dir) / "run.json").read_text(encoding="utf-8"))
    ds = load_dataset(a.data, man["config"]["split"])
    shipped = Path(ds.root) / "simulator" / f"memo_{man['simulator_version']}.jsonl.gz"
    rep = replay_run(a.run_dir, ds, [*([shipped] if shipped.exists() else []), *a.patient_memo], a.concurrency)
    _p(rep)
    return 0 if rep["byte_identical"] else 1


def cmd_score(a) -> int:
    from .data import resolve_root
    from .scoring import score_run
    rep = score_run(Path(a.run_dir), resolve_root(a.data))
    s = rep["itt_full_split"]["strict"]
    if rep.get("track") and rep["track"] != "standard":
        print(f"track: {rep['track']} — patient guard {rep.get('patient_guard', {}).get('id')} on; report separately from unguarded runs", file=sys.stderr)
    print(f"strict MRR@30 {s['mrr30']:.4f} over all {rep['itt_full_split']['n_cases']} {rep['itt_full_split']['split']} cases "
          "(intention-to-treat: a case not run or without a final list scores 0)", file=sys.stderr)
    if rep["attempted_cases"]:
        print(f"strict MRR@30 {rep['attempted_cases']['strict']['mrr30']:.4f} on the {rep['attempted_cases']['n_cases']} attempted cases", file=sys.stderr)
    if rep.get("lite"):
        print(f"strict MRR@30 {rep['lite']['strict']['mrr30']:.4f} on ViOSCE-Lite ({rep['lite']['n_cases']} cases)"
              + ("" if rep.get("official_lite_score") else " — not an official Lite score"), file=sys.stderr)
    if not rep["official_score"]:
        print("not an official score: " + "; ".join(rep["custom_reasons"] + ([f"{rep['n_missing']} missing"] if rep["n_missing"] else [])
                                                 + (["subset of the split"] if rep["attempted_cases"] else [])), file=sys.stderr)
    _p({k: rep.get(k) for k in ("track", "official_score", "official_lite_score", "custom_reasons", "n_attempted", "n_ok", "n_error", "describe")} |
       {"lite_strict": {k: v for k, v in rep["lite"]["strict"].items() if k != "by_organ_system"} if rep.get("lite") else None} |
       {"strict": {k: v for k, v in rep["itt_full_split"]["strict"].items() if k != "by_organ_system"},
        "attempted_strict": {k: v for k, v in (rep["attempted_cases"] or {}).get("strict", {}).items() if k != "by_organ_system"} or None})
    return 0


def cmd_compare(a) -> int:
    from .compare import compare, table
    from .data import resolve_root
    rep = compare(Path(a.run_dir), resolve_root(a.data), a.metric)
    print(json.dumps(rep, ensure_ascii=False, indent=1) if a.json else table(rep))
    return 0


def cmd_fidelity(a) -> int:
    from . import fidelity as F
    if a.fid_cmd == "diff":
        rep = F.diff(a.ref, a.kit, a.show)
        _p(rep)
        return 0 if rep["pass_all"] else 1
    from .data import load_dataset
    ds = load_dataset(a.data, "dev")
    pc, _ = _patient_client(a)
    _p(F.replay(a.replay, ds, pc, a.out, a.variant, a.concurrency, a.simulator))
    return 0


def cmd_submit(a) -> int:
    from . import submit as S
    from .data import resolve_root
    root = resolve_root(a.data)
    if a.sub_cmd == "prepare":
        _p(S.prepare(a.run_dir, a.out, root, a.agent_name, a.agent_model, a.modified_prompts, a.notes))
        return 0
    key = Path(a.key_file).read_bytes().strip() if a.key_file else None
    rep = S.validate(a.sub_dir, root, key)
    if rep.get("track") and rep["track"] != "standard":
        print(f"track: {rep['track']}", file=sys.stderr)
    _p(rep)
    return 0 if rep["valid"] else 1


def _add_role(sp, role: str, required: bool = False):
    sp.add_argument(f"--{role}-base-url", default=None, help=f"OpenAI-compatible base URL of the {role} model (e.g. http://127.0.0.1:8000/v1)")
    sp.add_argument(f"--{role}-model", default=None, help=f"model id served at the {role} endpoint")
    sp.add_argument(f"--{role}-api-key", default=None, help=f"API key (default: $VIOSCE_{role.upper()}_API_KEY" +
                    (" or $OPENAI_API_KEY)" if role == "doctor" else "; never $OPENAI_API_KEY)"))
    sp.add_argument(f"--{role}-extra-body", default=None, help="JSON merged into every request body (e.g. '{\"chat_template_kwargs\": {\"enable_thinking\": false}}')")
    if role == "doctor":
        sp.add_argument("--doctor-temperature", type=float, default=0.0)
        sp.add_argument("--doctor-seed", type=int, default=None, help="request seed for the doctor (default: --seed)")
        sp.add_argument("--doctor-no-seed", action="store_true", help="send no seed to the doctor (for APIs that reject it)")
        sp.add_argument("--doctor-token-param", choices=["max_tokens", "max_completion_tokens"], default="max_tokens",
                        help="name of the output-length parameter sent to the doctor API (OpenAI reasoning models need max_completion_tokens)")
        sp.add_argument("--doctor-ask-tokens", type=int, default=256, help="output tokens for each question (raise it for thinking models)")
        sp.add_argument("--doctor-decide-tokens", type=int, default=512, help="output tokens for the final diagnosis list")
    if role == "patient":
        sp.add_argument("--patient-hosted", action="store_true",
                        help=f"use the official patient hosted by the maintainers ({HOSTED_PATIENT['base_url']}, model {HOSTED_PATIENT['model']}); "
                             f"key in $VIOSCE_PATIENT_API_KEY, from {HOSTED_PATIENT['keys']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="viosce", description=f"ViOSCE evaluation kit {KIT_VERSION} (simulator {SIMULATOR_VERSION}, dataset {DATASET_VERSION})")
    ap.add_argument("--version", action="version", version=f"viosce {KIT_VERSION} · simulator {SIMULATOR_VERSION} · dataset {DATASET_VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--data", default=None, help="dataset snapshot directory (default: $VIOSCE_DATA, the enclosing dataset repo, or download from the Hub)")
        sp.add_argument("--timeout", type=float, default=300.0)

    sp = sub.add_parser("check", help="verify dataset + simulator files; optionally probe the patient endpoint")
    common(sp)
    sp.add_argument("--split", default="dev")
    _add_role(sp, "patient")
    sp.set_defaults(fn=cmd_check, patient_temperature=0.0, patient_seed=None)

    sp = sub.add_parser("run", help="run a doctor agent against the simulated patients")
    common(sp)
    sp.add_argument("--split", default="dev")
    sp.add_argument("--doctor", choices=["llm", "bank", "random", "no-question"], default="llm")
    _add_role(sp, "doctor")
    _add_role(sp, "patient")
    sp.add_argument("--patient-offline", choices=["scripted", "hash"], default=None, help="offline patient LLM (smoke tests only; run is 'custom')")
    sp.add_argument("--out", required=True)
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument("--order", default="sorted", help='"sorted" or "sha256:<salt>" (fixed pseudo-random subset)')
    sp.add_argument("--ids-file", default=None)
    sp.add_argument("--subset", choices=["full", "lite"], default="full", help="lite = ViOSCE-Lite, a fixed 100-profile subset of dev")
    sp.add_argument("--concurrency", type=int, default=4)
    sp.add_argument("--seed", type=int, default=0)
    sp.add_argument("--budget", type=int, default=MAX_QUESTIONS, help=argparse.SUPPRESS)
    sp.add_argument("--variant", default="default", help=argparse.SUPPRESS)
    sp.add_argument("--demographics-preamble", action="store_true", help=argparse.SUPPRESS)
    sp.add_argument("--guard", choices=["off", "v3"], default="off",
                    help="patient-side anti-cheat layer (experimental; default off, recommended on). A guarded run is labelled 'guarded (experimental)'")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--simulator", choices=["r10L-2", "cert-1", "cert-2"], default=None,
                    help="patient simulator version (default: the kit's official one; any other version makes the run 'custom')")
    sp.add_argument("--patient-memo", action="append", default=[], metavar="FILE",
                    help="extra read-only memo table (repeatable). Every run also writes its own table, OUT/patient_memo.jsonl")
    sp.add_argument("--no-patient-memo", action="store_true", help="do not reuse or record the patient model's answers (the run cannot be replayed)")
    sp.set_defaults(fn=cmd_run, patient_temperature=0.0, patient_seed=None)

    sp = sub.add_parser("replay", help="rebuild a finished run from its questions and memo, without a model, and check that every reply is byte-identical")
    common(sp)
    sp.add_argument("run_dir")
    sp.add_argument("--patient-memo", action="append", default=[], metavar="FILE", help="extra memo table (repeatable)")
    sp.add_argument("--concurrency", type=int, default=8)
    sp.set_defaults(fn=cmd_replay)

    sp = sub.add_parser("score", help="score a run directory with the official scorer")
    common(sp)
    sp.add_argument("run_dir")
    sp.set_defaults(fn=cmd_score)

    sp = sub.add_parser("compare", help="paired comparison of a dev run with the published per-case scores of GRACE and the baselines")
    common(sp)
    sp.add_argument("run_dir")
    sp.add_argument("--metric", choices=["strict_rr30", "lenient_rr30", "strict_hit10"], default="strict_rr30")
    sp.add_argument("--json", action="store_true", help="print the JSON report instead of the table")
    sp.set_defaults(fn=cmd_compare)

    sp = sub.add_parser("fidelity", help="simulator fidelity: replay frozen questions / diff against a reference")
    fs = sp.add_subparsers(dest="fid_cmd", required=True)
    r = fs.add_parser("replay")
    common(r)
    _add_role(r, "patient")
    r.add_argument("--patient-offline", choices=["scripted", "hash"], default=None)
    r.add_argument("--replay", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--variant", default="default")
    r.add_argument("--concurrency", type=int, default=8)
    r.add_argument("--simulator", choices=["r10L-2", "cert-1", "cert-2"], default=None, help="simulator version to replay (default: the kit's SIMULATOR_VERSION)")
    r.set_defaults(fn=cmd_fidelity, patient_temperature=0.0, patient_seed=None)
    d = fs.add_parser("diff")
    d.add_argument("ref")
    d.add_argument("kit")
    d.add_argument("--show", type=int, default=20)
    d.set_defaults(fn=cmd_fidelity)

    sp = sub.add_parser("submit", help="prepare / validate a submission from a run directory")
    ss = sp.add_subparsers(dest="sub_cmd", required=True)
    p = ss.add_parser("prepare")
    common(p)
    p.add_argument("run_dir")
    p.add_argument("--out", required=True)
    p.add_argument("--agent-name", required=True)
    p.add_argument("--agent-model", default="")
    p.add_argument("--modified-prompts", action="store_true")
    p.add_argument("--notes", default="")
    p.set_defaults(fn=cmd_submit)
    v = ss.add_parser("validate")
    common(v)
    v.add_argument("sub_dir")
    v.add_argument("--key-file", default=None, help="HMAC key used to sign episodes (maintainers)")
    v.set_defaults(fn=cmd_submit)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
