// Post-build step (run by `npm run build`): Workers static assets cap files at 25 MiB, but Evidence
// bundles DuckDB-WASM binaries of ~33-39 MiB. Leave them out of the upload (.assetsignore) and
// redirect their hashed URLs (_redirects) to the byte-identical file on jsDelivr, pinned to the
// installed duckdb-wasm version. The dashboard therefore needs jsDelivr to run queries.

import { createHash } from "node:crypto";
import { appendFileSync, readdirSync, readFileSync, statSync } from "node:fs";
import { basename, join, sep } from "node:path";

const BUILD_DIR = "build";
const MAX_ASSET_BYTES = 25 * 1024 * 1024;
const pkgDir = "node_modules/@duckdb/duckdb-wasm";
const { version } = JSON.parse(
  readFileSync(join(pkgDir, "package.json"), "utf8"),
);

const sha256 = (path) =>
  createHash("sha256").update(readFileSync(path)).digest("hex");

const offloaded = [];
const tooLarge = [];
for (const file of readdirSync(BUILD_DIR, { recursive: true })) {
  const path = join(BUILD_DIR, file);
  if (statSync(path).size <= MAX_ASSET_BYTES) continue; // directories are tiny too
  // Vite names them e.g. duckdb-eh.9ubY-jlA.wasm (original name + content hash).
  const name = /^(duckdb-[\w-]+?)\.[\w-]+\.wasm$/.exec(basename(file))?.[1];
  // Only offload a file that is exactly the published one, so the CDN serves the same bytes.
  if (name && sha256(path) === sha256(join(pkgDir, "dist", `${name}.wasm`))) {
    offloaded.push({ url: `/${file.split(sep).join("/")}`, name });
  } else {
    tooLarge.push(path);
  }
}

if (tooLarge.length) {
  console.error(
    `Files over the 25 MiB Workers asset limit that cannot be offloaded:\n  ${tooLarge.join("\n  ")}`,
  );
  process.exit(1);
}

const redirects = offloaded.map(
  ({ url, name }) =>
    `${url} https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@${version}/dist/${name}.wasm 302`,
);
// Append: keep anything Evidence or static/ may already have put there.
appendFileSync(
  join(BUILD_DIR, ".assetsignore"),
  `\n${offloaded.map(({ url }) => url).join("\n")}\n`,
);
appendFileSync(join(BUILD_DIR, "_redirects"), `\n${redirects.join("\n")}\n`);
console.log(
  `Offloaded ${redirects.length} DuckDB .wasm file(s) to jsDelivr (duckdb-wasm@${version}):`,
);
for (const line of redirects) console.log(`  ${line}`);
