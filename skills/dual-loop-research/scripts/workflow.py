"""
Domain-Agnostic Nested Dual-Loop Autonomous Research Engine (`dual-loop-research`).
Includes automatic disk-checkpoint resume and transient TLS/API retry resilience.
"""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

CONCISE_GUARD = (
    "\n## 速度与精炼准则（软指引，切勿删空行内耗）\n"
    "- 保持代码与文档精炼清晰（建议代码 ~100-220 行、文档 <= 80 行），严禁浪费轮次专门压缩行数；\n"
    "- 总工具调用尽量控制在 <= 6 轮以内，合并读写与测试命令，单次运行 < 35s；\n"
    "- 写完目标文件后立即调用 `finish` 返回精炼要点（每条 <= 120 字），不在 JSON 内重复粘贴长篇全文。\n"
)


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


def load_role(skill_root: Path, name: str) -> str:
    return (skill_root / "references" / f"{name}.md").read_text(encoding="utf-8") + CONCISE_GUARD


def run_gate_cli(gate_script: Path, *cli_args: str) -> dict | list:
    proc = subprocess.run(
        [sys.executable, str(gate_script), *cli_args],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


async def safe_call(coro_fn, fallback: dict) -> dict:
    try:
        res = await coro_fn()
        return {"ok": True, "data": res}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "data": fallback}


async def agent_resilient(
    prompt: str,
    *,
    schema: dict,
    role: str,
    model: str,
    disk_recover_fn=None,
    max_retries: int = 2,
) -> dict:
    if disk_recover_fn is not None:
        recovered = disk_recover_fn()
        if recovered is not None:
            log(f"[{role}] Resumed directly from verified on-disk checkpoint.")
            return recovered

    last_exc = None
    for attempt in range(max_retries + 1):
        try:
            extra = (
                ""
                if attempt == 0
                else f"\n\n[系统重试提示 第 {attempt} 次] 前次连接中断；若目标目录下部分文件已生成，请直接检查复用并尽快完成剩余文件后调用 `finish`。"
            )
            return await agent(prompt + extra, schema=schema, role=role, model=model)
        except Exception as exc:
            last_exc = exc
            if disk_recover_fn is not None:
                recovered = disk_recover_fn()
                if recovered is not None:
                    log(f"[{role}] Recovered valid disk artifacts after transient error ({exc}).")
                    return recovered
            if attempt < max_retries:
                log(f"[{role}] Transient error ({exc}); retrying ({attempt + 1}/{max_retries})...")
                await asyncio.sleep(4 * (attempt + 1))
    raise last_exc


def _try_recover_explorer(gate_script: Path, round_dir: Path) -> dict | None:
    t_md = round_dir / "theory.md"
    s_py = round_dir / "solver.py"
    p_js = round_dir / "predictions_locked.json"
    if not (t_md.exists() and t_md.stat().st_size > 50 and s_py.exists() and p_js.exists()):
        return None
    try:
        lock_info = run_gate_cli(gate_script, "lock", str(round_dir))
        if not lock_info.get("ok"):
            return None
        doc = json.loads(p_js.read_text(encoding="utf-8"))
        assumps = [str(a.get("id", "")) for a in doc.get("assumptions", []) if isinstance(a, dict)]
        return {
            "hypothesis_summary": "Recovered from verified on-disk theory.md, solver.py, and predictions_locked.json",
            "assumptions": assumps,
            "self_aborted_nogo": False,
        }
    except Exception:
        return None


def _try_recover_experimenter(round_dir: Path) -> dict | None:
    r_py = round_dir / "run_experiments.py"
    e_js = round_dir / "empirical_raw.json"
    if not (r_py.exists() and e_js.exists() and e_js.stat().st_size > 50):
        return None
    try:
        doc = json.loads(e_js.read_text(encoding="utf-8"))
        meas = doc.get("measurements", [])
        if not isinstance(meas, list) or len(meas) == 0:
            return None
        return {
            "num_tests": len(meas),
            "fresh_holdouts_added": sum(1 for m in meas if isinstance(m, dict) and m.get("split") == "holdout"),
            "summary": "Recovered from verified on-disk empirical_raw.json",
        }
    except Exception:
        return None


