import { defineConfig } from "@playwright/test";

const python = process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python";

// Own ports, so tests always run against a fresh production build,
// even while `npm run dev` and the dev backend are running on 3000 and 8000.
const web = "http://localhost:3100";
const api = "http://localhost:8100";

export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: web,
    // Uses the Edge that ships with Windows. Set PW_CHANNEL=chrome to use Chrome instead.
    channel: process.env.PW_CHANNEL ?? "msedge",
    // Synthetic camera and microphone for the recording test.
    launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] },
  },
  webServer: [
    {
      // A fresh database and media folder for every run; the dev data in .data is never touched.
      command: `${python} -c "import shutil; shutil.rmtree('.data-e2e', ignore_errors=True)" && ${python} -m uvicorn app.main:app --port 8100`,
      cwd: "../backend",
      url: `${api}/api/v1/health`,
      env: { APP_MODE: "demo", CORS_ORIGINS: web, DATA_DIR: ".data-e2e", PUBLIC_API_URL: api },
      reuseExistingServer: false,
    },
    {
      // Same backend in APP_MODE=aws, with AWS faked locally. Used by e2e/phase5.spec.ts.
      command: `${python} -m tests.e2e_aws_server 8101 ${web}`,
      cwd: "../backend",
      url: "http://localhost:8101/api/v1/health",
      reuseExistingServer: false,
    },
    {
      // And with AUTH_BACKEND=cognito, against a fake user pool. Used by e2e/phase8.spec.ts.
      command: `${python} -m tests.e2e_aws_server 8102 ${web} accounts`,
      cwd: "../backend",
      url: "http://localhost:8102/api/v1/health",
      reuseExistingServer: false,
    },
    {
      command: "npm run build && npm run start -- -p 3100",
      url: web,
      env: { NEXT_PUBLIC_API_URL: api },
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
