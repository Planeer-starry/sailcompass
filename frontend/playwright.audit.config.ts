import { defineConfig } from '@playwright/test'
import base from './playwright.config'

export default defineConfig({
  ...base,
  timeout: 60000,
  expect: { ...base.expect, timeout: 12000 },
  reporter: [['line'], ['json', { outputFile: 'test-results/audit-browser-results.json' }]],
  use: {
    ...base.use,
    actionTimeout: 12000,
    navigationTimeout: 25000,
  },
})
