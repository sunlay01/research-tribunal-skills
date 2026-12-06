---
name: loop-studio
description: >-
  Execute declarative multi-agent Loop & Stage blueprints saved by the Loop Studio visual
  console via `run_workflow`, with automatic Research Lorebook memory injection. Use when the
  user asks to open Loop Studio or run a saved Loop Studio pipeline blueprint.
---

# Loop Studio Pipeline Runner (`loop-studio`)

Runs any declarative `pipeline.json` blueprint created in the **Loop Studio** visual console using `run_workflow`.

## Opening the Visual Console

- Users can open **Loop Studio** anytime from the left sidebar (`global` view) or the side pane `"+"` menu (`aux_pane`), or you can call the `loop-studio_console` tool `open_console` to open it in the side pane.

## Running a Saved Blueprint

Locate the directory containing this `SKILL.md` (`<SKILL_DIR>`) and call `run_workflow`:
- `ScriptPath`: `<SKILL_DIR>/scripts/dynamic_workflow.py`
- `Cwd`: `<SKILL_DIR>`
- `Description`: `"Run Loop Studio Pipeline (<pipeline_id>)"`
- `Args`:
  ```json
  {
    "pipeline_file": "/absolute/path/to/<pipeline_id>.json",
    "target_dir": "/absolute/path/to/target_project_dir",
    "output_dir": "/absolute/path/to/writable_output_dir",
    "focus": "Neutral factual description of the task or claims to evaluate",
    "domain": "<optional_domain_key>",
    "target_venue": "<optional_target_venue>",
    "author_goal": "<optional_author_goal_and_constraints>"
  }
  ```

*(All fields after `output_dir` are optional. `pipeline_file` can point to any blueprint saved by Loop Studio under its data directory.)*
