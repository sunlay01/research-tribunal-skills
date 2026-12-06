/**
 * 通用流程蓝图与角色预设（全中文界面）。
 */
import os from "node:os";
import path from "node:path";

const SKILLS_ROOT = path.join(os.homedir(), ".gemini", "config", "skills");

export const AGENT_PRESETS = [
  {
    id: "scout",
    role: "先验文献与刊物核查官",
    model: "flash",
    visibility: "scout_and_chair",
    prompt_file: path.join(SKILLS_ROOT, "research-tribunal-audit", "references", "prior_art_scout.md"),
    prompt: "",
  },
  {
    id: "red_critic",
    role: "红方敌对审计员",
    model: "flash",
    visibility: "all_reviewers",
    prompt_file: path.join(SKILLS_ROOT, "research-tribunal-audit", "references", "critic.md"),
    prompt: "",
  },
  {
    id: "blue_advocate",
    role: "蓝方钢人辩护员",
    model: "flash",
    visibility: "all_reviewers",
    prompt_file: path.join(SKILLS_ROOT, "research-tribunal-audit", "references", "advocate.md"),
    prompt: "",
  },
  {
    id: "occam_razor",
    role: "奥卡姆剃刀守门官",
    model: "flash",
    visibility: "all_reviewers",
    prompt_file: path.join(SKILLS_ROOT, "research-tribunal-audit", "references", "occam_razor.md"),
    prompt: "",
  },
  {
    id: "arbiter",
    role: "终审事实大法官",
    model: "inherit",
    visibility: "scout_and_chair",
    prompt_file: path.join(SKILLS_ROOT, "research-tribunal-audit", "references", "arbiter.md"),
    prompt: "",
  },
  {
    id: "senior_chair",
    role: "资深主席与去留决策官",
    model: "inherit",
    visibility: "chair_only",
    prompt_file: path.join(SKILLS_ROOT, "research-tribunal-audit", "references", "go_stop_strategist.md"),
    prompt: "",
  },
  {
    id: "explorer",
    role: "假设推导探索者",
    model: "inherit",
    visibility: "all_reviewers",
    prompt_file: path.join(SKILLS_ROOT, "dual-loop-research", "references", "explorer.md"),
    prompt: "",
  },
  {
    id: "experimenter",
    role: "盲测短实验执行者",
    model: "flash",
    visibility: "all_reviewers",
    prompt_file: path.join(SKILLS_ROOT, "dual-loop-research", "references", "blind_experimenter.md"),
    prompt: "",
  },
  {
    id: "custom_agent",
    role: "自定义角色",
    model: "flash",
    visibility: "all_reviewers",
    prompt_file: "",
    prompt: "请在此填写该角色的职责、评判标准与输出要求。",
  },
];

export const DEFAULT_PIPELINES = [
  {
    id: "research_tribunal_audit",
    name: "三阶段科研盲审与去留决策",
    description: "4 席并行盲审 → 大法官事实裁决 → 资深主席反包装与去留拍板。",
    default_focus: "全面核查推导、代码实现、数据一致性、文献撞车与概念包装风险。",
    stages: [
      {
        id: "blind_audit",
        name: "阶段 1：四席并行盲审",
        mode: "parallel",
        max_iterations: 1,
        exit_on: ["PASS"],
        enabled: true,
        agents: [
          { ...AGENT_PRESETS[0], enabled: true },
          { ...AGENT_PRESETS[1], enabled: true },
          { ...AGENT_PRESETS[2], enabled: true },
          { ...AGENT_PRESETS[3], enabled: true },
        ],
      },
      {
        id: "arbiter_ruling",
        name: "阶段 2：大法官事实裁决",
        mode: "serial",
        max_iterations: 1,
        exit_on: ["PASS"],
        enabled: true,
        agents: [{ ...AGENT_PRESETS[4], enabled: true }],
      },
      {
        id: "go_stop_chair",
        name: "阶段 3：资深主席去留拍板",
        mode: "serial",
        max_iterations: 1,
        exit_on: ["PASS"],
        enabled: true,
        agents: [{ ...AGENT_PRESETS[5], enabled: true }],
      },
    ],
  },
  {
    id: "dual_loop_discovery",
    name: "双循环自主探索（内环证伪 + 外环仲裁）",
    description: "先验查重 → 内环证伪迭代（最多 3 轮，收敛即停）→ 外环三方仲裁。",
    default_focus: "围绕研究假设执行可证伪推导、受控实验检验与外环仲裁。",
    stages: [
      {
        id: "bootstrap_scout",
        name: "阶段 1：先验文献查重",
        mode: "serial",
        max_iterations: 1,
        exit_on: ["PASS"],
        enabled: true,
        agents: [{ ...AGENT_PRESETS[0], enabled: true }],
      },
      {
        id: "inner_falsification",
        name: "阶段 2：快内环证伪循环",
        mode: "loop",
        max_iterations: 3,
        exit_on: ["CONVERGED", "PASS", "STOP"],
        enabled: true,
        agents: [
          { ...AGENT_PRESETS[6], enabled: true },
          { ...AGENT_PRESETS[7], enabled: true },
        ],
      },
      {
        id: "outer_tribunal",
        name: "阶段 3：外环三方并行仲裁",
        mode: "parallel",
        max_iterations: 1,
        exit_on: ["PASS"],
        enabled: true,
        agents: [
          { ...AGENT_PRESETS[1], enabled: true },
          { ...AGENT_PRESETS[2], enabled: true },
          { ...AGENT_PRESETS[3], enabled: true },
        ],
      },
      {
        id: "outer_arbiter",
        name: "阶段 4：主审裁决路由",
        mode: "serial",
        max_iterations: 1,
        exit_on: ["PASS"],
        enabled: true,
        agents: [{ ...AGENT_PRESETS[4], enabled: true }],
      },
    ],
  },
];
