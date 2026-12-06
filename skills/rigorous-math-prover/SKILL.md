---
name: rigorous-math-prover
description: >-
  Domain-agnostic mathematical theorem formulation, constructive non-vacuity verification,
  deterministic 0-token Python Monte-Carlo & symbolic counterexample fuzzing gate, and blind
  adversarial proof referee workflow. Use whenever formulating, proving, repairing, or verifying
  mathematical theorems, lemmas, propositions, bounds, or algebraic identities before writing them
  into a paper.
---

# Rigorous Math Prover & Counterexample Gate (`rigorous-math-prover`)

Prevents hand-waved proof steps, vacuous/empty-set premises, boundary singularities ($\log 0$, singular matrices), asymmetric offset omissions, and spec–LaTeX mismatches by enforcing an executable closed loop via `run_workflow`.

## Pipeline Architecture

1. **Stage 1 (`Theorem Architect & Executable Specifier`)**:
   - Drafts or repairs `theorem_latex.tex` (exact drop-in LaTeX theorem + proof) and `executable_spec.py` exposing:
     - `REGIMES: list[str]` (must cover `"interior"`, `"asymmetric"`, `"boundary"`, `"minimal_dim"`);
     - `sample_valid_instance(rng, regime: str) -> dict` (constructively samples legal instances, proving premises are non-empty);
     - `assert_premises(inst: dict) -> None` (explicitly checks every premise in the theorem statement);
     - `check_conclusions(inst: dict) -> dict` (evaluates every claimed equality/inequality end-to-end from raw definitions, returning `{"passed": bool, "max_error": float, "metrics": dict}`).
2. **Stage 2 (`Deterministic 0-Token Python Gate`, `scripts/math_gate.py`)**:
   - Executes `executable_spec.py` in an isolated subprocess (`python3 -I`) across `N = 400` randomized trials (`100` per regime):
     - **Non-Vacuity Gate**: Fails immediately if `sample_valid_instance` or `assert_premises` ever fails or degenerates to an empty set;
     - **End-to-End Conclusion Gate**: Fails immediately on the first numerical counterexample (`passed == False`).
3. **Stage 3 (`2-Way Parallel Blind Adversarial Attack & Formal Proof Audit`)**:
   - **Seat A (`Blind Adversarial Counterexample Hunter`)**: Reads ONLY `theorem_latex.tex` + `executable_spec.py`, writes `adversarial_attack.py` probing pathological legal edge cases (asymmetric cones, non-zero mean shifts, ill-conditioned oblique covariances, boundary limits, minimal dimensions), which `math_gate.py` executes deterministically;
   - **Seat B (`Blind Formal Proof Referee`)**: Audits `theorem_latex.tex` line-by-line for quantifier order, function domains, unstated assumptions, and **strict 1-to-1 correspondence** between every claim in `theorem_latex.tex` and what `executable_spec.py` actually tests.
4. **Stage 4 (`Stateful Iterative Repair Loop + Short-Circuit -> Certificate Seal`)**:
   - Up to `max_rounds` (default `3`): reuses a stateful `Theorem Architect` session across rounds (no cold-start rereading); if the Blind Referee already returned `PASS` and a repair only adjusts `executable_spec.py` (leaving `theorem_latex.tex` SHA-256 unchanged), Stage 3 short-circuits directly into the deterministic Gate without rerunning the heavy Referee. Emits `proof_certificate.json` (`status: "CERTIFIED"`) with per-stage `timings_sec`.

## Mode Selection & Calibrated Timing (严禁虚报偏短耗时！)

- `"mode": "fast"` (**实测 ~6–15 min** across 1–3 rounds; all seats on `flash`): Rapid lemma sanity checks.
- `"mode": "balanced"` (**推荐默认，实测 ~12–25 min** across 1–3 rounds; `inherit` on Prover, `flash` on Fuzzer & Referee): Best speed/rigor balance.
- `"mode": "full"` (**实测 ~15–50+ min** across 1–3 rounds; `inherit` on both Prover and Referee): Final pre-submission formal certification for hard theorems.
- **播报红线**：Python 门禁本身只要 ~0.3s，但 LLM 多轮思考与修复是主要耗时；启动前必须按上述实测区间如实告知用户（并说明若触发 2–3 轮返工可能达到上限），严禁拍脑袋报“4–8 分钟”。

## How to Run

Call `run_workflow` with:
- `ScriptPath`: `/Users/sunlay/.gemini/config/skills/rigorous-math-prover/scripts/prove_workflow.py`
- `Cwd`: `/Users/sunlay/.gemini/config/skills/rigorous-math-prover`
- `Description`: `"Run Rigorous Math Prover & Counterexample Gate"`
- `Args`:
  ```json
  {
    "work_dir": "/absolute/path/to/writable_proof_workspace",
    "goal": "Exact mathematical theorem goal, context definitions, and target conclusions to formulate/repair and certify",
    "context_files": ["/optional/abs/path/to/main.tex"],
    "mode": "balanced",
    "max_rounds": 3,
    "trials_per_regime": 100
  }
  ```

## Output Files Written to `work_dir`

- `theorem_latex.tex`: Certified drop-in LaTeX `\begin{theorem}...\end{theorem}\begin{proof}...\end{proof}`.
- `executable_spec.py` & `adversarial_attack.py`: Constructive sampler, end-to-end conclusion verifier, and adversarial edge-case suite.
- `referee_report.md`: Line-by-line formal audit & spec-to-LaTeX correspondence report.
- `proof_certificate.json`: Final verification status, trial counts, max numerical residual, and round history.
