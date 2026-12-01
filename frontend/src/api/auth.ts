import type { ApiKey, ApiKeyCreated, ModelsInfo, Page, Role, Scope, TokenResponse, User } from '../types/api';
import { api, qs } from './client';

export const login = (email: string, password: string) =>
  api<TokenResponse>('/auth/login', { method: 'POST', json: { email, password } });

export const me = () => api<User>('/auth/me');

// ---- amministrazione (ruolo admin)

export const listUsers = (page = 1, size = 50) => api<Page<User>>(`/users${qs({ page, size })}`);

export const createUser = (email: string, password: string, role: Role) =>
  api<User>('/users', { method: 'POST', json: { email, password, role } });

export const updateUser = (id: string, patch: { role?: Role; is_active?: boolean; password?: string }) =>
  api<User>(`/users/${id}`, { method: 'PATCH', json: patch });

export const listApiKeys = () => api<ApiKey[]>('/api-keys');

export const createApiKey = (name: string, scopes: Scope[]) =>
  api<ApiKeyCreated>('/api-keys', { method: 'POST', json: { name, scopes } });

export const revokeApiKey = (id: string) => api<void>(`/api-keys/${id}`, { method: 'DELETE' });

export const getModels = () => api<ModelsInfo>('/models');
