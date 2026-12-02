import type { FullConfig } from '@playwright/test';
import {
  assertBackendHealthIsMock,
  enforceMockProviderMode,
  type HealthPayload,
} from './mock-guard';

export default async function globalSetup(config: FullConfig): Promise<void> {
  enforceMockProviderMode(process.env);

  const baseURL = config.projects[0]?.use?.baseURL || process.env.E2E_BASE_URL || 'http://localhost';
  const healthUrl = new URL('/api/v1/health', baseURL).toString();

  const response = await fetch(healthUrl, {
    headers: { Accept: 'application/json' },
    signal: AbortSignal.timeout(5_000),
  }).catch((err: unknown) => {
    const message = err instanceof Error ? err.message : String(err);
    throw new Error(
      `[E2E PREFLIGHT] Local NOVA LAB stack is unreachable at ${healthUrl} (${message}). Start the stack via "docker compose -f infra/docker-compose.yml up -d" first.`,
    );
  });

  if (!response.ok) {
    throw new Error(
      `[E2E PREFLIGHT] Expected 200 OK from ${healthUrl}, received HTTP ${response.status}.`,
    );
  }

  const payload = (await response.json()) as HealthPayload;
  assertBackendHealthIsMock(payload);
}
