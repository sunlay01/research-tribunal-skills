# Research Tribunal Skills

Anti-sycophancy, zero-context multi-agent scientific audit and autonomous 0-to-1 discovery skills for agentic coding & research environments.

## Included Skills

### 1. [`skills/research-tribunal-audit`](skills/research-tribunal-audit/SKILL.md) — Pure Audit + Outcome Tier, Dual-Paradigm Ceiling & Go/Stop Evaluator
A read-only, blind 4-stage review and portfolio-decision workflow (`fast` ~4–6 min | `full` ~8–10 min):
- **Stage 0 (`0.1s`, `0` tokens)**: Deterministic active-file indexing & capped anomaly pre-scan (`precheck.py`).
- **Stage 1 (`4-Way Parallel`)**: Simultaneous launch of **Prior-Art & Paradigm Scout**, **Hostile Red-Team Critic** (+ 200-word rejection memo), **Constructive Steelman & Rebuttal Advocate**, and **Provenance-Aware Occam's Razor** (preventing self-ablation cannibalization).
- **Stage 2 (`Presiding Research Arbiter`)**: Targeted raw-file cross-examination producing binary rulings, **Keep List**, **Kill List**, and **Priority Fixes**.
- **Stage 3 (`Blind Senior Chair & Go/Stop Strategist`)**: Independent post-audit evaluator with zero sunk-cost bias that outputs:
  - **Rebuttal Survival Stress-Test**
  - **Dual-Framing Ceiling Matrix** (expected ceiling under *current framing* vs. *optimal native-paradigm reframing* without new multi-week experiments)
  - **Marginal ROI Ledger** & **4-Way Go/Stop Call** (`WRAP_UP_AND_STOP_HERE` | `HIGH_ROI_CONTINUE` | `PIVOT_CORE_ANGLE` | `HARD_STOP_ABANDON`).

### 2. [`skills/dual-loop-research`](skills/dual-loop-research/SKILL.md) — Nested Two-Loop 0-to-1 Autonomous Discovery Engine
Separates fast inner-loop empirical falsification from slow outer-loop adversarial arbitration:
- **Fast Inner Loop**: `Explorer` (explicit root assumptions + zero-free-parameter `solver.py`) $\leftrightarrow$ `Deterministic 0-Token Gate` (snapshot lock + batched isolated `python -I` sandbox + $L_\infty$ normalized bottleneck + cumulative ID retention) $\leftrightarrow$ `Blind Experimenter` (100% root-assumption probes + fresh out-of-grid holdouts + raw trivial baselines).
- **Slow Outer Loop**: `3-Way Parallel Tribunal` $\to$ `Presiding Arbiter` updating persistent `findings.md` and `graveyard.md` with **Fork-and-Flush** state-machine routing (`REJECT_BACK_TO_INNER` | `FORK_PIVOT` | `PROMOTE` | `GRADUATE` | `ESCALATE`).

## Installation

Copy the skills into your global skills directory:

```bash
mkdir -p ~/.gemini/config/skills
cp -R skills/research-tribunal-audit ~/.gemini/config/skills/
cp -R skills/dual-loop-research ~/.gemini/config/skills/
```

## License

MIT
