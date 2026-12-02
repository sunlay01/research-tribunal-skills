#!/usr/bin/env python3
"""
Deterministic 0.1s Evidence & Anomaly Pre-Scanner for `research-tribunal-audit` v2.
Inventories active target files (.md, .tex, .py, .json, .csv), skips historical audit/archive
clutter, and caps output cleanly (<= 130 lines) so downstream reviewers never drown in noise.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    ".lake",
    "build",
    "wandb",
    ".system_generated",
}
ARCHIVE_PREFIXES = ("audit_", "tribunal_audit", "archive", "old_", "bak_", "backup", "deprecated")
INTEREST_EXTS = {".md", ".tex", ".py", ".json", ".csv", ".tsv", ".lean"}


def _is_archived_path(rel_parts: tuple[str, ...]) -> bool:
    for part in rel_parts[:-1]:
        low = part.lower()
        if low.startswith(ARCHIVE_PREFIXES) or low.endswith(("_old", "_bak", "_archive")):
            return True
    return False


def _priority_key(target_root: Path, p: Path) -> tuple[int, str]:
    rel = p.name if target_root.is_file() else str(p.relative_to(target_root))
    low = rel.lower()
    ext = p.suffix.lower()
    if low in ("main.tex", "paper/main.tex", "readme.md", "submission.md"):
        rank = 0
    elif ext in (".tex", ".md", ".lean"):
        rank = 1
    elif ext == ".py":
        rank = 2
    elif ext in (".csv", ".tsv"):
        rank = 3
    else:
        rank = 4
    return (rank, rel)


def _scan_json_anomalies(obj: Any, prefix: str = "", out: list[str] | None = None) -> list[str]:
    if out is None:
        out = []
    if len(out) >= 8:
        return out
    if obj is None:
        out.append(f"`{prefix}` = `null`")
    elif isinstance(obj, float):
        if not math.isfinite(obj):
            out.append(f"`{prefix}` = `{obj}` (non-finite)")
        elif abs(obj) >= 1e8:
            out.append(f"`{prefix}` = `{obj:.4g}` (extreme >= 1e8)")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if len(out) >= 8:
                break
            _scan_json_anomalies(v, f"{prefix}.{k}" if prefix else str(k), out)
    elif isinstance(obj, list):
        for idx, v in enumerate(obj[:30]):
            if len(out) >= 8:
                break
            _scan_json_anomalies(v, f"{prefix}[{idx}]", out)
    return out


def run_precheck(target_path: Path, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    active_files: list[Path] = []
    skipped_archive_count = 0

    if target_path.is_file():
        active_files = [target_path]
    else:
        for p in sorted(target_path.rglob("*")):
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            if not (p.is_file() and p.suffix.lower() in INTEREST_EXTS):
                continue
            rel_parts = p.relative_to(target_path).parts
            if _is_archived_path(rel_parts):
                skipped_archive_count += 1
                continue
            active_files.append(p)

    active_files.sort(key=lambda p: _priority_key(target_path, p))

    lines = [
        f"# Deterministic Pre-Audit Inventory (`{target_path}`)",
        f"- Active indexed files: `{len(active_files)}` (skipped `{skipped_archive_count}` historical archive/audit files)",
        "",
        "## 1. Priority Active Files (up to 80)",
    ]
    for f in active_files[:80]:
        rel = f.name if target_path.is_file() else str(f.relative_to(target_path))
        lines.append(f"- `{rel}` ({f.stat().st_size} bytes)")
    if len(active_files) > 80:
        lines.append(f"- *(... {len(active_files) - 80} additional lower-priority files omitted)*")

    lines.extend(["", "## 2. Mechanical JSON Anomaly Sample (capped <= 25 items)"])
    anomaly_count = 0
    for f in active_files:
        if anomaly_count >= 25:
            lines.append("- *(... anomaly cap reached; inspect raw JSONs directly if relevant)*")
            break
        if f.suffix.lower() == ".json" and f.stat().st_size <= 2_000_000:
            try:
                doc = json.loads(f.read_text(encoding="utf-8"))
                rel = f.name if target_path.is_file() else str(f.relative_to(target_path))
                anoms = _scan_json_anomalies(doc)
                for a in anoms[:4]:
                    lines.append(f"- `{rel}`: {a}")
                    anomaly_count += 1
                    if anomaly_count >= 25:
                        break
            except Exception as exc:
                lines.append(f"- `{f.name}`: JSON parse error `{exc}`")
                anomaly_count += 1
    if anomaly_count == 0:
        lines.append("- None detected mechanically.")

    report_path = output_dir / "precheck_inventory.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


if __name__ == "__main__":
    tp = Path(sys.argv[1]).resolve()
    od = Path(sys.argv[2]).resolve()
    out_file = run_precheck(tp, od)
    print(json.dumps({"ok": True, "inventory_path": str(out_file)}))
