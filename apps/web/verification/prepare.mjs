// Keep the verifier out of the main bundle. Vite copies this directory unchanged.
import { copyFile, mkdir } from "node:fs/promises";
const target = "public/verification/";
await mkdir(target, { recursive: true });
for (const file of [
  "pyodide.js",
  "pyodide.asm.js",
  "pyodide.asm.wasm",
  "python_stdlib.zip",
  "pyodide-lock.json",
]) {
  await copyFile("node_modules/pyodide/" + file, target + file);
}
await copyFile("../api/rowproof/export/replay.py", target + "replay.py");
for (const file of ["worker.js", "archive.py"]) await copyFile("verification/" + file, target + file);
