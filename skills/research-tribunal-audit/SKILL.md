---
name: research-tribunal-audit
description: >-
  Domain-agnostic, zero-sycophancy scientific paper, mathematical proof, code, and empirical data
  audit + independent outcome-tier, dual-paradigm ceiling, Go/Stop ROI evaluation, and persistent
  multi-round Senior Chair rebuttal workflow. Supports "fast" (~5-8 min), "balanced" (~9-14 min,
  recommended default), "full" (~18-25 min), and "rebuttal" (~2-5 min, resumes persisted Senior
  Chair session without rerunning Stages 0-2). Use when the user asks to audit, review, red-team,
  verify, evaluate venue tier/ceiling/Go-Stop, or run author rebuttal against the Senior Chair.
---

# Research Tribunal Audit & Go/Stop Evaluator (`research-tribunal-audit`)

Runs a blind, zero-context, read-only multi-agent audit + **independent Senior Chair outcome-tier, dual-paradigm ceiling & Go/Stop ROI evaluation** via `run_workflow`. Works across any quantitative, theoretical, algorithmic, or empirical discipline.

## Pipeline Architecture

- **Stage 0 (`0.1s`, `0` tokens)**: `scripts/precheck.py` indexes active `.tex/.md/.py/.csv/.tsv/.json/.lean` files, and the standalone modular **`research_memory`** engine (`~/.gemini/config/research_memory/lib/`, connected via thin adapter `scripts/memory_store.py`) activates SillyTavern-style **Research Lorebook** entries (Global / Domain / Venue: blue-light constant + green-light keyword/regex + recursive scan + priority + token budget + role visibility) plus **Project Rolling Episodic Memory** (`data/projects/<project_key>.json`).
- **Stage 1 (`Cold-Start Scout-First` or `Warm-Cache 4-Way Parallel Blind Audit`)**:
  - When `domain` or `target_venue` is unverified / cold-start (or `refresh_memory=True`), `Prior-Art, Domain Norms & Venue Scout` runs first to **verify domain special-case norms against real literature** (`[VERIFIED]`/`[PARTIAL]`/`[REFUTED]` + citations) and **retrieve recent accepted papers from `target_venue`** to profile venue taste/bar, persisting both into Long-Term Memory before the other 3 seats run.
  - On warm cache hits (subsequent iterations), all 4 seats run in full parallel immediately (`0` added latency) while `Scout` still persists any incremental memory updates:
    1. `Prior-Art, Domain Norms & Venue Scout` (`literature_map.md`)
    2. `Red-Team Hostile Critic` (`red_critic.md` + 200-word rejection memo — sees verified `domain_norms`, blind to personal `author_goal`)
    3. `Blue-Team Steelman & Rebuttal Advocate` (`blue_advocate.md` — sees verified `domain_norms`, blind to personal `author_goal`)
    4. `Occam's Razor & Provenance-Aware Baseline Killer` (`occam_razor.md` — sees verified `domain_norms`, blind to personal `author_goal`)
- **Stage 2 (`Presiding Research Arbiter`)**: Receives all four Stage-1 reports inline + verified `domain_norms` & objective `venue_profile`, verifies contested facts against raw files, strikes down reviewer provenance/paradigm/domain-norm blunders, and outputs `arbiter_verdict.md` (`Keep List`, `Kill List`, `Priority Fixes`).
- **Stage 3 (`Blind Senior Chair & Portfolio Go/Stop Strategist`)**: Independent post-audit evaluator with zero sunk-cost bias that outputs `go_stop_assessment.md`:
  - **Rebuttal Survival Stress-Test** (what stands vs. what fails even under the strongest author rebuttal);
  - **Dual-Framing Ceiling Matrix + Anti-Packaging Gate** (`packaging_risk` + `reframing_substance_check`; deterministic Python guardrail blocks pure-narrative tier inflation when `packaging_risk == SEVERE`);
  - **Author Goal & Target Venue Alignment** (`goal_alignment` evaluated against `author_goal` + verified `venue_profile` without inflating the objective 6-tier scale);
  - **Marginal ROI Ledger** (`<1-2d` wrap-up vs. multi-week push vs. pivot/re-target/abandon);
  - **Explicit Go/Stop Call**: `WRAP_UP_AND_STOP_HERE` | `HIGH_ROI_CONTINUE` | `PIVOT_CORE_ANGLE` | `HARD_STOP_ABANDON`.

## Main-Agent Dispatcher Rules (管家严格脱敏守则)

