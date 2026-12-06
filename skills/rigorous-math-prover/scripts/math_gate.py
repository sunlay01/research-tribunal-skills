#!/usr/bin/env python3
"""Deterministic 0-Token Python Non-Vacuity, Monte-Carlo Fuzzing & Adversarial Gate."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path


def _find_scientific_python() -> str:
    candidates = []
    for cand in (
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
    return sys.executable


RUNNER_CODE = textwrap.dedent("""
import importlib.util
import json
import math
import sys
import traceback
import numpy as np

spec_path = sys.argv[1]
trials_per_regime = int(sys.argv[2])
adv_path = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else ""

def load_mod(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return mod

try:
    mod = load_mod("executable_spec", spec_path)
    for fn in ("sample_valid_instance", "assert_premises", "check_conclusions"):
        if not hasattr(mod, fn):
            raise RuntimeError(f"executable_spec.py missing required function: {fn}")
    regimes = list(getattr(mod, "REGIMES", ["interior", "asymmetric", "boundary", "minimal_dim"]))
    if len(regimes) < 3:
        raise RuntimeError("REGIMES must declare at least 3 distinct regimes")

    rng = np.random.default_rng(20261203)
    total_trials = 0
    max_err = 0.0
    regime_stats = {}

    for reg in regimes:
        reg_max = 0.0
        for t in range(trials_per_regime):
            total_trials += 1
            inst = mod.sample_valid_instance(rng, reg)
            if not isinstance(inst, dict) or len(inst) == 0:
                raise RuntimeError(f"Empty instance returned in regime={reg}, trial={t}")
            mod.assert_premises(inst)
            res = mod.check_conclusions(inst)
            if not isinstance(res, dict) or "passed" not in res:
                raise RuntimeError("check_conclusions must return dict with 'passed' bool")
            err = float(res.get("max_error", 0.0))
            if not math.isfinite(err):
                raise RuntimeError(f"Non-finite max_error={err} in regime={reg}, trial={t}")
            reg_max = max(reg_max, err)
            max_err = max(max_err, err)
            if not bool(res["passed"]):
                print(json.dumps({
                    "ok": False,
                    "stage": "monte_carlo_fuzz",
                    "failed_regime": reg,
                    "trial": t,
                    "max_error": err,
                    "details": {k: (float(v) if isinstance(v, (int, float, np.floating)) else str(v))
                                for k, v in res.items()},
                }))
                sys.exit(0)
        regime_stats[reg] = {"trials": trials_per_regime, "max_error": reg_max}

    adv_summary = None
    if adv_path:
        adv_mod = load_mod("adversarial_attack", adv_path)
        if not hasattr(adv_mod, "run_adversarial_suite"):
            raise RuntimeError("adversarial_attack.py must define run_adversarial_suite(spec_mod) -> dict")
        adv_res = adv_mod.run_adversarial_suite(mod)
        if not isinstance(adv_res, dict) or "all_passed" not in adv_res:
            raise RuntimeError("run_adversarial_suite must return dict with 'all_passed' bool")
        adv_summary = adv_res
        if not bool(adv_res["all_passed"]):
            print(json.dumps({
                "ok": False,
                "stage": "adversarial_attack",
                "adversarial_result": adv_res,
                "regime_stats": regime_stats,
            }))
            sys.exit(0)

    print(json.dumps({
        "ok": True,
        "total_trials": total_trials,
        "max_error": max_err,
        "regime_stats": regime_stats,
        "adversarial_result": adv_summary,
    }))
except Exception as exc:
    print(json.dumps({
        "ok": False,
        "stage": "exception",
        "error": f"{type(exc).__name__}: {exc}",
        "traceback": traceback.format_exc()[-2000:],
    }))
""")


def main() -> None:
    if len(sys.argv) < 3:
        print(json.dumps({"ok": False, "error": "Usage: math_gate.py <spec.py> <trials_per_regime> [adv.py]"}))
        sys.exit(1)
    spec_path = str(Path(sys.argv[1]).resolve())
    trials = str(int(sys.argv[2]))
    adv_path = str(Path(sys.argv[3]).resolve()) if len(sys.argv) > 3 and sys.argv[3] else ""

    py_bin = _find_scientific_python()
    clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    proc = subprocess.run(
        [py_bin, "-E", "-c", RUNNER_CODE, spec_path, trials, adv_path],
        capture_output=True,
        text=True,
        env=clean_env,
        timeout=60,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        print(json.dumps({
            "ok": False,
            "stage": "subprocess_crash",
            "returncode": proc.returncode,
            "stdout": proc.stdout[-1500:],
            "stderr": proc.stderr[-1500:],
        }))
        sys.exit(0)
    print(proc.stdout.strip().splitlines()[-1])


if __name__ == "__main__":
    main()
