import type {
  Conversation,
  ConversationDetail,
  ConversationSuggestion,
  Message,
  Page,
  Problem,
  Source,
} from '../types/api';
import { api, apiFetch, qs } from './client';
import { readSse } from './sse';

export interface ConversationFilters {
  q?: string;
  tag?: string[];
  categoria?: string;
  da?: string;
  a?: string;
  archived?: boolean;
  document_id?: string;
  page?: number;
  size?: number;
}

export const listConversations = (f: ConversationFilters = {}) =>
  api<Page<Conversation>>(`/conversations${qs({ ...f })}`);

export const listCategories = () => api<string[]>('/conversations/categories');

export const createConversation = (body: { title?: string; tags?: string[]; document_ids?: string[] } = {}) =>
  api<Conversation>('/conversations', { method: 'POST', json: body });

export const getConversation = (id: string) => api<ConversationDetail>(`/conversations/${id}`);

export const updateConversation = (
  id: string,
  patch: { title?: string; category?: string | null; tags?: string[]; archived?: boolean },
) => api<Conversation>(`/conversations/${id}`, { method: 'PATCH', json: patch });

export const deleteConversation = (id: string) => api<void>(`/conversations/${id}`, { method: 'DELETE' });

export const setConversationDocuments = (id: string, documentIds: string[]) =>
  api<Conversation>(`/conversations/${id}/documents`, { method: 'PUT', json: { document_ids: documentIds } });

export const suggestConversation = (id: string) =>
  api<ConversationSuggestion>(`/conversations/${id}/suggest`, { method: 'POST' });

/** Carica tutto lo storico (pagine da 100, in ordine cronologico). */
export async function loadAllMessages(id: string): Promise<Message[]> {
  const all: Message[] = [];
  for (let page = 1; ; page++) {
    const res = await api<Page<Message>>(`/conversations/${id}/messages${qs({ page, size: 100 })}`);
    all.push(...res.items);
    if (all.length >= res.total || res.items.length === 0) break;
  }
  return all;
}

export interface StreamHandlers {
  onUserMessage?: (m: Message) => void;
  onSources?: (s: Source[]) => void;
  onToken?: (t: string) => void;
  onDone?: (assistant: Message, suggestTitle: boolean) => void;
  onError?: (p: Pick<Problem, 'status' | 'title' | 'detail'>) => void;
}

/** Invia un messaggio e riceve la risposta in streaming SSE, token per token (RF-05). */
export async function sendMessageStream(
  conversationId: string,
  content: string,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const res = await apiFetch(`/conversations/${conversationId}/messages`, {
    method: 'POST',
    json: { content },
    headers: { Accept: 'text/event-stream' },
    signal,
  });
  if (!res.body) throw new Error('Streaming non supportato dal browser');
  for await (const ev of readSse(res.body)) {
    const data = JSON.parse(ev.data);
    switch (ev.event) {
      case 'user_message':
        handlers.onUserMessage?.(data as Message);
        break;
      case 'sources':
        handlers.onSources?.(data as Source[]);
        break;
      case 'token':
        handlers.onToken?.((data as { content: string }).content);
        break;
      case 'done':
        handlers.onDone?.(data.assistant_message as Message, Boolean(data.suggest_title));
        break;
      case 'error':
        handlers.onError?.(data);
        break;
    }
  }
}
