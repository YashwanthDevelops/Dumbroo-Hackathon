import { cp, mkdir, rename } from "node:fs/promises";

await mkdir("dist/app", { recursive: true });
await rename("dist/index.html", "dist/app/index.html");
await cp("../website", "dist", { recursive: true });
