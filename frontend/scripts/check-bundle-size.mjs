// Fails if the JavaScript loaded on the first page view is over budget (frontend/CLAUDE.md:
// initial JS <= 200 KB gzip, measured in KiB). Counts every script and modulepreload linked
// from dist/index.html, gzip level 9. Run after `npm run build`.
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { fileURLToPath } from "node:url";

const BUDGET_KIB = 200;
const DIST = fileURLToPath(new URL("../dist/", import.meta.url));
const html = readFileSync(`${DIST}index.html`, "utf8");
const files = [
  ...new Set([...html.matchAll(/(?:src|href)="\/?(assets\/[^"]+\.js)"/g)].map((m) => m[1])),
];

let total = 0;
for (const file of files.sort()) {
  const size = gzipSync(readFileSync(`${DIST}${file}`), { level: 9 }).length / 1024;
  total += size;
  console.log(`${file.padEnd(48)} ${size.toFixed(2)} KiB`);
}
console.log(`initial JS: ${total.toFixed(2)} KiB gzip (budget ${BUDGET_KIB} KiB)`);
if (total > BUDGET_KIB) {
  console.error("Initial JS is over budget. Lazy-load the new code or trim the entry chunk.");
  process.exit(1);
}
