import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

type AgentCfg = {
  id: string;
  role: string;
  model: string;
  visibility: "all_reviewers" | "scout_and_chair" | "chair_only";
  prompt_file: string;
  prompt: string;
  scope?: "global" | "workspace";
  enabled: boolean;
};

type StageCfg = {
  id: string;
  name: string;
  mode: "serial" | "parallel" | "loop" | "parallel+loop";
  is_parallel?: boolean;
  is_loop?: boolean;
  max_iterations: number;
  exit_on: string[];
  enabled: boolean;
  agents: AgentCfg[];
};

function getStageFlags(st: StageCfg): { isParallel: boolean; isLoop: boolean } {
  const isParallel = typeof st.is_parallel === "boolean" ? st.is_parallel : st.mode === "parallel" || st.mode === "parallel+loop";
  const isLoop = typeof st.is_loop === "boolean" ? st.is_loop : st.mode === "loop" || st.mode === "parallel+loop";
  return { isParallel, isLoop };
}

function syncStageMode(st: StageCfg, isParallel: boolean, isLoop: boolean) {
  st.is_parallel = isParallel;
  st.is_loop = isLoop;
  st.mode = isParallel && isLoop ? "parallel+loop" : isParallel ? "parallel" : isLoop ? "loop" : "serial";
  if (isLoop && (!st.max_iterations || st.max_iterations < 2)) st.max_iterations = 3;
}

type PipelineCfg = {
  id: string;
  name: string;
  description: string;
  default_focus: string;
  stages: StageCfg[];
  _file?: string;
};

type WorkspaceCfg = {
  id: string;
  title: string;
  domain: string;
  conversation_label: string;
  target_dir: string;
  target_venue: string;
  author_goal: string;
  project_key: string;
  updated_at?: string;
  pipeline_file?: string;
  custom_agents?: AgentCfg[];
  pipeline: PipelineCfg;
  _file?: string;
};

type LoreEntry = {
  id: string;
  title: string;
  content: string;
  book: string;
  trigger: "constant" | "keyword";
  keys: string[];
  secondary_keys: string[];
  selective_logic: "AND_ANY" | "NOT_ANY" | "OR";
  priority: number;
  visibility: "all_reviewers" | "scout_and_chair" | "chair_only";
  status: "verified" | "partial" | "draft_unverified" | "refuted";
  last_verified: string;
  citations: string[];
  enabled: boolean;
};

type LoreBook = {
  category: "global" | "domains" | "venues";
  key: string;
  file: string;
  meta: Record<string, unknown>;
  entries: LoreEntry[];
};

type ProjectMem = {
  project_key: string;
  updated_at?: string;
  rounds: Array<{
    round: number;
    date: string;
    overall_verdict: string;
    current_tier: string;
    go_stop_decision: string;
    packaging_risk?: string;
    priority_fixes?: string[];
  }>;
};

type StudioState = {
  workspaces: WorkspaceCfg[];
  pipelines: PipelineCfg[];
  agent_presets: AgentCfg[];
  lorebooks: LoreBook[];
  projects: ProjectMem[];
  paths: {
    workspaces_dir?: string;
    pipelines_dir: string;
    memory_root: string;
    dynamic_workflow: string;
  };
};

type Selection =
  | { kind: "workspace" }
  | { kind: "stage"; sIdx: number }
  | { kind: "agent"; sIdx: number; aIdx: number };

const MODEL_LABELS: Record<string, string> = {
  flash: "极速",
  inherit: "主模型",
  pro: "深度",
  flash_lite: "轻量",
};

const VIS_LABELS: Record<string, string> = {
  all_reviewers: "全员审稿人",
  scout_and_chair: "文献官+主席",
  chair_only: "仅终审主席",
};

const STATUS_LABELS: Record<string, string> = {
  verified: "已核验",
  partial: "部分核验",
  draft_unverified: "待核验草稿",
  refuted: "已证伪屏蔽",
};

const LOGIC_LABELS: Record<string, string> = {
  AND_ANY: "且含任一 (AND)",
  NOT_ANY: "且不含 (NOT)",
  OR: "或 (OR)",
};

function getRoleTheme(role: string, id: string): { color: string; icon: string } {
  const s = `${role} ${id}`.toLowerCase();
  if (s.includes("scout") || s.includes("文献") || s.includes("查重")) return { color: "#0284c7", icon: "🔍" };
  if (s.includes("explorer") || s.includes("探索") || s.includes("推导")) return { color: "#7c3aed", icon: "🧠" };
  if (s.includes("experiment") || s.includes("实验")) return { color: "#059669", icon: "🧪" };
  if (s.includes("red") || s.includes("critic") || s.includes("红方") || s.includes("敌对")) return { color: "#e11d48", icon: "🛡" };
  if (s.includes("blue") || s.includes("advocate") || s.includes("蓝方") || s.includes("辩护")) return { color: "#2563eb", icon: "💎" };
  if (s.includes("occam") || s.includes("剃刀")) return { color: "#d97706", icon: "✂" };
  if (s.includes("arbiter") || s.includes("法官") || s.includes("裁决")) return { color: "#4f46e5", icon: "⚖" };
  if (s.includes("chair") || s.includes("主席") || s.includes("去留")) return { color: "#db2777", icon: "👑" };
  return { color: "#475569", icon: "🧩" };
}

const app = new App({ name: "Loop Studio", version: "1.0.0" }, {});

let state: StudioState | null = null;
let viewMode: "home" | "workspace" | "global_lore" | "global_agents" = "home";
let groupBy: "domain" | "conversation" | "flat" = "domain";
let searchQuery = "";
let showCreateForm = false;

let activeWorkspaceId = "";
let activeDetailTab: "pipelines" | "agents" | "lorebooks" | "history" = "pipelines";
let agentLibScope: "workspace" | "global" = "workspace";
let selection: Selection = { kind: "workspace" };

let loreCategory: "global" | "domains" | "venues" = "domains";
let selectedLoreFile = "";
let canSendMessage = false;

const mainRoot = document.getElementById("main-root")!;
const topbarLeft = document.getElementById("topbar-left")!;
const detailTabs = document.getElementById("detail-tabs")!;
const statusPill = document.getElementById("status-pill")!;
const tabPipelinesBtn = document.getElementById("tab-pipelines")!;
const tabAgentsBtn = document.getElementById("tab-agents")!;
const tabLorebooksBtn = document.getElementById("tab-lorebooks")!;
const tabHistoryBtn = document.getElementById("tab-history")!;
const globalRefreshBtn = document.getElementById("btn-global-refresh")!;

function setStatus(msg: string, kind: "" | "ok" | "err" = "") {
  statusPill.textContent = msg;
  statusPill.className = `status-pill ${kind}`.trim();
}

function esc(s: unknown): string {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function slug(s: string): string {
  return (
    s
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9\u4e00-\u9fff]+/g, "_")
      .replace(/^_+|_+$/g, "") || `item_${Date.now()}`
  );
}

function deepClone<T>(obj: T): T {
  return JSON.parse(JSON.stringify(obj));
}

async function callTool(name: string, args: Record<string, unknown> = {}): Promise<any> {
  const res = await app.callServerTool({ name, arguments: args });
  if (res.isError) {
    const txt = res.content?.map((c: any) => c.text || "").join("\n") || "工具调用失败";
    throw new Error(txt);
  }
  return res.structuredContent ?? res;
}

async function refreshState() {
  setStatus("加载中...");
  try {
    const data = (await callTool("studio_get_state", {})) as StudioState;
    applyState(data);
    setStatus("已同步", "ok");
  } catch (err: any) {
    setStatus(err?.message || "加载失败", "err");
  }
}

function applyState(data: StudioState) {
  state = {
    ...data,
    workspaces: Array.isArray(data.workspaces) ? data.workspaces : [],
  };
  if (viewMode === "workspace" && !state.workspaces.some((w) => w.id === activeWorkspaceId)) {
    viewMode = "home";
    activeWorkspaceId = "";
  }
  render();
}

function currentWorkspace(): WorkspaceCfg | undefined {
  return state?.workspaces.find((w) => w.id === activeWorkspaceId);
}

function currentLorebook(): LoreBook | undefined {
  return state?.lorebooks.find((b) => b.file === selectedLoreFile);
}

function findProjectHistory(ws: WorkspaceCfg): ProjectMem | undefined {
  if (!state) return undefined;
  const k1 = slug(ws.project_key || "");
  const k2 = slug(ws.target_dir ? ws.target_dir.split("/").filter(Boolean).pop() || "" : "");
  const k3 = slug(ws.id);
  return state.projects.find((p) => {
    const pk = slug(p.project_key);
    return (k1 && pk === k1) || (k2 && pk === k2) || pk === k3;
  });
}

function openWorkspace(wsId: string) {
  activeWorkspaceId = wsId;
  viewMode = "workspace";
  activeDetailTab = "pipelines";
  selection = { kind: "workspace" };
  const ws = currentWorkspace();
  if (ws && state) {
    const dKey = slug(ws.domain || "");
    const matchDomain = dKey && state.lorebooks.find((b) => b.category === "domains" && b.key === dKey);
    loreCategory = "domains";
    selectedLoreFile = matchDomain?.file || state.lorebooks.find((b) => b.category === "domains")?.file || "";
  }
  render();
}

