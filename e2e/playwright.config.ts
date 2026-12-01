import { defineConfig, devices } from '@playwright/test';

/**
 * Test end-to-end sullo stack avviato con `docker compose up` (Ollama reale con modello piccolo).
 * Variabili: E2E_BASE_URL (default http://localhost), E2E_EMAIL, E2E_PASSWORD (admin del file .env).
 */
export default defineConfig({
  testDir: './tests',
  timeout: 300_000, // il modello su CPU può impiegare minuti
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost',
    viewport: { width: 1366, height: 900 }, // RNF-17: >= 1280 px
    locale: 'it-IT',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1366, height: 900 } } }],
});
