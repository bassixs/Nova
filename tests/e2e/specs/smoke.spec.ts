import { expect, test } from '@playwright/test';

test.describe('NOVA LAB Alpha 0.1 — Stand Smoke & Security Gate', () => {
  test.beforeEach(async ({ page }) => {
    // Hard network guard: block any accidental direct browser traffic to AITunnel
    await page.route(/aitunnel/i, async (route) => {
      await route.abort('blockedbyclient');
    });
  });

  test('GET /api/v1/health reports ok, mock provider mode, and invite_only registration', async ({
    request,
  }) => {
    const response = await request.get('/api/v1/health');
    expect(response.status()).toBe(200);

    const body = await response.json();
    expect(body).toMatchObject({
      status: 'ok',
      db: 'ok',
      ai_provider_mode: 'mock',
      registration_mode: 'invite_only',
    });
  });

  test('Nginx blocks direct external access to /internal-media/* (X-Accel-Redirect protection)', async ({
    request,
  }) => {
    const response = await request.get('/internal-media/workspaces/00000000-0000-0000-0000-000000000000/probe.png');
    expect(response.status()).toBe(404);
  });

  test('SPA shell loads on / in Dark Theme without runtime page errors', async ({ page }) => {
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => {
      pageErrors.push(err.message);
    });

    const response = await page.goto('/');
    expect(response).not.toBeNull();
    expect(response!.status()).toBeLessThan(400);

    await expect(page.locator('#root')).toBeAttached();
    expect(pageErrors).toEqual([]);
  });
});
