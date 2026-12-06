"""Role-routed prompt assembly (Lorebook block + Rolling Project Summary + Author's Note)."""
from __future__ import annotations

from typing import Any

from .models import ActivationResult


def render_lorebook_block(result: ActivationResult) -> str:
    if not result.entries:
        return ""
    lines = [
        f"### 科研世界书激活记忆（Research Lorebook | role=`{result.role}` | "
        f"entries={len(result.entries)} | ~{result.estimated_tokens}/{result.token_budget} tok"
        + (f" | dropped={result.dropped_count}" if result.dropped_count else "")
        + "）",
        "> 规则：严格尊重 `[VERIFIED]` 领域正当局限（禁止误杀），但绝不放水——必须按局限内硬标准与反包装红线严审！",
        "",
    ]
    for e in result.entries:
        lamp = "🔵蓝灯常驻" if e.trigger == "constant" else "🟢绿灯触发"
        tag = f"[{e.status.upper()}]"
        cites = f" *(Refs: {'; '.join(e.citations[:3])})*" if e.citations else ""
        lines.append(f"- **{e.title}** (`{e.id}` | `{e.book}` | {lamp} | {tag}): {e.content}{cites}")
    return "\n".join(lines) + "\n"


def render_project_summary_block(project_history: dict[str, Any], max_rounds: int = 2) -> str:
    rounds = project_history.get("rounds") or []
    if not rounds:
        return ""
    recent = rounds[-max_rounds:]
    lines = [
        f"### 本项目历史演进记忆（Rolling Project Summary: `{project_history.get('project_key', '')}`）",
        "> 仅用于核查前序 P0 是否已修复与避免重复车轱辘；所有事实仍须以当前最新文件为准。",
        "",
    ]
    for r in recent:
        lines.append(
            f"- **第 {r.get('round')} 轮 ({r.get('date', '')})**："
            f"verdict=`{r.get('overall_verdict')}` | tier=`{r.get('current_tier')}` | "
            f"go_stop=`{r.get('go_stop_decision')}` | packaging=`{r.get('packaging_risk', 'NONE')}`"
        )
        if r.get("priority_fixes"):
            lines.append(f"  - 待验证已修复的 P0：{'; '.join(r['priority_fixes'][:4])}")
        if r.get("keep_list"):
            lines.append(f"  - 前序已确认资产：{'; '.join(r['keep_list'][:3])}")
    return "\n".join(lines) + "\n"


def render_authors_note(
    *,
    author_goal: str = "",
    target_venue: str = "",
) -> str:
    """Shallow-depth Author's Note injected at the tail of Stage 3 Chair prompt."""
    lines = [
        "---",
        "### [Author's Note — 终审前强提醒（低深度防稀释）]",
        "- **反概念包装红线**：严格区分“诚实去水”与“概念包装/换壳升舱”。若无独立通过目标范式硬门槛的实质证据，严禁通过换叙事上调天花板（`packaging_risk=SEVERE` 时必须锁死不升档）。",
        "- **客观刻度不妥协**：6 级档位刻度严禁因作者目标高低或时间紧迫而放水。",
    ]
    if target_venue:
        lines.append(f"- **目标刊物/会议**：`{target_venue}`（对照已激活的刊物画像评估差距与雷区）。")
    if author_goal:
        lines.append(f"- **作者目标与约束**：{author_goal}")
    return "\n".join(lines) + "\n"