function renderTopbar() {
  if (viewMode === "workspace") {
    const ws = currentWorkspace();
    topbarLeft.innerHTML = `
      <button class="sm" id="btn-back-home">← 课题列表</button>
      <span class="brand-icon">⟳</span>
      <span>${esc(ws?.title || "未命名课题")}</span>
      ${ws?.domain ? `<span class="badge blue">${esc(ws.domain)}</span>` : ""}
      ${ws?.conversation_label ? `<span class="badge purple">${esc(ws.conversation_label)}</span>` : ""}
    `;
    detailTabs.classList.remove("hidden");
    tabPipelinesBtn.classList.toggle("active", activeDetailTab === "pipelines");
    tabAgentsBtn.classList.toggle("active", activeDetailTab === "agents");
    tabLorebooksBtn.classList.toggle("active", activeDetailTab === "lorebooks");
    tabHistoryBtn.classList.toggle("active", activeDetailTab === "history");
    document.getElementById("btn-back-home")?.addEventListener("click", () => {
      viewMode = "home";
      render();
    });
  } else if (viewMode === "global_lore") {
    topbarLeft.innerHTML = `
      <button class="sm" id="btn-back-home">← 课题列表</button>
      <span class="brand-icon">📚</span>
      <span>全局世界书管理</span>
    `;
    detailTabs.classList.add("hidden");
    document.getElementById("btn-back-home")?.addEventListener("click", () => {
      viewMode = "home";
      render();
    });
  } else if (viewMode === "global_agents") {
    topbarLeft.innerHTML = `
      <button class="sm" id="btn-back-home">← 课题列表</button>
      <span class="brand-icon">🤖</span>
      <span>全局默认智能体库</span>
    `;
    detailTabs.classList.add("hidden");
    document.getElementById("btn-back-home")?.addEventListener("click", () => {
      viewMode = "home";
      render();
    });
  } else {
    topbarLeft.innerHTML = `
      <span class="brand-icon">⟳</span>
      <span>循环控制台 · 研究课题工作台</span>
    `;
    detailTabs.classList.add("hidden");
  }
}

function render() {
  renderTopbar();
  if (!state) {
    mainRoot.innerHTML = `<div class="scroll-page"><div class="muted">等待数据加载...</div></div>`;
    return;
  }
  if (viewMode === "home") renderHomeView();
  else if (viewMode === "global_lore") renderLorebooksView(null);
  else if (viewMode === "global_agents") renderAgentLibraryView(null);
  else {
    const ws = currentWorkspace();
    if (!ws) {
      viewMode = "home";
      renderHomeView();
      return;
    }
    if (activeDetailTab === "pipelines") renderFlowStudio(ws);
    else if (activeDetailTab === "agents") renderAgentLibraryView(ws);
    else if (activeDetailTab === "lorebooks") renderLorebooksView(ws);
    else renderWorkspaceHistory(ws);
  }
}

/* ==================== LEVEL 1: HOME (TOPIC LIST) ==================== */

