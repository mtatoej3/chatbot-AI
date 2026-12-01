import { type APIRequestContext, type Page, expect } from '@playwright/test';

export const EMAIL = process.env.E2E_EMAIL ?? 'admin@example.com';
export const PASSWORD = process.env.E2E_PASSWORD ?? 'change-me-Admin-2026';

export async function loginUi(page: Page) {
  await page.goto('/login');
  await page.getByLabel('Email').fill(EMAIL);
  await page.locator('#password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Accedi' }).click();
  await expect(page).toHaveURL(/\/chat/);
}

export async function apiToken(request: APIRequestContext): Promise<string> {
  const res = await request.post('/api/v1/auth/login', { data: { email: EMAIL, password: PASSWORD } });
  expect(res.ok()).toBeTruthy();
  return (await res.json()).access_token as string;
}

/** Carica un file di testo via API e attende l'indicizzazione (RF-14, RF-15). */
export async function uploadAndIndex(request: APIRequestContext, token: string, name: string, content: string) {
  const res = await request.post('/api/v1/documents', {
    headers: { Authorization: `Bearer ${token}` },
    multipart: {
      files: { name, mimeType: 'text/plain', buffer: Buffer.from(content, 'utf-8') },
      tags: '["e2e"]',
    },
  });
  expect(res.status()).toBe(201);
  const doc = (await res.json()).documents[0];
  await expect
    .poll(
      async () => {
        const r = await request.get(`/api/v1/documents/${doc.id}`, { headers: { Authorization: `Bearer ${token}` } });
        return (await r.json()).status;
      },
      { timeout: 240_000, intervals: [2000] },
    )
    .toBe('indexed');
  return doc as { id: string; title: string };
}
