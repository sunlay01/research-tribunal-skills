import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pluginRoot = path.resolve(__dirname, "..");
const uiDir = path.join(pluginRoot, "ui");
const distDir = path.join(pluginRoot, "dist");

fs.mkdirSync(distDir, { recursive: true });

const result = await esbuild.build({
  entryPoints: [path.join(uiDir, "app.ts")],
  bundle: true,
  format: "iife",
  platform: "browser",
  minify: true,
  write: false,
  target: ["es2022"],
  nodePaths: [path.join(__dirname, "node_modules")],
});

const bundledJs = result.outputFiles[0].text.replace(/<\/script>/gi, "<\\/script>");
const template = fs.readFileSync(path.join(uiDir, "index.html"), "utf-8");
const finalHtml = template.replace(
  "<!-- APP_BUNDLE_PLACEHOLDER -->",
  () => `<script>\n${bundledJs}\n</script>`
);

const outFile = path.join(distDir, "app.html");
fs.writeFileSync(outFile, finalHtml, "utf-8");
console.log(`Built single-file MCP App UI -> ${outFile} (${(finalHtml.length / 1024).toFixed(1)} KiB)`);