function renderHomeView() {
  const s = state!;
  const q = searchQuery.trim().toLowerCase();
  const filtered = s.workspaces.filter((w) => {
    if (!q) return true;
    return [w.title, w.domain, w.conversation_label, w.target_venue, w.author_goal]
      .join(" ")
      .toLowerCase()
      .includes(q);
  });

  const templateOpts = s.pipelines
    .filter((p) => !p.id.startsWith("ws_"))
    .map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`)
    .join("");

  const createBoxHtml = showCreateForm
    ? `
      <div class="card">
        <div class="card-header">
          <strong>新建研究课题 / 研究问题</strong>
          <button class="sm ghost" id="btn-cancel-create">取消</button>
        </div>
        <div class="row">
          <div class="field"><label>课题名称 *</label>
            <input type="text" id="new-ws-title" placeholder="例如：某方法预投稿审稿 / 某理论猜想探索" />
          </div>
          <div class="field"><label>所属研究领域</label>
            <input type="text" id="new-ws-domain" placeholder="例如：ml_theory / cv_generation" />
          </div>
        </div>
        <div class="row">
          <div class="field"><label>关联对话 / 项目标签</label>
            <input type="text" id="new-ws-conv" placeholder="例如：论文主实验对话" />
          </div>
          <div class="field"><label>初始流程模板</label>
            <select id="new-ws-template">${templateOpts}<option value="__blank__">空白流程</option></select>
          </div>
        </div>
        <div class="row">
          <div class="field"><label>目标项目目录（可选）</label>
            <input type="text" id="new-ws-dir" placeholder="/项目绝对路径" />
          </div>
          <div class="field"><label>目标刊物/会议（可选）</label>
            <input type="text" id="new-ws-venue" placeholder="例如：ICML / ICLR / TMLR" />
          </div>
        </div>
        <div class="field"><label>作者目标与约束（仅终审主席可见）</label>
          <input type="text" id="new-ws-goal" placeholder="例如：两周内投稿，单卡 5090" />
        </div>
        <div class="row">
          <button class="primary" id="btn-submit-create">创建并进入流程图</button>
        </div>
      </div>`
    : "";

  const renderCard = (w: WorkspaceCfg) => {
    const stages = w.pipeline?.stages?.filter((st) => st.enabled) || [];
    const agentTotal = stages.reduce((acc, st) => acc + st.agents.filter((a) => a.enabled).length, 0);
    const hist = findProjectHistory(w);
    const lastRound = hist?.rounds?.[hist.rounds.length - 1];
    return `
      <div class="topic-card" data-open-ws="${esc(w.id)}">
        <div class="card-header">
          <strong style="font-size:14.5px;">${esc(w.title)}</strong>
          <button class="sm danger" data-del-ws="${esc(w.id)}">删除</button>
        </div>
        <div class="row">
          <span class="badge blue">📂 ${esc(w.domain || "未分类领域")}</span>
          <span class="badge purple">💬 ${esc(w.conversation_label || "默认对话")}</span>
          ${w.target_venue ? `<span class="badge green">🎯 ${esc(w.target_venue)}</span>` : ""}
        </div>
        <div class="muted">
          ${stages.length} 个阶段 · ${agentTotal} 个启用模块
          ${lastRound ? ` · 最近第 ${lastRound.round} 轮：${esc(lastRound.current_tier)}` : ""}
        </div>
        <div class="row" style="justify-content:space-between; margin-top:2px;">
          <span class="muted" style="font-size:11px;">更新于 ${esc(w.updated_at || "刚刚")}</span>
          <span class="badge blue">打开流程图 →</span>
        </div>
      </div>`;
  };

  let listHtml = "";
  if (filtered.length === 0) {
    listHtml = `
      <div class="empty-box">
        <div style="font-size:15px;font-weight:700;color:var(--txt-1);">还没有保存的研究课题</div>
        <div class="muted">按领域或对话建立课题后，点开即可进入 ComfyUI / 积木式流程图工作台。</div>
        <button class="primary" id="btn-empty-create">+ 新建第一个研究课题</button>
      </div>`;
  } else if (groupBy === "flat") {
    listHtml = `<div class="grid-cards">${filtered.map(renderCard).join("")}</div>`;
  } else {
    const groups = new Map<string, WorkspaceCfg[]>();
    for (const w of filtered) {
      const gKey =
        groupBy === "domain"
          ? w.domain?.trim() || "未分类领域"
          : w.conversation_label?.trim() || "未绑定对话";
      if (!groups.has(gKey)) groups.set(gKey, []);
      groups.get(gKey)!.push(w);
    }
    listHtml = Array.from(groups.entries())
      .map(
        ([gName, items]) => `
        <div class="group-title">
          <span>${groupBy === "domain" ? "📂 领域：" : "💬 对话："}${esc(gName)}</span>
          <span class="badge">${items.length}</span>
        </div>
        <div class="grid-cards">${items.map(renderCard).join("")}</div>`
      )
      .join("");
  }

  mainRoot.innerHTML = `
    <div class="toolbar">
      <button class="sm ${groupBy === "domain" ? "primary" : ""}" data-group="domain">按领域</button>
      <button class="sm ${groupBy === "conversation" ? "primary" : ""}" data-group="conversation">按对话</button>
      <button class="sm ${groupBy === "flat" ? "primary" : ""}" data-group="flat">全部</button>
      <input type="text" id="home-search" value="${esc(searchQuery)}" placeholder="搜索课题 / 领域 / 对话..." style="min-width:170px; flex:1;" />
      <button class="sm" id="btn-open-global-agents">🤖 全局智能体</button>
      <button class="sm" id="btn-open-global-lore">📚 全局世界书</button>
      <button class="primary sm" id="btn-toggle-create">+ 新建研究课题</button>
    </div>
    <div class="scroll-page">
      ${createBoxHtml}
      ${listHtml}
    </div>
  `;

  wireHomeEvents();
}

function wireHomeEvents() {
  mainRoot.querySelectorAll("[data-group]").forEach((el) => {
    el.addEventListener("click", () => {
      groupBy = el.getAttribute("data-group") as any;
      render();
    });
  });

  document.getElementById("home-search")?.addEventListener("input", (e) => {
    searchQuery = (e.target as HTMLInputElement).value;
    renderHomeView();
    const inp = document.getElementById("home-search") as HTMLInputElement | null;
    if (inp) {
      inp.focus();
      inp.setSelectionRange(inp.value.length, inp.value.length);
    }
  });

  document.getElementById("btn-open-global-agents")?.addEventListener("click", () => {
    viewMode = "global_agents";
    agentLibScope = "global";
    render();
  });

  document.getElementById("btn-open-global-lore")?.addEventListener("click", () => {
    viewMode = "global_lore";
    loreCategory = "global";
    selectedLoreFile = state!.lorebooks.find((b) => b.category === "global")?.file || "";
    render();
  });

  document.getElementById("btn-toggle-create")?.addEventListener("click", () => {
    showCreateForm = !showCreateForm;
    render();
  });
  document.getElementById("btn-empty-create")?.addEventListener("click", () => {
    showCreateForm = true;
    render();
  });
  document.getElementById("btn-cancel-create")?.addEventListener("click", () => {
    showCreateForm = false;
    render();
  });

  document.getElementById("btn-submit-create")?.addEventListener("click", async () => {
    const title = (document.getElementById("new-ws-title") as HTMLInputElement)?.value.trim();
    if (!title) {
      setStatus("请填写课题名称", "err");
      return;
    }
    const domain = (document.getElementById("new-ws-domain") as HTMLInputElement)?.value.trim() || "";
    const conv = (document.getElementById("new-ws-conv") as HTMLInputElement)?.value.trim() || "";
    const targetDir = (document.getElementById("new-ws-dir") as HTMLInputElement)?.value.trim() || "";
    const targetVenue = (document.getElementById("new-ws-venue") as HTMLInputElement)?.value.trim() || "";
    const authorGoal = (document.getElementById("new-ws-goal") as HTMLInputElement)?.value.trim() || "";
    const tplId = (document.getElementById("new-ws-template") as HTMLSelectElement)?.value || "";

    const tpl = state!.pipelines.find((p) => p.id === tplId);
    const pipeline: PipelineCfg = tpl
      ? deepClone(tpl)
      : {
          id: "custom",
          name: `${title} 流程`,
          description: "",
          default_focus: "",
          stages: [
            {
              id: "stage_1",
              name: "阶段 1：首轮处理",
              mode: "parallel",
              max_iterations: 1,
              exit_on: ["PASS"],
              enabled: true,
              agents: [{ ...state!.agent_presets[0], enabled: true }],
            },
          ],
        };

    const wsId = `${slug(title)}_${Date.now().toString().slice(-4)}`;
    const ws: WorkspaceCfg = {
      id: wsId,
      title,
      domain,
      conversation_label: conv,
      target_dir: targetDir,
      target_venue: targetVenue,
      author_goal: authorGoal,
      project_key: slug(targetDir ? targetDir.split("/").filter(Boolean).pop() || title : title),
      pipeline,
    };

    setStatus("创建中...");
    try {
      const res = await callTool("studio_save_workspace", { workspace: ws });
      showCreateForm = false;
      await refreshState();
      openWorkspace(res.saved_id || wsId);
      setStatus("已创建 ✓", "ok");
    } catch (err: any) {
      setStatus(err?.message || "创建失败", "err");
    }
  });

  mainRoot.querySelectorAll("[data-open-ws]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      if ((ev.target as HTMLElement).closest("[data-del-ws]")) return;
      openWorkspace(el.getAttribute("data-open-ws")!);
    });
  });

  mainRoot.querySelectorAll("[data-del-ws]").forEach((el) => {
    el.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      const id = el.getAttribute("data-del-ws")!;
      setStatus("删除中...");
      try {
        await callTool("studio_delete_workspace", { id });
        await refreshState();
        setStatus("已删除", "ok");
      } catch (err: any) {
        setStatus(err?.message || "删除失败", "err");
      }
    });
  });
}

/* ==================== LEVEL 2A: COMFYUI / SCRATCH FLOWCHART STUDIO ==================== */

function renderFlowStudio(ws: WorkspaceCfg) {
  const s = state!;
  const p = ws.pipeline;

  // Validate selection bounds
  if (selection.kind === "stage" && !p.stages[selection.sIdx]) selection = { kind: "workspace" };
  if (selection.kind === "agent" && !p.stages[selection.sIdx]?.agents[selection.aIdx]) {
    selection = { kind: "workspace" };
  }

  const templateOpts = s.pipelines
    .filter((x) => !x.id.startsWith("ws_"))
    .map((x) => `<option value="${esc(x.id)}">${esc(x.name)}</option>`)
    .join("");

  const stageBoxesHtml = p.stages
    .map((st, sIdx) => {
      const isStageSel = selection.kind === "stage" && selection.sIdx === sIdx;
      const { isParallel, isLoop } = getStageFlags(st);
      const boxModeCls = isParallel && isLoop ? "mode-both" : isParallel ? "mode-parallel" : isLoop ? "mode-loop" : "mode-serial";

      const nodesHtml = st.agents
        .map((ag, aIdx) => {
          const isNodeSel = selection.kind === "agent" && selection.sIdx === sIdx && selection.aIdx === aIdx;
          const theme = getRoleTheme(ag.role, ag.id);
          const preview = ag.prompt?.trim()
            ? ag.prompt.trim()
            : ag.prompt_file
            ? `已挂载提示词文件`
            : "点击编辑此模块指令";
          return `
            <div class="node-block ${isNodeSel ? "selected" : ""} ${ag.enabled ? "" : "disabled"}"
                 style="--node-color:${theme.color}"
                 data-select-agent="${sIdx}:${aIdx}"
                 id="node-${sIdx}-${aIdx}">
              <span class="port in"></span>
              <span class="port out"></span>
              <div class="node-head">
                <span>${theme.icon} ${esc(ag.role)}</span>
                <span style="font-size:10px;opacity:0.9;">${esc(MODEL_LABELS[ag.model] || ag.model)}</span>
              </div>
              <div class="node-body">
                <div class="row" style="gap:4px;">
                  <span class="badge">${esc(VIS_LABELS[ag.visibility] || ag.visibility)}</span>
                  ${ag.scope === "workspace" ? `<span class="badge purple">专用</span>` : ""}
                  ${ag.enabled ? "" : `<span class="badge danger">已停用</span>`}
                </div>
                <div class="node-preview">${esc(preview)}</div>
              </div>
            </div>`;
        })
        .join("");

      const nodesCls = isParallel ? "stage-nodes" : "stage-nodes horizontal";
      return `
        <div class="stage-box ${boxModeCls} ${isStageSel ? "selected" : ""} ${st.enabled ? "" : "disabled"}"
             id="stage-box-${sIdx}" data-stage-idx="${sIdx}">
          <div class="stage-head" data-select-stage="${sIdx}">
            <span class="stage-title">${esc(st.name)}</span>
            <div class="row" style="gap:4px;">
              <button class="toggle-pill ${isParallel ? "on-parallel" : ""}" data-quick-parallel="${sIdx}" title="开关：本阶段内模块是否并行执行">⚡ 并行</button>
              <button class="toggle-pill ${isLoop ? "on-loop" : ""}" data-quick-loop="${sIdx}" title="开关：本阶段是否循环迭代">↻ 循环${isLoop ? `×${st.max_iterations || 3}` : ""}</button>
            </div>
          </div>
          <div class="${nodesCls}">
            ${nodesHtml || `<div class="muted" style="padding:10px 6px;">空阶段</div>`}
          </div>
          <button class="add-unit-btn" data-add-unit="${sIdx}">
            ${isParallel ? "＋ 添加并行单元" : "＋ 添加模块"}
          </button>
        </div>`;
    })
    .join("");

  mainRoot.innerHTML = `
    <div class="toolbar">
      <select id="apply-tpl-select" style="max-width:200px;">${templateOpts}</select>
      <button class="sm" id="btn-apply-tpl">套用模板</button>
      <button class="sm" id="btn-select-ws-meta">⚙ 课题参数</button>
      <button class="primary sm" id="btn-save-ws">💾 保存课题</button>
      <span class="spacer"></span>
      ${
        canSendMessage
          ? `<button class="primary sm" id="btn-run-chat">▶ 发给当前对话运行</button>`
          : `<span class="badge warn">在右侧副面板打开可一键运行</span>`
      }
    </div>
    <div class="studio-split">
      <div class="canvas-wrap" id="flow-canvas">
        <div class="flow-board" id="flow-board">
          <svg class="flow-svg" id="flow-svg"></svg>
          ${stageBoxesHtml}
          <div class="add-stage-node" id="btn-add-stage">
            <span style="font-size:20px;">＋</span>
            <span>添加阶段</span>
          </div>
        </div>
      </div>
      <div class="inspector" id="inspector-pane">
        ${renderInspectorHtml(ws)}
      </div>
    </div>
  `;

  wireFlowStudioEvents(ws);
  requestAnimationFrame(() => drawFlowWires(ws));
}

function drawFlowWires(ws: WorkspaceCfg) {
  const board = document.getElementById("flow-board");
  const svg = document.getElementById("flow-svg");
  if (!board || !svg) return;

  const bRect = board.getBoundingClientRect();
  svg.setAttribute("width", String(board.scrollWidth));
  svg.setAttribute("height", String(board.scrollHeight));

  const paths: string[] = [
    `<defs>
      <marker id="arr-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#38bdf8" />
      </marker>
      <marker id="arr-purple" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#a78bfa" />
      </marker>
    </defs>`,
  ];

  const getPort = (el: HTMLElement, side: "in" | "out") => {
    const r = el.getBoundingClientRect();
    return {
      x: (side === "in" ? r.left : r.right) - bRect.left,
      y: r.top + r.height / 2 - bRect.top,
    };
  };

  const bezier = (x1: number, y1: number, x2: number, y2: number, color: string, marker: string, dash = "") => {
    const dx = Math.max(36, Math.abs(x2 - x1) * 0.45);
    return `<path d="M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}"
      fill="none" stroke="${color}" stroke-width="2.2" stroke-linecap="round"
      ${dash ? `stroke-dasharray="${dash}"` : ""} marker-end="url(#${marker})" opacity="0.88" />`;
  };

  const stages = ws.pipeline.stages;

  // 1. Internal wires within non-parallel stages + loop feedback arc
  stages.forEach((st, sIdx) => {
    const { isParallel, isLoop } = getStageFlags(st);
    if (st.agents.length && !isParallel) {
      for (let a = 0; a < st.agents.length - 1; a++) {
        const n1 = document.getElementById(`node-${sIdx}-${a}`);
        const n2 = document.getElementById(`node-${sIdx}-${a + 1}`);
        if (n1 && n2) {
          const p1 = getPort(n1, "out");
          const p2 = getPort(n2, "in");
          paths.push(bezier(p1.x, p1.y, p2.x, p2.y, isLoop ? "#a78bfa" : "#38bdf8", isLoop ? "arr-purple" : "arr-blue"));
        }
      }
    }
    if (isLoop) {
      const box = document.getElementById(`stage-box-${sIdx}`);
      if (box) {
        const r = box.getBoundingClientRect();
        const xRight = r.right - bRect.left - 24;
        const xLeft = r.left - bRect.left + 24;
        const yBot = r.bottom - bRect.top + 4;
        const yArc = yBot + 26;
        paths.push(
          `<path d="M ${xRight} ${yBot} C ${xRight} ${yArc}, ${xLeft} ${yArc}, ${xLeft} ${yBot}"
            fill="none" stroke="#a78bfa" stroke-width="2.2" stroke-dasharray="5 4" marker-end="url(#arr-purple)" />`
        );
        paths.push(
          `<text x="${(xLeft + xRight) / 2}" y="${yArc + 11}" text-anchor="middle" fill="#a78bfa" font-size="11" font-weight="600">↻ ${isParallel ? "并行" : "串行"}循环（最多 ${st.max_iterations || 3} 轮）</text>`
        );
      }
    }
  });

  // 2. Stage-to-Stage wires
  for (let s = 0; s < stages.length - 1; s++) {
    const cur = stages[s];
    const nxt = stages[s + 1];
    const curPar = getStageFlags(cur).isParallel;
    const nxtPar = getStageFlags(nxt).isParallel;
    const outNodes: HTMLElement[] = curPar
      ? (cur.agents.map((_, i) => document.getElementById(`node-${s}-${i}`)).filter(Boolean) as HTMLElement[])
      : ([document.getElementById(`node-${s}-${cur.agents.length - 1}`)].filter(Boolean) as HTMLElement[]);
    const inNodes: HTMLElement[] = nxtPar
      ? (nxt.agents.map((_, i) => document.getElementById(`node-${s + 1}-${i}`)).filter(Boolean) as HTMLElement[])
      : ([document.getElementById(`node-${s + 1}-0`)].filter(Boolean) as HTMLElement[]);

    if (outNodes.length && inNodes.length) {
      for (const o of outNodes) {
        for (const i of inNodes) {
          const p1 = getPort(o, "out");
          const p2 = getPort(i, "in");
          paths.push(bezier(p1.x, p1.y, p2.x, p2.y, "#38bdf8", "arr-blue"));
        }
      }
    } else {
      const b1 = document.getElementById(`stage-box-${s}`);
      const b2 = document.getElementById(`stage-box-${s + 1}`);
      if (b1 && b2) {
        const p1 = getPort(b1, "out");
        const p2 = getPort(b2, "in");
        paths.push(bezier(p1.x, p1.y, p2.x, p2.y, "#38bdf8", "arr-blue"));
      }
    }
  }

  svg.innerHTML = paths.join("");
}

function renderInspectorHtml(ws: WorkspaceCfg): string {
  const s = state!;
  const p = ws.pipeline;

  if (selection.kind === "agent") {
    const { sIdx, aIdx } = selection;
    const ag = p.stages[sIdx].agents[aIdx];
    const theme = getRoleTheme(ag.role, ag.id);
    return `
      <div class="inspector-title">
        <span>${theme.icon} 模块属性编辑</span>
        <button class="sm danger" id="insp-del-agent">删除模块</button>
      </div>
      <div class="row">
        <label class="row" style="cursor:pointer;">
          <input type="checkbox" id="insp-ag-enabled" ${ag.enabled ? "checked" : ""} />
          <span>启用该模块</span>
        </label>
        <span class="spacer"></span>
        <button class="sm" id="insp-ag-prev" ${aIdx === 0 ? "disabled" : ""}>← 前移</button>
        <button class="sm" id="insp-ag-next" ${aIdx === p.stages[sIdx].agents.length - 1 ? "disabled" : ""}>后移 →</button>
      </div>
      <div class="field"><label>模块 / 角色名称</label><input type="text" id="insp-ag-role" value="${esc(ag.role)}" /></div>
      <div class="row">
        <div class="field"><label>模型档位</label>
          <select id="insp-ag-model">
            ${["flash", "inherit", "pro", "flash_lite"]
              .map((m) => `<option value="${m}" ${ag.model === m ? "selected" : ""}>${MODEL_LABELS[m]} (${m})</option>`)
              .join("")}
          </select>
        </div>
        <div class="field"><label>世界书可见范围</label>
          <select id="insp-ag-vis">
            ${["all_reviewers", "scout_and_chair", "chair_only"]
              .map((v) => `<option value="${v}" ${ag.visibility === v ? "selected" : ""}>${VIS_LABELS[v]}</option>`)
              .join("")}
          </select>
        </div>
      </div>
      <div class="field"><label>节点标识 ID</label><input type="text" id="insp-ag-id" value="${esc(ag.id)}" /></div>
      <div class="field"><label>外部提示词文件（可选）</label>
        <input type="text" id="insp-ag-pfile" value="${esc(ag.prompt_file)}" placeholder="/绝对路径/prompt.md" />
      </div>
      <div class="field"><label>自定义提示词 / 附加指令</label>
        <textarea id="insp-ag-prompt" rows="6" placeholder="输入该模块的专属规则、评判标准或输出要求...">${esc(ag.prompt)}</textarea>
      </div>
      <div class="row">
        <button class="sm" id="insp-save-as-ws-agent" title="将当前模块保存为本课题/对话专用智能体模板">🎯 存为本课题专用智能体</button>
      </div>
    `;
  }

  if (selection.kind === "stage") {
    const { sIdx } = selection;
    const st = p.stages[sIdx];
    const { isParallel, isLoop } = getStageFlags(st);
    const customAgents = ws.custom_agents || [];
    const customPaletteHtml = customAgents.length
      ? customAgents
          .map((pr, idx) => {
            const th = getRoleTheme(pr.role, pr.id);
            return `<button class="palette-chip" data-add-custom="${idx}">
              <span class="chip-dot" style="background:${th.color}"></span>
              <span>${esc(pr.role)}</span>
            </button>`;
          })
          .join("")
      : `<div class="muted" style="grid-column:1/-1;font-size:11px;">暂无本课题专用智能体，点下方按钮新建。</div>`;

    const globalPaletteHtml = s.agent_presets
      .map((pr, idx) => {
        const th = getRoleTheme(pr.role, pr.id);
        return `<button class="palette-chip" data-add-preset="${idx}">
          <span class="chip-dot" style="background:${th.color}"></span>
          <span>${esc(pr.role)}</span>
        </button>`;
      })
      .join("");
    return `
      <div class="inspector-title">
        <span>📦 阶段容器配置</span>
        <button class="sm danger" id="insp-del-stage">删除阶段</button>
      </div>
      <div class="row">
        <label class="row" style="cursor:pointer;">
          <input type="checkbox" id="insp-st-enabled" ${st.enabled ? "checked" : ""} />
          <span>启用阶段</span>
        </label>
        <span class="spacer"></span>
        <button class="sm" id="insp-st-prev" ${sIdx === 0 ? "disabled" : ""}>← 左移</button>
        <button class="sm" id="insp-st-next" ${sIdx === p.stages.length - 1 ? "disabled" : ""}>右移 →</button>
      </div>
      <div class="field"><label>阶段名称</label><input type="text" id="insp-st-name" value="${esc(st.name)}" /></div>
      <div class="field"><label>执行方式（并行与循环独立开关）</label>
        <div class="row">
          <button class="sm ${isParallel ? "primary" : ""}" id="insp-toggle-parallel" style="flex:1;justify-content:center;">
            ⚡ 并行：${isParallel ? "已开启" : "已关闭（串行）"}
          </button>
          <button class="sm ${isLoop ? "primary" : ""}" id="insp-toggle-loop" style="flex:1;justify-content:center;">
            ↻ 循环：${isLoop ? "已开启" : "已关闭（单轮）"}
          </button>
        </div>
      </div>
      ${
        isLoop
          ? `<div class="row">
              <div class="field"><label>最大循环轮数</label><input type="number" min="1" max="10" id="insp-st-iters" value="${st.max_iterations || 3}" /></div>
              <div class="field"><label>跳出状态</label><input type="text" id="insp-st-exit" value="${esc((st.exit_on || []).join(", "))}" /></div>
            </div>`
          : ""
      }
      <div class="field" style="margin-top:6px;">
        <div class="row" style="justify-content:space-between;">
          <label>🎯 本课题专用智能体（点击加入）</label>
          <button class="sm ghost" id="insp-goto-new-custom">+ 新建专用</button>
        </div>
        <div class="palette-grid">${customPaletteHtml}</div>
      </div>
      <div class="field" style="margin-top:4px;">
        <div class="row" style="justify-content:space-between;">
          <label>🌐 全局默认智能体（点击加入）</label>
          <button class="sm ghost" id="insp-goto-global-lib">编辑默认</button>
        </div>
        <div class="palette-grid">${globalPaletteHtml}</div>
      </div>
    `;
  }

  // Workspace metadata inspector
  return `
    <div class="inspector-title">
      <span>⚙ 课题信息与运行参数</span>
    </div>
    <div class="muted">点击画布中的任意<strong>彩色模块</strong>或<strong>阶段标题</strong>即可编辑对应属性。</div>
    <div class="field"><label>课题名称</label><input type="text" id="ws-title" value="${esc(ws.title)}" /></div>
    <div class="row">
      <div class="field"><label>所属领域</label><input type="text" id="ws-domain" value="${esc(ws.domain)}" /></div>
      <div class="field"><label>关联对话</label><input type="text" id="ws-conv" value="${esc(ws.conversation_label)}" /></div>
    </div>
    <div class="field"><label>目标项目目录</label><input type="text" id="ws-dir" value="${esc(ws.target_dir)}" placeholder="/项目绝对路径" /></div>
    <div class="field"><label>目标刊物/会议</label><input type="text" id="ws-venue" value="${esc(ws.target_venue)}" /></div>
    <div class="field"><label>默认任务焦点</label><textarea id="ws-focus" rows="3">${esc(p.default_focus)}</textarea></div>
    <div class="field"><label>作者目标与约束（仅终审主席可见）</label><textarea id="ws-goal" rows="3">${esc(ws.author_goal)}</textarea></div>
  `;
}

function wireFlowStudioEvents(ws: WorkspaceCfg) {
  const p = ws.pipeline;

  // Canvas click -> workspace metadata
  document.getElementById("flow-canvas")?.addEventListener("click", (ev) => {
    const t = ev.target as HTMLElement;
    if (t.closest("[data-select-agent]") || t.closest("[data-select-stage]") || t.closest("#btn-add-stage")) return;
    selection = { kind: "workspace" };
    renderFlowStudio(ws);
  });

  document.getElementById("btn-select-ws-meta")?.addEventListener("click", () => {
    selection = { kind: "workspace" };
    renderFlowStudio(ws);
  });

  mainRoot.querySelectorAll("[data-select-stage]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      if ((ev.target as HTMLElement).closest("[data-quick-parallel],[data-quick-loop]")) return;
      ev.stopPropagation();
      selection = { kind: "stage", sIdx: Number(el.getAttribute("data-select-stage")) };
      renderFlowStudio(ws);
    });
  });

  mainRoot.querySelectorAll("[data-quick-parallel]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const sIdx = Number(el.getAttribute("data-quick-parallel"));
      const st = p.stages[sIdx];
      const { isParallel, isLoop } = getStageFlags(st);
      syncStageMode(st, !isParallel, isLoop);
      selection = { kind: "stage", sIdx };
      renderFlowStudio(ws);
    });
  });

  mainRoot.querySelectorAll("[data-quick-loop]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const sIdx = Number(el.getAttribute("data-quick-loop"));
      const st = p.stages[sIdx];
      const { isParallel, isLoop } = getStageFlags(st);
      syncStageMode(st, isParallel, !isLoop);
      selection = { kind: "stage", sIdx };
      renderFlowStudio(ws);
    });
  });

  mainRoot.querySelectorAll("[data-add-unit]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const sIdx = Number(el.getAttribute("data-add-unit"));
      selection = { kind: "stage", sIdx };
      renderFlowStudio(ws);
      setStatus("请在右侧点击智能体积木加入本阶段");
    });
  });

  mainRoot.querySelectorAll("[data-select-agent]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const [s, a] = (el.getAttribute("data-select-agent") || "0:0").split(":").map(Number);
      selection = { kind: "agent", sIdx: s, aIdx: a };
      renderFlowStudio(ws);
    });
  });

  document.getElementById("btn-add-stage")?.addEventListener("click", () => {
    const n = p.stages.length + 1;
    p.stages.push({
      id: `stage_${n}`,
      name: `阶段 ${n}`,
      mode: "serial",
      max_iterations: 1,
      exit_on: ["PASS", "CONVERGED", "STOP"],
      enabled: true,
      agents: [{ ...state!.agent_presets[state!.agent_presets.length - 1], id: `node_${n}_1`, enabled: true }],
    });
    selection = { kind: "stage", sIdx: p.stages.length - 1 };
    renderFlowStudio(ws);
  });

  document.getElementById("btn-apply-tpl")?.addEventListener("click", () => {
    const sel = document.getElementById("apply-tpl-select") as HTMLSelectElement;
    const tpl = state!.pipelines.find((x) => x.id === sel?.value);
    if (!tpl) return;
    ws.pipeline = deepClone(tpl);
    selection = { kind: "workspace" };
    renderFlowStudio(ws);
    setStatus("已套用模板（记得保存）");
  });

  document.getElementById("btn-save-ws")?.addEventListener("click", async () => {
    setStatus("保存中...");
    try {
      const res = await callTool("studio_save_workspace", { workspace: ws });
      ws.pipeline_file = res.pipeline_file || ws.pipeline_file;
      await refreshState();
      setStatus("已保存 ✓", "ok");
    } catch (err: any) {
      setStatus(err?.message || "保存失败", "err");
    }
  });

  document.getElementById("btn-run-chat")?.addEventListener("click", async () => {
    setStatus("保存并发送中...");
    try {
      const saved = await callTool("studio_save_workspace", { workspace: ws });
      const filePath = saved.pipeline_file || ws.pipeline_file;
      const lines = [
        `请使用 \`loop-studio\` skill 的 \`dynamic_workflow.py\` 运行课题「${ws.title}」的流程蓝图：`,
        `- pipeline_file: \`${filePath}\``,
      ];
      if (ws.target_dir.trim()) lines.push(`- target_dir: \`${ws.target_dir.trim()}\``);
      if (ws.domain.trim()) lines.push(`- domain: \`${slug(ws.domain)}\``);
      if (ws.target_venue.trim()) lines.push(`- target_venue: \`${ws.target_venue.trim()}\``);
      if (ws.author_goal.trim()) lines.push(`- author_goal: ${ws.author_goal.trim()}`);
      await app.sendMessage({
        role: "user",
        content: [{ type: "text", text: lines.join("\n") }],
      });
      setStatus("已发至对话 ✓", "ok");
    } catch (err: any) {
      setStatus(err?.message || "发送失败", "err");
    }
  });

  // Inspector bindings
  if (selection.kind === "workspace") {
    document.getElementById("ws-title")?.addEventListener("input", (e) => { ws.title = (e.target as HTMLInputElement).value; });
    document.getElementById("ws-domain")?.addEventListener("input", (e) => { ws.domain = (e.target as HTMLInputElement).value; });
    document.getElementById("ws-conv")?.addEventListener("input", (e) => { ws.conversation_label = (e.target as HTMLInputElement).value; });
    document.getElementById("ws-dir")?.addEventListener("input", (e) => { ws.target_dir = (e.target as HTMLInputElement).value; });
    document.getElementById("ws-venue")?.addEventListener("input", (e) => { ws.target_venue = (e.target as HTMLInputElement).value; });
    document.getElementById("ws-focus")?.addEventListener("input", (e) => { p.default_focus = (e.target as HTMLTextAreaElement).value; });
    document.getElementById("ws-goal")?.addEventListener("input", (e) => { ws.author_goal = (e.target as HTMLTextAreaElement).value; });
  } else if (selection.kind === "stage") {
    const { sIdx } = selection;
    const st = p.stages[sIdx];
    document.getElementById("insp-st-enabled")?.addEventListener("change", (e) => { st.enabled = (e.target as HTMLInputElement).checked; renderFlowStudio(ws); });
    document.getElementById("insp-st-name")?.addEventListener("input", (e) => { st.name = (e.target as HTMLInputElement).value; const t = document.querySelector(`#stage-box-${sIdx} .stage-title`); if (t) t.textContent = st.name; });
    document.getElementById("insp-toggle-parallel")?.addEventListener("click", () => {
      const { isParallel, isLoop } = getStageFlags(st);
      syncStageMode(st, !isParallel, isLoop);
      renderFlowStudio(ws);
    });
    document.getElementById("insp-toggle-loop")?.addEventListener("click", () => {
      const { isParallel, isLoop } = getStageFlags(st);
      syncStageMode(st, isParallel, !isLoop);
      renderFlowStudio(ws);
    });
    document.getElementById("insp-st-iters")?.addEventListener("input", (e) => { st.max_iterations = Math.max(1, Number((e.target as HTMLInputElement).value) || 1); drawFlowWires(ws); });
    document.getElementById("insp-st-exit")?.addEventListener("input", (e) => { st.exit_on = (e.target as HTMLInputElement).value.split(",").map((x) => x.trim().toUpperCase()).filter(Boolean); });
    document.getElementById("insp-st-prev")?.addEventListener("click", () => {
      if (sIdx > 0) { [p.stages[sIdx - 1], p.stages[sIdx]] = [p.stages[sIdx], p.stages[sIdx - 1]]; selection = { kind: "stage", sIdx: sIdx - 1 }; renderFlowStudio(ws); }
    });
    document.getElementById("insp-st-next")?.addEventListener("click", () => {
      if (sIdx < p.stages.length - 1) { [p.stages[sIdx + 1], p.stages[sIdx]] = [p.stages[sIdx], p.stages[sIdx + 1]]; selection = { kind: "stage", sIdx: sIdx + 1 }; renderFlowStudio(ws); }
    });
    document.getElementById("insp-del-stage")?.addEventListener("click", () => {
      p.stages.splice(sIdx, 1);
      selection = { kind: "workspace" };
      renderFlowStudio(ws);
    });
    document.getElementById("insp-goto-new-custom")?.addEventListener("click", () => {
      activeDetailTab = "agents";
      agentLibScope = "workspace";
      render();
    });
    document.getElementById("insp-goto-global-lib")?.addEventListener("click", () => {
      activeDetailTab = "agents";
      agentLibScope = "global";
      render();
    });
    mainRoot.querySelectorAll("[data-add-custom]").forEach((el) => {
      el.addEventListener("click", () => {
        const preset = (ws.custom_agents || [])[Number(el.getAttribute("data-add-custom"))];
        if (!preset) return;
        st.agents.push({ ...deepClone(preset), id: `${preset.id}_${st.agents.length + 1}`, scope: "workspace", enabled: true });
        selection = { kind: "agent", sIdx, aIdx: st.agents.length - 1 };
        renderFlowStudio(ws);
      });
    });
    mainRoot.querySelectorAll("[data-add-preset]").forEach((el) => {
      el.addEventListener("click", () => {
        const preset = state!.agent_presets[Number(el.getAttribute("data-add-preset"))];
        if (!preset) return;
        st.agents.push({ ...deepClone(preset), id: `${preset.id}_${st.agents.length + 1}`, scope: "global", enabled: true });
        selection = { kind: "agent", sIdx, aIdx: st.agents.length - 1 };
        renderFlowStudio(ws);
      });
    });
  } else if (selection.kind === "agent") {
    const { sIdx, aIdx } = selection;
    const st = p.stages[sIdx];
    const ag = st.agents[aIdx];
    document.getElementById("insp-ag-enabled")?.addEventListener("change", (e) => { ag.enabled = (e.target as HTMLInputElement).checked; renderFlowStudio(ws); });
    document.getElementById("insp-ag-role")?.addEventListener("input", (e) => { ag.role = (e.target as HTMLInputElement).value; renderFlowStudio(ws); });
    document.getElementById("insp-ag-model")?.addEventListener("change", (e) => { ag.model = (e.target as HTMLSelectElement).value; renderFlowStudio(ws); });
    document.getElementById("insp-ag-vis")?.addEventListener("change", (e) => { ag.visibility = (e.target as HTMLSelectElement).value as any; renderFlowStudio(ws); });
    document.getElementById("insp-ag-id")?.addEventListener("change", (e) => { ag.id = slug((e.target as HTMLInputElement).value); });
    document.getElementById("insp-ag-pfile")?.addEventListener("input", (e) => { ag.prompt_file = (e.target as HTMLInputElement).value; });
    document.getElementById("insp-ag-prompt")?.addEventListener("input", (e) => { ag.prompt = (e.target as HTMLTextAreaElement).value; const pr = document.querySelector(`#node-${sIdx}-${aIdx} .node-preview`); if (pr) pr.textContent = ag.prompt.trim() || "点击编辑此模块指令"; });
    document.getElementById("insp-ag-prev")?.addEventListener("click", () => {
      if (aIdx > 0) { [st.agents[aIdx - 1], st.agents[aIdx]] = [st.agents[aIdx], st.agents[aIdx - 1]]; selection = { kind: "agent", sIdx, aIdx: aIdx - 1 }; renderFlowStudio(ws); }
    });
    document.getElementById("insp-ag-next")?.addEventListener("click", () => {
      if (aIdx < st.agents.length - 1) { [st.agents[aIdx + 1], st.agents[aIdx]] = [st.agents[aIdx], st.agents[aIdx + 1]]; selection = { kind: "agent", sIdx, aIdx: aIdx + 1 }; renderFlowStudio(ws); }
    });
    document.getElementById("insp-del-agent")?.addEventListener("click", () => {
      st.agents.splice(aIdx, 1);
      selection = { kind: "stage", sIdx };
      renderFlowStudio(ws);
    });
    document.getElementById("insp-save-as-ws-agent")?.addEventListener("click", async () => {
      if (!ws.custom_agents) ws.custom_agents = [];
      const copy = { ...deepClone(ag), id: slug(ag.role || ag.id), scope: "workspace" as const, enabled: true };
      const idx = ws.custom_agents.findIndex((x) => x.id === copy.id);
      if (idx >= 0) ws.custom_agents[idx] = copy;
      else ws.custom_agents.push(copy);
      setStatus("正在保存为本课题专用智能体...");
      try {
        await callTool("studio_save_workspace", { workspace: ws });
        setStatus("已存入本课题专用智能体 ✓", "ok");
      } catch (err: any) {
        setStatus(err?.message || "保存失败", "err");
      }
    });
  }
}