1. **Structured Neutral Handoff & Goal Isolation**: Pass `target_dir`, `output_dir`, `mode`, neutral factual `focus`, and optionally `domain` / `domain_norms_file`, `target_venue`, and factual `author_goal` (e.g., target venue, deadline/compute budget, decision question). **NEVER** leak prior debate history, emotional hopes, or main-agent opinions. The workflow automatically isolates `author_goal` from Stage 1 Red/Blue/Occam and Stage 2 Arbiter so blind factual rigor is never compromised.
2. **Mode Selection & Calibrated Timing (严禁虚报偏短耗时！)**:
   - `"mode": "fast"` (**实测 ~5–8 min**, all 6 agents on `flash`): Rapid iteration sanity checks.
   - `"mode": "balanced"` (**推荐默认，实测 ~9–14 min**, Stage 1 all 4 seats on `flash` eliminating the single-seat Red Critic straggler + Stage 2 Arbiter & Stage 3 Strategist on `inherit` with compact dossier): Best speed/rigor ratio for daily milestones.
   - `"mode": "full"` (**实测 ~18–25 min**, Stage 1 Red Critic + Stage 2 Arbiter + Stage 3 Strategist on `inherit`): Pre-submission deep audit.
   - `"mode": "rebuttal"` (**实测 ~2–5 min**, skips Stages 0–2 and reloads `output_dir/chair_session.json`): Runs multi-round Senior Chair Rebuttal Deliberation without discarding the Stage 3 decision-maker.
   - **播报红线**：向用户报预计耗时时，必须直接引用上述实测区间，严禁拍脑袋报“3–5 分钟”或只按脚本秒数估时。
3. **Preserve Stage 3 Senior Chair for Rebuttal (拍板官不抛弃规则)**:
   - Every audit run persists `output_dir/chair_session.json` (compact dossier + full round-by-round Chair decisions).
   - For follow-up author rebuttal, either:
     - **Option A (Workflow Rebuttal Round)**: Re-invoke `audit_workflow.py` with `"mode": "rebuttal"`, the same `"output_dir"`, and `"rebuttal_text"` (or `"rebuttal_file"`). Supports unlimited rounds (`rebuttal_r1_verdict.md`, `rebuttal_r2_verdict.md`, ...).
     - **Option B (Persistent Interactive Subagent)**: For live multi-turn debate in chat, spawn a dedicated `invoke_subagent` Senior Chair seeded with `references/go_stop_strategist.md` + `output_dir/chair_session.json` and continue via `send_message` without killing it until the rebuttal concludes.
4. **No Sycophantic Overlay**: Present `arbiter_verdict.md` and `go_stop_assessment.md` straight to the user without main-chat cushioning.

## How to Run

Locate the directory containing this `SKILL.md` (`<SKILL_DIR>`), and call `run_workflow`:
- `ScriptPath`: `<SKILL_DIR>/scripts/audit_workflow.py`
- `Cwd`: `<SKILL_DIR>`
- `Description`: `"Run Research Tribunal Audit (<fast|balanced|full|rebuttal>) + Go/Stop Evaluation"`
- `Args` (initial audit):
  ```json
  {
    "target_dir": "/absolute/path/to/repo_or_paper_dir",
    "output_dir": "/absolute/path/to/writable_scratch_audit_output_dir",
    "mode": "balanced",
    "focus": "Neutral description of target files and claims to audit",
    "domain": "<optional_domain_key>",
    "domain_norms_file": "",
    "target_venue": "<optional_target_venue_or_track>",
    "author_goal": "<optional_target_bar_and_constraints>",
    "refresh_memory": false
  }
  ```
  *(All fields after `focus` are optional. `domain` loads/persists `~/.gemini/config/research_memory/domains/<domain>.md`; `target_venue` loads/persists `venues/<venue>.md`; pass `memory_dir` to override the default shared Long-Term Memory directory.)*
- `Args` (follow-up rebuttal on an existing `output_dir`):
  ```json
  {
    "output_dir": "/absolute/path/to/same_audit_output_dir",
    "mode": "rebuttal",
    "rebuttal_text": "Author point-by-point rebuttal and new evidence pointers..."
  }
  ```
  *(Tip: Choose an `output_dir` outside conversation-private `brain/<id>` folders—e.g. a scratch or workspace subfolder—for clean cross-tool portability.)*

## Output Files Written to `output_dir`

- `precheck_inventory.md`: Active file index + capped mechanical JSON anomaly scan.
- `literature_map.md`, `red_critic.md`, `blue_advocate.md`, `occam_razor.md`: Stage-1 parallel blind reports.
- `arbiter_verdict.md`: Adjudicated **Keep List**, **Kill List**, and **Priority Fixes**.
- `go_stop_assessment.md`: Latest **Current Tier**, **Dual-Framing Ceiling**, **ROI Ledger**, and **Go/Stop Decision**.
- `chair_session.json`: Persisted Senior Chair dossier and multi-round rebuttal history (reused by `mode="rebuttal"`).
- `rebuttal_r{k}_verdict.md` & `rebuttal_r{k}_summary.json`: Persisted per-round rebuttal deliberations.
- `audit_summary.json`: Structured summary including per-stage `elapsed_seconds`.
