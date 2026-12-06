"""Disk persistence for Lorebooks (global / domains / venues) and external norm files."""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Any

from .models import MemoryEntry

DEFAULT_TTL_DAYS = 90


def slugify_key(raw: str) -> str:
    text = (raw or "").strip().lower()
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", text)
    return text.strip("_")


def is_fresh_date(date_str: str, ttl_days: int = DEFAULT_TTL_DAYS) -> bool:
    if not date_str:
        return False
    try:
        dt = _dt.date.fromisoformat(date_str[:10])
    except ValueError:
        return False
    return (_dt.date.today() - dt).days <= ttl_days


def load_lorebook_file(path: Path, default_book: str) -> tuple[dict[str, Any], list[MemoryEntry]]:
    """Load a JSON lorebook (or wrap a legacy Markdown file as a single constant entry)."""
    if not path.exists():
        return {}, []
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        meta = payload.get("meta", {})
        entries = [
            MemoryEntry.from_dict(item, default_book=default_book)
            for item in payload.get("entries", [])
            if isinstance(item, dict)
        ]
        return meta, entries
    # Legacy .md fallback: wrap as a single blue-light entry
    raw = path.read_text(encoding="utf-8").strip()
    entry = MemoryEntry(
        id=f"md_{slugify_key(path.stem)}",
        title=path.stem,
        content=raw,
        book=default_book,
        trigger="constant",
        priority=85,
        visibility="all_reviewers",
        status="draft_unverified",
    )
    return {"source": str(path), "format": "markdown"}, [entry]


def save_lorebook_file(path: Path, meta: dict[str, Any], entries: list[MemoryEntry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": meta,
        "entries": [e.to_dict() for e in entries],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def upsert_entries(
    existing: list[MemoryEntry],
    patches: list[dict[str, Any]],
    *,
    default_book: str,
    today: str | None = None,
) -> list[MemoryEntry]:
    """Upsert structured entry patches by entry.id while preserving untouched entries."""
    now = today or _dt.date.today().isoformat()
    by_id: dict[str, MemoryEntry] = {e.id: e for e in existing}
    order: list[str] = [e.id for e in existing]

    for raw in patches:
        if not isinstance(raw, dict):
            continue
        eid = str(raw.get("id", "")).strip()
        if not eid:
            continue
        if eid in by_id:
            merged = by_id[eid].to_dict()
            for k, v in raw.items():
                if v is not None and v != "":
                    merged[k] = v
            if not merged.get("last_verified") and merged.get("status") in ("verified", "partial", "refuted"):
                merged["last_verified"] = now
            by_id[eid] = MemoryEntry.from_dict(merged, default_book=default_book)
        else:
            patch = dict(raw)
            if not patch.get("last_verified") and patch.get("status") in ("verified", "partial", "refuted"):
                patch["last_verified"] = now
            by_id[eid] = MemoryEntry.from_dict(patch, default_book=default_book)
            order.append(eid)

    return [by_id[i] for i in order if i in by_id]


def book_needs_verification(
    entries: list[MemoryEntry],
    *,
    ttl_days: int = DEFAULT_TTL_DAYS,
    refresh: bool = False,
) -> bool:
    if refresh or not entries:
        return True
    active = [e for e in entries if e.enabled and e.status != "refuted"]
    if not active:
        return True
    # Needs verification if any active entry is unverified or stale
    for e in active:
        if e.status == "draft_unverified":
            return True
        if not is_fresh_date(e.last_verified, ttl_days):
            return True
    return False
