import { defineConfig } from "@playwright/test";
import path from "node:path";
const python = path.resolve(
  process.platform === "win32"
    ? "../.venv/Scripts/python.exe"
    : "../.venv/bin/python",
);
export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  timeout: 45000,
  retries: 0,
  reporter: [["list"], ["json", { outputFile: "test-results/results.json" }]],
  use: {
    baseURL: "http://127.0.0.1:5174",
    channel: "msedge",
    headless: true,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 1000 } } },
    {
      name: "mobile",
      use: {
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: [
    {
      command: `"${python}" -m uvicorn API.main_apis:app --app-dir .. --host 127.0.0.1 --port 8001 --no-access-log`,
      url: "http://127.0.0.1:8001/health",
      reuseExistingServer: false,
      env: {
        DB_BACKEND: "sqlite",
        SQLITE_PATH: path.resolve(`../.local/e2e-${process.pid}.db`),
        CORS_ORIGINS: "http://127.0.0.1:5174",
      },
    },
    {
      command:
        "node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5174 --strictPort",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
      env: { VITE_API_BASE_URL: "http://127.0.0.1:8001" },
    },
  ],
});
