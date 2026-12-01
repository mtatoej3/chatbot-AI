import type { TagCount } from '../types/api';
import { api, qs } from './client';

/** Tag esistenti (chat + documenti) con conteggio d'uso, per l'autocompletamento (RF-11). */
export const fetchTags = (q?: string, limit = 20) => api<TagCount[]>(`/tags${qs({ q, limit })}`);
