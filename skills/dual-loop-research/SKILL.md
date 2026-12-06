---
name: dual-loop-research
description: >-
  Domain-agnostic nested Two-Loop (Fast Inner Falsification Loop + Slow Outer Tribunal &
  Fork-and-Flush) autonomous 0-to-1 scientific discovery workflow engine. Combines Prior-Art
  Scout, Explorer with locked zero-parameter predictions, Blind Short-Experiment Executor,
  deterministic 0-token Python Gate, and a 3-way parallel Tribunal routed by a Presiding Arbiter.
---

# Dual-Loop Autonomous Research Engine (`dual-loop-research`)

Runs an anti-sycophancy, double-blind 0-to-1 scientific discovery workflow via `run_workflow`. Separates fast inner-loop falsification (`Explorer ↔ Blind Experimenter ↔ Deterministic 0-Token Gate`) from slow outer-loop adversarial arbitration (`parallel [Red Critic, Blue Advocate, Occam's Razor] → Presiding Arbiter + Fork-and-Flush`).

## Architecture

1. **Bootstrap / Pivot Scout (`Prior-Art Scout`)**: Checks prior-art collisions, extracts reusable known lemmas, and isolates the true open research gap.
2. **Fast Inner Loop (`Explorer ↔ Blind Experimenter ↔ 0-Token Python Gate`)**:
   - `Explorer` writes explicit falsifiable root assumptions (`A1..Ak`), an analytical/mechanistic `solver.py` exposing `def predict(case: dict) -> float` with **zero free fitting parameters**, and `predictions_locked.json`.
   - `Gate` (`scripts/gate.py`) snapshots `solver.py` + `predictions_locked.json` before experiments run.
   - `Blind Experimenter` runs controlled short experiments (`< 45s`), probes 100% of declared root assumptions, adds fresh out-of-grid holdouts, and logs raw trivial baselines in `empirical_raw.json`.
   - `Gate` recomputes all predictions in a single isolated empty-directory subprocess (`python -I`), verifies non-tampering and cumulative historical ID retention, and evaluates $L_\infty$ normalized bottleneck progress.
3. **Slow Outer Loop (`3-Way Parallel Tribunal → Presiding Arbiter`)**:
   - Runs `Red Critic`, `Blue Steelman Advocate`, and `Occam's Razor` in parallel on inner-loop artifacts.
   - `Presiding Arbiter` updates `findings.md` and `graveyard.md` (with automatic graveyard deduplication) and routes the state machine: `REJECT_BACK_TO_INNER` | `FORK_PIVOT` (2-way parallel branch race with clean context) | `PROMOTE` | `GRADUATE` | `ESCALATE`.

## Main-Agent Dispatcher Rules (管家严格脱敏守则)

1. **Zero-Context Neutral Framing**: Frame `goal` and `initial_hypothesis` as neutral falsifiable scientific questions where `NO-GO` and `GO` earn equal credit. Never inject user wishful thinking.
2. **Mode Selection & Calibrated Timing (严禁虚报偏短耗时！)**:
   - `"mode": "fast"` (all seats on `flash`, **实测约 10–20 min / outer epoch**): Rapid exploratory prototyping.
   - `"mode": "full"` (`inherit` on Explorer, Red Critic, and Arbiter + `flash` on Scout, Experimenter, Blue, and Occam; **实测约 25–45+ min / outer epoch**; 若触发 `FORK_PIVOT` 双分支可能更久): Deep mathematical/algorithmic derivation.
   - **播报红线**：嵌套双循环会叠加多轮 LLM 思考与实验往返，启动前必须按 `max_outer_epochs × 上述单轮实测区间` 如实告知用户，严禁拍脑袋低估耗时。
3. **Transparent Reporting**: Present `findings.md`, `graveyard.md`, and `arbiter_verdict.md` without sugarcoating.

## How to Run

Locate the directory containing this `SKILL.md` (`<SKILL_DIR>`), and call `run_workflow`:
- `ScriptPath`: `<SKILL_DIR>/scripts/workflow.py`
- `Cwd`: `<SKILL_DIR>`
- `Description`: `"Run Dual-Loop 0-to-1 Research Engine (<fast|full>)"`
- `Args`:
  ```json
  {
    "project_dir": "/absolute/path/to/writable_project_output_dir",
    "goal": "Neutral falsifiable research question and target phenomenon",
    "initial_hypothesis": "Initial candidate mechanism or mathematical ansatz",
    "mode": "fast",
    "max_outer_epochs": 2,
    "max_inner_steps": 2,
    "max_stale": 2
  }
  ```
