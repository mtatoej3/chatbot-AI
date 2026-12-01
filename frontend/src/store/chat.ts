import { create } from 'zustand';

import type { Message } from '../types/api';

// Stato della chat corrente: messaggi caricati e testo in arrivo in streaming.
interface ChatState {
  conversationId: string | null;
  messages: Message[];
  streamingText: string;
  streaming: boolean;
  reset: (conversationId: string | null, messages?: Message[]) => void;
  addMessage: (m: Message) => void;
  replaceMessage: (id: string, m: Message) => void;
  appendToken: (t: string) => void;
  setStreaming: (s: boolean) => void;
}

export const useChatStore = create<ChatState>()((set) => ({
  conversationId: null,
  messages: [],
  streamingText: '',
  streaming: false,
  reset: (conversationId, messages = []) => set({ conversationId, messages, streamingText: '', streaming: false }),
  addMessage: (m) => set((s) => ({ messages: [...s.messages, m] })),
  replaceMessage: (id, m) => set((s) => ({ messages: s.messages.map((x) => (x.id === id ? m : x)) })),
  appendToken: (t) => set((s) => ({ streamingText: s.streamingText + t })),
  setStreaming: (streaming) => set(streaming ? { streaming, streamingText: '' } : { streaming }),
}));
