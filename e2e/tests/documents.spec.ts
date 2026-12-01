import { expect, test } from '@playwright/test';

import { apiToken, loginUi, uploadAndIndex } from './helpers';

test('RF-14/15 upload dalla UI e stato visibile', async ({ page }) => {
  await loginUi(page);
  await page.getByRole('menuitem', { name: 'Documenti' }).click();
  await page.locator('input[type=file]').setInputFiles({
    name: `nota-e2e-${Date.now()}.txt`,
    mimeType: 'text/plain',
    buffer: Buffer.from('Nota di prova per il test end-to-end.'),
  });
  await page.getByRole('button', { name: 'Carica' }).click();
  await expect(page.getByText(/file caricati/)).toBeVisible();
  await expect(page.getByText(/Caricato|In elaborazione|Indicizzato/).first()).toBeVisible();
});

test('RF-15 un file corrotto va in stato errore con il motivo senza bloccare gli altri', async ({ request }) => {
  const token = await apiToken(request);
  const res = await request.post('/api/v1/documents', {
    headers: { Authorization: `Bearer ${token}` },
    multipart: { files: { name: 'rotto.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4 non valido') } },
  });
  expect(res.status()).toBe(201);
  const doc = (await res.json()).documents[0];
  await expect
    .poll(
      async () =>
        (await (await request.get(`/api/v1/documents/${doc.id}`, { headers: { Authorization: `Bearer ${token}` } })).json())
          .status,
      { timeout: 120_000 },
    )
    .toBe('error');
  const detail = await (
    await request.get(`/api/v1/documents/${doc.id}`, { headers: { Authorization: `Bearer ${token}` } })
  ).json();
  expect(detail.error_reason).toBeTruthy();
});

test('RNF-06 un eseguibile rinominato viene rifiutato', async ({ request }) => {
  const token = await apiToken(request);
  const res = await request.post('/api/v1/documents', {
    headers: { Authorization: `Bearer ${token}` },
    multipart: { files: { name: 'fattura.pdf', mimeType: 'application/pdf', buffer: Buffer.from('MZ\x90\x00binario') } },
  });
  expect(res.status()).toBe(415);
});

test('RF-20/21/22 CRUD metadati e campi immutabili', async ({ request, page }) => {
  const token = await apiToken(request);
  const auth = { Authorization: `Bearer ${token}` };
  const doc = await uploadAndIndex(request, token, `meta-${Date.now()}.txt`, 'Documento per i metadati.');

  // RF-22: uploaded_by e created_at -> 422, valori invariati
  const before = await (await request.get(`/api/v1/documents/${doc.id}`, { headers: auth })).json();
  for (const body of [{ uploaded_by: '00000000-0000-0000-0000-000000000000' }, { created_at: '2000-01-01T00:00:00Z' }]) {
    const r = await request.patch(`/api/v1/documents/${doc.id}`, { headers: auth, data: body });
    expect(r.status()).toBe(422);
    expect((await r.json()).detail).toContain('non sono modificabili');
  }
  const after = await (await request.get(`/api/v1/documents/${doc.id}`, { headers: auth })).json();
  expect(after.uploaded_by).toBe(before.uploaded_by);
  expect(after.created_at).toBe(before.created_at);

  // RF-20: CRUD via API
  expect((await request.post(`/api/v1/documents/${doc.id}/metadata`, { headers: auth, data: { key: 'cliente', value: 'ACME' } })).status()).toBe(201);
  expect((await request.put(`/api/v1/documents/${doc.id}/metadata/cliente`, { headers: auth, data: { value: 'ACME S.p.A.' } })).ok()).toBeTruthy();
  const list = await (await request.get(`/api/v1/documents/${doc.id}/metadata`, { headers: auth })).json();
  expect(list).toEqual([expect.objectContaining({ key: 'cliente', value: 'ACME S.p.A.' })]);

  // RF-23: chi e quando
  expect(list[0].updated_by).toBeTruthy();
  expect(list[0].updated_at).toBeTruthy();

  // UI: il metadato appare nel dettaglio e si elimina
  await loginUi(page);
  await page.goto(`/documenti/${doc.id}`);
  await expect(page.getByText('cliente')).toBeVisible();
  await page.getByRole('button', { name: 'Elimina' }).last().click();
  await expect(page.getByText('Metadato eliminato')).toBeVisible();
});
