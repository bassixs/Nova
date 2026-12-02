import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '../../..');

function enforceMock(env) {
  if (env.AI_PROVIDER_MODE === undefined || env.AI_PROVIDER_MODE.trim() === '') {
    env.AI_PROVIDER_MODE = 'mock';
  }
  const normalized = env.AI_PROVIDER_MODE.trim().toLowerCase();
  if (normalized !== 'mock') {
    throw new Error(
      `[SECURITY/BUDGET BLOCK] Automated E2E tests are strictly forbidden unless AI_PROVIDER_MODE=mock (received "${env.AI_PROVIDER_MODE}").`,
    );
  }
  return 'mock';
}

function assertBackendHealthIsMock(payload) {
  if (payload?.ai_provider_mode !== 'mock') {
    throw new Error(
      `[SECURITY/BUDGET BLOCK] Target backend reported ai_provider_mode="${String(payload?.ai_provider_mode)}" instead of "mock".`,
    );
  }
}

// 1. Default unset -> forced to `mock`
const emptyEnv = {};
assert.equal(enforceMock(emptyEnv), 'mock');
assert.equal(emptyEnv.AI_PROVIDER_MODE, 'mock');

// 2. Explicit `mock` -> allowed
assert.equal(enforceMock({ AI_PROVIDER_MODE: 'mock' }), 'mock');

// 3. Explicit `live` -> strictly rejected
assert.throws(
  () => enforceMock({ AI_PROVIDER_MODE: 'live' }),
  /SECURITY\/BUDGET BLOCK/,
  'AI_PROVIDER_MODE=live MUST be blocked',
);

// 4. Verify `.env.example` enforces safe defaults and has no real secrets
const envExamplePath = path.join(repoRoot, '.env.example');
const envExample = fs.readFileSync(envExamplePath, 'utf8');
assert.match(envExample, /^AI_PROVIDER_MODE=mock$/m);
assert.match(envExample, /^REGISTRATION_MODE=invite_only$/m);
assert.match(envExample, /^COOKIE_SECURE=false$/m);
assert.match(envExample, /^MEDIA_ROOT=\/data\/media$/m);
assert.match(envExample, /^AITUNNEL_API_KEY=$/m);

// 5. Verify HTTP health preflight blocks `live` backend and accepts `mock` backend
let simulatedMode = 'live';
const server = http.createServer((req, res) => {
  if (req.url === '/api/v1/health') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(
      JSON.stringify({
        status: 'ok',
        db: 'ok',
        ai_provider_mode: simulatedMode,
        registration_mode: 'invite_only',
        version: '0.1.0',
      }),
    );
    return;
  }
  res.writeHead(404);
  res.end();
});

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const { port } = server.address();

try {
  const liveRes = await fetch(`http://127.0.0.1:${port}/api/v1/health`);
  const liveBody = await liveRes.json();
  assert.throws(() => assertBackendHealthIsMock(liveBody), /SECURITY\/BUDGET BLOCK/);

  simulatedMode = 'mock';
  const mockRes = await fetch(`http://127.0.0.1:${port}/api/v1/health`);
  const mockBody = await mockRes.json();
  assertBackendHealthIsMock(mockBody);
  assert.equal(mockBody.registration_mode, 'invite_only');
} finally {
  await new Promise((resolve) => server.close(resolve));
}

console.log('OK: E2E mock-provider guard, HTTP health preflight, and .env.example invariants verified.');
