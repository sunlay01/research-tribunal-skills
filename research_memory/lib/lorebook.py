"""SillyTavern-inspired Lorebook activation engine (zero external dependencies).

Supports:
- Constant (blue-light) & Keyword/Regex (green-light) triggers
- Secondary keys with selective logic (AND_ANY / NOT_ANY / OR)
- Bounded recursive scanning (default depth=2)
- Role-based visibility filtering (anti-sycophancy isolation)
- Priority sorting + hard token-budget truncation
"""
from __future__ import annotations

import re
from typing import Iterable

from .models import ActivationResult, MemoryEntry, ROLE_VISIBILITY_MAP


def estimate_tokens(text: str) -> int:
    """Conservative mixed CJK/English token estimate (~3 chars/token)."""
    if not text:
        return 0
    return max(1, (len(text) + 2) // 3)


def _match_single_key(key: str, haystack: str, haystack_lower: str) -> bool:
    if not key:
        return False
    if key.startswith("re:"):
        pattern = key[3:]
        try:
            return bool(re.search(pattern, haystack, flags=re.IGNORECASE))
        except re.error:
            return False
    return key.lower() in haystack_lower


def _matches_entry(entry: MemoryEntry, haystack: str, haystack_lower: str) -> bool:
    if entry.trigger == "constant":
        return True
    if not entry.keys:
        return False
    primary_hit = any(_match_single_key(k, haystack, haystack_lower) for k in entry.keys)
    if not primary_hit:
        return False
    if not entry.secondary_keys:
        return True
    sec_hits = [_match_single_key(k, haystack, haystack_lower) for k in entry.secondary_keys]
    if entry.selective_logic == "AND_ANY":
        return any(sec_hits)
    if entry.selective_logic == "NOT_ANY":
        return not any(sec_hits)
    return True  # "OR"


def activate_entries(
    entries: Iterable[MemoryEntry],
    *,
    scan_text: str,
    role: str,
    token_budget: int = 1600,
    max_recursion_depth: int = 2,
    include_refuted: bool = False,
) -> ActivationResult:
    """Activate, recursively expand, filter by role visibility, and cap by token budget."""
    allowed_vis = ROLE_VISIBILITY_MAP.get(role, {"all_reviewers"})
    pool = [
        e for e in entries
        if e.enabled
        and e.content
        and e.visibility in allowed_vis
        and (include_refuted or e.status != "refuted")
    ]

    activated_by_id: dict[str, MemoryEntry] = {}
    current_scan = scan_text or ""

    for depth in range(max_recursion_depth + 1):
        scan_lower = current_scan.lower()
        newly_added: list[MemoryEntry] = []
        for entry in pool:
            if entry.id in activated_by_id:
                continue
            if _matches_entry(entry, current_scan, scan_lower):
                activated_by_id[entry.id] = entry
                newly_added.append(entry)
        if not newly_added or depth == max_recursion_depth:
            break
        # Recursive scan: append newly activated contents for next pass
        current_scan = current_scan + "\n" + "\n".join(
            f"{e.title}\n{e.content}" for e in newly_added
        )

    # Sort: constant (blue) first, then priority desc, then verified before draft
    status_rank = {"verified": 3, "partial": 2, "draft_unverified": 1, "refuted": 0}
    ordered = sorted(
        activated_by_id.values(),
        key=lambda e: (
            1 if e.trigger == "constant" else 0,
            e.priority,
            status_rank.get(e.status, 0),
        ),
        reverse=True,
    )

    selected: list[MemoryEntry] = []
    used_tokens = 0
    dropped = 0
    for entry in ordered:
        cost = estimate_tokens(entry.title) + estimate_tokens(entry.content) + 18
        if used_tokens + cost > token_budget and selected:
            dropped += 1
            continue
        selected.append(entry)
        used_tokens += cost

    return ActivationResult(
        role=role,
        entries=selected,
        estimated_tokens=used_tokens,
        token_budget=token_budget,
        dropped_count=dropped,
        matched_ids=[e.id for e in selected],
    )
