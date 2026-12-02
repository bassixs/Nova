import fs from 'node:fs';
import path from 'node:path';

/**
 * Reads key-value pairs from the repository root `.env` if present,
 * without overriding explicitly provided process environment variables.
 */
export function loadRootEnvDefaults(
  repoRoot: string = path.resolve(__dirname, '../..'),
  env: NodeJS.ProcessEnv = process.env,
): void {
  const envPath = path.join(repoRoot, '.env');
  if (!fs.existsSync(envPath)) {
    return;
  }

  const content = fs.readFileSync(envPath, 'utf8');
  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) continue;
    const eqIndex = line.indexOf('=');
    if (eqIndex <= 0) continue;
    const key = line.slice(0, eqIndex).trim();
    const value = line.slice(eqIndex + 1).trim().replace(/^['"]|['"]$/g, '');
    if (env[key] === undefined) {
      env[key] = value;
    }
  }
}

/**
 * Enforces Rule 02 (02-security-and-budget.md):
 * Every automated test run MUST execute strictly with `AI_PROVIDER_MODE=mock`.
 */
export function enforceMockProviderMode(env: NodeJS.ProcessEnv = process.env): 'mock' {
  if (env.AI_PROVIDER_MODE === undefined || env.AI_PROVIDER_MODE.trim() === '') {
    env.AI_PROVIDER_MODE = 'mock';
  }

  const normalized = env.AI_PROVIDER_MODE.trim().toLowerCase();
  if (normalized !== 'mock') {
    throw new Error(
      `[SECURITY/BUDGET BLOCK] Automated E2E tests are strictly forbidden unless AI_PROVIDER_MODE=mock (received "${env.AI_PROVIDER_MODE}").`,
    );
  }

  env.AI_PROVIDER_MODE = 'mock';
  return 'mock';
}

export interface HealthPayload {
  status?: string;
  db?: string;
  ai_provider_mode?: string;
  registration_mode?: string;
  version?: string;
}

/**
 * Verifies that a live backend `/api/v1/health` payload is running in `mock` mode
 * before allowing UI scenarios to interact with the stand.
 */
export function assertBackendHealthIsMock(payload: HealthPayload): void {
  if (payload.ai_provider_mode !== 'mock') {
    throw new Error(
      `[SECURITY/BUDGET BLOCK] Target backend reported ai_provider_mode="${String(payload.ai_provider_mode)}" instead of "mock". Aborting E2E run to protect AITunnel budget.`,
    );
  }
}
