# Research Tribunal Skills & Loop Studio

Anti-sycophancy, domain-agnostic multi-agent scientific audit, autonomous 0-to-1 discovery, formal proof verification, a modular SillyTavern-inspired **Research Lorebook** memory engine, and the **Loop Studio** visual flowchart console plugin for Antigravity.

## Repository Layout

```text
├── skills/
│   ├── research-tribunal-audit/   # Blind 4-stage paper/code/proof audit + Anti-Packaging Go/Stop Chair + Rebuttal
│   ├── dual-loop-research/        # Nested Two-Loop (Fast Inner Falsification + Slow Outer Tribunal & Fork-and-Flush)
│   └── rigorous-math-prover/      # Constructive non-vacuity, 0-token Monte-Carlo/symbolic fuzzing gate & blind referee
├── research_memory/               # Standalone zero-dependency Research Lorebook & Project Rolling Memory engine
├── plugins/
│   └── loop-studio/               # Antigravity MCP App visual console (ComfyUI/Scratch-style node flowchart + Lorebook UI)
└── examples/
    └── transformer_icl_ood/       # Complete worked example (workspace blueprint + domain Lorebook)
```

---

## Core Modules

### 1. [`skills/research-tribunal-audit`](skills/research-tribunal-audit/SKILL.md) — Blind Audit, Anti-Packaging Gate & Go/Stop Strategist
- **Stage 0 (`0.1s`, `0` tokens)**: Deterministic pre-check (`precheck.py`) + Research Lorebook activation via `research_memory`.
- **Stage 1 (`Cold-Start Scout-First` / `Warm-Cache 4-Way Parallel`)**:
  - **Prior-Art, Domain Norms & Venue Scout** verifies domain special-case norms against real literature (`verified` / `partial` / `refuted` + citations) and profiles target venue acceptance bars into Long-Term Memory.
  - **Red-Team Hostile Critic**, **Blue-Team Steelman Advocate**, and **Occam's Razor** run blind with verified domain norms (strictly isolated from personal `author_goal`).
- **Stage 2 (`Presiding Research Arbiter`)**: Binary fact cross-examination producing **Keep List**, **Kill List**, and **Priority Fixes**.
- **Stage 3 (`Blind Senior Chair & Go/Stop Strategist`)**:
  - **Anti-Packaging Gate**: Distinguishes honest scope de-escalation from conceptual packaging, with a deterministic Python guardrail clamping pure-narrative tier inflation when `packaging_risk == SEVERE`.
  - **Author Goal & Target Venue Alignment**: Keeps the 6-tier objective scale invariant while aligning Marginal ROI & Go/Stop decisions against the author's stated goal and constraints.
  - **Persistent Multi-Round Rebuttal**: Resumes `chair_session.json` via `mode="rebuttal"` without rerunning Stages 0–2.

### 2. [`skills/dual-loop-research`](skills/dual-loop-research/SKILL.md) — Nested Two-Loop 0-to-1 Autonomous Discovery Engine
Separates fast inner-loop falsification (`Explorer ↔ 0-Token Python Gate ↔ Blind Experimenter`) from slow outer-loop adversarial arbitration (`3-Way Parallel Tribunal → Presiding Arbiter + Fork-and-Flush`).

### 3. [`skills/rigorous-math-prover`](skills/rigorous-math-prover/SKILL.md) — Rigorous Theorem Prover & Counterexample Fuzzing Gate
Constructive non-vacuity verification, deterministic 0-token Python Monte-Carlo & symbolic counterexample fuzzing, and blind adversarial proof refereeing.

### 4. [`research_memory`](research_memory/README.md) — Standalone Modular Research Lorebook Engine
Pure-Python, zero-dependency Long-Term Memory module shared across skills:
- **Global / Domain / Venue Lorebooks**: Blue-light (`constant`) + Green-light (`keyword` / `re:`) triggers, secondary keys (`AND_ANY` / `NOT_ANY` / `OR`), bounded recursive scanning (`depth=2`), priority ordering, and hard `token_budget` caps.
- **Role-Based Visibility Isolation**: `all_reviewers` vs. `scout_and_chair` vs. `chair_only`.
- **Project Rolling Episodic Memory**: Tracks multi-round verdicts and open P0 fixes across audit iterations.
- **Shallow-Depth Author's Note**: Injects `author_goal` and anti-packaging guardrails at the tail of Stage 3 Chair prompts.

### 5. [`plugins/loop-studio`](plugins/loop-studio/plugin.json) — Visual Node Flowchart & Lorebook Console (MCP App Plugin)
Native Antigravity MCP App (`aux_pane` + `global` sidebar entrypoints):
- **2-Level Topic Workspace**: Organize research topics by **Domain** or **Conversation**, click any topic to enter its dedicated console.
- **ComfyUI / Scratch-Style Flowchart**: Color-coded Agent module blocks, Serial / Parallel / Loop stage containers, smooth SVG Bezier wires & loop feedback arcs, and a clean right-hand Inspector drawer.
- **Integrated Lorebook Editor**: Visually edit Global / Domain / Venue entries and inspect project rolling histories.
- **One-Click Execution**: Saves declarative `pipeline.json` blueprints and runs them via `dynamic_workflow.py` (`run_workflow`).

### 6. [`examples/transformer_icl_ood`](examples/transformer_icl_ood/README.md) — Worked Example
A ready-to-import example showing how to configure a **Transformer ICL Spurious Correlations & OOD Implicit Operators** research topic workspace and its domain Lorebook.

---

## Installation

```bash
# 1. Install skills
mkdir -p ~/.gemini/config/skills
cp -R skills/research-tribunal-audit ~/.gemini/config/skills/
cp -R skills/dual-loop-research ~/.gemini/config/skills/
cp -R skills/rigorous-math-prover ~/.gemini/config/skills/

# 2. Install standalone Research Memory engine
mkdir -p ~/.gemini/config/research_memory
cp -R research_memory/* ~/.gemini/config/research_memory/

# 3. Install Loop Studio visual console plugin
mkdir -p ~/.gemini/config/plugins
cp -R plugins/loop-studio ~/.gemini/config/plugins/
cd ~/.gemini/config/plugins/loop-studio/server && npm install && npm run build:ui
```

## License

MIT