/* ==================== LEVEL 2A-2: AGENT LIBRARY (GLOBAL + WORKSPACE) ==================== */

function renderAgentLibraryView(ws: WorkspaceCfg | null) {
  const s = state!;
  const isGlobal = !ws || agentLibScope === "global";
  if (ws && !ws.custom_agents) ws.custom_agents = [];
  const list: AgentCfg[] = isGlobal ? s.agent_presets : ws!.custom_agents!;

  const scopeTabs = ws
    ? `
      <button class="sm ${!isGlobal ? "primary" : ""}" id="lib-scope-ws">🎯 本课题专用（存于当前对话 · ${ws.custom_agents!.length}）</button>
      <button class="sm ${isGlobal ? "primary" : ""}" id="lib-scope-global">🌐 全局默认智能体（存于全局 · ${s.agent_presets.length}）</button>
    `
    : `<span class="badge blue">🌐 全局默认智能体（存储在全局配置，所有课题共享）</span>`;

  const cardsHtml = list.length
    ? list
        .map((ag, idx) => {
          const th = getRoleTheme(ag.role, ag.id);
          return `
            <div class="card" style="border-left: 4px solid ${th.color};">
              <div class="card-header">
                <div class="row">
                  <span style="font-size:15px;">${th.icon}</span>
                  <input type="text" data-lib="role" data-i="${idx}" value="${esc(ag.role)}" style="font-weight:700; min-width:190px;" />
                  <span class="badge ${isGlobal ? "blue" : "purple"}">${isGlobal ? "全局默认" : "本课题专用"}</span>
                </div>
                <button class="sm danger" data-lib-del="${idx}">删除</button>
              </div>
              <div class="row">
                <div class="field"><label>智能体 ID</label><input type="text" data-lib="id" data-i="${idx}" value="${esc(ag.id)}" /></div>
                <div class="field"><label>默认模型</label>
                  <select data-lib="model" data-i="${idx}">
                    ${["flash", "inherit", "pro", "flash_lite"]
                      .map((m) => `<option value="${m}" ${ag.model === m ? "selected" : ""}>${MODEL_LABELS[m]} (${m})</option>`)
                      .join("")}
                  </select>
                </div>
                <div class="field"><label>世界书可见范围</label>
                  <select data-lib="visibility" data-i="${idx}">
                    ${["all_reviewers", "scout_and_chair", "chair_only"]
                      .map((v) => `<option value="${v}" ${ag.visibility === v ? "selected" : ""}>${VIS_LABELS[v]}</option>`)
                      .join("")}
                  </select>
                </div>
              </div>
              <div class="field"><label>完整提示词（Prompt）</label>
                <textarea data-lib="prompt" data-i="${idx}" rows="5" placeholder="在此编写该智能体的完整角色设定、审查/推导规则与输出要求...">${esc(ag.prompt)}</textarea>
              </div>
            </div>`;
        })
        .join("")
    : `<div class="empty-box"><div><strong>${isGlobal ? "暂无全局智能体" : "当前课题还没有专用智能体"}</strong></div><div class="muted">${isGlobal ? "点击上方新增全局智能体，或恢复内置默认。" : "为本领域/本对话创建专用子智能体（例如特定领域的证明核查官、实验脚本专家），提示词仅保存在当前课题下。"}</div></div>`;

  mainRoot.innerHTML = `
    <div class="toolbar">
      ${scopeTabs}
      <span class="spacer"></span>
      <button class="sm" id="btn-lib-add">+ 新增${isGlobal ? "全局" : "专用"}智能体</button>
      ${isGlobal ? `<button class="sm" id="btn-lib-reset">恢复内置默认</button>` : ""}
      <button class="primary sm" id="btn-lib-save">💾 保存${isGlobal ? "全局智能体" : "本课题专用智能体"}</button>
    </div>
    <div class="scroll-page">${cardsHtml}</div>
  `;

  document.getElementById("lib-scope-ws")?.addEventListener("click", () => { agentLibScope = "workspace"; render(); });
  document.getElementById("lib-scope-global")?.addEventListener("click", () => { agentLibScope = "global"; render(); });

  document.getElementById("btn-lib-add")?.addEventListener("click", () => {
    const n = list.length + 1;
    list.push({
      id: isGlobal ? `global_agent_${n}` : `domain_agent_${n}`,
      role: isGlobal ? `自定义全局智能体 ${n}` : `${ws?.domain || "本领域"}专用智能体 ${n}`,
      model: "flash",
      visibility: "all_reviewers",
      prompt_file: "",
      prompt: "请在此编写该智能体的核心职责、工作流程与输出规范。",
      scope: isGlobal ? "global" : "workspace",
      enabled: true,
    });
    render();
  });

  document.getElementById("btn-lib-reset")?.addEventListener("click", async () => {
    setStatus("恢复默认中...");
    try {
      await callTool("studio_reset_global_agents", {});
      await refreshState();
      setStatus("已恢复内置默认 ✓", "ok");
    } catch (err: any) {
      setStatus(err?.message || "恢复失败", "err");
    }
  });

  document.getElementById("btn-lib-save")?.addEventListener("click", async () => {
    setStatus("保存中...");
    try {
      if (isGlobal) {
        await callTool("studio_save_global_agents", { agents: s.agent_presets });
      } else if (ws) {
        await callTool("studio_save_workspace", { workspace: ws });
      }
      await refreshState();
      setStatus("已保存 ✓", "ok");
    } catch (err: any) {
      setStatus(err?.message || "保存失败", "err");
    }
  });

  mainRoot.querySelectorAll("[data-lib-del]").forEach((el) => {
    el.addEventListener("click", () => {
      list.splice(Number(el.getAttribute("data-lib-del")), 1);
      render();
    });
  });

  mainRoot.querySelectorAll("[data-lib]").forEach((el) => {
    const field = el.getAttribute("data-lib");
    const ev = el.tagName === "SELECT" ? "change" : "input";
    el.addEventListener(ev, () => {
      const ag = list[Number(el.getAttribute("data-i"))];
      const val = (el as HTMLInputElement).value;
      if (field === "role") ag.role = val;
      else if (field === "id") ag.id = slug(val);
      else if (field === "model") ag.model = val;
      else if (field === "visibility") ag.visibility = val as any;
      else if (field === "prompt") ag.prompt = val;
    });
  });
}

