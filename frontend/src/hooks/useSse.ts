import { useCallback, useEffect, useRef } from 'react';

import { errorMessage } from '../api/client';
import { sendMessageStream } from '../api/conversations';
import { useChatStore } from '../store/chat';
import type { Message, Source } from '../types/api';

interface Options {
  onError?: (message: string) => void;
  onFirstExchange?: () => void;
}

/** Invio di un messaggio con risposta in streaming SSE, aggiornando lo store della chat. */
export function useSse(conversationId: string | undefined, opts: Options = {}) {
  const abortRef = useRef<AbortController | null>(null);
  const optsRef = useRef(opts);
  optsRef.current = opts;
  const { addMessage, appendToken, setStreaming } = useChatStore.getState();

  useEffect(() => () => abortRef.current?.abort(), [conversationId]);

  const send = useCallback(
    async (content: string) => {
      if (!conversationId) return;
      const controller = new AbortController();
      abortRef.current = controller;
      const pendingId = `pending-${Date.now()}`;
      let sources: Source[] = [];
      setStreaming(true);
      addMessage({
        id: pendingId,
        conversation_id: conversationId,
        role: 'user',
        content,
        model: null,
        sources: [],
        created_at: new Date().toISOString(),
      });
      try {
        await sendMessageStream(
          conversationId,
          content,
          {
            onUserMessage: (m: Message) => useChatStore.getState().replaceMessage(pendingId, m),
            onSources: (s) => {
              sources = s;
            },
            onToken: (t) => appendToken(t),
            onDone: (assistant, suggestTitle) => {
              addMessage({ ...assistant, sources: assistant.sources?.length ? assistant.sources : sources });
              setStreaming(false);
              if (suggestTitle) optsRef.current.onFirstExchange?.();
            },
            onError: (p) => {
              setStreaming(false);
              optsRef.current.onError?.(p.detail || p.title);
            },
          },
          controller.signal,
        );
      } catch (err) {
        if ((err as Error).name !== 'AbortError') optsRef.current.onError?.(errorMessage(err));
      } finally {
        setStreaming(false);
      }
    },
    [conversationId, addMessage, appendToken, setStreaming],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  return { send, stop };
}
