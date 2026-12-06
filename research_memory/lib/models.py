"""Core data models for the modular Research Long-Term Memory engine."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

VALID_TRIGGERS = ("constant", "keyword")
VALID_LOGIC = ("AND_ANY", "NOT_ANY", "OR")
VALID_VISIBILITY = ("all_reviewers", "scout_and_chair", "chair_only")
VALID_STATUS = ("verified", "partial", "draft_unverified", "refuted")

ROLE_VISIBILITY_MAP: dict[str, set[str]] = {
    "critic": {"all_reviewers"},
    "advocate": {"all_reviewers"},
    "occam_razor": {"all_reviewers"},
    "arbiter": {"all_reviewers", "scout_and_chair"},
    "scout": {"all_reviewers", "scout_and_chair"},
    "strategist": {"all_reviewers", "scout_and_chair", "chair_only"},
}


@dataclass
class MemoryEntry:
    id: str
    title: str
    content: str
    book: str = "global"
    trigger: str = "keyword"  # "constant" (blue light) | "keyword" (green light)
    keys: list[str] = field(default_factory=list)
    secondary_keys: list[str] = field(default_factory=list)
    selective_logic: str = "AND_ANY"  # "AND_ANY" | "NOT_ANY" | "OR"
    priority: int = 50
    visibility: str = "all_reviewers"  # "all_reviewers" | "scout_and_chair" | "chair_only"
    status: str = "draft_unverified"  # "verified" | "partial" | "draft_unverified" | "refuted"
    last_verified: str = ""
    citations: list[str] = field(default_factory=list)
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any], default_book: str = "global") -> "MemoryEntry":
        trigger = str(data.get("trigger", "keyword")).strip().lower()
        if trigger not in VALID_TRIGGERS:
            trigger = "keyword"
        logic = str(data.get("selective_logic", "AND_ANY")).strip().upper()
        if logic not in VALID_LOGIC:
            logic = "AND_ANY"
        vis = str(data.get("visibility", "all_reviewers")).strip().lower()
        if vis not in VALID_VISIBILITY:
            vis = "all_reviewers"
        status = str(data.get("status", "draft_unverified")).strip().lower()
        if status not in VALID_STATUS:
            status = "draft_unverified"
        return cls(
            id=str(data.get("id", "")).strip() or "unnamed_entry",
            title=str(data.get("title", "")).strip() or "Untitled Entry",
            content=str(data.get("content", "")).strip(),
            book=str(data.get("book", default_book)).strip() or default_book,
            trigger=trigger,
            keys=[str(k).strip() for k in (data.get("keys") or []) if str(k).strip()],
            secondary_keys=[str(k).strip() for k in (data.get("secondary_keys") or []) if str(k).strip()],
            selective_logic=logic,
            priority=int(data.get("priority", 50)),
            visibility=vis,
            status=status,
            last_verified=str(data.get("last_verified", "") or "").strip(),
            citations=[str(c).strip() for c in (data.get("citations") or []) if str(c).strip()],
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class ActivationResult:
    role: str
    entries: list[MemoryEntry]
    estimated_tokens: int
    token_budget: int
    dropped_count: int = 0
    matched_ids: list[str] = field(default_factory=list)
