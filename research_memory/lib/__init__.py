"""Public façade for the standalone Research Long-Term Memory module."""
from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any

from .lorebook import activate_entries
from .models import ActivationResult, MemoryEntry
from .project_memory import load_project_history, record_project_round
from .renderer import render_authors_note, render_lorebook_block, render_project_summary_block
from .store import (
    DEFAULT_TTL_DAYS,
    book_needs_verification,
    load_lorebook_file,
    save_lorebook_file,
    slugify_key,
    upsert_entries,
)


def resolve_memory_root(skill_root: Path, wf_args: dict[str, Any] | None = None) -> Path:
    if wf_args and str(wf_args.get("memory_dir", "")).strip():
        return Path(str(wf_args["memory_dir"])).expanduser().resolve()
    if skill_root.parent.name == "skills":
        return (skill_root.parent.parent / "research_memory").resolve()
    return (skill_root / "memory").resolve()


class ResearchMemoryEngine:
    """Orchestrates Global / Domain / Venue Lorebooks + Project Rolling Memory."""

    def __init__(
        self,
        memory_root: Path,
        *,
        domain: str = "",
        domain_norms_file: str = "",
        target_venue: str = "",
        project_key: str = "",
        refresh: bool = False,
        ttl_days: int = DEFAULT_TTL_DAYS,
    ) -> None:
        self.root = memory_root.resolve()
        self.data_dir = self.root / "data"
        self.global_dir = self.data_dir / "global"
        self.domains_dir = self.data_dir / "domains"
        self.venues_dir = self.data_dir / "venues"
        self.projects_dir = self.data_dir / "projects"
        for d in (self.global_dir, self.domains_dir, self.venues_dir, self.projects_dir):
            d.mkdir(parents=True, exist_ok=True)

        self.domain_raw = domain.strip()
        self.domain_key = slugify_key(self.domain_raw)
        self.domain_norms_file = domain_norms_file.strip()
        self.target_venue_raw = target_venue.strip()
        self.venue_key = slugify_key(self.target_venue_raw)
        self.project_key = slugify_key(project_key)
        self.refresh = refresh
        self.ttl_days = ttl_days

        self.global_entries: list[MemoryEntry] = []
        self.domain_entries: list[MemoryEntry] = []
        self.domain_meta: dict[str, Any] = {}
        self.venue_entries: list[MemoryEntry] = []
        self.venue_meta: dict[str, Any] = {}
        self.project_history: dict[str, Any] = {"project_key": self.project_key, "rounds": []}

        self._load_all()

    def _load_all(self) -> None:
        # 1. Global lorebooks
        self.global_entries = []
        for p in sorted(self.global_dir.glob("*.json")):
            if p.name.startswith("_"):
                continue
            _, ents = load_lorebook_file(p, default_book="global")
            self.global_entries.extend(ents)

        # 2. Domain lorebook (explicit file overrides built-in key)
        self.domain_entries = []
        self.domain_meta = {}
        if self.domain_norms_file:
            p = Path(self.domain_norms_file).expanduser().resolve()
            if p.exists():
                if not self.domain_key:
                    self.domain_key = slugify_key(p.stem)
                self.domain_meta, self.domain_entries = load_lorebook_file(
                    p, default_book=f"domain:{self.domain_key}"
                )
        if not self.domain_entries and self.domain_key:
            p = self.domains_dir / f"{self.domain_key}.json"
            if p.exists():
                self.domain_meta, self.domain_entries = load_lorebook_file(
                    p, default_book=f"domain:{self.domain_key}"
                )

        # 3. Venue lorebook
        self.venue_entries = []
        self.venue_meta = {}
        if self.venue_key:
            p = self.venues_dir / f"{self.venue_key}.json"
            if p.exists():
                self.venue_meta, self.venue_entries = load_lorebook_file(
                    p, default_book=f"venue:{self.venue_key}"
                )

        # 4. Project rolling memory
        self.project_history = load_project_history(self.projects_dir, self.project_key)

    @property
    def needs_domain_verify(self) -> bool:
        if not (self.domain_key or self.domain_norms_file):
            return False
        return book_needs_verification(
            self.domain_entries, ttl_days=self.ttl_days, refresh=self.refresh
        )

    @property
    def needs_venue_verify(self) -> bool:
        if not self.venue_key:
            return False
        return book_needs_verification(
            self.venue_entries, ttl_days=self.ttl_days, refresh=self.refresh
        )

    @property
    def needs_scout_first(self) -> bool:
        return self.needs_domain_verify or self.needs_venue_verify

    def all_entries(self) -> list[MemoryEntry]:
        return [*self.global_entries, *self.domain_entries, *self.venue_entries]

    def activate_for_role(
        self,
        role: str,
        *,
        scan_text: str,
        token_budget: int = 1600,
    ) -> ActivationResult:
        return activate_entries(
            self.all_entries(),
            scan_text=scan_text,
            role=role,
            token_budget=token_budget,
            include_refuted=(role == "scout"),
        )

    def render_for_role(
        self,
        role: str,
        *,
        scan_text: str,
        token_budget: int = 1600,
        include_project_history: bool = True,
    ) -> tuple[str, ActivationResult]:
        res = self.activate_for_role(role, scan_text=scan_text, token_budget=token_budget)
        blocks = []
        lb = render_lorebook_block(res)
        if lb:
            blocks.append(lb)
        if include_project_history:
            ph = render_project_summary_block(self.project_history)
            if ph:
                blocks.append(ph)
        return ("\n".join(blocks).strip(), res)

    def render_authors_note(self, author_goal: str = "") -> str:
        return render_authors_note(
            author_goal=author_goal,
            target_venue=self.target_venue_raw or self.venue_key,
        )

    def apply_scout_patches(
        self,
        scout_data: dict[str, Any],
        *,
        source_run: str = "",
    ) -> dict[str, Any]:
        """Persist Scout's structured entry patches (and legacy markdown fallback) to disk."""
        today = _dt.date.today().isoformat()
        updated = {"domain_saved": "", "venue_saved": "", "entries_upserted": 0}
        patches = scout_data.get("memory_entry_patches") or []

        domain_patches = [p for p in patches if isinstance(p, dict) and str(p.get("target_book", "")).startswith("domain")]
        venue_patches = [p for p in patches if isinstance(p, dict) and str(p.get("target_book", "")).startswith("venue")]

        # Legacy markdown fallback if Scout filled *_update_md instead of structured patches
        if not domain_patches and self.domain_key:
            d_md = str(scout_data.get("domain_norms_update_md", "") or "").strip()
            if len(d_md) >= 60:
                d_st = str(scout_data.get("domain_norms_verification_status", "VERIFIED")).lower()
                domain_patches.append({
                    "id": f"{self.domain_key}_verified_summary",
                    "title": f"{self.domain_raw or self.domain_key} 核验规范汇总",
                    "content": d_md,
                    "trigger": "constant",
                    "priority": 85,
                    "visibility": "all_reviewers",
                    "status": "verified" if d_st in ("verified", "partially_verified") else "draft_unverified",
                    "last_verified": today,
                })
        if not venue_patches and self.venue_key:
            v_md = str(scout_data.get("venue_profile_update_md", "") or "").strip()
            if len(v_md) >= 60:
                venue_patches.append({
                    "id": f"{self.venue_key}_venue_profile",
                    "title": f"{self.target_venue_raw or self.venue_key} 刊物风格与门槛画像",
                    "content": v_md,
                    "trigger": "constant",
                    "priority": 80,
                    "visibility": "scout_and_chair",
                    "status": "verified",
                    "last_verified": today,
                })

        if self.domain_key and domain_patches:
            book_name = f"domain:{self.domain_key}"
            cleaned = [{k: v for k, v in p.items() if k != "target_book"} for p in domain_patches]
            self.domain_entries = upsert_entries(
                self.domain_entries, cleaned, default_book=book_name, today=today
            )
            self.domain_meta = {
                **self.domain_meta,
                "domain": self.domain_raw or self.domain_key,
                "last_verified": today,
                "last_source_run": source_run,
            }
            out = self.domains_dir / f"{self.domain_key}.json"
            save_lorebook_file(out, self.domain_meta, self.domain_entries)
            updated["domain_saved"] = str(out)
            updated["entries_upserted"] += len(cleaned)

        if self.venue_key and venue_patches:
            book_name = f"venue:{self.venue_key}"
            cleaned = [{k: v for k, v in p.items() if k != "target_book"} for p in venue_patches]
            self.venue_entries = upsert_entries(
                self.venue_entries, cleaned, default_book=book_name, today=today
            )
            self.venue_meta = {
                **self.venue_meta,
                "venue": self.target_venue_raw or self.venue_key,
                "domain_context": self.domain_key,
                "last_verified": today,
                "last_source_run": source_run,
            }
            out = self.venues_dir / f"{self.venue_key}.json"
            save_lorebook_file(out, self.venue_meta, self.venue_entries)
            updated["venue_saved"] = str(out)
            updated["entries_upserted"] += len(cleaned)

        return updated

    def record_audit_round(
        self,
        *,
        overall_verdict: str,
        current_tier: str,
        go_stop_decision: str,
        packaging_risk: str = "NONE",
        keep_list: list[str] | None = None,
        kill_list: list[str] | None = None,
        priority_fixes: list[str] | None = None,
        ruling_summary: str = "",
    ) -> str:
        p = record_project_round(
            self.projects_dir,
            self.project_key,
            overall_verdict=overall_verdict,
            current_tier=current_tier,
            go_stop_decision=go_stop_decision,
            packaging_risk=packaging_risk,
            keep_list=keep_list,
            kill_list=kill_list,
            priority_fixes=priority_fixes,
            ruling_summary=ruling_summary,
        )
        return str(p) if p else ""

    def summary_dict(self) -> dict[str, Any]:
        return {
            "memory_root": str(self.root),
            "domain": self.domain_key,
            "domain_entries": len(self.domain_entries),
            "venue": self.venue_key,
            "venue_entries": len(self.venue_entries),
            "global_entries": len(self.global_entries),
            "project_key": self.project_key,
            "prior_project_rounds": len(self.project_history.get("rounds", [])),
        }


__all__ = [
    "ActivationResult",
    "MemoryEntry",
    "ResearchMemoryEngine",
    "resolve_memory_root",
    "slugify_key",
]
