import { defineConfig } from "@playwright/test";
const host = "http://127.0.0.1:8793";
const python = process.env.TL_PYTHON || "python";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  fullyParallel: false,
  timeout: 30000,
  use: {
    baseURL: host,
    headless: true,
    viewport: { width: 1440, height: 936 },
    trace: "retain-on-failure",
    launchOptions: { executablePath: process.env.TL_CHROMIUM || undefined },
  },
  webServer: {
    command:
      '"' +
      python +
      '" -m threadline serve --port 8793 ' +
      (process.env.TL_E2E_AI ? "" : "--lexical"),
    cwd: "..",
    url: host + "/api/v1/health",
    reuseExistingServer: false,
    timeout: 60000,
    env: {
      THREADLINE_DB: ".local/e2e-" + Date.now() + ".sqlite3",
      THREADLINE_LLM_URL: process.env.TL_E2E_AI
        ? "http://127.0.0.1:8766/v1"
        : "",
    },
  },
});
