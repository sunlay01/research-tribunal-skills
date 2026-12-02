"""
Standalone Pure-Audit + Outcome Ceiling & Go/Stop Workflow (`research-tribunal-audit` v2).

Pipeline (zero model training, strictly read-only on target_dir, parent-managed file writes):
  Stage 0: Deterministic Python precheck (`precheck_inventory.md`, 0.1s, 0 tokens, <=130 lines)
  Stage 1: 4-Way Parallel Blind Audit (`parallel` — zero serial Scout bottleneck):
             - Prior-Art & Citation Scout (`literature_map.md`)
             - Red-Team Hostile Critic + 200w AC Kill Memo (`red_critic.md`)
             - Blue-Team Steelman Advocate (`blue_advocate.md`)
             - Occam's Razor & Baseline Killer (`occam_razor.md`)
  Stage 2: Presiding Research Arbiter (`arbiter_verdict.md` — binary cross-examination, Kill/Keep/Fixes)
  Stage 3: Blind Senior AC & Portfolio Strategist (`go_stop_assessment.md` — current tier,
             expected ceiling if finished, glass-ceiling bottlenecks, ROI ledger, and Go/Wrap-Up/Stop decision)

Modes (`mode` arg):
  - "fast" (or `fast_mode=True`): Rapid iteration check (~3–5 min). All 6 agents run on `flash`
    with tight batched tool-turn budgets and high-density concise reports.
  - "full" (default, or `fast_mode=False`): Pre-submission / milestone deep audit (~7–10 min).
    Stage 1 runs Scout/Blue/Occam on `flash` + Red Critic on `inherit` (deep model);
    Stage 2 Arbiter and Stage 3 Go/Stop Strategist run on `inherit`.
"""
import json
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


def load_prompt(skill_root: Path, name: str) -> str:
    return (skill_root / "references" / f"{name}.md").read_text(encoding="utf-8")


async def safe_call(coro_fn, fallback: dict) -> dict:
    t0 = time.monotonic()
    try:
        res = await coro_fn()
        return {"ok": True, "elapsed_sec": round(time.monotonic() - t0, 1), "data": res}
    except Exception as exc:
        return {
            "ok": False,
            "elapsed_sec": round(time.monotonic() - t0, 1),
            "error": f"{type(exc).__name__}: {exc}",
            "data": fallback,
        }


SCOUT_SCHEMA = {
    "type": "object",
    "properties": {
        "collision_risk": {"type": "string", "enum": ["LOW", "PARTIAL", "HIGH"]},
        "true_novel_delta": {"type": "string"},
        "citation_errors": {"type": "array", "items": {"type": "string"}},
        "report_markdown": {"type": "string"},
    },
    "required": ["collision_risk", "true_novel_delta", "citation_errors", "report_markdown"],
}

SEAT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "WARN", "BLOCK"]},
        "headline": {"type": "string"},
        "key_points": {"type": "array", "items": {"type": "string"}},
        "report_markdown": {"type": "string"},
    },
    "required": ["verdict", "headline", "key_points", "report_markdown"],
}

ARBITER_SCHEMA = {
    "type": "object",
    "properties": {
        "overall_verdict": {"type": "string", "enum": ["READY", "MAJOR_REVISION", "REJECT_AND_REBUILD"]},
        "ruling_summary": {"type": "string"},
        "kill_list": {"type": "array", "items": {"type": "string"}},
        "keep_list": {"type": "array", "items": {"type": "string"}},
        "priority_fixes": {"type": "array", "items": {"type": "string"}},
        "report_markdown": {"type": "string"},
    },
    "required": ["overall_verdict", "ruling_summary", "kill_list", "keep_list", "priority_fixes", "report_markdown"],
}