/* ==================== LEVEL 2B: LOREBOOK VIEW ==================== */

function renderLorebooksView(ws: WorkspaceCfg | null) {
  const s = state!;
  const cats: Array<{ id: typeof loreCategory; label: string }> = [
    { id: "domains", label: "领域规范" },
    { id: "venues", label: "刊物画像" },
    { id: "global", label: "全局规则" },
  ];

  const catBar = cats
    .map((c) => `<button class="sm ${loreCategory === c.id ? "primary" : ""}" data-cat="${c.id}">${c.label}</button>`)
    .join("");

  const books = s.lorebooks.filter((b) => b.category === loreCategory);
  if (!books.some((b) => b.file === selectedLoreFile)) selectedLoreFile = books[0]?.file || "";
  const book = currentLorebook();

  const bookOpts = books
    .map((b) => `<option value="${esc(b.file)}" ${b.file === selectedLoreFile ? "selected" : ""}>${esc(b.key)}（${b.entries.length} 条）</option>`)
    .join("");

  let quickCreateHint = "";
  if (ws && loreCategory === "domains" && ws.domain.trim() && !books.some((b) => b.key === slug(ws.domain))) {
    quickCreateHint = `<button class="sm primary" id="btn-quick-ws-book">+ 为「${esc(ws.domain)}」建世界书</button>`;
  } else if (ws && loreCategory === "venues" && ws.target_venue.trim() && !books.some((b) => b.key === slug(ws.target_venue))) {
    quickCreateHint = `<button class="sm primary" id="btn-quick-ws-book">+ 为「${esc(ws.target_venue)}」建画像</button>`;
  }

  const entriesHtml = book
    ? book.entries
        .map(
          (e, idx) => `
        <div class="card ${e.enabled ? "" : "disabled"}">
          <div class="card-header">
            <div class="row">
              <input type="checkbox" data-le="enabled" data-i="${idx}" ${e.enabled ? "checked" : ""} />
              <button class="sm ${e.trigger === "constant" ? "primary" : ""}" data-lact="toggle-lamp" data-i="${idx}">
                ${e.trigger === "constant" ? "🔵 蓝灯常驻" : "🟢 绿灯触发"}
              </button>
              <input type="text" data-le="title" data-i="${idx}" value="${esc(e.title)}" style="font-weight:600; min-width:200px;" />
              <span class="badge ${e.status === "verified" ? "green" : e.status === "refuted" ? "danger" : "warn"}">${esc(STATUS_LABELS[e.status] || e.status)}</span>
            </div>
            <button class="sm danger" data-lact="del-entry" data-i="${idx}">删除</button>
          </div>
          <div class="row">
            <div class="field"><label>条目编号</label><input type="text" data-le="id" data-i="${idx}" value="${esc(e.id)}" /></div>
            <div class="field"><label>优先级</label><input type="number" data-le="priority" data-i="${idx}" value="${e.priority}" /></div>
            <div class="field"><label>可见范围</label>
              <select data-le="visibility" data-i="${idx}">
                ${["all_reviewers", "scout_and_chair", "chair_only"]
                  .map((v) => `<option value="${v}" ${e.visibility === v ? "selected" : ""}>${VIS_LABELS[v]}</option>`)
                  .join("")}
              </select>
            </div>
            <div class="field"><label>核验状态</label>
              <select data-le="status" data-i="${idx}">
                ${["verified", "partial", "draft_unverified", "refuted"]
                  .map((st) => `<option value="${st}" ${e.status === st ? "selected" : ""}>${STATUS_LABELS[st]}</option>`)
                  .join("")}
              </select>
            </div>
          </div>
          ${
            e.trigger === "keyword"
              ? `<div class="row">
                  <div class="field"><label>主触发词（逗号分隔，支持 re:正则）</label><input type="text" data-le="keys" data-i="${idx}" value="${esc((e.keys || []).join(", "))}" /></div>
                  <div class="field"><label>二级触发词</label><input type="text" data-le="secondary_keys" data-i="${idx}" value="${esc((e.secondary_keys || []).join(", "))}" /></div>
                  <div class="field" style="max-width:130px;"><label>匹配逻辑</label>
                    <select data-le="selective_logic" data-i="${idx}">
                      ${["AND_ANY", "NOT_ANY", "OR"]
                        .map((lg) => `<option value="${lg}" ${e.selective_logic === lg ? "selected" : ""}>${LOGIC_LABELS[lg]}</option>`)
                        .join("")}
                    </select>
                  </div>
                </div>`
              : ""
          }
          <div class="field"><label>条目内容</label><textarea data-le="content" data-i="${idx}">${esc(e.content)}</textarea></div>
          <div class="field"><label>支撑文献（分号分隔）</label><input type="text" data-le="citations" data-i="${idx}" value="${esc((e.citations || []).join("; "))}" /></div>
        </div>`
        )
        .join("")
    : `<div class="empty-box"><div class="muted">该分类下暂无世界书，请点击上方新建。</div></div>`;

  mainRoot.innerHTML = `
    <div class="toolbar">
      ${catBar}
      ${quickCreateHint}
      <span class="spacer"></span>
      <select id="lore-select" style="min-width:180px;">${bookOpts || `<option value="">(空)</option>`}</select>
      <button class="sm" id="btn-add-entry" ${!book ? "disabled" : ""}>+ 新增条目</button>
      <button class="primary sm" id="btn-save-book" ${!book ? "disabled" : ""}>💾 保存世界书</button>
      <input type="text" id="new-book-key" placeholder="新世界书名称" style="width:130px;" />
      <button class="sm" id="btn-create-book">+ 新建</button>
    </div>
    <div class="scroll-page">${entriesHtml}</div>
  `;

  wireLoreEvents(ws);
}

