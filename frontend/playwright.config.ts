import { defineConfig } from '@playwright/test'

const executablePath = process.env.SAILCOMPASS_E2E_BROWSER_PATH?.trim()
const channel = process.env.SAILCOMPASS_E2E_BROWSER_CHANNEL?.trim() || 'msedge'

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: process.env.SAILCOMPASS_E2E_BASE_URL?.trim() || 'http://127.0.0.1:8010',
    ...(executablePath ? { launchOptions: { executablePath } } : { channel }),
  },
})
