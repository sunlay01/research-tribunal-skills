"""Thin adapter loading the standalone `research_memory` module.

Keeps memory logic completely decoupled from `research-tribunal-audit` so multiple
skills (`research-tribunal-audit`, `dual-loop-research`, etc.) share one engine.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any


def _import_memory_lib(memory_root: Path):
    pkg_name = "research_memory_lib"
    if pkg_name in sys.modules:
        return sys.modules[pkg_name]
    lib_dir = memory_root / "lib"
    init_py = lib_dir / "__init__.py"
    if not init_py.exists():
        raise RuntimeError(
            f"Standalone research_memory engine not found at {init_py}. "
            "Ensure ~/.gemini/config/research_memory/lib exists or pass 'memory_dir' in Args."
        )
    spec = importlib.util.spec_from_file_location(
        pkg_name,
        str(init_py),
        submodule_search_locations=[str(lib_dir)],
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load research_memory engine from {init_py}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[pkg_name] = mod
    spec.loader.exec_module(mod)
    return mod


def create_memory_engine(skill_root: Path, wf_args: dict[str, Any], *, project_key: str = ""):
    raw_dir = str(wf_args.get("memory_dir", "") or "").strip()
    if raw_dir:
        mem_root = Path(raw_dir).expanduser().resolve()
    elif skill_root.parent.name == "skills":
        mem_root = (skill_root.parent.parent / "research_memory").resolve()
    else:
        mem_root = (skill_root / "memory").resolve()

    lib = _import_memory_lib(mem_root)
    return lib.ResearchMemoryEngine(
        mem_root,
        domain=str(wf_args.get("domain", "") or ""),
        domain_norms_file=str(wf_args.get("domain_norms_file", "") or ""),
        target_venue=str(wf_args.get("target_venue", "") or ""),
        project_key=str(wf_args.get("project_id", "") or project_key),
        refresh=bool(wf_args.get("refresh_memory", False)),
        ttl_days=int(wf_args.get("memory_ttl_days", 90)),
    )
