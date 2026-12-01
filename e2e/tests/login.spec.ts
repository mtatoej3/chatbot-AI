import { expect, test } from '@playwright/test';

import { EMAIL, loginUi } from './helpers';

test('RF-01 login con email e password', async ({ page }) => {
  await loginUi(page);
  await expect(page.getByText(EMAIL)).toBeVisible();
});

test('RF-01 credenziali errate mostrano un errore', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(EMAIL);
  await page.locator('#password').fill('password-sbagliata');
  await page.getByRole('button', { name: 'Accedi' }).click();
  await expect(page.getByText('Email o password non corretti')).toBeVisible();
});

test('RF-24 le API senza autenticazione rispondono 401 in formato Problem Details', async ({ request }) => {
  const res = await request.get('/api/v1/conversations');
  expect(res.status()).toBe(401);
  expect(res.headers()['content-type']).toContain('application/problem+json');
  const body = await res.json();
  expect(body).toMatchObject({ status: 401 });
  expect(body.title).toBeTruthy();
});

test('RF-24 OpenAPI aggregata disponibile', async ({ request }) => {
  const res = await request.get('/api/v1/openapi.json');
  expect(res.ok()).toBeTruthy();
  const spec = await res.json();
  expect(Object.keys(spec.paths)).toEqual(expect.arrayContaining(['/conversations', '/documents', '/tags']));
  expect(Object.keys(spec.paths).some((p) => p.startsWith('/internal'))).toBeFalsy();
});