STRATEGIST_SCHEMA = {
    "type": "object",
    "properties": {
        "native_track": {
            "type": "string",
            "enum": [
                "THEORY_AND_MECHANISTIC_SCIENCE",
                "EMPIRICAL_ALGORITHM_AND_SOTA",
                "BENCHMARK_AND_SYSTEMS",
            ],
        },
        "current_tier": {
            "type": "string",
            "enum": [
                "DESK_REJECT_UNPUBLISHABLE",
                "WORKSHOP_OR_TECH_REPORT",
                "SOLID_RIGOR_OR_SPECIALIST_VENUE",
                "TOP_CONF_BORDERLINE_LOTTERY",
                "TOP_CONF_SOLID_POSTER",
                "TOP_CONF_SPOTLIGHT_ORAL",
            ],
        },
        "ceiling_under_current_framing": {
            "type": "string",
            "enum": [
                "DESK_REJECT_UNPUBLISHABLE",
                "WORKSHOP_OR_TECH_REPORT",
                "SOLID_RIGOR_OR_SPECIALIST_VENUE",
                "TOP_CONF_BORDERLINE_LOTTERY",
                "TOP_CONF_SOLID_POSTER",
                "TOP_CONF_SPOTLIGHT_ORAL",
            ],
        },
        "ceiling_under_native_track_reframing": {
            "type": "string",
            "enum": [
                "DESK_REJECT_UNPUBLISHABLE",
                "WORKSHOP_OR_TECH_REPORT",
                "SOLID_RIGOR_OR_SPECIALIST_VENUE",
                "TOP_CONF_BORDERLINE_LOTTERY",
                "TOP_CONF_SOLID_POSTER",
                "TOP_CONF_SPOTLIGHT_ORAL",
            ],
        },
        "go_stop_decision": {
            "type": "string",
            "enum": [
                "WRAP_UP_AND_STOP_HERE",
                "HIGH_ROI_CONTINUE",
                "PIVOT_CORE_ANGLE",
                "HARD_STOP_ABANDON",
            ],
        },
        "decision_rationale": {"type": "string"},
        "what_is_genuinely_good": {"type": "array", "items": {"type": "string"}},
        "glass_ceiling_bottlenecks": {"type": "array", "items": {"type": "string"}},
        "actionable_next_move": {"type": "string"},
        "report_markdown": {"type": "string"},
    },
    "required": [
        "native_track",
        "current_tier",
        "ceiling_under_current_framing",
        "ceiling_under_native_track_reframing",
        "go_stop_decision",
        "decision_rationale",
        "what_is_genuinely_good",
        "glass_ceiling_bottlenecks",
        "actionable_next_move",
        "report_markdown",
    ],
}


def _resolve_mode(wf_args: dict) -> str:
    raw_mode = str(wf_args.get("mode", "")).strip().lower()
    if raw_mode in ("fast", "quick", "lite"):
        return "fast"
    if raw_mode in ("full", "deep", "thorough"):
        return "full"
    if "fast_mode" in wf_args:
        return "fast" if bool(wf_args["fast_mode"]) else "full"
    return "full"


