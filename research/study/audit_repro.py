#!/usr/bin/env python3
"""Independent reproducibility audit for the Stratego study (task-7).

Checks (read-only; writes only its own JSON report if --json-out is given):
  1. freeze manifest: SHA-256 / size of every frozen file vs current file,
     plus mtime ordering relative to final.json / manifest write time;
  2. final scenario: re-derive the 30 pairs from the seed + EMA pool and
     validate arrangement multiset / uniqueness / pair symmetry;
  3. final results: per-shard meta + record consistency (seed formula,
     game_id, setups, outcome, plies == len(actions), pair/color coverage)
     for all conditions found in experiments/results/final;
  4. overall W/D/L/score recomputed from records per condition.

Usage (inside WSL):
    python study/audit_repro.py [--require-complete] [--json-out study/audit_logs/repro_audit.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FINAL_SC = ROOT / "experiments" / "scenarios" / "final.json"
FREEZE = ROOT / "experiments" / "freeze_manifest.json"
FINAL_DIR = ROOT / "experiments" / "results" / "final"
POOL_PATH = ROOT / "repos" / "ataraxos" / "pretrained" / "final_run" / "ema_arrangements42400.pkl"
DESIGN = ROOT / "experiments" / "final_design.json"

CHAR_TO_TYPE = {
    "C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "H": 5, "I": 6,
    "J": 7, "K": 8, "L": 9, "M": 10, "B": 11,
}
CLASSIC_COUNTS = [1, 8, 5, 4, 4, 4, 3, 2, 1, 1, 1, 6]
SEED_MOD = 2 ** 32 - 1
KNOWN_TERMS = {"flag_capture", "wipe_out", "battle_timeout", "gamelen_timeout", "kamikaze",
               "max_steps_exceeded", "unknown"}
# stem agent token -> record "agent" field set by run_eval.build_agent
AGENT_TOKEN_TO_NAME = {
    "llm_generic": "llm_generic",
    "llm_openbook": "llm_openbook",
    "llm_oracle": "llm_heuristic_oracle",
    "random": "random",
    "greedy": "greedy",
}
OPP_TOKEN_TO_NAME = {"ataraxos": "ataraxos_ema_policy", "random": "random", "greedy": "greedy"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")


# ---------------------------------------------------------------------------
# 1. freeze manifest
# ---------------------------------------------------------------------------
def audit_freeze() -> dict:
    out: dict = {"path": str(FREEZE.relative_to(ROOT)), "errors": [], "warnings": []}
    if not FREEZE.exists():
        out["errors"].append("freeze manifest missing")
        return out
    man = json.loads(FREEZE.read_text(encoding="utf-8"))
    sc = json.loads(FINAL_SC.read_text(encoding="utf-8")) if FINAL_SC.exists() else None
    final_created = _parse_iso(sc["created_at"]) if sc else None
    man_created = _parse_iso(man["created_at_local"])
    out["manifest_created_at"] = man["created_at_local"]
    out["final_scenario_created_at"] = sc.get("created_at") if sc else None
    out["manifest_after_scenario_seconds"] = (
        (man_created - final_created).total_seconds() if final_created else None
    )
    rows = []
    for rel, meta in man["files"].items():
        p = ROOT / rel
        if not p.exists():
            out["errors"].append(f"frozen file missing: {rel}")
            continue
        h = sha256(p)
        st = p.stat()
        mtime = datetime.fromtimestamp(st.st_mtime).astimezone()
        row = {
            "file": rel,
            "sha256_ok": h == meta.get("sha256"),
            "size_ok": st.st_size == meta.get("size"),
            "size": st.st_size,
            "mtime": mtime.isoformat(timespec="milliseconds"),
            "mtime_after_final_scenario": bool(final_created and mtime > final_created),
            "mtime_after_manifest": bool(mtime > man_created),
        }
        rows.append(row)
        if not row["sha256_ok"]:
            out["errors"].append(f"sha256 mismatch: {rel}")
        if not row["size_ok"]:
            out["errors"].append(f"size mismatch: {rel}")
    out["files"] = rows
    out["all_hashes_ok"] = all(r["sha256_ok"] and r["size_ok"] for r in rows) and not out["errors"]
    out["files_after_final_scenario"] = [r["file"] for r in rows if r["mtime_after_final_scenario"]]
    out["files_after_manifest"] = [r["file"] for r in rows if r["mtime_after_manifest"]]
    if out["files_after_final_scenario"]:
        out["warnings"].append(
            "freeze ordering claim not supported by mtimes: files changed after final.json was created: "
            + ", ".join(out["files_after_final_scenario"])
        )
    if out["files_after_manifest"]:
        out["errors"].append("frozen file modified after manifest write")
    wrows = []
    for rel, meta in man.get("weights", {}).items():
        p = ROOT / rel
        ok = p.exists() and sha256(p) == meta.get("sha256") and p.stat().st_size == meta.get("size")
        wrows.append({"file": rel, "ok": bool(ok)})
        if not ok:
            out["errors"].append(f"weight hash/size mismatch: {rel}")
    out["weights"] = wrows

    # extra evidence: hmm the changes are not visible from hashes alone; record
    # mtime of the changed file(s) explicitly for the report
    out["changed_after_scenario_detail"] = [
        r for r in rows if r["mtime_after_final_scenario"]
    ]

    if DESIGN.exists():
        d = json.loads(DESIGN.read_text(encoding="utf-8"))
        out["design_scenario_sha256_ok"] = (d.get("scenario_sha256") == sha256(FINAL_SC))
        out["design_conditions"] = [
            {"agent_key": c.get("agent_key"), "agent_name": c.get("agent_name"),
             "opponent": c.get("opponent"), "n_pairs": c.get("n_pairs"), "games": c.get("games"),
             "role": c.get("role")}
            for c in d.get("conditions", [])
        ]
        if not out["design_scenario_sha256_ok"]:
            out["errors"].append("final_design.scenario_sha256 != sha256(final.json)")
    return out


# ---------------------------------------------------------------------------
# 2. final scenario reproducibility
# ---------------------------------------------------------------------------
def audit_scenario() -> dict:
    out: dict = {"path": str(FINAL_SC.relative_to(ROOT)), "errors": [], "warnings": []}
    sc = json.loads(FINAL_SC.read_text(encoding="utf-8"))
    seed = int(sc["seed"])
    n = int(sc["n_pairs"])
    pairs = sc["pairs"]
    out["seed"] = seed
    out["seed_bits"] = seed.bit_length()
    out["seed_mod_2_32_minus_1"] = seed % SEED_MOD
    out["n_pairs"] = n
    out["created_at"] = sc.get("created_at")
    out["schema"] = sc.get("schema")
    out["arrangement_pool"] = sc.get("arrangement_pool")

    obj = pickle.load(open(POOL_PATH, "rb"))
    pool = list(obj[0]) if obj[0] == obj[1] else list(dict.fromkeys(list(obj[0]) + list(obj[1])))
    out["pool_len"] = len(pool)
    out["pool_two_sides_equal"] = list(obj[0]) == list(obj[1])

    rng = random.Random(seed)
    perm = rng.sample(range(len(pool)), 2 * n)
    expected = [
        {"pair_id": i, "arr_challenger": pool[perm[2 * i]], "arr_opponent": pool[perm[2 * i + 1]]}
        for i in range(n)
    ]
    out["rederived_matches_file"] = (expected == pairs)
    out["pair_ids_exact"] = [int(p["pair_id"]) for p in pairs] == list(range(n))

    bad = []
    all_arrs = []
    for i, p in enumerate(pairs):
        for key in ("arr_challenger", "arr_opponent"):
            s = p[key]
            all_arrs.append(s)
            if not isinstance(s, str) or len(s) != 40 or any(c not in CHAR_TO_TYPE for c in s):
                bad.append((i, key, "bad string"))
                continue
            cnt = Counter(CHAR_TO_TYPE[c] for c in s)
            if [cnt.get(t, 0) for t in range(12)] != CLASSIC_COUNTS:
                bad.append((i, key, "non-classic multiset"))
            if s not in pool:
                bad.append((i, key, "not in pool"))
    out["n_arrangement_slots"] = len(all_arrs)
    out["n_distinct_arrangements"] = len(set(all_arrs))
    out["all_distinct"] = len(set(all_arrs)) == len(all_arrs)
    out["all_valid_classic"] = not bad
    out["bad_arrangements"] = bad[:20]
    out["pairs_identical_inside_pair"] = [i for i, p in enumerate(pairs) if p["arr_challenger"] == p["arr_opponent"]]
    if not out["rederived_matches_file"]:
        out["errors"].append("make_pairs(seed) re-derivation does NOT match final.json")
    if bad:
        out["errors"].append(f"{len(bad)} invalid arrangement slots")
    if not out["all_distinct"]:
        out["errors"].append("duplicate arrangement in final scenario")
    return out


# ---------------------------------------------------------------------------
# 3/4. final results: consistency + recomputed summaries
# ---------------------------------------------------------------------------
def load_jsonl(path: Path) -> list[dict]:
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception as e:  # noqa: BLE001
                raise ValueError(f"{path.name}:{ln}: bad json: {e}") from e
    return out


def _parse_stem(stem: str):
    """llm_generic_vs_ataraxos_s0 / final_random_vs_ataraxos_s0 -> metadata."""
    m = re.match(r"^(?:final_)?(.+?)_vs_(.+?)_s(\d+)$", stem)
    if not m:
        return None
    atok, otok, shard = m.group(1), m.group(2), int(m.group(3))
    if atok not in AGENT_TOKEN_TO_NAME or otok not in OPP_TOKEN_TO_NAME:
        return None
    cond = f"{atok}_vs_{otok}"
    return {
        "condition": cond,
        "agent_token": atok,
        "agent_name": AGENT_TOKEN_TO_NAME[atok],
        "opponent_token": otok,
        "opponent_name": OPP_TOKEN_TO_NAME[otok],
        "shard": shard,
    }


def audit_results(require_complete: bool = False) -> dict:
    out: dict = {"dir": str(FINAL_DIR.relative_to(ROOT)), "errors": [], "warnings": [],
                 "files": {}, "complete": False, "conditions": {}}
    sc = json.loads(FINAL_SC.read_text(encoding="utf-8"))
    seed = int(sc["seed"])
    pairs = {int(p["pair_id"]): p for p in sc["pairs"]}
    n = int(sc["n_pairs"])

    jsonl_files = sorted(FINAL_DIR.glob("*.jsonl"))
    if not jsonl_files:
        out["errors"].append("no final result jsonl files yet")
        return out

    per_cond: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for fp in jsonl_files:
        stem = fp.name[: -len(".jsonl")]
        info = _parse_stem(stem)
        frec = {"file": fp.name, "n": 0, "errors": [], "warnings": []}
        try:
            recs = load_jsonl(fp)
        except ValueError as e:
            frec["errors"].append(str(e))
            recs = []
        frec["n"] = len(recs)
        if info is None:
            frec["errors"].append("cannot parse condition/shard from filename")
            out["files"][fp.name] = frec
            out["errors"].append(f"{fp.name}: unparseable filename")
            continue
        frec.update({k: info[k] for k in ("condition", "agent_name", "opponent_name", "shard")})
        pids = sorted({int(r["pair_id"]) for r in recs if "pair_id" in r})
        frec["pair_ids"] = pids
        frec["colors"] = sorted({int(r.get("challenger_color", -1)) for r in recs})
        per_cond[info["condition"]].extend((fp.name, r) for r in recs)

        seen_gid = set()
        for iso in recs:
            errs = []
            try:
                pid = int(iso["pair_id"]); color = int(iso["challenger_color"])
                p = pairs[pid]
                gid = f"p{pid:04d}_{chr(65 + color)}"
                if iso.get("game_id") != gid:
                    errs.append(f"game_id {iso.get('game_id')!r} != {gid}")
                exp_seed = int((seed + 7919 * pid + 1009 * color + 17) % SEED_MOD)
                if int(iso["seed"]) != exp_seed:
                    errs.append(f"seed {iso.get('seed')} != {exp_seed}")
                if iso.get("error") is not None:
                    errs.append("error record: " + str(iso.get("error"))[:200])
                if iso.get("outcome") not in (-1, 0, 1):
                    errs.append(f"outcome invalid: {iso.get('outcome')!r}")
                rp = float(iso.get("reward_pl0", float("nan")))
                if rp in (-1.0, 0.0, 1.0) and iso.get("outcome") is not None:
                    want = int(round(rp * (1 if color == 0 else -1)))
                    if int(iso["outcome"]) != want:
                        errs.append(f"outcome {iso['outcome']} != sign(reward_pl0={rp}, color={color}) -> {want}")
                acts = iso.get("actions") or []
                if iso.get("plies") != len(acts):
                    errs.append(f"plies {iso.get('plies')} != len(actions) {len(acts)}")
                if iso.get("termination") not in KNOWN_TERMS:
                    errs.append(f"unknown termination {iso.get('termination')!r}")
                if color == 0:
                    want_p0, want_p1 = p["arr_challenger"], p["arr_opponent"]
                else:
                    want_p0, want_p1 = p["arr_opponent"], p["arr_challenger"]
                if iso.get("p0_setup") != want_p0 or iso.get("p1_setup") != want_p1:
                    errs.append("p0_setup/p1_setup do not match scenario/color")
                if (iso.get("setup_challenger") != p["arr_challenger"]
                        or iso.get("setup_opponent") != p["arr_opponent"]):
                    errs.append("setup_challenger/opponent do not match scenario")
                if iso.get("agent") != info["agent_name"]:
                    errs.append(f"agent {iso.get('agent')!r} != {info['agent_name']!r}")
                if iso.get("opponent") != info["opponent_name"]:
                    errs.append(f"opponent {iso.get('opponent')!r} != {info['opponent_name']!r}")
                if not str(iso.get("run_id", "")).startswith("final_"):
                    errs.append(f"run_id {iso.get('run_id')!r} does not start with final_")
                if iso.get("game_id") in seen_gid:
                    errs.append(f"duplicate game_id {iso.get('game_id')}")
                seen_gid.add(iso.get("game_id"))
            except Exception as e:  # noqa: BLE001
                errs.append(f"record exception: {type(e).__name__}: {e}")
            for e in errs:
                frec["errors"].append(f"{iso.get('game_id')}: {e}")
        frec["errors_count"] = len(frec["errors"])
        out["files"][fp.name] = frec

    # meta files
    out["metas"] = {}
    for mf in sorted(FINAL_DIR.glob("*.jsonl.meta.json")):
        m = json.loads(mf.read_text(encoding="utf-8"))
        fname = mf.name[: -len(".meta.json")]
        frec = out["files"].get(fname)
        merr, mwarn = [], []
        info = _parse_stem(fname[: -len(".jsonl")])
        if m.get("scenario_seed") != seed:
            merr.append("scenario_seed mismatch")
        if m.get("scenario_file") != "experiments/scenarios/final.json":
            merr.append("scenario_file != experiments/scenarios/final.json")
        if info is not None:
            if m.get("agent") != info["agent_name"]:
                merr.append(f"meta agent {m.get('agent')!r} != {info['agent_name']!r}")
            if m.get("opponent") != info["opponent_name"]:
                merr.append(f"meta opponent {m.get('opponent')!r} != {info['opponent_name']!r}")
            want_run = "final_" + info["condition"]
            if m.get("run_id") != want_run:
                merr.append(f"meta run_id {m.get('run_id')!r} != {want_run!r}")
        req = list(m.get("pairs_requested") or [])
        cur = list(frec.get("pair_ids", [])) if frec else []
        if cur and not set(cur) <= set(req):
            merr.append("pair ids in file are not a subset of pairs_requested")
        elif set(req) != set(cur):
            mwarn.append(f"partial: file covers {len(cur)}/{len(req)} requested pairs")
        out["metas"][mf.name] = {"errors": merr, "warnings": mwarn,
                                 "started_at": m.get("started_at"),
                                 "pairs_requested": m.get("pairs_requested")}
        if merr:
            out["errors"].append(mf.name + ": " + "; ".join(merr))
        if mwarn:
            out["warnings"].append(mf.name + ": " + "; ".join(mwarn))

    # per-condition completeness + coverage + recomputed summaries
    out["conditions"] = {}
    for cond, rows in per_cond.items():
        recs = [r for _, r in rows]
        pids = sorted(int(r["pair_id"]) for r in recs)
        cc = Counter(pids)
        both = sum(1 for k, v in cc.items() if v == 2)
        by_col = Counter(int(r.get("challenger_color", -1)) for r in recs)
        valid = [r for r in recs if r.get("error") is None]
        outcomes = Counter(int(r.get("outcome", 0)) for r in valid)
        w = outcomes.get(1, 0); d = outcomes.get(0, 0); l = outcomes.get(-1, 0); nn = len(valid)
        terms = Counter(r.get("termination") for r in valid)
        plies = [int(r.get("plies", 0)) for r in valid]
        out["conditions"][cond] = {
            "n_records": len(recs), "n_valid": nn,
            "n_pairs_both_colors": both, "pairs_seen": len(cc),
            "pair_ids_exact_0_to_29": sorted(cc) == list(range(n)),
            "colors": dict(by_col), "W": w, "D": d, "L": l,
            "score": (w + 0.5 * d) / nn if nn else None,
            "terminations": dict(terms),
            "plies_min": min(plies) if plies else None,
            "plies_median": sorted(plies)[len(plies)//2] if plies else None,
            "plies_max": max(plies) if plies else None,
            "errors": sum(1 for r in recs if r.get("error") is not None),
        }
        if len(recs) != 2 * n:
            out["warnings"].append(f"{cond}: {len(recs)} records (expected {2*n})")
        if sorted(cc) != list(range(n)) or both != n:
            out["warnings"].append(f"{cond}: pair coverage incomplete: pairs={len(cc)} both={both}")
        if w + d + l != nn:
            out["errors"].append(f"{cond}: outcome counts inconsistent")

    out["complete"] = bool(per_cond) and all(len(v) == 2 * n for v in per_cond.values())
    out["n_conditions"] = len(per_cond)
    out["n_total_records"] = sum(len(v) for v in per_cond.values())
    # expected conditions from final_design (5) + the extra llm_generic vs random
    design_conds = {
        "llm_generic_vs_ataraxos", "llm_openbook_vs_ataraxos", "llm_oracle_vs_ataraxos",
        "random_vs_ataraxos", "greedy_vs_ataraxos", "llm_generic_vs_random",
    }
    out["conditions_missing_vs_design_and_extra"] = sorted(design_conds - set(per_cond))
    if out["conditions_missing_vs_design_and_extra"]:
        out["warnings"].append("conditions not yet complete: " + ", ".join(out["conditions_missing_vs_design_and_extra"]))
    if require_complete:
        missing = out["conditions_missing_vs_design_and_extra"]
        incomplete = [c for c, s in out["conditions"].items() if s["n_records"] != 2 * n]
        if missing or incomplete:
            out["errors"].append(f"results incomplete: missing={missing} incomplete={incomplete}")
    for fn, fr in out["files"].items():
        if fr["errors"]:
            out["errors"].append(f"{fn}: {fr['errors_count']} record errors (see files)")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--require-complete", action="store_true")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args(argv)

    report = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "freeze": audit_freeze(),
        "scenario": audit_scenario(),
        "results": audit_results(require_complete=args.require_complete),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2)[:20000])
    if args.json_out:
        outp = Path(args.json_out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", outp, file=sys.stderr)

    errs = report["freeze"]["errors"] + report["scenario"]["errors"] + report["results"]["errors"]
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
