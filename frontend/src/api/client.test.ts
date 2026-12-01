import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';

import { useAuthStore } from '../store/auth';
import { ApiError, api, qs } from './client';

const user = { id: 'u1', email: 'a@example.com', role: 'user', is_active: true, created_at: '2026-01-01T00:00:00Z' };

const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  useAuthStore.getState().logout();
});
afterAll(() => server.close());

describe('client API', () => {
  it('costruisce query string con parametri ripetuti', () => {
    expect(qs({ tag: ['a', 'b'], q: 'x', vuoto: '', nullo: null })).toBe('?tag=a&tag=b&q=x');
    expect(qs({})).toBe('');
  });

  it('invia il JWT e rinnova il token su 401 (RF-01)', async () => {
    useAuthStore.setState({ accessToken: 'vecchio', refreshToken: 'refresh', user: user as never });
    server.use(
      http.get('*/api/v1/tags', ({ request }) =>
        request.headers.get('Authorization') === 'Bearer nuovo'
          ? HttpResponse.json([{ tag: 'contratti', count: 2, conversations: 1, documents: 1 }])
          : HttpResponse.json({ status: 401, title: 'Non autenticato', detail: 'Token scaduto' }, { status: 401 }),
      ),
      http.post('*/api/v1/auth/refresh', () =>
        HttpResponse.json({ access_token: 'nuovo', refresh_token: 'r2', token_type: 'bearer', expires_in: 900, user }),
      ),
    );
    const tags = await api<{ tag: string }[]>('/tags');
    expect(tags[0].tag).toBe('contratti');
    expect(useAuthStore.getState().accessToken).toBe('nuovo');
  });

  it('converte gli errori Problem Details in ApiError (RF-22)', async () => {
    useAuthStore.setState({ accessToken: 't', refreshToken: null, user: user as never });
    server.use(
      http.patch('*/api/v1/documents/1', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Dati non validi',
            status: 422,
            detail: 'I campi uploaded_by sono impostati dal sistema e non sono modificabili',
          },
          { status: 422 },
        ),
      ),
    );
    await expect(api('/documents/1', { method: 'PATCH', json: { uploaded_by: 'x' } })).rejects.toBeInstanceOf(ApiError);
    await expect(api('/documents/1', { method: 'PATCH', json: {} })).rejects.toMatchObject({ status: 422 });
  });
});
