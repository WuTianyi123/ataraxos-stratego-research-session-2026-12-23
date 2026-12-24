# Phase 5 — Ataraxos/Stratego continuation

Main report: [`REPORT.md`](REPORT.md).

**Phase 6 follow-up (value-head distillation):** [`../phase6/REPORT.md`](../phase6/REPORT.md) — offline distillation works well; online transfer is only partial (theory-linear holdout 0.308 vs openbook 0.192, p=0.087; the teacher is 0.583).

Key result (fresh holdout, 30 pairs = 60 games):

| condition | score |
|---|---:|
| llm_generic (closed-book v1) | 0.017 |
| llm_openbook (public setup pool, v1) | 0.192 |
| value_generic (public value head) | 0.050 (20 pairs) |
| **value_openbook (public value head + setup pool)** | **0.583** |
| policy mirror (Ataraxos policy as challenger) | 0.517 |

The value-guided agent is a **model-access** condition: it uses the public Ataraxos value head as an evaluator, but no extra training. It is not the pure no-network LLM heuristic. The pure no-network best remains `openbook` at 19.2%; pure heuristic weight/term tweaks did not produce a reliable gain.

Layout:

- `REPORT.md` — methods, results, theory, limitations, reproduction.
- `results/` — raw JSONL for dev/holdout conditions.
- `scenarios/` — frozen scenario files and code/scenario hashes.
- `analysis/` — summary statistics, trajectory diagnostics, openbook belief collapse.
- `figures/` — score 2×2 and value/material diagnosis figures.
- `code/` — `value_search.py`, runners, trajectory/belief analyzers, plotting.
- `session_lessons.md` — lessons extracted from the archived full session logs.

The official engine/weights live in `../../ataraxos`; the working-tree symlink is `../repos/ataraxos`. The original Phase 1–4 archive is `../../../ataraxos-stratego-research-session-2026-12-23`.
