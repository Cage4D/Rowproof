import { defineConfig } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

const baseURL = process.env.PW_BASE_URL || "http://127.0.0.1:8189";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  use: {
    baseURL,
    ignoreHTTPSErrors: !!process.env.PW_LOCAL_TLS,
    reducedMotion: "reduce",
    viewport: { width: 1440, height: 900 },
    channel: process.env.PW_CHANNEL || undefined,
  },
  webServer: process.env.PW_BASE_URL
    ? undefined
    : {
        cwd: "../..",
        command: "uv run uvicorn rowproof.main:create_app --factory --host 127.0.0.1 --port 8189 --no-access-log",
        env: {
          STATE_DIR: join(tmpdir(), "rowproof-tests-" + process.pid),
          COOKIE_SECURE: "false",
          LIVE_ENABLED: "false",
        },
        url: baseURL + "/api/v1/healthz",
      },
});