function wireLoreEvents(ws: WorkspaceCfg | null) {
  mainRoot.querySelectorAll("[data-cat]").forEach((el) => {
    el.addEventListener("click", () => {
      loreCategory = el.getAttribute("data-cat") as any;
      selectedLoreFile = "";
      render();
    });
  });

  document.getElementById("lore-select")?.addEventListener("change", (e) => {
    selectedLoreFile = (e.target as HTMLSelectElement).value;
    render();
  });

  const createBook = async (rawKey: string) => {
    if (!rawKey) return;
    setStatus("创建中...");
    try {
      const res = await callTool("studio_create_lorebook", { category: loreCategory, key: slug(rawKey) });
      selectedLoreFile = res.file || "";
      await refreshState();
      setStatus("已创建 ✓", "ok");
    } catch (err: any) {
      setStatus(err?.message || "创建失败", "err");
    }
  };

  document.getElementById("btn-create-book")?.addEventListener("click", () => {
    createBook((document.getElementById("new-book-key") as HTMLInputElement)?.value.trim() || "");
  });
  document.getElementById("btn-quick-ws-book")?.addEventListener("click", () => {
    if (ws) createBook(loreCategory === "domains" ? ws.domain : ws.target_venue);
  });

  const book = currentLorebook();
  if (!book) return;

  document.getElementById("btn-add-entry")?.addEventListener("click", () => {
    const n = book.entries.length + 1;
    const bookTag = book.category === "global" ? "global" : `${book.category.slice(0, -1)}:${book.key}`;
    book.entries.push({
      id: `${book.key}_entry_${n}`,
      title: `新条目 ${n}`,
      content: "",
      book: bookTag,
      trigger: "keyword",
      keys: [],
      secondary_keys: [],
      selective_logic: "AND_ANY",
      priority: 75,
      visibility: book.category === "venues" ? "scout_and_chair" : "all_reviewers",
      status: "draft_unverified",
      last_verified: "",
      citations: [],
      enabled: true,
    });
    render();
  });

  document.getElementById("btn-save-book")?.addEventListener("click", async () => {
    setStatus("保存中...");
    try {
      await callTool("studio_save_lorebook", { category: book.category, key: book.key, meta: book.meta, entries: book.entries });
      await refreshState();
      setStatus("已保存 ✓", "ok");
    } catch (err: any) {
      setStatus(err?.message || "保存失败", "err");
    }
  });

  mainRoot.querySelectorAll("[data-lact]").forEach((el) => {
    el.addEventListener("click", () => {
      const act = el.getAttribute("data-lact");
      const i = Number(el.getAttribute("data-i"));
      if (act === "toggle-lamp") { book.entries[i].trigger = book.entries[i].trigger === "constant" ? "keyword" : "constant"; render(); }
      else if (act === "del-entry") { book.entries.splice(i, 1); render(); }
    });
  });

  mainRoot.querySelectorAll("[data-le]").forEach((el) => {
    const field = el.getAttribute("data-le");
    const ev = el.tagName === "SELECT" || (el as HTMLInputElement).type === "checkbox" ? "change" : "input";
    el.addEventListener(ev, () => {
      const i = Number(el.getAttribute("data-i"));
      const entry = book.entries[i];
      if (field === "enabled") { entry.enabled = (el as HTMLInputElement).checked; render(); }
      else if (field === "title") entry.title = (el as HTMLInputElement).value;
      else if (field === "id") entry.id = slug((el as HTMLInputElement).value);
      else if (field === "priority") entry.priority = Number((el as HTMLInputElement).value) || 50;
      else if (field === "visibility") entry.visibility = (el as HTMLSelectElement).value as any;
      else if (field === "status") { entry.status = (el as HTMLSelectElement).value as any; render(); }
      else if (field === "keys") entry.keys = (el as HTMLInputElement).value.split(",").map((x) => x.trim()).filter(Boolean);
      else if (field === "secondary_keys") entry.secondary_keys = (el as HTMLInputElement).value.split(",").map((x) => x.trim()).filter(Boolean);
      else if (field === "selective_logic") entry.selective_logic = (el as HTMLSelectElement).value as any;
      else if (field === "content") entry.content = (el as HTMLTextAreaElement).value;
      else if (field === "citations") entry.citations = (el as HTMLInputElement).value.split(";").map((x) => x.trim()).filter(Boolean);
    });
  });
}