SCOUT_SCHEMA = {
    "type": "object",
    "properties": {
        "full_collision": {"type": "boolean"},
        "reusable_lemmas": {"type": "array", "items": {"type": "string"}},
        "true_novel_gap": {"type": "string"},
    },
    "required": ["full_collision", "reusable_lemmas", "true_novel_gap"],
}

EXPLORER_SCHEMA = {
    "type": "object",
    "properties": {
        "hypothesis_summary": {"type": "string"},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "self_aborted_nogo": {"type": "boolean"},
    },
    "required": ["hypothesis_summary", "assumptions", "self_aborted_nogo"],
}

EXPERIMENTER_SCHEMA = {
    "type": "object",
    "properties": {
        "num_tests": {"type": "integer"},
        "fresh_holdouts_added": {"type": "integer"},
        "summary": {"type": "string"},
    },
    "required": ["num_tests", "fresh_holdouts_added", "summary"],
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "WARN", "BLOCK"]},
        "headline": {"type": "string"},
        "key_points": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["verdict", "headline", "key_points"],
}

ARBITER_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {
            "type": "string",
            "enum": ["REJECT_BACK_TO_INNER", "FORK_PIVOT", "PROMOTE", "GRADUATE", "ESCALATE"],
        },
        "ruling_summary": {"type": "string"},
        "kill_list": {"type": "array", "items": {"type": "string"}},
        "keep_list": {"type": "array", "items": {"type": "string"}},
        "next_hypotheses": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["action", "ruling_summary", "kill_list", "keep_list", "next_hypotheses"],
}


def _resolve_mode(wf_args: dict) -> str:
    raw = str(wf_args.get("mode", "")).strip().lower()
    if raw in ("fast", "quick", "lite"):
        return "fast"
    if raw in ("full", "deep", "thorough"):
        return "full"
    if "fast_mode" in wf_args:
        return "fast" if bool(wf_args["fast_mode"]) else "full"
    return "fast"


