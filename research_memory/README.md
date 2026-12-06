# Research Long-Term Memory (`research_memory`)

Standalone, zero-dependency Python memory module inspired by SillyTavern's layered memory architecture, shared across research skills (`research-tribunal-audit`, `dual-loop-research`, etc.).

## Architecture

- `lib/` — Pure-Python modular engine:
  - `models.py`: `MemoryEntry`, `ActivationResult`, role visibility matrix (`all_reviewers` / `scout_and_chair` / `chair_only`).
  - `lorebook.py`: Deterministic World Info activation — **Blue-light (`constant`)** & **Green-light (`keyword` / `re:`)**, secondary keys (`AND_ANY` / `NOT_ANY` / `OR`), bounded recursive scanning (`depth=2`), priority ordering, and hard `token_budget` cap.
  - `store.py`: JSON Lorebook (and legacy `.md`) persistence, TTL freshness checks, and incremental `upsert_entries` patching.
  - `project_memory.py`: Project-level rolling episodic memory (`data/projects/<project_key>.json`) for multi-round continuity without repeating settled debates.
  - `renderer.py`: Role-routed prompt assembly + shallow-depth **Author's Note** injection for Stage 3 Chair.
  - `__init__.py`: `ResearchMemoryEngine` façade.
- `data/` — Cleanly separated human-editable persistent memory:
  - `global/`: Cross-domain core rules (always active).
  - `domains/`: Per-domain special-case Lorebooks (`<domain_key>.json`, user-authored from `_template.json` or auto-created and literature-verified by Scout).
  - `venues/`: Per-venue taste & acceptance-bar Lorebooks, populated by Scout from recent accepted papers.
  - `projects/`: Auto-maintained per-project rolling audit summaries.
