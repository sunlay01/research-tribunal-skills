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
  - "fast" (or `fast_mode=True`): Rapid iteration check (empirically ~5–8 min). All 6 agents run on `flash`
    with tight batched tool-turn budgets and high-density concise reports.
  - "balanced" (recommended daily driver, ~9–14 min): Stage 1 runs all 4 blind seats on `flash`
    (eliminating the 9–14 min single-seat Red Critic straggler), while Stage 2 Arbiter and Stage 3
    Go/Stop Strategist run on `inherit` with compact adjudicated context.
  - "full" (default, or `fast_mode=False`): Pre-submission deep audit (empirically ~18–25 min).
    Stage 1 runs Scout/Blue/Occam on `flash` + Red Critic on `inherit`; Stage 2 & Stage 3 on `inherit`.
  - "rebuttal": Resumes the persisted Stage 3 Senior Chair session (`output_dir/chair_session.json`)
    to deliberate on author rebuttal (`rebuttal_text` or `rebuttal_file`) WITHOUT rerunning Stages 0–2
    (~2–5 min per rebuttal round). Supports unlimited sequential rebuttal rounds.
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
        "domain_norms_verification_status": {
            "type": "string",
            "enum": ["NOT_APPLICABLE", "VERIFIED", "PARTIALLY_VERIFIED", "REFUTED_OR_OUTDATED"],
        },
        "memory_entry_patches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "target_book": {"type": "string", "enum": ["domain", "venue"]},
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "content": {"type": "string"},
                    "trigger": {"type": "string", "enum": ["constant", "keyword"]},
                    "keys": {"type": "array", "items": {"type": "string"}},
                    "priority": {"type": "integer"},
                    "visibility": {"type": "string", "enum": ["all_reviewers", "scout_and_chair", "chair_only"]},
                    "status": {"type": "string", "enum": ["verified", "partial", "refuted"]},
                    "citations": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["target_book", "id", "title", "content", "status"],
            },
        },
        "domain_norms_update_md": {"type": "string"},
        "venue_profile_update_md": {"type": "string"},
        "report_markdown": {"type": "string"},
    },
    "required": [
        "collision_risk",
        "true_novel_delta",
        "citation_errors",
        "domain_norms_verification_status",
        "memory_entry_patches",
        "domain_norms_update_md",
        "venue_profile_update_md",
        "report_markdown",
    ],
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