async def execute_workflow(wf_args: dict) -> dict:
    skill_root = _resolve_skill_root(wf_args)
    gate_script = skill_root / "scripts" / "gate.py"
    project_dir = Path(wf_args["project_dir"]).resolve()
    project_dir.mkdir(parents=True, exist_ok=True)
    findings_path = project_dir / "findings.md"
    graveyard_path = project_dir / "graveyard.md"
    lit_path = project_dir / "literature_map.md"

    for p, hdr in [
        (findings_path, "# Verified Findings Ledger\n"),
        (graveyard_path, "# Falsified Hypotheses Graveyard\n"),
        (lit_path, "# Literature & Prior-Art Map\n"),
    ]:
        if not p.exists():
            p.write_text(hdr, encoding="utf-8")

    goal = wf_args["goal"]
    mode = _resolve_mode(wf_args)
    heavy_model = "flash" if mode == "fast" else "inherit"
    if isinstance(wf_args.get("initial_hypotheses"), list) and wf_args["initial_hypotheses"]:
        active_hypotheses = [str(h) for h in wf_args["initial_hypotheses"] if str(h).strip()]
    else:
        active_hypotheses = [str(wf_args["initial_hypothesis"])]
    max_outer_epochs = int(wf_args.get("max_outer_epochs", 2))
    max_inner_steps = int(wf_args.get("max_inner_steps", 2))
    max_stale = int(wf_args.get("max_stale", 2))
    need_scout = not bool(wf_args.get("skip_initial_scout", False))

    async def run_fast_inner_loop(epoch_idx: int, branch_idx: int, hypothesis: str) -> dict:
        branch_dir = project_dir / "epochs" / f"epoch_{epoch_idx:02d}" / f"branch_{branch_idx}"
        branch_dir.mkdir(parents=True, exist_ok=True)
        stale_count = 0
        prev_bottleneck = None
        probe_feedback = "首轮内环启动。"
        last_round_dir = branch_dir / "round_00"

        for step_idx in range(max_inner_steps):
            round_dir = branch_dir / f"round_{step_idx:02d}"
            round_dir.mkdir(parents=True, exist_ok=True)
            last_round_dir = round_dir

            exp_prompt = (
                f"{load_role(skill_root, 'explorer')}\n---\n"
                f"- 总目标：{goal}\n- 当前假说（B{branch_idx}.S{step_idx}）：{hypothesis}\n"
                f"- 输出目录：`{round_dir}`\n- 账本：`{findings_path}` | 墓地：`{graveyard_path}` | 文献：`{lit_path}`\n"
                f"- 上轮探针反馈：\n{probe_feedback}\n"
                f"注意：`solver.py` 必须暴露纯函数 `def predict(case: dict) -> float`（闸门将在空临时目录隔离子进程中批量复算）。"
                f"写入 `{round_dir}/theory.md`、`{round_dir}/solver.py`、`{round_dir}/predictions_locked.json` 后立即调用 `finish`。"
            )
            exp_out = await agent_resilient(
                exp_prompt,
                schema=EXPLORER_SCHEMA,
                role=f"E{epoch_idx}.B{branch_idx}.S{step_idx} Explorer",
                model=heavy_model,
                disk_recover_fn=lambda rd=round_dir: _try_recover_explorer(gate_script, rd),
            )
            if exp_out["self_aborted_nogo"]:
                return {"branch_idx": branch_idx, "exit_status": "STALLED", "exit_reason": "SELF_NOGO", "last_round_dir": str(round_dir)}

            lock_info = run_gate_cli(gate_script, "lock", str(round_dir))
            if not lock_info.get("ok"):
                probe_feedback = f"锁定失败：{lock_info.get('error')}，请确保 `solver.py` 语法合法且包含顶层 `def predict(case: dict) -> float`。"
                stale_count += 1
                if stale_count >= max_stale:
                    return {"branch_idx": branch_idx, "exit_status": "STALLED", "exit_reason": lock_info.get("error"), "last_round_dir": str(round_dir)}
                continue

            emp_prompt = (
                f"{load_role(skill_root, 'blind_experimenter')}\n---\n"
                f"- 总目标：{goal}\n- 待测目录：`{round_dir}`（严禁改动 `predictions_locked.json` 与 `solver.py`）\n"
                f"- 盲测种子：`{epoch_idx * 100 + branch_idx * 10 + step_idx}`\n"
                f"契约要求：1) 新增盲测项在 `measurements` 中标记 `\"split\": \"holdout\"` 并附带传给 `predict(case)` 的参数字典 `\"case\": {{...}}`；"
                f"2) 多随机种子测量建议同时记录原始样本数组 `\"samples\": [...]` 供零值守恒律标准误核验；"
                f"3) `assumption_probes` 必须 100% 覆盖全部 `is_root: true` 假设；"
                f"4) `trivial_baselines` 每项提供原始预测 `\"value\": float` 或完整映射 `\"values\": {{id: float}}`。写完后立即调用 `finish`。"
            )
            await agent_resilient(
                emp_prompt,
                schema=EXPERIMENTER_SCHEMA,
                role=f"E{epoch_idx}.B{branch_idx}.S{step_idx} Experimenter",
                model="flash",
                disk_recover_fn=lambda rd=round_dir: _try_recover_experimenter(rd),
            )

            allow_retry = "1" if (step_idx == 0 and max_inner_steps > 1) else "0"
            gate_res = run_gate_cli(
                gate_script,
                "eval",
                str(round_dir),
                "None" if prev_bottleneck is None else str(prev_bottleneck),
                str(stale_count),
                str(max_stale),
                allow_retry,
            )
            log(f"[E{epoch_idx}.B{branch_idx}.S{step_idx}] Gate={gate_res['status']} ({gate_res['reason']}) L_inf={gate_res['bottleneck_error']:.4g}")

            if gate_res["status"] in ("HIT", "STALLED"):
                return {
                    "branch_idx": branch_idx,
                    "exit_status": gate_res["status"],
                    "exit_reason": gate_res["reason"],
                    "last_round_dir": str(round_dir),
                    "gate_summary": gate_res["summary_md"],
                }
            prev_bottleneck = gate_res["bottleneck_error"]
            stale_count = gate_res["stale_count"]
            probe_feedback = gate_res["summary_md"]

        return {"branch_idx": branch_idx, "exit_status": "MAX_STEPS_EXIT", "last_round_dir": str(last_round_dir)}

    final_verdict = {"action": "ESCALATE", "ruling_summary": "No epochs run."}

    for epoch in range(max_outer_epochs):
        phase(f"Outer Epoch {epoch}: Scout & Fast Inner Loop")
        if need_scout:
            scout_res = await agent_resilient(
                f"{load_role(skill_root, 'prior_art_scout')}\n---\n目标：{goal}\n候选假说：{active_hypotheses}\n写入 `{lit_path}` 后 `finish`。",
                schema=SCOUT_SCHEMA,
                role=f"E{epoch} Scout",
                model="flash",
            )
            if scout_res["full_collision"]:
                return {"action": "ESCALATE", "ruling_summary": f"Prior-art collision: {scout_res['true_novel_gap']}"}

        wrapped_branches = await parallel(
            list(enumerate(active_hypotheses)),
            lambda item: safe_call(
                lambda: run_fast_inner_loop(epoch, item[0], item[1]),
                {"branch_idx": item[0], "exit_status": "CRASHED"},
            ),
        )
        ok_branches = [b["data"] for b in wrapped_branches if b["ok"]]
        if not ok_branches:
            return {"action": "ESCALATE", "ruling_summary": "All inner branches failed.", "errors": wrapped_branches}

        phase(f"Outer Epoch {epoch}: 3-Way Tribunal & Arbiter")
        bundle_json = json.dumps(ok_branches, ensure_ascii=False)
        seats = [
            ("critic", f"E{epoch} Red Critic", heavy_model),
            ("advocate", f"E{epoch} Blue Advocate", "flash"),
            ("occam_razor", f"E{epoch} Occam Razor", "flash"),
        ]
        wrapped_reviews = await parallel(
            seats,
            lambda cfg: safe_call(
                lambda: agent_resilient(
                    f"{load_role(skill_root, cfg[0])}\n---\n总目标：{goal}\n账本目录：`{project_dir}`\n内环结果：\n{bundle_json}\n核查 `last_round_dir` 后 `finish`。",
                    schema=REVIEW_SCHEMA,
                    role=cfg[1],
                    model=cfg[2],
                ),
                {"verdict": "WARN", "headline": "SEAT_ERROR", "key_points": []},
            ),
        )
        if sum(1 for r in wrapped_reviews if r["ok"]) < 2:
            return {"action": "ESCALATE", "ruling_summary": "Tribunal quorum (<2/3) failed.", "reviews": wrapped_reviews}

        reviews_payload = [r["data"] for r in wrapped_reviews]
        decision = await agent_resilient(
            f"{load_role(skill_root, 'arbiter')}\n---\n总目标：{goal}\n项目目录：`{project_dir}`\n内环：{bundle_json}\n三审：{json.dumps(reviews_payload, ensure_ascii=False)}\n"
            f"更新 `{findings_path}` 与 `{graveyard_path}`，写简明 `{project_dir}/epochs/epoch_{epoch:02d}/arbiter_verdict.md`（<=60行）后 `finish`。",
            schema=ARBITER_SCHEMA,
            role=f"E{epoch} Arbiter",
            model=heavy_model,
        )
        run_gate_cli(gate_script, "compact_graveyard", str(graveyard_path))
        final_verdict = decision
        action = decision["action"]
        cleaned_next = run_gate_cli(gate_script, "filter_hypotheses", str(graveyard_path), json.dumps(decision["next_hypotheses"]))

        if action == "REJECT_BACK_TO_INNER":
            active_hypotheses = cleaned_next[:1] or active_hypotheses[:1]
            need_scout = False
        elif action == "FORK_PIVOT":
            if len(cleaned_next) < 2:
                return {"action": "ESCALATE", "ruling_summary": "FORK_PIVOT lacked 2 alive non-graveyard branches.", "decision": decision}
            active_hypotheses = cleaned_next[:2]
            need_scout = True
        elif action == "PROMOTE":
            if not cleaned_next:
                return {"action": "ESCALATE", "ruling_summary": "PROMOTE lacked alive next hypothesis.", "decision": decision}
            active_hypotheses = cleaned_next[:1]
            need_scout = True
        else:
            break

    return final_verdict


if "args" in globals():
    print(json.dumps(await execute_workflow(args), indent=2, ensure_ascii=False))
