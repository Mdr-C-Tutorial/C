// 抽取《Modern C》（第 3 版）译稿中的完整清单与独立 C 示例，调用 gcc/clang 验证编译。
// 用法：node scripts/modernc-verify-code.mjs [--strict]

import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../", import.meta.url));
const MC_DIR = join(ROOT, "docs/教程/ModernC");
const INC_DIR = join(ROOT, "code/ModernC");
const COMPILER = process.env.CC || "gcc";

// 提取 Markdown 中指定标记所在的（或紧随其后的）C 代码块
function extractByAnchor(file, marker, inside = false) {
  const lines = readFileSync(join(MC_DIR, file), "utf8").split(/\r?\n/);
  const idx = lines.findIndex((l) => l.includes(marker));
  if (idx < 0) throw new Error(`Marker not found in ${file}: ${marker}`);
  let i = idx;
  if (inside) {
    while (i >= 0 && !/^\s*`{3,}c\b/.test(lines[i])) i--;
    if (i < 0) throw new Error(`Enclosing code fence not found in ${file}: ${marker}`);
  } else {
    while (i < lines.length && !/^\s*`{3,}c\b/.test(lines[i])) i++;
    if (i >= lines.length) throw new Error(`Code fence not found after marker in ${file}: ${marker}`);
  }
  const body = [];
  i++;
  while (i < lines.length && !/^\s*`{3,}\s*$/.test(lines[i])) {
    body.push(lines[i++]);
  }
  return body.join("\n");
}

// 待验证清单（wrap=true 表示函数/头文件片段，自动前置 c23-fallback.h）
const CASES = [
  { id: "L1.1", file: "01_入门.md", marker: "清单 1.1", wrap: false },
  { id: "L1.2 (intentional flaws)", file: "01_入门.md", marker: "清单 1.2", wrap: false },
  { id: "L3.1", file: "03_一切都与控制有关.md", marker: "constexpr double eps1m01", wrap: false, inside: true },
  { id: "L5.1", file: "05_基本值与数据.md", marker: "enum corvid { magpie, raven, jay, chough, corvid_num", wrap: true, inside: true },
  { id: "L6.1", file: "06_派生数据类型.md", marker: "void swap_double(double a[static 2])", wrap: false, inside: true },
  { id: "L6.2", file: "06_派生数据类型.md", marker: "清单 6.2", wrap: false },
  { id: "L6.3", file: "06_派生数据类型.md", marker: "清单 6.3", wrap: false },
  { id: "L8.1", file: "08_C库函数.md", marker: "flush.c", wrap: false },
  { id: "L8.2", file: "08_C库函数.md", marker: "清单 8.2", wrap: true },
  { id: "L8.3", file: "08_C库函数.md", marker: "清单 8.3", wrap: false },
  { id: "L10.1", file: "10_组织与文档.md", marker: "rationals.h", wrap: true },
  { id: "L13.1", file: "13_存储.md", marker: "清单 13.1", wrap: false },
  { id: "L13.2", file: "13_存储.md", marker: "清单 13.2", wrap: false },
  { id: "L13.3", file: "13_存储.md", marker: "清单 13.3", wrap: true },
  { id: "L15.1", file: "15_程序故障.md", marker: "清单 15.1", wrap: true },
  { id: "L15.2", file: "15_程序故障.md", marker: "清单 15.2", wrap: true },
];

const work = mkdtempSync(join(tmpdir(), "modernc-verify-"));
// 为 L10.1 提供最小 euclid.h 桩声明
writeFileSync(join(work, "euclid.h"), "#include <stddef.h>\nsize_t gcd(size_t a, size_t b);\n", "utf8");

let passed = 0;
let failed = 0;
try {
  for (const c of CASES) {
    let code = extractByAnchor(c.file, c.marker, Boolean(c.inside));
    if (c.wrap) code = `#include "c23-fallback.h"\n${code}`;
    const src = join(work, `${c.id.replace(/[^A-Za-z0-9_.-]/g, "_")}.c`);
    writeFileSync(src, `${code}\n`, "utf8");
    const args = [
      "-std=c2x",
      "-D__USE_MINGW_ANSI_STDIO=1",
      "-fsyntax-only",
      "-Wall",
      "-Wextra",
      "-Wno-attributes",
      `-I${INC_DIR}`,
      `-I${work}`,
      src,
    ];
    try {
      execFileSync(COMPILER, args, { stdio: ["ignore", "pipe", "pipe"], encoding: "utf8" });
      console.log(`[PASS] ${c.id}`);
      passed++;
    } catch (err) {
      console.error(`[FAIL] ${c.id}\n${err.stderr || err.message}`);
      failed++;
    }
  }
} finally {
  rmSync(work, { recursive: true, force: true });
}

console.log(`\nModern C code check: ${passed} passed, ${failed} failed (compiler: ${COMPILER}).`);
process.exit(failed > 0 ? 1 : 0);
