// Tipi delle API /api/v1 (allineati allo schema OpenAPI aggregato dal gateway: /api/v1/openapi.json)

export interface Page<T> {
  items: T[];
  page: number;
  size: number;
  total: number;
}

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail: string;
  errors?: { field: string; message: string }[];
}

export type Role = 'user' | 'admin';

export interface User {
  id: string;
  email: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Conversation {
  id: string;
  owner_id: string;
  title: string;
  category: string | null;
  archived: boolean;
  tags: string[];
  document_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface AttachedDocument {
  id: string;
  title: string;
  filename?: string | null;
  status?: DocumentStatus | null;
  removed: boolean;
}

export interface ConversationDetail extends Conversation {
  documents: AttachedDocument[];
  message_count: number;
}

export interface Source {
  ref: number;
  document_id: string;
  document_title: string;
  filename: string;
  chunk_id: string;
  chunk_index: number;
  page: number | null;
  score: number;
  excerpt: string;
  removed?: boolean;
}

export type MessageRole = 'user' | 'assistant' | 'system';

export interface Message {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string;
  model: string | null;
  sources: Source[];
  created_at: string;
}

export interface ConversationSuggestion {
  title: string;
  category: string;
  tags: string[];
}

export type DocumentStatus = 'uploaded' | 'processing' | 'indexed' | 'error';

export interface DocumentItem {
  id: string;
  filename: string;
  title: string;
  description: string | null;
  mime_type: string;
  extension: string;
  size_bytes: number;
  sha256: string;
  status: DocumentStatus;
  error_reason: string | null;
  chunk_count: number;
  tags: string[];
  uploaded_by: string;
  created_at: string;
  updated_by: string | null;
  updated_at: string | null;
  indexed_at: string | null;
}

export interface MetadataItem {
  key: string;
  value: string;
  updated_by: string;
  updated_at: string;
}

export interface DocumentDetail extends DocumentItem {
  metadata: MetadataItem[];
  preview: string | null;
}

export interface RejectedFile {
  filename: string;
  status: number;
  detail: string;
}

export interface UploadResult {
  documents: DocumentItem[];
  rejected: RejectedFile[];
}

export interface TagCount {
  tag: string;
  count: number;
  conversations: number;
  documents: number;
}

export type Scope = 'read' | 'write';

export interface ApiKey {
  id: string;
  name: string;
  key_prefix: string;
  scopes: Scope[];
  created_by: string;
  created_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
}

export interface ApiKeyCreated extends ApiKey {
  key: string;
}

export interface ModelsInfo {
  chat_model: string;
  embed_model: string;
  embed_dim: number;
  available: Record<string, boolean>;
  note: string;
}