async def run_audit(wf_args: dict) -> dict:
    t_start = time.monotonic()
    skill_root = _resolve_skill_root(wf_args)
    precheck_script = skill_root / "scripts" / "precheck.py"
    target_dir = Path(wf_args["target_dir"]).resolve()
    output_dir = Path(wf_args["output_dir"]).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    focus = wf_args.get(
        "focus",
        "全面核查数学推导、代码实现、原始数据与正文一致性、文献撞车、黑话包装与零成本基线，并独立评估成果档次、预期天花板与去留决策。",
    )
    mode = _resolve_mode(wf_args)
    is_fast = mode == "fast"
    deep_model = "flash" if is_fast else "inherit"

    budget_hint_stage1 = (
        "【极速迭代模式硬约束】严禁调用 `write_file`！第 1 轮请并发 `read_file` 批量读取核心稿件与代码（4-8 个文件同轮并发），"
        "第 2 轮用单次 `<4s` 的 `python3 -c` 批量完成数值对账/符号核验，总工具轮数严格 `<= 3` 轮！"
        "`report_markdown` 控制在 `<= 75` 行高密度表格与要点，直接在 `finish` 返回。"
        if is_fast
        else "【完整深审模式硬约束】严禁调用 `write_file`（由父工作流统一落盘）！请合并同轮并发 `read_file` 与批量 `python3 -c` 核验脚本，"
        "避免逐文件串行读取，总工具轮数严格 `<= 6` 轮！`report_markdown` 控制在 `<= 120` 行高密度干货，直接在 `finish` 返回。"
    )

    phase(f"Stage 0: Deterministic Pre-Check (mode={mode})")
    proc = subprocess.run(
        [sys.executable, str(precheck_script), str(target_dir), str(output_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    inv_path = Path(json.loads(proc.stdout)["inventory_path"])
    inv_text = inv_path.read_text(encoding="utf-8")
    log(f"Precheck inventory ready ({len(inv_text)} chars)")

    phase("Stage 1: 4-Way Parallel Blind Audit (Scout + Red + Blue + Occam)")
    stage1_specs = [
        (
            "scout",
            "Prior-Art & Citation Scout",
            "flash",
            SCOUT_SCHEMA,
            output_dir / "literature_map.md",
            load_prompt(skill_root, "prior_art_scout"),
            {"collision_risk": "PARTIAL", "true_novel_delta": "SCOUT_ERROR", "citation_errors": [], "report_markdown": "# Scout Error\n"},
        ),
        (
            "critic",
            "Red-Team Hostile Critic",
            deep_model,
            SEAT_SCHEMA,
            output_dir / "red_critic.md",
            load_prompt(skill_root, "critic"),
            {"verdict": "WARN", "headline": "CRITIC_ERROR", "key_points": [], "report_markdown": "# Red Critic Error\n"},
        ),
        (
            "advocate",
            "Blue-Team Steelman Advocate",
            "flash",
            SEAT_SCHEMA,
            output_dir / "blue_advocate.md",
            load_prompt(skill_root, "advocate"),
            {"verdict": "WARN", "headline": "ADVOCATE_ERROR", "key_points": [], "report_markdown": "# Blue Advocate Error\n"},
        ),
        (
            "occam_razor",
            "Occam's Razor & Baseline Killer",
            "flash",
            SEAT_SCHEMA,
            output_dir / "occam_razor.md",
            load_prompt(skill_root, "occam_razor"),
            {"verdict": "WARN", "headline": "OCCAM_ERROR", "key_points": [], "report_markdown": "# Occam Razor Error\n"},
        ),
    ]

    stage1_results = await parallel(
        stage1_specs,
        lambda spec: safe_call(
            lambda: agent(
                f"{spec[5]}\n---\n"
                f"- 当前运行模式：`{mode}`\n"
                f"- 待审目标路径（只读，严禁修改任何原文件）：`{target_dir}`\n"
                f"- 审查重点：{focus}\n"
                f"- {budget_hint_stage1}\n\n"
                f"### 机械预检清单 (`precheck_inventory.md`)\n{inv_text}",
                schema=spec[3],
                role=spec[1],
                model=spec[2],
            ),
            spec[6],
        ),
    )

    by_key = {}
    stage1_timings = {}
    for spec, res in zip(stage1_specs, stage1_results):
        key, _, _, _, out_file, _, _ = spec
        data = res["data"]
        md = data.get("report_markdown", "").strip() or f"# {key} (empty report)\n"
        if not res["ok"]:
            md += f"\n\n> Workflow Error: `{res.get('error')}`\n"
        out_file.write_text(md + "\n", encoding="utf-8")
        by_key[key] = data
        stage1_timings[key] = res["elapsed_sec"]

    quorum_ok = sum(1 for i in (1, 2, 3) if stage1_results[i]["ok"])
    if quorum_ok < 2:
        return {"error": "Tribunal quorum (<2/3) failed", "details": stage1_results}

    phase("Stage 2: Presiding Research Arbiter (Fact Adjudication)")
    arbiter_budget = (
        "【极速迭代模式硬约束】严禁调用 `write_file`！四席完整报告已直接附在下方，无需再读报告文件。"
        "仅针对红蓝剃刀正面冲突的具体行号/数值做 `<= 1` 轮极速核对（若证据已充分可 `0` 轮工具直接裁决），"
        "`report_markdown` 控制在 `<= 90` 行，立即调用 `finish`。"
        if is_fast
        else "【完整深审模式硬约束】严禁调用 `write_file`！四席完整报告已直接附在下方，严禁从头重审全仓库！"
        "仅针对各席存在事实分歧的 `2-5` 个焦点做 `<= 3` 轮靶向原始文件/脚本核实，"
        "`report_markdown` 控制在 `<= 130` 行高密度判词，随后调用 `finish`。"
    )
    t_arb = time.monotonic()
    arbiter_decision = await agent(
        f"{load_prompt(skill_root, 'arbiter')}\n---\n"
        f"- 当前运行模式：`{mode}`\n"
        f"- 待审目标路径（只读，仅供靶向核实分歧点）：`{target_dir}`\n"
        f"- 审查重点：{focus}\n"
        f"- {arbiter_budget}\n\n"
        f"## [席位 0] 先验文献与撞车报告 (`literature_map.md`)\n{by_key['scout']['report_markdown']}\n\n"
        f"## [席位 1] 红方敌对审计报告 (`red_critic.md`)\n{by_key['critic']['report_markdown']}\n\n"
        f"## [席位 2] 蓝方钢人淘金报告 (`blue_advocate.md`)\n{by_key['advocate']['report_markdown']}\n\n"
        f"## [席位 3] 奥卡姆剃刀与基线报告 (`occam_razor.md`)\n{by_key['occam_razor']['report_markdown']}\n",
        schema=ARBITER_SCHEMA,
        role="Presiding Research Arbiter",
        model=deep_model,
    )
    arbiter_sec = round(time.monotonic() - t_arb, 1)
    verdict_path = output_dir / "arbiter_verdict.md"
    verdict_path.write_text(arbiter_decision["report_markdown"].strip() + "\n", encoding="utf-8")

    phase("Stage 3: Outcome Tier, Expected Ceiling & Go/Stop Strategist")
    strategist_budget = (
        "【极速迭代模式硬约束】严禁调用 `write_file`！事实真伪与优缺点已由下方终审裁决书与四席报告锁定。"
        "你最多做 `<= 1` 轮并发 `read_file` 查看主稿标题/摘要/实验设置以确认体量边界（或 `0` 轮直接评估），"
        "`report_markdown` 控制在 `<= 85` 行，直接调用 `finish` 给出冷酷诚实的档次、天花板与去留拍板。"
        if is_fast
        else "【完整深审模式硬约束】严禁调用 `write_file`！事实真伪已由下方终审裁决书锁定，严禁重复挑细枝末节的算术刺！"
        "你最多做 `<= 2` 轮并发 `read_file` 查看主稿引言/实验规模与核心定理形式以锚定领域水准，"
        "`report_markdown` 控制在 `<= 120` 行，直接调用 `finish` 给出零讨好、零沉没成本偏见的档次、天花板与 Go/Stop 拍板。"
    )
    t_strat = time.monotonic()
    strategy_decision = await agent(
        f"{load_prompt(skill_root, 'go_stop_strategist')}\n---\n"
        f"- 当前运行模式：`{mode}`\n"
        f"- 待审目标路径（只读）：`{target_dir}`\n"
        f"- 审查重点：{focus}\n"
        f"- {strategist_budget}\n\n"
        f"## 机械预检文件规模摘要\n{inv_text}\n\n"
        f"## 先验文献与撞车边界 (`literature_map.md`)\n{by_key['scout']['report_markdown']}\n\n"
        f"## 蓝方核心真金提炼 (`blue_advocate.md`)\n{by_key['advocate']['report_markdown']}\n\n"
        f"## 奥卡姆剃刀与平庸度拷问 (`occam_razor.md`)\n{by_key['occam_razor']['report_markdown']}\n\n"
        f"## 终审大法官事实裁决书 (`arbiter_verdict.md`)\n{arbiter_decision['report_markdown']}\n",
        schema=STRATEGIST_SCHEMA,
        role="Blind Senior AC & Go/Stop Portfolio Strategist",
        model=deep_model,
    )
    strategist_sec = round(time.monotonic() - t_strat, 1)
    strategy_path = output_dir / "go_stop_assessment.md"
    strategy_path.write_text(strategy_decision["report_markdown"].strip() + "\n", encoding="utf-8")

    total_sec = round(time.monotonic() - t_start, 1)
    summary_payload = {
        "mode": mode,
        "elapsed_seconds": {
            "total": total_sec,
            "stage1_parallel": stage1_timings,
            "stage2_arbiter": arbiter_sec,
            "stage3_go_stop_strategist": strategist_sec,
        },
        "overall_audit_verdict": arbiter_decision["overall_verdict"],
        "ruling_summary": arbiter_decision["ruling_summary"],
        "native_track": strategy_decision["native_track"],
        "current_tier": strategy_decision["current_tier"],
        "ceiling_under_current_framing": strategy_decision["ceiling_under_current_framing"],
        "ceiling_under_native_track_reframing": strategy_decision["ceiling_under_native_track_reframing"],
        "go_stop_decision": strategy_decision["go_stop_decision"],
        "decision_rationale": strategy_decision["decision_rationale"],
        "what_is_genuinely_good": strategy_decision["what_is_genuinely_good"],
        "glass_ceiling_bottlenecks": strategy_decision["glass_ceiling_bottlenecks"],
        "actionable_next_move": strategy_decision["actionable_next_move"],
        "kill_list": arbiter_decision["kill_list"],
        "keep_list": arbiter_decision["keep_list"],
        "priority_fixes": arbiter_decision["priority_fixes"],
        "files": {
            "precheck": str(inv_path),
            "literature_map": str(output_dir / "literature_map.md"),
            "red_critic": str(output_dir / "red_critic.md"),
            "blue_advocate": str(output_dir / "blue_advocate.md"),
            "occam_razor": str(output_dir / "occam_razor.md"),
            "arbiter_verdict": str(verdict_path),
            "go_stop_assessment": str(strategy_path),
        },
    }
    (output_dir / "audit_summary.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return summary_payload


if "args" in globals():
    print(json.dumps(await run_audit(args), indent=2, ensure_ascii=False))
