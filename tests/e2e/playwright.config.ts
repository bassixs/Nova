import { defineConfig, devices } from '@playwright/test';
import { enforceMockProviderMode, loadRootEnvDefaults } from './mock-guard';

loadRootEnvDefaults();
enforceMockProviderMode(process.env);

const baseURL = process.env.E2E_BASE_URL || 'http://localhost';

export default defineConfig({
  testDir: './specs',
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  timeout: 30_000,
  reporter: [['list'], ['html', { open: 'never' }]],
  globalSetup: './global-setup.ts',
  use: {
    baseURL,
    colorScheme: 'dark',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
  },
  projects: [
    {
      name: 'chromium-dark',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
