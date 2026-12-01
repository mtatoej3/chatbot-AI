import type { DocumentDetail, DocumentItem, DocumentStatus, MetadataItem, Page, UploadResult } from '../types/api';
import { api, apiFetch, qs } from './client';

export interface DocumentFilters {
  q?: string;
  tag?: string[];
  type?: string;
  status?: DocumentStatus;
  date_from?: string;
  date_to?: string;
  ids?: string[];
  page?: number;
  size?: number;
}

export const listDocuments = (f: DocumentFilters = {}) => api<Page<DocumentItem>>(`/documents${qs({ ...f })}`);

export const getDocument = (id: string) => api<DocumentDetail>(`/documents/${id}`);

export function uploadDocuments(
  files: File[],
  opts: { tags?: string[]; metadata?: Record<string, string>; title?: string; description?: string } = {},
) {
  const form = new FormData();
  files.forEach((f) => form.append('files', f, f.name));
  if (opts.tags?.length) form.append('tags', JSON.stringify(opts.tags));
  if (opts.metadata && Object.keys(opts.metadata).length) form.append('metadata', JSON.stringify(opts.metadata));
  if (opts.title) form.append('title', opts.title);
  if (opts.description) form.append('description', opts.description);
  return api<UploadResult>('/documents', { method: 'POST', body: form });
}

export const updateDocument = (
  id: string,
  patch: { title?: string; description?: string | null; tags?: string[] },
) => api<DocumentItem>(`/documents/${id}`, { method: 'PATCH', json: patch });

export const deleteDocument = (id: string) => api<void>(`/documents/${id}`, { method: 'DELETE' });

export const reindexDocument = (id: string) => api<DocumentItem>(`/documents/${id}/reindex`, { method: 'POST' });

export const suggestDocumentTags = (id: string) =>
  api<{ tags: string[] }>(`/documents/${id}/suggest-tags`, { method: 'POST' });

export async function fetchDocumentBlob(id: string, download = false): Promise<Blob> {
  const res = await apiFetch(`/documents/${id}/content${qs({ download })}`);
  return res.blob();
}

export async function downloadDocument(doc: Pick<DocumentItem, 'id' | 'filename'>): Promise<void> {
  const blob = await fetchDocumentBlob(doc.id, true);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = doc.filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

// ---- metadati personalizzati (RF-20)

export const listMetadata = (id: string) => api<MetadataItem[]>(`/documents/${id}/metadata`);

export const addMetadata = (id: string, key: string, value: string) =>
  api<MetadataItem>(`/documents/${id}/metadata`, { method: 'POST', json: { key, value } });

export const putMetadata = (id: string, key: string, value: string) =>
  api<MetadataItem>(`/documents/${id}/metadata/${encodeURIComponent(key)}`, { method: 'PUT', json: { value } });

export const deleteMetadata = (id: string, key: string) =>
  api<void>(`/documents/${id}/metadata/${encodeURIComponent(key)}`, { method: 'DELETE' });
