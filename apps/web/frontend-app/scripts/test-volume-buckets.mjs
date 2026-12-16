import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const app = fileURLToPath(new URL("../", import.meta.url));
const require = createRequire(import.meta.url);
const output = mkdtempSync(join(tmpdir(), "ia-logs-volume-tests-"));

function run(args) {
  const result = spawnSync(process.execPath, args, { cwd: app, stdio: "inherit" });
  if (result.error) throw result.error;
  return result.status ?? 1;
}

try {
  process.exitCode = run([
    require.resolve("typescript/bin/tsc"),
    "--strict",
    "--skipLibCheck",
    "--types", "node",
    "--target", "ES2022",
    "--module", "Node16",
    "--rootDir", "src",
    "--outDir", output,
    "src/components/dashboard/volume-buckets.test.ts",
  ]) || run(["--test", join(output, "components", "dashboard", "volume-buckets.test.js")]);
} finally {
  rmSync(output, { recursive: true, force: true });
}