TIER_RANK = {
    "DESK_REJECT_UNPUBLISHABLE": 0,
    "WORKSHOP_OR_TECH_REPORT": 1,
    "SOLID_RIGOR_OR_SPECIALIST_VENUE": 2,
    "TOP_CONF_BORDERLINE_LOTTERY": 3,
    "TOP_CONF_SOLID_POSTER": 4,
    "TOP_CONF_SPOTLIGHT_ORAL": 5,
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
        "packaging_risk": {
            "type": "string",
            "enum": ["NONE", "MODERATE", "SEVERE"],
        },
        "reframing_substance_check": {"type": "string"},
        "goal_alignment": {
            "type": "string",
            "enum": [
                "NO_GOAL_SPECIFIED",
                "ALIGNED",
                "STRETCH_WITH_GAP",
                "MISALIGNED_OVERREACH",
                "OVERQUALIFIED",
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
        "packaging_risk",
        "reframing_substance_check",
        "goal_alignment",
        "go_stop_decision",
        "decision_rationale",
        "what_is_genuinely_good",
        "glass_ceiling_bottlenecks",
        "actionable_next_move",
        "report_markdown",
    ],
}


def _enforce_anti_packaging_gate(decision: dict) -> dict:
    """Deterministic Python guardrail: block tier inflation when packaging_risk is SEVERE."""
    if decision.get("packaging_risk") == "SEVERE":
        cur_c = decision.get("ceiling_under_current_framing", "WORKSHOP_OR_TECH_REPORT")
        nat_c = decision.get("ceiling_under_native_track_reframing", cur_c)
        if TIER_RANK.get(nat_c, 0) > TIER_RANK.get(cur_c, 0):
            decision["ceiling_under_native_track_reframing"] = cur_c
            note = (
                f"\n\n> **[Anti-Packaging Gate 自动拦截]**：因 `packaging_risk=SEVERE`，"
                f"已禁止纯叙事换壳抬档，将 `ceiling_under_native_track_reframing` 从 `{nat_c}` 回调至 `{cur_c}`。\n"
            )
            decision["report_markdown"] = decision.get("report_markdown", "").rstrip() + note
    return decision


def _resolve_mode(wf_args: dict) -> str:
    raw_mode = str(wf_args.get("mode", "")).strip().lower()
    if raw_mode in ("rebuttal", "deliberate", "appeal"):
        return "rebuttal"
    if raw_mode in ("fast", "quick", "lite"):
        return "fast"
    if raw_mode in ("balanced", "standard", "mid"):
        return "balanced"
    if raw_mode in ("full", "deep", "thorough"):
        return "full"
    if "fast_mode" in wf_args:
        return "fast" if bool(wf_args["fast_mode"]) else "full"
    return "balanced"


def _load_rebuttal_text(wf_args: dict) -> str:
    text = str(wf_args.get("rebuttal_text", "") or "").strip()
    reb_file = str(wf_args.get("rebuttal_file", "") or "").strip()
    if reb_file:
        p = Path(reb_file).resolve()
        if p.exists():
            file_txt = p.read_text(encoding="utf-8").strip()
            text = f"{text}\n\n{file_txt}".strip() if text else file_txt
    return text


def _build_compact_strategist_dossier(
    inv_text: str,
    by_key: dict,
    arbiter_decision: dict,
    *,
    chair_memory_block: str = "",
) -> str:
    inv_head = inv_text[:3500] + ("\n...(truncated)" if len(inv_text) > 3500 else "")
    scout = by_key["scout"]
    blue = by_key["advocate"]
    occam = by_key["occam_razor"]
    blue_pts = "\n".join(f"- {p}" for p in blue.get("key_points", [])[:8])
    occam_pts = "\n".join(f"- {p}" for p in occam.get("key_points", [])[:8])
    cit_errs = "\n".join(f"- {c}" for c in scout.get("citation_errors", [])[:6]) or "- (none)"
    extra_md = f"{chair_memory_block}\n\n" if chair_memory_block else ""
    return (
        f"{extra_md}"
        f"## 机械预检文件规模摘要\n{inv_head}\n\n"
        f"## 先验文献与撞车边界摘要 (`Scout`)\n"
        f"- Collision Risk: `{scout.get('collision_risk')}`\n"
        f"- Domain Norms Verification: `{scout.get('domain_norms_verification_status', 'NOT_APPLICABLE')}`\n"
        f"- True Novel Delta: {scout.get('true_novel_delta')}\n"
        f"- Citation Issues:\n{cit_errs}\n\n"
        f"## 蓝方核心真金要点 (`Blue Advocate`: {blue.get('verdict')} — {blue.get('headline')})\n{blue_pts}\n\n"
        f"## 奥卡姆剃刀要点 (`Occam's Razor`: {occam.get('verdict')} — {occam.get('headline')})\n{occam_pts}\n\n"
        f"## 终审大法官事实裁决书 (`arbiter_verdict.md`)\n{arbiter_decision['report_markdown']}\n"
    )


async def _run_rebuttal_only(wf_args: dict, skill_root: Path, output_dir: Path, t_start: float) -> dict:
    session_path = output_dir / "chair_session.json"
    if not session_path.exists():
        raise RuntimeError(
            f"Cannot run rebuttal mode: persisted Senior Chair session not found at {session_path}. "
            "Run an audit first (mode='fast'|'balanced'|'full') to create chair_session.json."
        )
    session = json.loads(session_path.read_text(encoding="utf-8"))
    rebuttal_text = _load_rebuttal_text(wf_args)
    if not rebuttal_text:
        raise RuntimeError("mode='rebuttal' requires non-empty 'rebuttal_text' or 'rebuttal_file' in Args.")

    base_mode = session.get("mode", "balanced")
    strat_model = str(wf_args.get("rebuttal_model", "")).strip() or ("flash" if base_mode == "fast" else "inherit")
    target_dir = session.get("target_dir", wf_args.get("target_dir", ""))
    focus = session.get("focus", wf_args.get("focus", ""))
    prior_rounds = session.get("rounds", [])
    round_num = len(prior_rounds)  # round 0 is initial Stage 3; round 1+ are rebuttals

    history_blocks = []
    for rec in prior_rounds:
        tag = "首轮拍板裁决 (Initial Stage 3)" if rec["round"] == 0 else f"第 {rec['round']} 轮抗辩复议"
        reb_part = f"\n**作者抗辩要点**：\n{rec['rebuttal_text']}\n" if rec.get("rebuttal_text") else ""
        dec = rec["decision"]
        history_blocks.append(
            f"### {tag}\n{reb_part}"
            f"- `current_tier`: `{dec['current_tier']}` | `ceiling_current`: `{dec['ceiling_under_current_framing']}` | "
            f"`ceiling_native`: `{dec['ceiling_under_native_track_reframing']}` | `go_stop`: `{dec['go_stop_decision']}`\n"
            f"- `decision_rationale`: {dec['decision_rationale']}\n"
            f"- 完整判词：\n{dec['report_markdown']}\n"
        )
    history_md = "\n---\n".join(history_blocks[-3:])

    phase(f"Stage 3R: Senior Chair Rebuttal Deliberation (Round {round_num}, model={strat_model})")
    t_reb = time.monotonic()
    chair = agent(
        load_prompt(skill_root, "go_stop_strategist"),
        schema=STRATEGIST_SCHEMA,
        role=f"Senior Chair Rebuttal Deliberation (R{round_num})",
        model=strat_model,
    )
    reb_prompt = (
        f"你正在主持**第 {round_num} 轮作者抗辩复议（Senior Chair Rebuttal Deliberation）**。\n"
        f"- 待审目标路径（只读，仅在作者引用了你尚未核实的新文件/新行号时才做 `<= 1` 轮靶向 `read_file`）：`{target_dir}`\n"
        f"- 原始审查重点：{focus}\n"
        f"- 严禁调用 `write_file`，`report_markdown` 控制在 `<= 110` 行，逐条回应作者抗辩（采纳并修正 vs 驳回并说明原因），并给出更新后的完整档次、双外壳天花板与 Go/Stop 拍板。\n\n"
        f"## 锁定卷宗（来自前期仲裁）\n{session['compact_dossier']}\n\n"
        f"## 你的前序裁决记录\n{history_md}\n\n"
        f"## 本轮作者抗辩陈述（Rebuttal R{round_num}）\n{rebuttal_text}\n"
    )
    reb_decision = _enforce_anti_packaging_gate(await chair(reb_prompt))
    reb_sec = round(time.monotonic() - t_reb, 1)

    reb_md_path = output_dir / f"rebuttal_r{round_num}_verdict.md"
    reb_md_path.write_text(reb_decision["report_markdown"].strip() + "\n", encoding="utf-8")
    (output_dir / "go_stop_assessment.md").write_text(reb_decision["report_markdown"].strip() + "\n", encoding="utf-8")

    prior_rounds.append({
        "round": round_num,
        "elapsed_sec": reb_sec,
        "model": strat_model,
        "rebuttal_text": rebuttal_text,
        "decision": reb_decision,
    })
    session["rounds"] = prior_rounds
    session_path.write_text(json.dumps(session, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    payload = {
        "mode": "rebuttal",
        "rebuttal_round": round_num,
        "elapsed_seconds": {"total": round(time.monotonic() - t_start, 1), "rebuttal_deliberation": reb_sec},
        "native_track": reb_decision["native_track"],
        "current_tier": reb_decision["current_tier"],
        "ceiling_under_current_framing": reb_decision["ceiling_under_current_framing"],
        "ceiling_under_native_track_reframing": reb_decision["ceiling_under_native_track_reframing"],
        "packaging_risk": reb_decision["packaging_risk"],
        "reframing_substance_check": reb_decision["reframing_substance_check"],
        "goal_alignment": reb_decision["goal_alignment"],
        "go_stop_decision": reb_decision["go_stop_decision"],
        "decision_rationale": reb_decision["decision_rationale"],
        "what_is_genuinely_good": reb_decision["what_is_genuinely_good"],
        "glass_ceiling_bottlenecks": reb_decision["glass_ceiling_bottlenecks"],
        "actionable_next_move": reb_decision["actionable_next_move"],
        "files": {
            "chair_session": str(session_path),
            "rebuttal_verdict": str(reb_md_path),
            "latest_go_stop_assessment": str(output_dir / "go_stop_assessment.md"),
        },
    }
    (output_dir / f"rebuttal_r{round_num}_summary.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return payload


async def run_audit(wf_args: dict) -> dict:
    t_start = time.monotonic()
    skill_root = _resolve_skill_root(wf_args)
    scripts_dir = str(skill_root / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import memory_store

    precheck_script = skill_root / "scripts" / "precheck.py"
    output_dir = Path(wf_args["output_dir"]).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    mode = _resolve_mode(wf_args)

    if mode == "rebuttal":
        return await _run_rebuttal_only(wf_args, skill_root, output_dir, t_start)

    target_dir = Path(wf_args["target_dir"]).resolve()
    focus = wf_args.get(
        "focus",
        "全面核查数学推导、代码实现、原始数据与正文一致性、文献撞车、黑话包装与零成本基线，并独立评估成果档次、预期天花板与去留决策。",
    )
    author_goal = str(wf_args.get("author_goal", "") or "").strip()
    is_fast = mode == "fast"
    critic_model = "inherit" if mode == "full" else "flash"
    deep_model = "flash" if is_fast else "inherit"

    budget_hint_stage1 = (
        "【极速/均衡并发硬约束】严禁调用 `write_file`！第 1 轮请并发 `read_file` 批量读取核心稿件与代码（4-8 个文件同轮并发），"
        "第 2 轮用单次 `<4s` 的 `python3 -c` 批量完成核心数值对账/符号核验，总工具轮数严格 `<= 3` 轮！"
        "`report_markdown` 控制在 `<= 75` 行高密度表格与要点，直接在 `finish` 返回。"
        if mode in ("fast", "balanced")
        else "【完整深审模式硬约束】严禁调用 `write_file`（由父工作流统一落盘）！聚焦最致命的 3-6 个 P0/P1 承重柱，合并同轮并发 `read_file` 与单次批量 `python3 -c` 核验脚本，"
        "严禁逐文件串行深挖次要细节，总工具轮数严格 `<= 4` 轮！`report_markdown` 控制在 `<= 110` 行高密度干货，直接在 `finish` 返回。"
    )

    phase(f"Stage 0: Deterministic Pre-Check + Research Lorebook Load (mode={mode})")
    proc = subprocess.run(
        [sys.executable, str(precheck_script), str(target_dir), str(output_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    inv_path = Path(json.loads(proc.stdout)["inventory_path"])
    inv_text = inv_path.read_text(encoding="utf-8")
    mem_engine = memory_store.create_memory_engine(skill_root, wf_args, project_key=target_dir.name)
    scan_corpus = f"{focus}\n{mem_engine.domain_raw}\n{mem_engine.target_venue_raw}\n{inv_text}"
    token_budget_reviewer = int(wf_args.get("memory_token_budget", 1600))
    log(
        f"Precheck ready ({len(inv_text)} chars) | LTM={mem_engine.summary_dict()} | "
        f"scout_first={mem_engine.needs_scout_first}"
    )

    def _build_scout_extra() -> str:
        parts = []
        scout_mem_md, _ = mem_engine.render_for_role(
            "scout", scan_text=scan_corpus, token_budget=token_budget_reviewer + 400
        )
        if scout_mem_md:
            parts.append(scout_mem_md)
        if mem_engine.needs_domain_verify:
            parts.append(
                f"【必要任务 — 领域世界书条目真伪核验】`domain={mem_engine.domain_raw or mem_engine.domain_key}` 当前存在未核验或过期条目。"
                "请结合真实文献逐条核实上述领域条目是否属实（标 `verified`/`partial`/`refuted` 并附代表论文 `citations`），"
                "通过 `memory_entry_patches`（`target_book='domain'`，保持原有 `id` 或新增细分绿灯条目）返回更新，供长期记忆模块持久化。"
            )
        if author_goal or mem_engine.target_venue_raw:
            parts.append(
                f"【必要任务 — 作者目标与目标刊物风格画像】\n"
                f"- 目标刊物/会议：`{mem_engine.target_venue_raw or '（从作者目标中识别）'}`\n"
                f"- 作者目标与诉求：{author_goal or '（未额外补充）'}\n"
                f"- 是否需要建立/刷新刊物世界书：`{mem_engine.needs_venue_verify}`\n"
                "请定向检索该目标刊物/会议在同方向近 2-3 年的代表性接收论文，总结其核心录用偏好、常见证据门槛与拒稿雷区，"
                "通过 `memory_entry_patches`（`target_book='venue'`、`visibility='scout_and_chair'`）写入长期记忆。"
            )
        return ("\n\n" + "\n\n".join(parts)) if parts else ""

    scout_fallback = {
        "collision_risk": "PARTIAL",
        "true_novel_delta": "SCOUT_ERROR",
        "citation_errors": [],
        "domain_norms_verification_status": "NOT_APPLICABLE",
        "memory_entry_patches": [],
        "domain_norms_update_md": "",
        "venue_profile_update_md": "",
        "report_markdown": "# Scout Error\n",
    }

    def _make_scout_spec():
        return (
            "scout",
            "Prior-Art, Domain Norms & Venue Scout",
            "flash",
            SCOUT_SCHEMA,
            output_dir / "literature_map.md",
            load_prompt(skill_root, "prior_art_scout"),
            scout_fallback,
            _build_scout_extra(),
        )

    def _make_blind_triad_specs():
        # Strictly role-routed Lorebook (`all_reviewers` only — NO personal author_goal!)
        triad_mem_md, _ = mem_engine.render_for_role(
            "critic", scan_text=scan_corpus, token_budget=token_budget_reviewer
        )
        triad_extra = f"\n\n{triad_mem_md}" if triad_mem_md else ""
        return [
            (
                "critic",
                "Red-Team Hostile Critic",
                critic_model,
                SEAT_SCHEMA,
                output_dir / "red_critic.md",
                load_prompt(skill_root, "critic"),
                {"verdict": "WARN", "headline": "CRITIC_ERROR", "key_points": [], "report_markdown": "# Red Critic Error\n"},
                triad_extra,
            ),
            (
                "advocate",
                "Blue-Team Steelman Advocate",
                "flash",
                SEAT_SCHEMA,
                output_dir / "blue_advocate.md",
                load_prompt(skill_root, "advocate"),
                {"verdict": "WARN", "headline": "ADVOCATE_ERROR", "key_points": [], "report_markdown": "# Blue Advocate Error\n"},
                triad_extra,
            ),
            (
                "occam_razor",
                "Occam's Razor & Baseline Killer",
                "flash",
                SEAT_SCHEMA,
                output_dir / "occam_razor.md",
                load_prompt(skill_root, "occam_razor"),
                {"verdict": "WARN", "headline": "OCCAM_ERROR", "key_points": [], "report_markdown": "# Occam Razor Error\n"},
                triad_extra,
            ),
        ]

    def _run_seat(spec):
        return safe_call(
            lambda: agent(
                f"{spec[5]}\n---\n"
                f"- 当前运行模式：`{mode}`\n"
                f"- 待审目标路径（只读，严禁修改任何原文件）：`{target_dir}`\n"
                f"- 审查重点：{focus}\n"
                f"- {budget_hint_stage1}"
                f"{spec[7]}\n\n"
                f"### 机械预检清单 (`precheck_inventory.md`)\n{inv_text}",
                schema=spec[3],
                role=spec[1],
                model=spec[2],
            ),
            spec[6],
        )

    by_key = {}
    stage1_timings = {}
    memory_updates = {"domain_saved": "", "venue_saved": "", "entries_upserted": 0}

    if mem_engine.needs_scout_first:
        phase("Stage 1A: Cold-Start Scout (Literature + Lorebook Verification + Venue Profiling)")
        scout_spec = _make_scout_spec()
        scout_res = await _run_seat(scout_spec)
        scout_data = scout_res["data"]
        scout_md = scout_data.get("report_markdown", "").strip() or "# scout (empty report)\n"
        if not scout_res["ok"]:
            scout_md += f"\n\n> Workflow Error: `{scout_res.get('error')}`\n"
        scout_spec[4].write_text(scout_md + "\n", encoding="utf-8")
        by_key["scout"] = scout_data
        stage1_timings["scout"] = scout_res["elapsed_sec"]
        if scout_res["ok"]:
            memory_updates = mem_engine.apply_scout_patches(scout_data, source_run=target_dir.name)
            log(f"Research Lorebook updated after Cold-Start Scout: {memory_updates}")

        phase("Stage 1B: 3-Way Parallel Blind Audit (Red + Blue + Occam with Verified Lorebook)")
        triad_specs = _make_blind_triad_specs()
        triad_results = await parallel(triad_specs, _run_seat)
        for spec, res in zip(triad_specs, triad_results):
            key, _, _, _, out_file, _, _, _ = spec
            data = res["data"]
            md = data.get("report_markdown", "").strip() or f"# {key} (empty report)\n"
            if not res["ok"]:
                md += f"\n\n> Workflow Error: `{res.get('error')}`\n"
            out_file.write_text(md + "\n", encoding="utf-8")
            by_key[key] = data
            stage1_timings[key] = res["elapsed_sec"]
        quorum_ok = sum(1 for r in triad_results if r["ok"])
        if quorum_ok < 2:
            return {"error": "Tribunal quorum (<2/3) failed", "details": triad_results}
    else:
        phase("Stage 1: 4-Way Parallel Blind Audit (Warm-Cache Lorebook + Scout + Red + Blue + Occam)")
        stage1_specs = [_make_scout_spec(), *_make_blind_triad_specs()]
        stage1_results = await parallel(stage1_specs, _run_seat)
        for spec, res in zip(stage1_specs, stage1_results):
            key, _, _, _, out_file, _, _, _ = spec
            data = res["data"]
            md = data.get("report_markdown", "").strip() or f"# {key} (empty report)\n"
            if not res["ok"]:
                md += f"\n\n> Workflow Error: `{res.get('error')}`\n"
            out_file.write_text(md + "\n", encoding="utf-8")
            by_key[key] = data
            stage1_timings[key] = res["elapsed_sec"]
        if stage1_results[0]["ok"]:
            memory_updates = mem_engine.apply_scout_patches(by_key["scout"], source_run=target_dir.name)
            if memory_updates["entries_upserted"]:
                log(f"Research Lorebook incrementally updated: {memory_updates}")
        quorum_ok = sum(1 for i in (1, 2, 3) if stage1_results[i]["ok"])
        if quorum_ok < 2:
            return {"error": "Tribunal quorum (<2/3) failed", "details": stage1_results}

    arbiter_mem_md, _ = mem_engine.render_for_role(
        "arbiter", scan_text=scan_corpus, token_budget=token_budget_reviewer + 400
    )
    chair_mem_md, chair_act = mem_engine.render_for_role(
        "strategist", scan_text=scan_corpus, token_budget=token_budget_reviewer + 600
    )
    authors_note_md = mem_engine.render_authors_note(author_goal=author_goal)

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
    arbiter_ltm_md = f"\n\n{arbiter_mem_md}\n" if arbiter_mem_md else ""
    t_arb = time.monotonic()
    arbiter_decision = await agent(
        f"{load_prompt(skill_root, 'arbiter')}\n---\n"
        f"- 当前运行模式：`{mode}`\n"
        f"- 待审目标路径（只读，仅供靶向核实分歧点）：`{target_dir}`\n"
        f"- 审查重点：{focus}\n"
        f"- {arbiter_budget}"
        f"{arbiter_ltm_md}\n"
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

    phase("Stage 3: Outcome Tier, Expected Ceiling, Anti-Packaging & Go/Stop Strategist")
    strategist_budget = (
        "【硬约束】严禁调用 `write_file`！事实真伪与各席核心要点已由下方终审裁决书与摘要锁定。"
        "**默认 `0` 轮工具直接评估**（仅当摘要中缺失关键规模/标题信息时才做 `<= 1` 轮并发 `read_file`），"
        f"`report_markdown` 控制在 `<= {90 if is_fast else 115}` 行，直接调用 `finish` 给出冷酷诚实的档次、反包装审查、目标对齐与 Go/Stop 拍板。"
    )
    compact_dossier = _build_compact_strategist_dossier(
        inv_text,
        by_key,
        arbiter_decision,
        chair_memory_block=chair_mem_md,
    )
    t_strat = time.monotonic()
    strategist = agent(
        load_prompt(skill_root, "go_stop_strategist"),
        schema=STRATEGIST_SCHEMA,
        role="Blind Senior AC & Go/Stop Portfolio Strategist",
        model=deep_model,
    )
    strategy_decision = _enforce_anti_packaging_gate(
        await strategist(
            f"- 当前运行模式：`{mode}`\n"
            f"- 待审目标路径（只读）：`{target_dir}`\n"
            f"- 审查重点：{focus}\n"
            f"- {strategist_budget}\n\n"
            f"{compact_dossier}\n\n"
            f"{authors_note_md}"
        )
    )
    strategist_sec = round(time.monotonic() - t_strat, 1)
    strategy_path = output_dir / "go_stop_assessment.md"
    strategy_path.write_text(strategy_decision["report_markdown"].strip() + "\n", encoding="utf-8")

    chair_rounds = [
        {
            "round": 0,
            "elapsed_sec": strategist_sec,
            "model": deep_model,
            "rebuttal_text": "",
            "decision": strategy_decision,
        }
    ]
    inline_rebuttal = _load_rebuttal_text(wf_args)
    rebuttal_sec = 0.0
    if inline_rebuttal:
        phase("Stage 3R: In-Session Senior Chair Rebuttal Deliberation (Round 1)")
        t_reb = time.monotonic()
        strategy_decision = _enforce_anti_packaging_gate(
            await strategist(
                f"作者针对你的首轮拍板提交了以下抗辩陈述，请在同一评议会话中逐条复核（采纳修正或驳回并说明理由），"
                f"如无新文件核查需求则 `0` 轮工具直接更新裁决并返回完整结构化字段与 `report_markdown`（<= 105 行）：\n\n"
                f"{inline_rebuttal}\n\n{authors_note_md}"
            )
        )
        rebuttal_sec = round(time.monotonic() - t_reb, 1)
        (output_dir / "rebuttal_r1_verdict.md").write_text(
            strategy_decision["report_markdown"].strip() + "\n", encoding="utf-8"
        )
        strategy_path.write_text(strategy_decision["report_markdown"].strip() + "\n", encoding="utf-8")
        chair_rounds.append(
            {
                "round": 1,
                "elapsed_sec": rebuttal_sec,
                "model": deep_model,
                "rebuttal_text": inline_rebuttal,
                "decision": strategy_decision,
            }
        )

    # Persist project rolling episodic memory for future audit rounds
    project_mem_saved = mem_engine.record_audit_round(
        overall_verdict=arbiter_decision["overall_verdict"],
        current_tier=strategy_decision["current_tier"],
        go_stop_decision=strategy_decision["go_stop_decision"],
        packaging_risk=strategy_decision["packaging_risk"],
        keep_list=arbiter_decision["keep_list"],
        kill_list=arbiter_decision["kill_list"],
        priority_fixes=arbiter_decision["priority_fixes"],
        ruling_summary=arbiter_decision["ruling_summary"],
    )

    session_path = output_dir / "chair_session.json"
    session_payload = {
        "mode": mode,
        "target_dir": str(target_dir),
        "output_dir": str(output_dir),
        "focus": focus,
        "domain": mem_engine.domain_raw or mem_engine.domain_key,
        "target_venue": mem_engine.target_venue_raw or mem_engine.venue_key,
        "author_goal": author_goal,
        "memory_root": str(mem_engine.root),
        "compact_dossier": f"{compact_dossier}\n\n{authors_note_md}",
        "rounds": chair_rounds,
    }
    session_path.write_text(json.dumps(session_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    total_sec = round(time.monotonic() - t_start, 1)
    elapsed_obj = {
        "total": total_sec,
        "stage1_parallel": stage1_timings,
        "stage2_arbiter": arbiter_sec,
        "stage3_go_stop_strategist": strategist_sec,
    }
    if rebuttal_sec:
        elapsed_obj["stage3r_inline_rebuttal"] = rebuttal_sec

    summary_payload = {
        "mode": mode,
        "elapsed_seconds": elapsed_obj,
        "long_term_memory": {
            **mem_engine.summary_dict(),
            "domain_verification": by_key["scout"].get("domain_norms_verification_status", "NOT_APPLICABLE"),
            "chair_activated_entry_ids": chair_act.matched_ids,
            "updates_persisted": memory_updates,
            "project_memory_saved": project_mem_saved,
        },
        "overall_audit_verdict": arbiter_decision["overall_verdict"],
        "ruling_summary": arbiter_decision["ruling_summary"],
        "native_track": strategy_decision["native_track"],
        "current_tier": strategy_decision["current_tier"],
        "ceiling_under_current_framing": strategy_decision["ceiling_under_current_framing"],
        "ceiling_under_native_track_reframing": strategy_decision["ceiling_under_native_track_reframing"],
        "packaging_risk": strategy_decision["packaging_risk"],
        "reframing_substance_check": strategy_decision["reframing_substance_check"],
        "goal_alignment": strategy_decision["goal_alignment"],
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
            "chair_session": str(session_path),
        },
    }
    (output_dir / "audit_summary.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return summary_payload


if "args" in globals():
    print(json.dumps(await run_audit(args), indent=2, ensure_ascii=False))
