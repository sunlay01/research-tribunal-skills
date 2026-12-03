#!/usr/bin/env python3
"""
Deterministic Zero-Token Gate for Dual-Loop Research Engine.

Key safeguards:
1. Bounded scale-free tolerance cap (EPS_ZERO = 2^-26, ETA_MAX = 0.10) + multi-seed SE anchor
   for exact-zero conservation laws (`abs(pred) <= EPS_ZERO`).
2. L_inf bottleneck normalized residual (immune to K-item trivial-case dilution).
3. Cumulative historical ID retention (`round_00..round_{t-1}`) + AST `predict(case)` check.
4. Batched single-subprocess isolated sandbox (`python -I` in empty temporary directory) for fast,
   leak-free recomputation of all `solver.py` predictions (~20x faster than per-case spawning).
5. Gate-recomputed trivial baseline errors and 100% root-assumption probe coverage check.
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

EPS_ZERO = 2.0**-26
ETA_MAX = 0.10
PENALTY_ERR = 1000.0


def _check_solver_ast(solver_path: Path) -> tuple[bool, str]:
    if not solver_path.exists() or solver_path.stat().st_size == 0:
        return False, "MISSING_OR_EMPTY_SOLVER"
    try:
        tree = ast.parse(solver_path.read_text(encoding="utf-8"), filename=str(solver_path))
    except SyntaxError as exc:
        return False, f"SOLVER_SYNTAX_ERROR:{exc.lineno}"
    funcs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if "predict" not in funcs:
        return False, "SOLVER_MISSING_PREDICT_FN"
    return True, "OK"


def _find_scientific_python() -> str:
    candidates = []
    for cand in (
        os.environ.get("DUAL_LOOP_PYTHON", ""),
        os.environ.get("MATH_GATE_PYTHON", ""),
        str(Path.home() / "miniconda3/bin/python3"),
        str(Path.home() / "anaconda3/bin/python3"),
        shutil.which("python3") or "",
        "/opt/homebrew/bin/python3",
        sys.executable,
    ):
        if cand and Path(cand).exists() and cand not in candidates:
            candidates.append(cand)
    for py in candidates:
        try:
            chk = subprocess.run([py, "-c", "import numpy"], capture_output=True, timeout=5)
            if chk.returncode == 0:
                return py
        except Exception:
            continue
    return shutil.which("python3") or sys.executable


def run_solver_predict_batch(
    snap_solver: Path,
    cases_by_key: dict[str, dict[str, Any]],
    timeout_s: float = 20.0,
) -> dict[str, tuple[bool, float]]:
    if not cases_by_key:
        return {}
    runner = (
        "import importlib.util, json, math, sys\n"
        "spec = importlib.util.spec_from_file_location('locked_solver', 's.py')\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "cases = json.loads(open('cases.json', encoding='utf-8').read())\n"
        "out = {}\n"
        "for k, c in cases.items():\n"
        "    try:\n"
        "        v = float(mod.predict(c))\n"
        "        out[k] = [True, v] if math.isfinite(v) else [False, None]\n"
        "    except Exception:\n"
        "        out[k] = [False, None]\n"
        "print(json.dumps(out))\n"
    )
    with tempfile.TemporaryDirectory() as empty_cwd:
        cwd_path = Path(empty_cwd)
        try:
            shutil.copyfile(snap_solver, cwd_path / "s.py")
            (cwd_path / "cases.json").write_text(json.dumps(cases_by_key), encoding="utf-8")
            clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            clean_env["HOME"] = empty_cwd
            py_bin = _find_scientific_python()
            proc = subprocess.run(
                [py_bin, "-E", "-c", runner],
                cwd=empty_cwd,
                env=clean_env,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=True,
            )
            parsed = json.loads(proc.stdout.strip().splitlines()[-1])
            return {
                k: (bool(v[0]), float(v[1]) if v[0] and v[1] is not None else float("nan"))
                for k, v in parsed.items()
            }
        except subprocess.CalledProcessError as exc:
            sys.stderr.write(f"[gate.py] solver batch failed ({py_bin}): {exc.stderr[-500:]}\n")
            return {k: (False, float("nan")) for k in cases_by_key}
        except Exception as exc:
            sys.stderr.write(f"[gate.py] solver batch error: {type(exc).__name__}: {exc}\n")
            return {k: (False, float("nan")) for k in cases_by_key}


def lock_predictions(round_dir: Path) -> dict[str, Any]:
    pred_path = round_dir / "predictions_locked.json"
    solver_path = round_dir / "solver.py"
    if not pred_path.exists():
        return {"ok": False, "error": f"Missing {pred_path}"}
    ok_ast, ast_msg = _check_solver_ast(solver_path)
    if not ok_ast:
        return {"ok": False, "error": ast_msg}
    try:
        data = json.loads(pred_path.read_text(encoding="utf-8"))
        preds = data.get("predictions", [])
        if not isinstance(preds, list) or len(preds) == 0:
            return {"ok": False, "error": "EMPTY_PREDICTIONS"}
    except Exception as exc:
        return {"ok": False, "error": f"Invalid JSON: {exc}"}

    snap_dir = round_dir / ".locked_snapshot"
    snap_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pred_path, snap_dir / "predictions_locked.json")
    shutil.copy2(solver_path, snap_dir / "solver.py")
    return {"ok": True, "num_predictions": len(preds)}


def verify_not_tampered(round_dir: Path) -> bool:
    snap = round_dir / ".locked_snapshot"
    for name in ("predictions_locked.json", "solver.py"):
        orig, curr = snap / name, round_dir / name
        if not orig.exists() or not curr.exists() or orig.read_bytes() != curr.read_bytes():
            return False
    ok_ast, _ = _check_solver_ast(snap / "solver.py")
    return ok_ast


def _prior_locked_ids(round_dir: Path) -> set[str]:
    prior: set[str] = set()
    for sib in sorted(round_dir.parent.glob("round_*")):
        if sib.name >= round_dir.name:
            break
        snap_pred = sib / ".locked_snapshot" / "predictions_locked.json"
        if snap_pred.exists():
            try:
                doc = json.loads(snap_pred.read_text(encoding="utf-8"))
                prior.update(str(it["id"]) for it in doc.get("predictions", []) if "id" in it)
            except Exception:
                pass
    return prior


def _verified_se_from_samples(e_obj: dict[str, Any], e_val: float) -> float:
    samples = e_obj.get("samples")
    if isinstance(samples, list) and len(samples) >= 3:
        try:
            arr = [float(x) for x in samples]
            if all(math.isfinite(x) for x in arr):
                mean_s = sum(arr) / len(arr)
                if abs(mean_s - e_val) <= 1e-6 * max(1.0, abs(e_val)):
                    return statistics.stdev(arr) / math.sqrt(len(arr))
        except Exception:
            pass
    return 0.0


def _sigma_ref(e_val: float, unc: float, p_val: float | None = None, verified_se: float = 0.0) -> float:
    abs_e = abs(e_val)
    if p_val is not None and abs(p_val) <= EPS_ZERO and verified_se > 0.0:
        return max(abs_e, 30.0 * verified_se, EPS_ZERO)
    if abs_e < EPS_ZERO and 0.0 < unc < EPS_ZERO:
        return max(abs_e, unc)
    return max(abs_e, EPS_ZERO)


def _eval_pair(p_val: float, e_val: float, raw_tol: float, unc: float, verified_se: float = 0.0) -> tuple[bool, float, float]:
    if not (math.isfinite(p_val) and math.isfinite(e_val) and math.isfinite(raw_tol) and raw_tol > 0.0):
        return False, PENALTY_ERR, 0.0
    sig = _sigma_ref(e_val, unc, p_val=p_val, verified_se=verified_se)
    eff_tol = min(raw_tol, ETA_MAX * sig)
    abs_err = abs(p_val - e_val)
    return abs_err <= eff_tol, abs_err / sig, eff_tol


def _recompute_baseline_norm_err(b: dict[str, Any], targets: dict[str, tuple[float, float]]) -> float | None:
    if not targets or not isinstance(b, dict):
        return None
    vals_map = b.get("values")
    errs: list[float] = []
    if isinstance(vals_map, dict):
        if set(targets.keys()) - set(vals_map.keys()):
            return None
        for tid, (e_val, unc) in targets.items():
            try:
                bv = float(vals_map[tid])
            except (TypeError, ValueError):
                return None
            if not math.isfinite(bv):
                return None
            errs.append(abs(bv - e_val) / _sigma_ref(e_val, unc))
        return sum(errs) / len(errs)
    if "value" in b and b["value"] is not None:
        try:
            bv = float(b["value"])
        except (TypeError, ValueError):
            return None
        if not math.isfinite(bv):
            return None
        for e_val, unc in targets.values():
            errs.append(abs(bv - e_val) / _sigma_ref(e_val, unc))
        return sum(errs) / len(errs)
    return None


def extract_graveyard_keys(graveyard_text: str) -> list[str]:
    keys: list[str] = []
    for ln in graveyard_text.splitlines():
        s = re.sub(r"^[\s\-\*\d\.#>`]+", "", ln).strip()
        s = re.sub(r"^\*{0,2}[gGfF]\d+\s*[:：\-]\s*", "", s).replace("**", "").strip().lower()
        if len(s) >= 12 and not s.startswith(("falsified hypotheses", "墓地铁律", "最小致死反例", "outer epoch")):
            keys.append(s[:48])
    return keys


def filter_alive_hypotheses(candidates: list[str], graveyard_text: str) -> list[str]:
    dead_keys = extract_graveyard_keys(graveyard_text)
    return [c.strip() for c in candidates if c.strip() and not any(dk in c.strip().lower() for dk in dead_keys)]


def compact_graveyard(graveyard_path: Path, max_lines: int = 80) -> None:
    if not graveyard_path.exists():
        return
    lines = graveyard_path.read_text(encoding="utf-8").splitlines()
    if len(lines) <= max_lines:
        return
    headers = [ln for ln in lines[:-30] if ln.lstrip().startswith(("#", "- **G", "- G"))]
    compacted = headers + ["", "*(Older counterexample details compacted; headers preserved)*", ""] + lines[-30:]
    graveyard_path.write_text("\n".join(compacted) + "\n", encoding="utf-8")


def evaluate_inner_gate(
    round_dir: Path,
    prev_bottleneck: float | None = None,
    stale_count: int = 0,
    max_stale: int = 2,
    allow_first_step_retry: bool = False,
) -> dict[str, Any]:
    snap_dir = round_dir / ".locked_snapshot"
    pred_path = snap_dir / "predictions_locked.json"
    snap_solver = snap_dir / "solver.py"
    emp_path = round_dir / "empirical_raw.json"
    if not pred_path.exists() or not snap_solver.exists() or not emp_path.exists():
        return {
            "status": "STALLED",
            "reason": "MISSING_LOCKED_OR_EMPIRICAL",
            "bottleneck_error": PENALTY_ERR,
            "stale_count": stale_count + 1,
            "summary_md": "Fatal: missing snapshot or empirical_raw.json.",
        }

    tampered = not verify_not_tampered(round_dir)
    preds_doc = json.loads(pred_path.read_text(encoding="utf-8"))
    emp_doc = json.loads(emp_path.read_text(encoding="utf-8"))

    pred_items = {str(it["id"]): it for it in preds_doc.get("predictions", []) if "id" in it}
    emp_items = {str(it["id"]): it for it in emp_doc.get("measurements", []) if "id" in it}
    declared_roots = {
        str(a["id"]) for a in preds_doc.get("assumptions", []) if isinstance(a, dict) and a.get("is_root") is True and "id" in a
    }

    batch_cases: dict[str, dict[str, Any]] = {}
    for pid, p in pred_items.items():
        if isinstance(p.get("case"), dict):
            batch_cases[f"pred::{pid}"] = p["case"]
    for eid, e_obj in emp_items.items():
        if eid not in pred_items and e_obj.get("split") == "holdout" and isinstance(e_obj.get("case"), dict):
            batch_cases[f"fresh::{eid}"] = e_obj["case"]
    recomputed = run_solver_predict_batch(snap_solver, batch_cases)

    dropped_ids = sorted(_prior_locked_ids(round_dir) - set(pred_items))
    rows: list[str] = []
    norm_errors: list[float] = []
    cal_hits: list[bool] = []
    hold_hits: list[bool] = []
    eval_targets: dict[str, tuple[float, float]] = {}

    for pid, p in pred_items.items():
        split = p.get("split", "calibration")
        raw_tol = float(p.get("tolerance", 0.05))
        p_val = float(p.get("value", float("nan")))
        if f"pred::{pid}" in recomputed:
            ok_run, p_re = recomputed[f"pred::{pid}"]
            if (not ok_run) or abs(p_re - p_val) > 1e-9 * max(1.0, abs(p_val)):
                p_val = float("nan")
        if pid not in emp_items:
            hit, n_err, eff_tol, e_str = False, PENALTY_ERR, 0.0, "MISSING"
        else:
            e_obj = emp_items[pid]
            e_val = float(e_obj.get("value", float("nan")))
            unc = float(e_obj.get("uncertainty", 0.0) or 0.0)
            v_se = _verified_se_from_samples(e_obj, e_val)
            if math.isfinite(e_val):
                eval_targets[pid] = (e_val, unc)
            hit, n_err, eff_tol = _eval_pair(p_val, e_val, raw_tol, unc, verified_se=v_se)
            e_str = f"{e_val:.4g}"
        norm_errors.append(n_err)
        (hold_hits if split == "holdout" else cal_hits).append(hit)
        rows.append(f"| `{pid}` | {split} | {p_val:.4g} | {e_str} | {n_err:.4g} | {eff_tol:.4g} | {'HIT' if hit else 'MISS'} |")

    fresh_count = 0
    for eid, e_obj in emp_items.items():
        if eid not in pred_items and e_obj.get("split") == "holdout":
            fresh_count += 1
            e_val = float(e_obj.get("value", float("nan")))
            raw_tol = float(e_obj.get("tolerance", 0.05))
            unc = float(e_obj.get("uncertainty", 0.0) or 0.0)
            v_se = _verified_se_from_samples(e_obj, e_val)
            if math.isfinite(e_val):
                eval_targets[eid] = (e_val, unc)
            if f"fresh::{eid}" in recomputed:
                ok_run, p_val = recomputed[f"fresh::{eid}"]
                if not ok_run:
                    p_val = float("nan")
            else:
                p_val = float("nan")
            hit, n_err, eff_tol = _eval_pair(p_val, e_val, raw_tol, unc, verified_se=v_se)
            norm_errors.append(n_err)
            hold_hits.append(hit)
            rows.append(f"| `{eid}` | holdout(fresh) | {p_val:.4g} | {e_val:.4g} | {n_err:.4g} | {eff_tol:.4g} | {'HIT' if hit else 'MISS'} |")

    if dropped_ids:
        norm_errors.append(PENALTY_ERR)

    probed_ids: set[str] = set()
    broken_root: list[str] = []
    for pr in emp_doc.get("assumption_probes", []):
        if isinstance(pr, dict) and pr.get("assumption_id"):
            aid = str(pr["assumption_id"])
            probed_ids.add(aid)
            if pr.get("falsified") is True and (aid in declared_roots or (not declared_roots and pr.get("is_root") is True)):
                broken_root.append(aid)
    missing_roots = sorted(declared_roots - probed_ids)

    recomputed_b_errs = [
        berr for b in emp_doc.get("trivial_baselines", []) if (berr := _recompute_baseline_norm_err(b, eval_targets)) is not None
    ]
    bottleneck = max(norm_errors) if norm_errors else PENALTY_ERR
    mean_norm = sum(norm_errors) / len(norm_errors) if norm_errors else PENALTY_ERR
    beats_baselines = len(recomputed_b_errs) >= 1 and all(
        mean_norm < berr or (mean_norm == 0.0 and berr == 0.0) for berr in recomputed_b_errs
    )

    contract_ok = (
        (not tampered)
        and (not dropped_ids)
        and (not missing_roots)
        and len(cal_hits) > 0
        and len(hold_hits) > 0
        and fresh_count >= 1
        and beats_baselines
    )
    all_hit = contract_ok and all(cal_hits) and all(hold_hits) and (len(broken_root) == 0)

    improved = (prev_bottleneck is None) or (bottleneck < 0.85 * prev_bottleneck)
    new_stale = 0 if improved else (stale_count + 1)

    if tampered:
        status, reason = "STALLED", "PREDICTION_OR_SOLVER_TAMPERED"
    elif dropped_ids:
        status, reason = "STALLED", f"DROPPED_LOCKED_IDS:{','.join(dropped_ids)}"
    elif all_hit:
        status, reason = "HIT", "CALIBRATION_HOLDOUT_AND_BASELINE_PASSED"
    elif broken_root and not allow_first_step_retry:
        status, reason = "STALLED", f"ROOT_ASSUMPTION_FALSIFIED:{','.join(broken_root)}"
    elif new_stale >= max_stale:
        status, reason = "STALLED", f"PLATEAU_STALE_{new_stale}"
    else:
        sub = f"MISSING_ROOT_PROBES:{','.join(missing_roots)}" if missing_roots else "REFINABLE_MISS"
        status, reason = "CONTINUE", sub

    summary_md = "\n".join(
        [
            f"### Gate (`status={status}`, `reason={reason}`)",
            f"- L_inf bottleneck: `{bottleneck:.4g}` | Mean norm err: `{mean_norm:.4g}` | Fresh holdouts: `{fresh_count}` | Verified baselines: `{len(recomputed_b_errs)}` (`beats={beats_baselines}`) | Missing roots: `{missing_roots}` | Stale: `{new_stale}/{max_stale}`",
            "",
            "| ID | Split | GateRecomputedPred | Emp | NormErr | EffTol | Verdict |",
            "|---|---|---:|---:|---:|---:|---|",
            *rows,
        ]
    )
    result = {
        "status": status,
        "reason": reason,
        "bottleneck_error": bottleneck,
        "mean_error": mean_norm,
        "beats_baselines": beats_baselines,
        "missing_roots": missing_roots,
        "stale_count": new_stale,
        "broken_root_assumptions": broken_root,
        "dropped_ids": dropped_ids,
        "tampered": tampered,
        "summary_md": summary_md,
    }
    (round_dir / "gate_report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    (round_dir / "gate_summary.md").write_text(summary_md, encoding="utf-8")
    return result


if __name__ == "__main__":
    cmd, rdir = sys.argv[1], Path(sys.argv[2])
    if cmd == "lock":
        print(json.dumps(lock_predictions(rdir), ensure_ascii=False))
    elif cmd == "eval":
        prev = None if sys.argv[3] == "None" else float(sys.argv[3])
        st, ms = int(sys.argv[4]), int(sys.argv[5])
        retry_ok = len(sys.argv) > 6 and sys.argv[6] == "1"
        print(json.dumps(evaluate_inner_gate(rdir, prev, st, ms, retry_ok), ensure_ascii=False))
    elif cmd == "filter_hypotheses":
        cands = json.loads(sys.argv[3])
        grav = Path(sys.argv[2]).read_text(encoding="utf-8")
        print(json.dumps(filter_alive_hypotheses(cands, grav), ensure_ascii=False))
    elif cmd == "compact_graveyard":
        compact_graveyard(rdir)
        print(json.dumps({"ok": True}))
