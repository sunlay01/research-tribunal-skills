#!/usr/bin/env node
/**
 * Loop Studio MCP App Server (`server/index.mjs`).
 *
 * Exposes:
 * - UI Resource: `ui://loop-studio/app.html` (`text/html;profile=mcp-app`)
 * - Model/Entrypoint Tool: `open_console` (`aux_pane` + `global` entrypoints)
 * - App-only CRUD Tools (`visibility: ["app"]`):
 *     studio_get_state, studio_save_pipeline, studio_delete_pipeline,
 *     studio_create_lorebook, studio_save_lorebook
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { AGENT_PRESETS, DEFAULT_PIPELINES } from "./presets.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = path.resolve(__dirname, "..");
const APP_URI = "ui://loop-studio/app.html";
const APP_HTML_PATH = process.env.LOOP_STUDIO_APP_HTML || path.join(PLUGIN_ROOT, "dist", "app.html");
const DYNAMIC_WORKFLOW_PATH = path.join(PLUGIN_ROOT, "skills", "loop-studio", "scripts", "dynamic_workflow.py");

function parseArg(prefix, fallback) {
  for (let i = 2; i < process.argv.length; i++) {
    const a = process.argv[i];
    if (a.startsWith(prefix + "=")) return a.slice(prefix.length + 1);
    if (a === prefix && i + 1 < process.argv.length) return process.argv[i + 1];
  }
  return fallback;
}

const DATA_DIR = path.resolve(
  parseArg("--data-dir", path.join(os.homedir(), ".gemini", "config", "loop_studio_data"))
);
const PIPELINES_DIR = path.join(DATA_DIR, "pipelines");
const WORKSPACES_DIR = path.join(DATA_DIR, "workspaces");
const AGENTS_DIR = path.join(DATA_DIR, "agents");
const GLOBAL_AGENTS_FILE = path.join(AGENTS_DIR, "global.json");
const MEMORY_ROOT = path.resolve(
  parseArg("--memory-dir", path.join(os.homedir(), ".gemini", "config", "research_memory"))
);
const MEMORY_DATA_DIR = path.join(MEMORY_ROOT, "data");

function hydratePresetPrompt(preset) {
  let promptText = String(preset.prompt || "").trim();
  if (!promptText && preset.prompt_file && fs.existsSync(preset.prompt_file)) {
    try {
      promptText = fs.readFileSync(preset.prompt_file, "utf-8").trim();
    } catch {
      // ignore read failure
    }
  }
  return {
    ...preset,
    scope: "global",
    prompt: promptText,
  };
}

function ensureDirs() {
  fs.mkdirSync(PIPELINES_DIR, { recursive: true });
  fs.mkdirSync(WORKSPACES_DIR, { recursive: true });
  fs.mkdirSync(AGENTS_DIR, { recursive: true });
  for (const sub of ["global", "domains", "venues", "projects"]) {
    fs.mkdirSync(path.join(MEMORY_DATA_DIR, sub), { recursive: true });
  }
  // Seed editable Global Default Agents once
  if (!fs.existsSync(GLOBAL_AGENTS_FILE)) {
    const hydrated = AGENT_PRESETS.map(hydratePresetPrompt);
    fs.writeFileSync(GLOBAL_AGENTS_FILE, JSON.stringify(hydrated, null, 2) + "\n", "utf-8");
  }
  // Seed starter blueprint templates once if pipelines_dir is empty
  const existing = fs.readdirSync(PIPELINES_DIR).filter((f) => f.endsWith(".json"));
  if (existing.length === 0) {
    for (const bp of DEFAULT_PIPELINES) {
      fs.writeFileSync(
        path.join(PIPELINES_DIR, `${bp.id}.json`),
        JSON.stringify(bp, null, 2) + "\n",
        "utf-8"
      );
    }
  }
}

function loadGlobalAgents() {
  ensureDirs();
  const data = readJsonSafe(GLOBAL_AGENTS_FILE);
  if (Array.isArray(data) && data.length > 0) return data;
  return AGENT_PRESETS.map(hydratePresetPrompt);
}

function slug(raw) {
  return (
    String(raw || "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9\u4e00-\u9fff]+/g, "_")
      .replace(/^_+|_+$/g, "") || `item_${Date.now()}`
  );
}

function readJsonSafe(file) {
  try {
    return JSON.parse(fs.readFileSync(file, "utf-8"));
  } catch {
    return null;
  }
}

function loadPipelines() {
  ensureDirs();
  const files = fs.readdirSync(PIPELINES_DIR).filter((f) => f.endsWith(".json")).sort();
  const out = [];
  for (const f of files) {
    const full = path.join(PIPELINES_DIR, f);
    const data = readJsonSafe(full);
    if (data && typeof data === "object") {
      out.push({ ...data, id: data.id || path.basename(f, ".json"), _file: full });
    }
  }
  return out;
}

function loadLorebooks() {
  ensureDirs();
  const books = [];
  for (const cat of ["global", "domains", "venues"]) {
    const dir = path.join(MEMORY_DATA_DIR, cat);
    if (!fs.existsSync(dir)) continue;
    const files = fs.readdirSync(dir).filter((f) => f.endsWith(".json") && !f.startsWith("_")).sort();
    for (const f of files) {
      const full = path.join(dir, f);
      const data = readJsonSafe(full);
      if (data && typeof data === "object") {
        books.push({
          category: cat,
          key: path.basename(f, ".json"),
          file: full,
          meta: data.meta || {},
          entries: Array.isArray(data.entries) ? data.entries : [],
        });
      }
    }
  }
  return books;
}

function loadProjects() {
  ensureDirs();
  const dir = path.join(MEMORY_DATA_DIR, "projects");
  if (!fs.existsSync(dir)) return [];
  const files = fs.readdirSync(dir).filter((f) => f.endsWith(".json")).sort();
  const out = [];
  for (const f of files) {
    const data = readJsonSafe(path.join(dir, f));
    if (data && typeof data === "object") {
      out.push({
        project_key: data.project_key || path.basename(f, ".json"),
        updated_at: data.updated_at || "",
        rounds: Array.isArray(data.rounds) ? data.rounds : [],
      });
    }
  }
  return out;
}

function loadWorkspaces() {
  ensureDirs();
  const files = fs.readdirSync(WORKSPACES_DIR).filter((f) => f.endsWith(".json")).sort();
  const out = [];
  for (const f of files) {
    const full = path.join(WORKSPACES_DIR, f);
    const data = readJsonSafe(full);
    if (data && typeof data === "object") {
      out.push({ ...data, id: data.id || path.basename(f, ".json"), _file: full });
    }
  }
  out.sort((a, b) => String(b.updated_at || "").localeCompare(String(a.updated_at || "")));
  return out;
}

function getFullState() {
  return {
    workspaces: loadWorkspaces(),
    pipelines: loadPipelines(),
    agent_presets: loadGlobalAgents(),
    lorebooks: loadLorebooks(),
    projects: loadProjects(),
    paths: {
      workspaces_dir: WORKSPACES_DIR,
      pipelines_dir: PIPELINES_DIR,
      global_agents_file: GLOBAL_AGENTS_FILE,
      memory_root: MEMORY_ROOT,
      dynamic_workflow: DYNAMIC_WORKFLOW_PATH,
    },
  };
}

const server = new McpServer({
  name: "loop-studio",
  version: "1.0.0",
});

// 1. UI Resource
server.registerResource(
  "loop-studio-app",
  APP_URI,
  {
    title: "Loop Studio Console",
    description: "Interactive visual orchestrator for multi-agent loops and Research Lorebook memory.",
    mimeType: "text/html;profile=mcp-app",
    _meta: {
      ui: { prefersBorder: false },
    },
  },
  async () => {
    const html = fs.existsSync(APP_HTML_PATH)
      ? fs.readFileSync(APP_HTML_PATH, "utf-8")
      : "<!doctype html><html><body><p>Loop Studio UI not built yet. Run npm run build:ui.</p></body></html>";
    return {
      contents: [
        {
          uri: APP_URI,
          mimeType: "text/html;profile=mcp-app",
          text: html,
        },
      ],
    };
  }
);

// 2. Entrypoint + Model Tool: open_console
server.registerTool(
  "open_console",
  {
    title: "循环控制台",
    description:
      "打开循环控制台可视化界面，自由编排多智能体串行/并行/循环流程并管理科研世界书记忆。",
    inputSchema: {
      pipeline_id: z.string().optional().describe("可选：默认选中的蓝图 ID"),
    },
    _meta: {
      ui: { resourceUri: APP_URI },
      "com.google.antigravity/ui": {
        entrypoints: [
          { type: "aux_pane", title: "循环控制台" },
          { type: "global", title: "循环控制台" },
        ],
      },
    },
  },
  async ({ pipeline_id } = {}) => {
    const st = getFullState();
    const names = st.pipelines.map((p) => `${p.name} (${p.id})`).join(", ");
    return {
      content: [
        {
          type: "text",
          text: `Opened Loop Studio console. Saved pipelines (${st.pipelines.length}): ${names || "none"}. Lorebooks: ${st.lorebooks.length}.`,
        },
      ],
      structuredContent: { ...st, selected_pipeline_id: pipeline_id || "" },
    };
  }
);

// 3. App-Only CRUD Tools (hidden from model)
const APP_ONLY_META = { ui: { visibility: ["app"] } };

server.registerTool(
  "studio_get_state",
  {
    title: "Get Loop Studio State",
    description: "Fetch pipelines, presets, lorebooks, and project histories.",
    inputSchema: {},
    _meta: APP_ONLY_META,
  },
  async () => {
    const st = getFullState();
    return {
      content: [{ type: "text", text: "ok" }],
      structuredContent: st,
    };
  }
);

server.registerTool(
  "studio_save_pipeline",
  {
    title: "Save Pipeline Blueprint",
    description: "Persist a pipeline blueprint JSON to disk.",
    inputSchema: {
      pipeline: z.record(z.any()),
    },
    _meta: APP_ONLY_META,
  },
  async ({ pipeline }) => {
    ensureDirs();
    const id = slug(pipeline.id || pipeline.name || "custom_pipeline");
    const clean = { ...pipeline, id };
    delete clean._file;
    const outFile = path.join(PIPELINES_DIR, `${id}.json`);
    fs.writeFileSync(outFile, JSON.stringify(clean, null, 2) + "\n", "utf-8");
    return {
      content: [{ type: "text", text: `Saved ${outFile}` }],
      structuredContent: { ok: true, saved_id: id, file: outFile },
    };
  }
);

server.registerTool(
  "studio_delete_pipeline",
  {
    title: "Delete Pipeline Blueprint",
    description: "Delete a saved pipeline blueprint JSON.",
    inputSchema: {
      id: z.string(),
    },
    _meta: APP_ONLY_META,
  },
  async ({ id }) => {
    const safeId = slug(id);
    const target = path.join(PIPELINES_DIR, `${safeId}.json`);
    if (fs.existsSync(target)) fs.unlinkSync(target);
    return {
      content: [{ type: "text", text: `Deleted ${safeId}` }],
      structuredContent: { ok: true, deleted_id: safeId },
    };
  }
);

server.registerTool(
  "studio_create_lorebook",
  {
    title: "Create Lorebook",
    description: "Create a new JSON lorebook in global, domains, or venues.",
    inputSchema: {
      category: z.enum(["global", "domains", "venues"]),
      key: z.string(),
    },
    _meta: APP_ONLY_META,
  },
  async ({ category, key }) => {
    ensureDirs();
    const safeKey = slug(key);
    const outFile = path.join(MEMORY_DATA_DIR, category, `${safeKey}.json`);
    if (!fs.existsSync(outFile)) {
      const bookTag = category === "global" ? "global" : `${category.slice(0, -1)}:${safeKey}`;
      const payload = {
        meta: {
          [category === "global" ? "name" : category.slice(0, -1)]: safeKey,
          last_verified: "",
        },
        entries: [
          {
            id: `${safeKey}_core_1`,
            title: `${safeKey} 核心规范`,
            content: "",
            book: bookTag,
            trigger: "constant",
            keys: [],
            secondary_keys: [],
            selective_logic: "AND_ANY",
            priority: 90,
            visibility: category === "venues" ? "scout_and_chair" : "all_reviewers",
            status: "draft_unverified",
            last_verified: "",
            citations: [],
            enabled: true,
          },
        ],
      };
      fs.writeFileSync(outFile, JSON.stringify(payload, null, 2) + "\n", "utf-8");
    }
    return {
      content: [{ type: "text", text: `Created ${outFile}` }],
      structuredContent: { ok: true, file: outFile, key: safeKey },
    };
  }
);

server.registerTool(
  "studio_save_lorebook",
  {
    title: "Save Lorebook",
    description: "Persist edited lorebook entries to ~/.gemini/config/research_memory/data/.",
    inputSchema: {
      category: z.enum(["global", "domains", "venues"]),
      key: z.string(),
      meta: z.record(z.any()).optional(),
      entries: z.array(z.record(z.any())),
    },
    _meta: APP_ONLY_META,
  },
  async ({ category, key, meta = {}, entries }) => {
    ensureDirs();
    const safeKey = slug(key);
    const outFile = path.join(MEMORY_DATA_DIR, category, `${safeKey}.json`);
    const payload = { meta, entries };
    fs.writeFileSync(outFile, JSON.stringify(payload, null, 2) + "\n", "utf-8");
    return {
      content: [{ type: "text", text: `Saved ${outFile}` }],
      structuredContent: { ok: true, file: outFile, count: entries.length },
    };
  }
);

server.registerTool(
  "studio_save_workspace",
  {
    title: "Save Research Workspace",
    description: "Save a domain/conversation-scoped research problem workspace and export its runnable pipeline JSON.",
    inputSchema: {
      workspace: z.record(z.any()),
    },
    _meta: APP_ONLY_META,
  },
  async ({ workspace }) => {
    ensureDirs();
    const id = slug(workspace.id || workspace.title || "topic");
    const now = new Date().toISOString().slice(0, 19).replace("T", " ");
    const clean = {
      ...workspace,
      id,
      updated_at: now,
    };
    delete clean._file;
    // Also export a runnable pipeline JSON for dynamic_workflow.py
    const pipeFile = path.join(PIPELINES_DIR, `ws_${id}.json`);
    if (clean.pipeline && typeof clean.pipeline === "object") {
      const pipePayload = {
        ...clean.pipeline,
        id: `ws_${id}`,
        name: clean.pipeline.name || clean.title || id,
      };
      delete pipePayload._file;
      fs.writeFileSync(pipeFile, JSON.stringify(pipePayload, null, 2) + "\n", "utf-8");
      clean.pipeline_file = pipeFile;
    }
    const outFile = path.join(WORKSPACES_DIR, `${id}.json`);
    fs.writeFileSync(outFile, JSON.stringify(clean, null, 2) + "\n", "utf-8");
    return {
      content: [{ type: "text", text: `Saved workspace ${id}` }],
      structuredContent: { ok: true, saved_id: id, file: outFile, pipeline_file: pipeFile },
    };
  }
);

server.registerTool(
  "studio_delete_workspace",
  {
    title: "Delete Research Workspace",
    description: "Delete a saved research problem workspace.",
    inputSchema: {
      id: z.string(),
    },
    _meta: APP_ONLY_META,
  },
  async ({ id }) => {
    const safeId = slug(id);
    const target = path.join(WORKSPACES_DIR, `${safeId}.json`);
    if (fs.existsSync(target)) fs.unlinkSync(target);
    const pipeTarget = path.join(PIPELINES_DIR, `ws_${safeId}.json`);
    if (fs.existsSync(pipeTarget)) fs.unlinkSync(pipeTarget);
    return {
      content: [{ type: "text", text: `Deleted workspace ${safeId}` }],
      structuredContent: { ok: true, deleted_id: safeId },
    };
  }
);

server.registerTool(
  "studio_save_global_agents",
  {
    title: "Save Global Default Agents",
    description: "Persist editable global default agent templates and prompts to ${PLUGIN_DATA}/agents/global.json.",
    inputSchema: {
      agents: z.array(z.record(z.any())),
    },
    _meta: APP_ONLY_META,
  },
  async ({ agents }) => {
    ensureDirs();
    const cleaned = agents.map((a, idx) => ({
      id: slug(a.id || a.role || `agent_${idx + 1}`),
      role: String(a.role || "未命名角色").trim(),
      model: String(a.model || "flash").trim(),
      visibility: String(a.visibility || "all_reviewers").trim(),
      prompt_file: String(a.prompt_file || "").trim(),
      prompt: String(a.prompt || ""),
      scope: "global",
    }));
    fs.writeFileSync(GLOBAL_AGENTS_FILE, JSON.stringify(cleaned, null, 2) + "\n", "utf-8");
    return {
      content: [{ type: "text", text: `Saved ${cleaned.length} global agents` }],
      structuredContent: { ok: true, count: cleaned.length, file: GLOBAL_AGENTS_FILE },
    };
  }
);

server.registerTool(
  "studio_reset_global_agents",
  {
    title: "Reset Global Default Agents",
    description: "Restore built-in global default agents.",
    inputSchema: {},
    _meta: APP_ONLY_META,
  },
  async () => {
    ensureDirs();
    const hydrated = AGENT_PRESETS.map(hydratePresetPrompt);
    fs.writeFileSync(GLOBAL_AGENTS_FILE, JSON.stringify(hydrated, null, 2) + "\n", "utf-8");
    return {
      content: [{ type: "text", text: `Reset ${hydrated.length} global agents` }],
      structuredContent: { ok: true, count: hydrated.length },
    };
  }
);

const transport = new StdioServerTransport();
await server.connect(transport);
