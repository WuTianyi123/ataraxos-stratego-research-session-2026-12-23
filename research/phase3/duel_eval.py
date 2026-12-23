"""Phase-3 head-to-head duels: is a candidate actually stronger than its v1 baseline?
This is opponent-strength/adaptation follow-up.  No Ataraxos model is loaded here; both
sides are our heuristic agents or SearchAgent.  Same final2 20-pair scenarios and pairing.
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path: sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))
import torch  # noqa
from study.arena import make_eval_env, run_duplicate_pairs, write_manifest
from study.agents.heuristic import HeuristicAgent
from study.agents.search_v2 import SearchAgent

def build(name):
    if name == "v1_generic":
        return HeuristicAgent(mode="generic", name="v1_generic")
    if name == "v1_safety1":
        return HeuristicAgent(mode="generic", weights={"safety": 1.0}, name="v1_safety1")
    if name == "v1_openbook":
        return HeuristicAgent(mode="openbook", name="v1_openbook")
    if name == "search_openbook":
        return SearchAgent(mode="openbook", n_worlds=8, top_k=6, search_weight=1.0, name="search_openbook")
    if name == "v1_safety1_openbook":
        return HeuristicAgent(mode="openbook", weights={"safety": 1.0}, name="v1_safety1_openbook")
    raise ValueError(name)

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--challenger", required=True)
    ap.add_argument("--opponent", required=True)
    ap.add_argument("--scenario-file", default=str(ROOT/"experiments"/"scenarios"/"final2.json"))
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args(argv)
    with open(args.scenario_file, encoding="utf-8") as f: sc = json.load(f)
    pairs = sorted(sc["pairs"], key=lambda p: int(p["pair_id"]))
    if args.end is not None: pairs = [p for p in pairs if args.start <= int(p["pair_id"]) < args.end]
    ch = build(args.challenger); op = build(args.opponent)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    rid = args.run_id or f"duel_{args.challenger}_vs_{args.opponent}"
    write_manifest(out.with_suffix(out.suffix+".meta.json"), {"run_id":rid, "challenger":args.challenger, "opponent":args.opponent,
        "scenario_file":args.scenario_file, "scenario_seed":str(sc["seed"]), "pair_ids":[int(p["pair_id"]) for p in pairs],
        "started_at":time.strftime("%Y-%m-%dT%H:%M:%S%z"), "note":"head-to-head duel (no Ataraxos model)"})
    print(f"[duel] {args.challenger} vs {args.opponent} pairs={[int(p['pair_id']) for p in pairs]}", flush=True)
    t0=time.perf_counter()
    recs=run_duplicate_pairs(make_eval_env(1), ch, op, pairs, out, run_id=rid, seed_base=int(sc["seed"]), resume=not args.no_resume, verbose=True)
    print(f"[duel] done in {time.perf_counter()-t0:.1f}s records={len(recs)}", flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())