/* ==================== LEVEL 2C: HISTORY ==================== */

function renderWorkspaceHistory(ws: WorkspaceCfg) {
  const hist = findProjectHistory(ws);
  if (!hist || !hist.rounds.length) {
    mainRoot.innerHTML = `<div class="scroll-page"><div class="empty-box"><div><strong>当前课题暂无演进记录</strong></div><div class="muted">运行一轮审稿或探索工作流后，每轮的裁决档次、反包装风险与待验证 P0 会自动记录在这里。</div></div></div>`;
    return;
  }
  mainRoot.innerHTML = `
    <div class="scroll-page">
      <div class="card">
        <div class="card-header">
          <strong>项目演进账本：${esc(hist.project_key)}</strong>
          <span class="muted">共 ${hist.rounds.length} 轮 · 更新于 ${esc(hist.updated_at || "-")}</span>
        </div>
        ${hist.rounds
          .slice()
          .reverse()
          .map(
            (r) => `
          <div class="card" style="background:var(--bg-0);">
            <div class="row">
              <strong>第 ${r.round} 轮</strong>
              <span class="badge blue">${esc(r.overall_verdict)}</span>
              <span class="badge purple">${esc(r.current_tier)}</span>
              <span class="badge">${esc(r.go_stop_decision)}</span>
              <span class="muted">${esc(r.date)}</span>
            </div>
            ${r.priority_fixes?.length ? `<div class="muted">待验 P0：${esc(r.priority_fixes.join("；"))}</div>` : ""}
          </div>`
          )
          .join("")}
      </div>
    </div>`;
}

