# Example: Transformer ICL Spurious Correlations & OOD Implicit Operators (`transformer_icl_ood`)

This directory provides a complete, ready-to-use example of combining **Loop Studio** (visual multi-agent workflow orchestrator) with **Research Lorebook** (`research_memory`):

- `workspace_transformer_icl_ood.json`: A 4-stage visual workflow blueprint combining Prior-Art/Venue Scout, a 3-iteration Fast Inner Falsification Loop (`Explorer → Blind Experimenter`), a 3-way Parallel Outer Tribunal (`Red Critic + Blue Advocate + Occam's Razor`), and `Arbiter → Senior Chair Go/Stop`.
- `domain_lorebook_transformer_icl_ood.json`: A domain-specific Research Lorebook with 1 constant (blue-light) core legitimacy entry and 3 keyword-triggered (green-light) guardrails covering Linear vs. Softmax Attention collisions, Expressivity vs. Training Dynamics, and Context Counterfactual / $w_{\text{eff}} = \nabla_{x_q}\hat{y}_q$ diagnostics.

## Quick Import

```bash
# 1. Import the domain Lorebook into Research Memory
mkdir -p ~/.gemini/config/research_memory/data/domains
cp domain_lorebook_transformer_icl_ood.json \
   ~/.gemini/config/research_memory/data/domains/transformer_icl_ood.json

# 2. Import the workspace into Loop Studio
mkdir -p ~/.gemini/antigravity/plugin_data/loop-studio/workspaces
cp workspace_transformer_icl_ood.json \
   ~/.gemini/antigravity/plugin_data/loop-studio/workspaces/transformer_icl_ood.json
```

Then click **↻ 刷新** inside **Loop Studio** (循环控制台) to open the workspace and edit the ComfyUI-style flowchart or Lorebook entries visually.
