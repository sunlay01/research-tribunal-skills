---
name: research-tribunal-audit
description: >-
  Domain-agnostic, zero-sycophancy scientific paper, mathematical proof, code, and empirical data
  audit + independent outcome-tier, dual-paradigm ceiling, and Go/Stop ROI evaluation workflow.
  Supports "fast" mode (~4-6 min rapid iteration check) and "full" mode (~8-10 min deep
  pre-submission audit). Use when the user asks to audit, review, red-team, verify, or evaluate
  the venue tier, expected ceiling, and whether to continue or stop a research project.
---

# Research Tribunal Audit & Go/Stop Evaluator (`research-tribunal-audit`)

Runs a blind, zero-context, read-only multi-agent audit + **independent Senior Chair outcome-tier, dual-paradigm ceiling & Go/Stop ROI evaluation** via `run_workflow`. Works across any quantitative, theoretical, algorithmic, or empirical discipline.

## Pipeline Architecture

- **Stage 0 (`0.1s`, `0` tokens)**: `scripts/precheck.py` indexes active `.tex/.md/.py/.csv/.tsv/.json/.lean` files, skips historical archive/audit clutter, and caps anomaly samples cleanly (`<= 130` lines).
- **Stage 1 (`4-Way Parallel Blind Audit`)**: Launches four orthogonal reviewers simultaneously:
  1. `Prior-Art, Paradigm Norms & Citation Scout` (`literature_map.md`)
  2. `Red-Team Hostile Critic` (`red_critic.md` + 200-word rejection memo)
  3. `Blue-Team Steelman & Rebuttal Advocate` (`blue_advocate.md`)
  4. `Occam's Razor & Provenance-Aware Baseline Killer` (`occam_razor.md`)
- **Stage 2 (`Presiding Research Arbiter`)**: Receives all four Stage-1 reports inline, verifies contested facts against raw files, strikes down reviewer provenance/paradigm blunders, and outputs `arbiter_verdict.md` (`Keep List`, `Kill List`, `Priority Fixes`).
- **Stage 3 (`Blind Senior Chair & Portfolio Go/Stop Strategist`)**: Independent post-audit evaluator with zero sunk-cost bias that outputs `go_stop_assessment.md`:
  - **Rebuttal Survival Stress-Test** (what stands vs. what fails even under the strongest author rebuttal);
  - **Dual-Framing Ceiling Matrix** (expected ceiling under *current manuscript framing* vs. *optimal native-paradigm reframing* with zero new experiment cycles);
  - **Marginal ROI Ledger** (`<1-2d` wrap-up vs. multi-week push vs. pivot/abandon);
  - **Explicit Go/Stop Call**: `WRAP_UP_AND_STOP_HERE` | `HIGH_ROI_CONTINUE` | `PIVOT_CORE_ANGLE` | `HARD_STOP_ABANDON`.

## Main-Agent Dispatcher Rules (管家严格脱敏守则)

1. **Zero-Context Neutral Handoff**: Pass ONLY `target_dir`, `output_dir`, `mode`, and a neutral factual `focus`. **NEVER** leak user hopes, prior debate history, sunk cost, or main-agent opinions into `Args`.
2. **Mode Selection**:
   - `"mode": "fast"` (**~4–6 min**, all 6 agents on `flash` with tight batched tool budgets): Default for rapid research iteration and sanity checks.
   - `"mode": "full"` (**~8–10 min**, deep `inherit` model on Red Critic, Arbiter, and Go/Stop Strategist + `flash` on Scout/Blue/Occam): Recommended before submission or major milestone decisions.
3. **No Sycophantic Overlay**: Present `arbiter_verdict.md` and `go_stop_assessment.md` straight to the user without main-chat cushioning.

## How to Run

Locate the directory containing this `SKILL.md` (`<SKILL_DIR>`), and call `run_workflow`:
- `ScriptPath`: `<SKILL_DIR>/scripts/audit_workflow.py`
- `Cwd`: `<SKILL_DIR>`
- `Description`: `"Run Research Tribunal Audit (<fast|full>) + Go/Stop Evaluation"`
- `Args`:
  ```json
  {
    "target_dir": "/absolute/path/to/repo_or_paper_dir",
    "output_dir": "/absolute/path/to/writable_scratch_audit_output_dir",
    "mode": "fast",
    "focus": "Neutral description of target files and claims to audit"
  }
  ```
  *(Tip: Choose an `output_dir` outside conversation-private `brain/<id>` folders—e.g. a scratch or workspace subfolder—for clean cross-tool portability.)*

## Output Files Written to `output_dir`

- `precheck_inventory.md`: Active file index + capped mechanical JSON anomaly scan.
- `literature_map.md`, `red_critic.md`, `blue_advocate.md`, `occam_razor.md`: Stage-1 parallel blind reports.
- `arbiter_verdict.md`: Adjudicated **Keep List**, **Kill List**, and **Priority Fixes**.
- `go_stop_assessment.md`: Independent **Current Tier**, **Dual-Framing Ceiling**, **ROI Ledger**, and **Go/Stop Decision**.
- `audit_summary.json`: Structured summary including per-stage `elapsed_seconds`.