/* ==================== LIFECYCLE ==================== */

tabPipelinesBtn.addEventListener("click", () => { activeDetailTab = "pipelines"; render(); });
tabAgentsBtn.addEventListener("click", () => { activeDetailTab = "agents"; render(); });
tabLorebooksBtn.addEventListener("click", () => { activeDetailTab = "lorebooks"; render(); });
tabHistoryBtn.addEventListener("click", () => { activeDetailTab = "history"; render(); });
globalRefreshBtn.addEventListener("click", () => refreshState());
window.addEventListener("resize", () => {
  const ws = currentWorkspace();
  if (viewMode === "workspace" && activeDetailTab === "pipelines" && ws) drawFlowWires(ws);
});

window.addEventListener("error", (ev) => {
  setStatus("脚本错误", "err");
  mainRoot.innerHTML = `<div class="scroll-page"><div class="card"><strong style="color:var(--danger)">界面运行时错误</strong><pre style="white-space:pre-wrap;font-size:11px;">${esc(ev.message || ev.error)}</pre></div></div>`;
});
window.addEventListener("unhandledrejection", (ev) => {
  setStatus("异步错误", "err");
  mainRoot.innerHTML = `<div class="scroll-page"><div class="card"><strong style="color:var(--danger)">界面异步错误</strong><pre style="white-space:pre-wrap;font-size:11px;">${esc(ev.reason?.message || ev.reason)}</pre></div></div>`;
});

app.ontoolinput = () => setStatus("打开中...");
app.ontoolresult = (result: any) => {
  if (result?.structuredContent?.pipelines) {
    applyState(result.structuredContent as StudioState);
    setStatus("就绪", "ok");
  }
};
app.onhostcontextchanged = (ctx: any) => {
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function boot() {
  setStatus("正在握手...");
  const warnTimer = setTimeout(() => {
    if (!state) {
      setStatus("握手超时", "err");
      mainRoot.innerHTML = `<div class="scroll-page"><div class="card"><strong>宿主握手超时</strong><div class="muted">脚本已运行，但尚未收到宿主的 <code>ui/initialize</code> 响应。请按 Cmd+R 刷新或重新打开循环控制台。</div></div></div>`;
    }
  }, 8000);
  try {
    await app.connect();
    clearTimeout(warnTimer);
    setStatus("已连接，加载数据...");
    const ctx = app.getHostContext();
    if (ctx?.theme) applyDocumentTheme(ctx.theme);
    if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
    const caps = app.getHostCapabilities() as any;
    canSendMessage = Boolean(caps?.message);
    if (!state) await refreshState();
    else render();
  } catch (err: any) {
    clearTimeout(warnTimer);
    setStatus("连接失败", "err");
    mainRoot.innerHTML = `<div class="scroll-page"><div class="muted">连接宿主失败：${esc(err?.message || err)}</div></div>`;
  }
}

boot();
