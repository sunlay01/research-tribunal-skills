"""
Rigorous Math Prover & Counterexample Gate Workflow (`rigorous-math-prover`).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def _resolve_skill_root(wf_args: dict | None = None) -> Path:
    if wf_args and wf_args.get("skill_dir"):
        return Path(wf_args["skill_dir"]).resolve()
    if "__file__" in globals():
        cand = Path(__file__).resolve().parent.parent
        if (cand / "SKILL.md").exists():
            return cand
    cwd = Path.cwd().resolve()
    if (cwd / "SKILL.md").exists():
        return cwd
    raise RuntimeError("Cannot locate skill root: set Cwd to the skill directory or pass 'skill_dir' in Args.")


CONCISE_GUARD = (
    "\n## 强约束：精炼度与轮次红线（严禁写巨型文件或死循环调脚本！）\n"
    "- `theorem_latex.tex` 必须是可直接嵌入正文的精炼定理与证明（严格控制在 **40–85 行** 以内，严禁写成几百行长文！）；\n"
    "- `executable_spec.py` 保持 **120–240 行** 干净闭合的 `numpy` 精确总体矩／解析计算（用精确解析协方差与有限状态精确枚举代替慢速大样本蒙特卡洛抽样，单次 `check_conclusions` 耗时 `< 5ms`！）；\n"
    "- `adversarial_attack.py` 保持 **80–160 行**；\n"
    "- **总工具调用严格 <= 5 轮**；调用 `run_command` 时直接写 `python3 /abs/path/script.py`，严禁在整条命令外层多套一层转义双引号！测试一通过立即调 `finish`。\n"
)


def load_role(skill_root: Path, name: str) -> str:
    return (skill_root / "references" / f"{name}.md").read_text(encoding="utf-8") + CONCISE_GUARD


def _detect_scientific_python() -> str:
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


def _sha256_file(path: Path) -> str:
    if not path.exists():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_math_gate(
    gate_script: Path,
    spec_path: Path,
    trials: int,
    adv_path: Path | None = None,
    sci_python: str = "",
) -> dict:
    t0 = time.monotonic()
    cmd = [sys.executable, str(gate_script), str(spec_path), str(trials)]
    if adv_path and adv_path.exists():
        cmd.append(str(adv_path))
    env = dict(os.environ)
    if sci_python:
        env["MATH_GATE_PYTHON"] = sci_python
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90, env=env)
    elapsed = round(time.monotonic() - t0, 2)
    if not proc.stdout.strip():
        return {"ok": False, "stage": "gate_empty", "elapsed_sec": elapsed, "stderr": proc.stderr[-1000:]}
    try:
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        out["elapsed_sec"] = elapsed
        return out
    except Exception as exc:
        return {"ok": False, "stage": "gate_json_error", "elapsed_sec": elapsed, "error": str(exc), "raw": proc.stdout[-1000:]}


PROVER_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "premises_list": {"type": "array", "items": {"type": "string"}},
        "conclusions_list": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "premises_list", "conclusions_list"],
}

FUZZER_SCHEMA = {
    "type": "object",
    "properties": {
        "num_attacks_written": {"type": "integer"},
        "attack_vectors": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["num_attacks_written", "attack_vectors"],
}

REFEREE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "BLOCK"]},
        "blocking_defects": {"type": "array", "items": {"type": "string"}},
        "minor_notes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["verdict", "blocking_defects", "minor_notes"],
}


async def execute_workflow(wf_args: dict) -> dict:
    t0 = time.monotonic()
    skill_root = _resolve_skill_root(wf_args)
    gate_script = skill_root / "scripts" / "math_gate.py"
    work_dir = Path(wf_args["work_dir"]).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    goal = wf_args["goal"]
    context_files = wf_args.get("context_files", [])
    mode = str(wf_args.get("mode", "full")).strip().lower()
    max_rounds = int(wf_args.get("max_rounds", 3))
    trials_per_regime = int(wf_args.get("trials_per_regime", 100))

    prover_model = "flash" if mode == "fast" else "inherit"
    referee_model = "inherit" if mode == "full" else "flash"
    fuzzer_model = "flash"
    sci_python = _detect_scientific_python()

    tex_path = work_dir / "theorem_latex.tex"
    spec_path = work_dir / "executable_spec.py"
    adv_path = work_dir / "adversarial_attack.py"
    ref_path = work_dir / "referee_report.md"
    cert_path = work_dir / "proof_certificate.json"

    prover_role = load_role(skill_root, "prover")
    fuzzer_role = load_role(skill_root, "fuzzer")
    referee_role = load_role(skill_root, "referee")

    # Stateful Prover reused across rounds so R2/R3 avoid cold-start file rereading
    prover_agent = agent(
        prover_role,
        PROVER_SCHEMA,
        role="Theorem Architect (Stateful)",
        model=prover_model,
    )
    prover_started = False

    resume_existing = bool(wf_args.get("resume_from_existing", False))
    history = []
    feedback = ""
    last_passed_tex_hash = ""
    last_passed_referee = None

    for rnd in range(1, max_rounds + 1):
        phase(f"Round {rnd}/{max_rounds}: Constructive Formulation & Python Gate")
        t_prover = time.monotonic()
        if rnd == 1 and resume_existing and tex_path.exists() and spec_path.exists() and not feedback:
            prover_res = {
                "summary": "Resumed from existing theorem_latex.tex and executable_spec.py",
                "premises_list": ["(resumed)"],
                "conclusions_list": ["(resumed)"],
            }
            log("Prover R1: Resumed existing candidate files directly into 0-Token Gate")
        elif not prover_started:
            ctx_str = "\n".join(f"- `{p}`" for p in context_files) if context_files else "- (none)"
            fb_block = f"\n\n## 上一轮门禁／盲审打回的致命反例与缺陷（必须逐条彻底修复！）\n{feedback}\n" if feedback else ""
            prover_prompt = (
                f"## 工作目录\n`{work_dir}`\n\n"
                f"## 参考上下文文件（按需靶向读取相关行，严禁发散）\n{ctx_str}\n\n"
                f"## 待证明／修复的数学目标\n{goal}"
                f"{fb_block}\n"
                f"请编写／更新 `{tex_path}`（40–85 行精炼正文级 LaTeX）与 `{spec_path}`（120–240 行解析总体计算），"
                f"然后直接运行一次 `{sci_python} {gate_script} {spec_path} 20` 确认输出 `\"ok\": true`，立即调用 `finish`。"
            )
            prover_res = await prover_agent(prover_prompt)
            prover_started = True
            log(f"Prover R{rnd}: {prover_res['summary']}")
        else:
            spec_only_hint = (
                "\n（注意：上一轮盲审数学裁判已判 `PASS`；如果本次仅是 `executable_spec.py` 浮点/数值精度问题，"
                "**请保持 `theorem_latex.tex` 原封不动**，只修 `executable_spec.py`，工作流将自动短路跳过重复盲审！）"
                if last_passed_tex_hash
                else ""
            )
            repair_prompt = (
                f"## Round {rnd} 增量修复指令（沿用你在上一轮的上下文，无需重读无关文件）\n"
                f"{feedback}{spec_only_hint}\n\n"
                f"请直接做最小外科手术式修复，运行一次 `{sci_python} {gate_script} {spec_path} 20` 确认 `\"ok\": true` 后立即调用 `finish`。"
            )
            prover_res = await prover_agent(repair_prompt)
            log(f"Prover R{rnd} (stateful repair): {prover_res['summary']}")
        prover_sec = round(time.monotonic() - t_prover, 1)

        gate1 = run_math_gate(gate_script, spec_path, trials_per_regime, None, sci_python)
        log(f"0-Token Monte-Carlo Gate R{rnd}: ok={gate1.get('ok')} max_err={gate1.get('max_error')} ({gate1.get('elapsed_sec')}s)")
        if not gate1.get("ok"):
            feedback = f"- **0-Token Monte-Carlo Gate 失败**：\n```json\n{json.dumps(gate1, ensure_ascii=False, indent=2)}\n```"
            history.append({"round": rnd, "timings_sec": {"prover": prover_sec, "gate_mc": gate1.get("elapsed_sec")}, "gate_mc": gate1, "certified": False})
            continue

        cur_tex_hash = _sha256_file(tex_path)
        if last_passed_tex_hash and cur_tex_hash == last_passed_tex_hash and adv_path.exists() and last_passed_referee is not None:
            phase(f"Round {rnd}/{max_rounds}: Short-Circuit Gate Re-Verification (LaTeX unchanged & Referee already PASS)")
            gate_adv = run_math_gate(gate_script, spec_path, trials_per_regime, adv_path, sci_python)
            log(f"Short-Circuit Adversarial Gate R{rnd}: ok={gate_adv.get('ok')} ({gate_adv.get('elapsed_sec')}s)")
            round_rec = {
                "round": rnd,
                "short_circuited_referee": True,
                "timings_sec": {"prover": prover_sec, "gate_mc": gate1.get("elapsed_sec"), "gate_adv": gate_adv.get("elapsed_sec")},
                "prover": prover_res,
                "gate_mc": gate1,
                "gate_adversarial": gate_adv,
                "referee": last_passed_referee,
                "certified": bool(gate_adv.get("ok")),
            }
            history.append(round_rec)
            if round_rec["certified"]:
                cert = {
                    "status": "CERTIFIED",
                    "mode": mode,
                    "rounds_used": rnd,
                    "elapsed_seconds": round(time.monotonic() - t0, 1),
                    "total_mc_trials": gate_adv.get("total_trials"),
                    "max_numerical_error": gate_adv.get("max_error"),
                    "adversarial_result": gate_adv.get("adversarial_result"),
                    "referee_verdict": last_passed_referee,
                    "files": {
                        "theorem_latex": str(tex_path),
                        "executable_spec": str(spec_path),
                        "adversarial_attack": str(adv_path),
                        "referee_report": str(ref_path),
                    },
                    "history": history,
                }
                cert_path.write_text(json.dumps(cert, ensure_ascii=False, indent=2), encoding="utf-8")
                return cert
            feedback = f"- **短路复检仍未通过既有对抗攻击脚本**：\n```json\n{json.dumps(gate_adv, ensure_ascii=False, indent=2)}\n```"
            continue

        phase(f"Round {rnd}/{max_rounds}: Parallel Adversarial Fuzzer & Blind Proof Referee")
        if adv_path.exists():
            adv_path.unlink()

        fuzzer_prompt = (
            f"{fuzzer_role}\n\n"
            f"## 目标文件\n- 定理与证明：`{tex_path}`\n- 可执行规范：`{spec_path}`\n- 输出攻击脚本：`{adv_path}`\n\n"
            f"请读取上述两个文件，编写 `{adv_path}`（工具调用 <= 3 轮），然后调用 `finish`。"
        )
        referee_prompt = (
            f"{referee_role}\n\n"
            f"## 待审文件\n- 定理与证明：`{tex_path}`\n- 可执行规范：`{spec_path}`\n- 审查报告输出路径：`{ref_path}`\n\n"
            f"## 原始数学任务边界\n{goal}\n\n"
            f"请逐行核查量词、非空性、奇点定义域、逻辑跳步以及 Spec–LaTeX 等价性，写入 `{ref_path}`（工具调用 <= 3 轮），然后调用 `finish`。"
        )

        async def _run_seat(kind: str):
            ts = time.monotonic()
            if kind == "fuzzer":
                res = await agent(
                    fuzzer_prompt,
                    FUZZER_SCHEMA,
                    role=f"Blind Counterexample Hunter (R{rnd})",
                    model=fuzzer_model,
                )
            else:
                res = await agent(
                    referee_prompt,
                    REFEREE_SCHEMA,
                    role=f"Blind Formal Proof Referee (R{rnd})",
                    model=referee_model,
                )
            return res, round(time.monotonic() - ts, 1)

        (fuzzer_res, fuzzer_sec), (referee_res, referee_sec) = await parallel(["fuzzer", "referee"], _run_seat)
        gate_adv = run_math_gate(gate_script, spec_path, trials_per_regime, adv_path, sci_python)
        log(
            f"Adversarial Gate R{rnd}: ok={gate_adv.get('ok')} ({gate_adv.get('elapsed_sec')}s) | "
            f"Fuzzer={fuzzer_sec}s | Referee={referee_sec}s verdict={referee_res['verdict']} defects={len(referee_res['blocking_defects'])}"
        )

        referee_passed = referee_res["verdict"] == "PASS" and len(referee_res["blocking_defects"]) == 0
        if referee_passed:
            last_passed_tex_hash = cur_tex_hash
            last_passed_referee = referee_res
        else:
            last_passed_tex_hash = ""
            last_passed_referee = None

        round_rec = {
            "round": rnd,
            "timings_sec": {
                "prover": prover_sec,
                "gate_mc": gate1.get("elapsed_sec"),
                "fuzzer": fuzzer_sec,
                "referee": referee_sec,
                "gate_adv": gate_adv.get("elapsed_sec"),
            },
            "prover": prover_res,
            "gate_mc": gate1,
            "fuzzer": fuzzer_res,
            "gate_adversarial": gate_adv,
            "referee": referee_res,
            "certified": bool(gate_adv.get("ok")) and referee_passed,
        }
        history.append(round_rec)

        if round_rec["certified"]:
            cert = {
                "status": "CERTIFIED",
                "mode": mode,
                "rounds_used": rnd,
                "elapsed_seconds": round(time.monotonic() - t0, 1),
                "total_mc_trials": gate_adv.get("total_trials"),
                "max_numerical_error": gate_adv.get("max_error"),
                "adversarial_result": gate_adv.get("adversarial_result"),
                "referee_verdict": referee_res,
                "files": {
                    "theorem_latex": str(tex_path),
                    "executable_spec": str(spec_path),
                    "adversarial_attack": str(adv_path),
                    "referee_report": str(ref_path),
                },
                "history": history,
            }
            cert_path.write_text(json.dumps(cert, ensure_ascii=False, indent=2), encoding="utf-8")
            return cert

        fb_parts = []
        if not gate_adv.get("ok"):
            fb_parts.append(f"- **独立反例猎人攻击脚本击穿了定理/规范**：\n```json\n{json.dumps(gate_adv, ensure_ascii=False, indent=2)}\n```")
        if referee_res["verdict"] != "PASS" or referee_res["blocking_defects"]:
            defects_md = "\n".join(f"  - {d}" for d in referee_res["blocking_defects"])
            fb_parts.append(f"- **独立盲审数学裁判判 `BLOCK`**：\n{defects_md}")
        feedback = "\n\n".join(fb_parts)

    cert = {
        "status": "FAILED_TO_CERTIFY",
        "rounds_used": max_rounds,
        "elapsed_seconds": round(time.monotonic() - t0, 1),
        "last_feedback": feedback,
        "history": history,
    }
    cert_path.write_text(json.dumps(cert, ensure_ascii=False, indent=2), encoding="utf-8")
    return cert


result = await execute_workflow(args)
print(json.dumps(result, ensure_ascii=False, indent=2))
