/**
 * 语料快照与 parity fixture 导出（一次性工具，不入运行时依赖）。
 * 仓库没有可用 bundler（esbuild 不在依赖树），改用根 node_modules 的 typescript
 * 做**类型剥离**（transpileModule，不做任何转换性变换），把真实的
 * src/lib/kb/seed.ts + chunk.ts 原样执行，保证 parity fixture 来自 TS 原实现：
 *  1. eval/fixtures/corpus-2026-11/snapshot.json
 *  2. eval/fixtures/corpus-2026-11/manifest.json
 *  3. eval/fixtures/chunk-parity/batch-1.json
 * utils-shim.mjs 内的 uid 原样复制自 src/lib/utils.ts@b8f9e20。
 *
 * 用法（cwd = 任意）: node services/rag-core/tools/export-corpus.mjs
 */

import { createRequire } from "node:module";
import { createHash } from "node:crypto";
import { mkdirSync, writeFileSync, rmSync, mkdtempSync, cpSync } from "node:fs";
import { pathToFileURL } from "node:url";
import os from "node:os";
import path from "node:path";

const repoRoot = path.resolve(import.meta.dirname, "../../..");
const packageRoot = path.join(repoRoot, "services/rag-core");
const fixtures = path.join(packageRoot, "eval/fixtures");
const kbDir = path.join(repoRoot, "src/lib/kb");

const require2 = createRequire(path.join(repoRoot, "package.json"));
const ts = require2("typescript");
if (!ts) throw new Error("typescript 不可解析（应在仓库根 node_modules）");

/** 类型剥离：删除 import type 行，再 transpileModule（不改语义）。 */
function stripTypes(source) {
  const withoutTypeImports = source
    .split("\n")
    .filter((line) => !/^\s*import\s+type\b/.test(line))
    .join("\n");
  return ts.transpileModule(withoutTypeImports, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText;
}

const tmp = mkdtempSync(path.join(os.tmpdir(), "rag-core-export-"));

// utils-shim：uid 原样复制（不改语义），chunk.ts 只依赖它
const utilsSource = ts.transpileModule(
  `export function uid(prefix = "id") { const rand = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10); return \`\${prefix}_\${rand}\`; }`,
  { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } },
).outputText;
writeFileSync(path.join(tmp, "utils-shim.mjs"), utilsSource, "utf8");

const chunkSource = stripTypes(require2("fs").readFileSync(path.join(kbDir, "chunk.ts"), "utf8"))
  .replace('from "@/lib/utils"', 'from "./utils-shim.mjs"');
writeFileSync(path.join(tmp, "chunk.mjs"), chunkSource, "utf8");

const seedSource = stripTypes(require2("fs").readFileSync(path.join(kbDir, "seed.ts"), "utf8")).replace('from "./chunk"', 'from "./chunk.mjs"');
writeFileSync(path.join(tmp, "seed.mjs"), seedSource, "utf8");

const mod = await import(pathToFileURL(path.join(tmp, "seed.mjs")).href);
const seedDocs = mod.SEED_DOCS;
if (!Array.isArray(seedDocs) || seedDocs.length === 0) throw new Error("seed.ts 载入失败：SEED_DOCS 为空");

mkdirSync(path.join(fixtures, "corpus-2026-11"), { recursive: true });
mkdirSync(path.join(fixtures, "chunk-parity"), { recursive: true });

const snapshot = {
  corpus_version: "seed-2026-11",
  kb_id: "kb_seed",
  provenance: {
    source: "src/lib/kb/seed.ts",
    repo_commit: "b8f9e20",
    exporter: "services/rag-core/tools/export-corpus.mjs",
    note: "浏览器本地演示数据快照，非生产数据（AGENTS.md 数据性质约束）",
  },
  docs: seedDocs.map((d) => ({ id: d.id, title: d.title, collection: d.collection, sensitivity: d.sensitivity, content: d.content })),
};
const snapshotPath = path.join(fixtures, "corpus-2026-11/snapshot.json");
const snapshotJson = JSON.stringify(snapshot, null, 2);
writeFileSync(snapshotPath, snapshotJson, "utf8");
const sha256 = createHash("sha256").update(snapshotJson).digest("hex");

writeFileSync(
  path.join(fixtures, "corpus-2026-11/manifest.json"),
  JSON.stringify(
    {
      snapshot_sha256: sha256,
      corpus_version: snapshot.corpus_version,
      kb_id: snapshot.kb_id,
      docs: snapshot.docs.length,
      created_from: snapshot.provenance,
      read_only_note: "评测期语料只读；改语料=新快照目录+新哈希+新基线（M0 定案）",
    },
    null,
    2,
  ),
  "utf8",
);

const parity = {
  corpus_version: snapshot.corpus_version,
  generated_by: "TS chunkText 原实现（src/lib/kb/chunk.ts@b8f9e20，类型剥离后在 Node 执行）",
  cases: seedDocs.map((d) => ({ doc_id: d.id, size: 280, overlap: 40, chunks: d.chunks.map((ck) => ck.text) })),
};
writeFileSync(path.join(fixtures, "chunk-parity/batch-1.json"), JSON.stringify(parity, null, 2), "utf8");

rmSync(tmp, { recursive: true, force: true });

console.log(JSON.stringify({ docs: snapshot.docs.length, snapshot_sha256: sha256, parity_cases: parity.cases.length }, null, 2));
