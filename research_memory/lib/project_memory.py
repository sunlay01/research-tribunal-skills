"""Project-level rolling episodic memory (inspired by SillyTavern Summarize).

Tracks multi-round audit/research history for a specific project so later rounds
verify previous P0 fixes and avoid repeating already-settled debates.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any

from .store import slugify_key

MAX_STORED_ROUNDS = 6


def load_project_history(projects_dir: Path, project_key: str) -> dict[str, Any]:
    key = slugify_key(project_key)
    if not key:
        return {"project_key": "", "rounds": []}
    path = projects_dir / f"{key}.json"
    if not path.exists():
        return {"project_key": key, "rounds": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"project_key": key, "rounds": []}


def record_project_round(
    projects_dir: Path,
    project_key: str,
    *,
    overall_verdict: str,
    current_tier: str,
    go_stop_decision: str,
    packaging_risk: str = "NONE",
    keep_list: list[str] | None = None,
    kill_list: list[str] | None = None,
    priority_fixes: list[str] | None = None,
    ruling_summary: str = "",
) -> Path | None:
    key = slugify_key(project_key)
    if not key:
        return None
    projects_dir.mkdir(parents=True, exist_ok=True)
    data = load_project_history(projects_dir, key)
    rounds: list[dict[str, Any]] = data.get("rounds", [])
    rounds.append(
        {
            "round": len(rounds) + 1,
            "date": _dt.date.today().isoformat(),
            "overall_verdict": overall_verdict,
            "current_tier": current_tier,
            "go_stop_decision": go_stop_decision,
            "packaging_risk": packaging_risk,
            "ruling_summary": ruling_summary[:400],
            "keep_list": (keep_list or [])[:6],
            "kill_list": (kill_list or [])[:6],
            "priority_fixes": (priority_fixes or [])[:6],
        }
    )
    data["project_key"] = key
    data["updated_at"] = _dt.date.today().isoformat()
    data["rounds"] = rounds[-MAX_STORED_ROUNDS:]
    out_path = projects_dir / f"{key}.json"
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_path
