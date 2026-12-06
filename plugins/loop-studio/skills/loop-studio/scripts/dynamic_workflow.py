"""
Generic Declarative Multi-Agent Loop & Stage Workflow Runner (`dynamic_workflow.py`).

Executes any `pipeline.json` blueprint authored in the Loop Studio visual console via `run_workflow`.
Supports:
  - Serial stages (`mode: "serial"`): run agents one by one, passing upstream outputs forward.
  - Parallel stages (`mode: "parallel"`): fan out all enabled agents concurrently via `parallel()`.
  - Loop stages (`mode: "loop"`): iterate up to `max_iterations` rounds until `exit_status` matches
    `exit_on` (e.g. `PASS`, `CONVERGED`, `STOP`) or budget exhausts.
  - Automatic integration with standalone `~/.gemini/config/research_memory/lib` (role-routed
    Lorebook activation + shallow-depth Author's Note for final/chair roles).
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

AGENT_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["PASS", "WARN", "BLOCK", "CONTINUE", "CONVERGED", "STOP"]},
        "headline": {"type": "string"},
        "key_points": {"type": "array", "items": {"type": "string"}},
        "report_markdown": {"type": "string"},
    },
    "required": ["status", "headline", "key_points", "report_markdown"],
}


def _load_memory_engine(wf_args: dict, project_key: str):
    raw_dir = str(wf_args.get("memory_dir", "") or "").strip()
    mem_root = Path(raw_dir).expanduser().resolve() if raw_dir else (Path.home() / ".gemini" / "config" / "research_memory")
    init_py = mem_root / "lib" / "__init__.py"
    if not init_py.exists():
        return None
    pkg_name = "research_memory_lib"
    if pkg_name in sys.modules:
        lib = sys.modules[pkg_name]
    else:
        spec = importlib.util.spec_from_file_location(
            pkg_name, str(init_py), submodule_search_locations=[str(mem_root / "lib")]
        )
        if spec is None or spec.loader is None:
            return None
        lib = importlib.util.module_from_spec(spec)
        sys.modules[pkg_name] = lib
        spec.loader.exec_module(lib)
    return lib.ResearchMemoryEngine(
        mem_root,
        domain=str(wf_args.get("domain", "") or ""),
        domain_norms_file=str(wf_args.get("domain_norms_file", "") or ""),
        target_venue=str(wf_args.get("target_venue", "") or ""),
        project_key=str(wf_args.get("project_id", "") or project_key),
        refresh=bool(wf_args.get("refresh_memory", False)),
    )


def _resolve_agent_prompt(agent_cfg: dict) -> str:
    p_file = str(agent_cfg.get("prompt_file", "") or "").strip()
    base = ""
    if p_file:
        p = Path(p_file).expanduser().resolve()
        if p.exists():
            base = p.read_text(encoding="utf-8").strip()
    inline = str(agent_cfg.get("prompt", "") or "").strip()
    if base and inline:
        return f"{base}\n\n## 控制台附加指令\n{inline}"
    return inline or base or f"你是 {agent_cfg.get('role', 'Research Agent')}，请严格基于事实完成本阶段任务并输出结构化报告。"


def _map_visibility_to_role(vis: str) -> str:
    v = (vis or "all_reviewers").strip().lower()
    if v == "chair_only":
        return "strategist"
    if v == "scout_and_chair":
        return "arbiter"
    return "critic"


async def _safe_run(coro_fn, fallback: dict) -> dict:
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


async def run_pipeline(wf_args: dict) -> dict:
    t_start = time.monotonic()
    pipeline_path = Path(str(wf_args["pipeline_file"])).expanduser().resolve()
    if not pipeline_path.exists():
        raise RuntimeError(f"Pipeline blueprint not found: {pipeline_path}")
    blueprint = json.loads(pipeline_path.read_text(encoding="utf-8"))

    target_dir = Path(str(wf_args.get("target_dir", ".") or ".")).expanduser().resolve()
    output_dir = Path(str(wf_args["output_dir"])).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    focus = str(wf_args.get("focus", "") or blueprint.get("default_focus", "按流程完成任务并输出可核验结果。"))
    author_goal = str(wf_args.get("author_goal", "") or "").strip()

    mem_engine = _load_memory_engine(wf_args, project_key=target_dir.name)
    scan_corpus = f"{focus}\n{blueprint.get('name', '')}\n{wf_args.get('domain', '')}\n{wf_args.get('target_venue', '')}"

    stages = [s for s in blueprint.get("stages", []) if s.get("enabled", True)]
    stage_records = []
    upstream_context: list[str] = []

    for s_idx, stage in enumerate(stages, start=1):
        s_id = str(stage.get("id") or f"stage_{s_idx}")
        s_name = str(stage.get("name") or s_id)
        legacy_mode = str(stage.get("mode", "serial")).strip().lower()
        is_parallel = bool(stage["is_parallel"]) if "is_parallel" in stage else (legacy_mode == "parallel")
        is_loop = bool(stage["is_loop"]) if "is_loop" in stage else (legacy_mode == "loop")
        s_mode = ("parallel+loop" if is_parallel and is_loop else "parallel" if is_parallel else "loop" if is_loop else "serial")
        max_iters = max(1, int(stage.get("max_iterations", 1))) if is_loop else 1
        exit_on = {str(x).upper() for x in (stage.get("exit_on") or ["CONVERGED", "STOP", "PASS"])}
        agents_cfg = [a for a in stage.get("agents", []) if a.get("enabled", True)]
        if not agents_cfg:
            continue

        stage_out_recs = []
        for it in range(1, max_iters + 1):
            iter_tag = f" (Iter {it}/{max_iters})" if is_loop else ""
            phase(f"Stage {s_idx}: {s_name} [{s_mode}]{iter_tag}")

            def _build_prompt(acfg: dict) -> str:
                sys_prompt = _resolve_agent_prompt(acfg)
                vis = str(acfg.get("visibility", "all_reviewers"))
                mem_block = ""
                if mem_engine is not None:
                    mem_role = _map_visibility_to_role(vis)
                    mem_md, _ = mem_engine.render_for_role(mem_role, scan_text=scan_corpus, token_budget=1600)
                    if mem_md:
                        mem_block = f"\n\n{mem_md}"
                upstream_md = ""
                if upstream_context:
                    upstream_md = "\n\n## 前序阶段产出摘要\n" + "\n\n".join(upstream_context[-6:])
                note_md = ""
                if vis == "chair_only" and mem_engine is not None:
                    note_md = "\n\n" + mem_engine.render_authors_note(author_goal=author_goal)
                elif vis == "chair_only" and author_goal:
                    note_md = f"\n\n### [Author's Note]\n- 作者目标与约束：{author_goal}\n"
                return (
                    f"{sys_prompt}\n---\n"
                    f"- 流程蓝图：`{blueprint.get('name', pipeline_path.stem)}` | 阶段：`{s_name}`{iter_tag}\n"
                    f"- 目标目录（默认只读，除非阶段指令明确允许写入）：`{target_dir}`\n"
                    f"- 任务焦点：{focus}\n"
                    f"- 请严禁重复造轮子，把完整高密度结果写入 `report_markdown` 后调用 `finish`。"
                    f"{mem_block}{upstream_md}{note_md}"
                )

            def _make_call(acfg: dict):
                role_name = str(acfg.get("role") or acfg.get("id") or "Agent")
                model_name = str(acfg.get("model") or "flash")
                fallback = {
                    "status": "WARN",
                    "headline": f"{role_name}_ERROR",
                    "key_points": [],
                    "report_markdown": f"# {role_name} Error\n",
                }
                return _safe_run(
                    lambda: agent(
                        _build_prompt(acfg),
                        schema=AGENT_OUTPUT_SCHEMA,
                        role=role_name,
                        model=model_name,
                    ),
                    fallback,
                )

            if is_parallel:
                results = await parallel(agents_cfg, _make_call)
            else:
                results = []
                for acfg in agents_cfg:
                    res = await _make_call(acfg)
                    results.append(res)
                    # Within serial/loop stage, immediately feed each agent's output to the next agent
                    if res["ok"]:
                        d = res["data"]
                        upstream_context.append(
                            f"### [{s_name} / {acfg.get('role')}] ({d.get('status')} — {d.get('headline')})\n"
                            f"{d.get('report_markdown', '')[:2800]}"
                        )

            iter_statuses = []
            for acfg, res in zip(agents_cfg, results):
                aid = str(acfg.get("id") or "agent")
                suffix = f"_iter{it}" if is_loop else ""
                out_file = output_dir / f"{s_idx:02d}_{s_id}_{aid}{suffix}.md"
                data = res["data"]
                md = data.get("report_markdown", "").strip() or f"# {aid}\n"
                if not res["ok"]:
                    md += f"\n\n> Workflow Error: `{res.get('error')}`\n"
                out_file.write_text(md + "\n", encoding="utf-8")
                iter_statuses.append(str(data.get("status", "WARN")).upper())
                if is_parallel:
                    upstream_context.append(
                        f"### [{s_name} / {acfg.get('role')}] ({data.get('status')} — {data.get('headline')})\n"
                        f"{md[:2200]}"
                    )
                stage_out_recs.append({
                    "iteration": it,
                    "agent_id": aid,
                    "role": acfg.get("role", aid),
                    "model": acfg.get("model", "flash"),
                    "ok": res["ok"],
                    "elapsed_sec": res["elapsed_sec"],
                    "status": data.get("status"),
                    "headline": data.get("headline"),
                    "file": str(out_file),
                })

            if is_loop and iter_statuses:
                # For parallel loop, exit if all branches hit exit_on; for serial loop, check final agent
                should_exit = all(st in exit_on for st in iter_statuses) if is_parallel else (iter_statuses[-1] in exit_on)
                if should_exit:
                    log(f"Loop stage '{s_name}' exited early at iter {it} with statuses={iter_statuses}")
                    break

        stage_records.append({
            "stage_id": s_id,
            "name": s_name,
            "mode": s_mode,
            "runs": stage_out_recs,
        })

    summary = {
        "pipeline_id": blueprint.get("id", pipeline_path.stem),
        "pipeline_name": blueprint.get("name", pipeline_path.stem),
        "pipeline_file": str(pipeline_path),
        "target_dir": str(target_dir),
        "output_dir": str(output_dir),
        "elapsed_total_sec": round(time.monotonic() - t_start, 1),
        "stages": stage_records,
    }
    (output_dir / "pipeline_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary


if "args" in globals():
    print(json.dumps(await run_pipeline(args), indent=2, ensure_ascii=False))
