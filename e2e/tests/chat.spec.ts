import { expect, test } from '@playwright/test';

import { apiToken, loginUi, uploadAndIndex } from './helpers';

const DOC_TEXT = `Contratto di fornitura Orione.
Articolo 7 - Penali. In caso di ritardo nella consegna il fornitore paga una penale
pari al 3 per cento del valore dell'ordine per ogni settimana di ritardo.
Articolo 8 - Foro competente. Per ogni controversia è competente il foro di Bologna.`;

test('RF-10 chat con documento allegato: risposta con fonti citate', async ({ request }) => {
  const token = await apiToken(request);
  const auth = { Authorization: `Bearer ${token}` };
  const doc = await uploadAndIndex(request, token, `orione-${Date.now()}.txt`, DOC_TEXT);

  const conv = await (
    await request.post('/api/v1/conversations', { headers: auth, data: { title: 'E2E RAG', document_ids: [doc.id] } })
  ).json();

  const res = await request.post(`/api/v1/conversations/${conv.id}/messages`, {
    headers: { ...auth, Accept: 'application/json' },
    data: { content: 'Qual è la penale per ritardo prevista dal contratto Orione?' },
    timeout: 300_000,
  });
  expect(res.ok()).toBeTruthy();
  const body = await res.json();
  // Struttura, non testo esatto (§8): almeno un riferimento a documento e chunk
  expect(body.assistant_message.content.length).toBeGreaterThan(0);
  expect(body.assistant_message.model).toBeTruthy();
  expect(body.assistant_message.sources.length).toBeGreaterThan(0);
  expect(body.assistant_message.sources[0]).toMatchObject({ document_id: doc.id });
  expect(body.assistant_message.sources[0].chunk_id).toBeTruthy();

  // RF-06/07: storico salvato in ordine
  const hist = await (await request.get(`/api/v1/conversations/${conv.id}/messages`, { headers: auth })).json();
  expect(hist.items.map((m: { role: string }) => m.role)).toEqual(['user', 'assistant']);

  // RF-19: documento eliminato -> la chat lo mostra come rimosso
  expect((await request.delete(`/api/v1/documents/${doc.id}`, { headers: auth })).status()).toBe(204);
  const detail = await (await request.get(`/api/v1/conversations/${conv.id}`, { headers: auth })).json();
  expect(detail.documents[0].removed).toBe(true);
  const hist2 = await (await request.get(`/api/v1/conversations/${conv.id}/messages`, { headers: auth })).json();
  expect(hist2.items[1].sources[0].removed).toBe(true);
});

test('RF-05/07 streaming nella UI e chat riaperta dopo il riavvio della sessione', async ({ page, browser }) => {
  await loginUi(page);
  await page.getByRole('button', { name: 'Nuova chat' }).click();
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}/);
  const url = page.url();

  await page.getByLabel('Messaggio').fill('Rispondi solo con la parola: ciao');
  await page.getByLabel('Messaggio').press('Enter');
  await expect(page.getByTestId('msg-user')).toHaveCount(1);
  await expect(page.getByTestId('msg-assistant')).toHaveCount(1, { timeout: 240_000 });
  await expect(page.getByRole('button', { name: 'Invia' })).toBeVisible({ timeout: 240_000 });

  // Nuovo contesto del browser con la stessa sessione salvata: i messaggi restano in ordine
  const state = await page.context().storageState();
  const ctx = await browser.newContext({ storageState: state });
  const page2 = await ctx.newPage();
  await page2.goto(url);
  await expect(page2.getByTestId('msg-user')).toHaveCount(1);
  await expect(page2.getByTestId('msg-assistant')).toHaveCount(1);
  await ctx.close();
});

test('RF-25 un sistema esterno usa le API con API key e scope', async ({ request }) => {
  const token = await apiToken(request);
  const auth = { Authorization: `Bearer ${token}` };
  const key = await (
    await request.post('/api/v1/api-keys', { headers: auth, data: { name: `e2e-${Date.now()}`, scopes: ['read'] } })
  ).json();
  expect(key.key).toMatch(/^pak_/);

  const ro = { 'X-API-Key': key.key };
  expect((await request.get('/api/v1/conversations', { headers: ro })).ok()).toBeTruthy();
  // scope solo lettura -> scrittura negata
  expect((await request.post('/api/v1/conversations', { headers: ro, data: {} })).status()).toBe(403);

  // revoca
  expect((await request.delete(`/api/v1/api-keys/${key.id}`, { headers: auth })).status()).toBe(204);
});
