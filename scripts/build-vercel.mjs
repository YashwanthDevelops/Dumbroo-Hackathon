import { execSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const frontendDir = resolve(root, "frontend");
const websiteDir = resolve(root, "website");
const outDir = resolve(root, "vercel-dist");

if (!existsSync(resolve(frontendDir, "node_modules"))) {
  console.log("[vercel-build] Installing frontend dependencies...");
  execSync("npm ci", { cwd: frontendDir, stdio: "inherit" });
}

console.log("[vercel-build] Building frontend with VITE_BASE_PATH=/app/ ...");
execSync("npm run build", {
  cwd: frontendDir,
  stdio: "inherit",
  env: { ...process.env, VITE_BASE_PATH: "/app/" },
});

console.log("[vercel-build] Assembling vercel-dist/ (landing at /, app at /app/)...");
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });

cpSync(websiteDir, outDir, { recursive: true });
cpSync(resolve(frontendDir, "dist"), resolve(outDir, "app"), { recursive: true });

console.log("[vercel-build] Done! Output ready in vercel-dist/");
