import { Button } from 'primereact/button';
import { Chip } from 'primereact/chip';
import { Dialog } from 'primereact/dialog';
import { InputText } from 'primereact/inputtext';
import { InputTextarea } from 'primereact/inputtextarea';
import { MultiSelect } from 'primereact/multiselect';
import { ProgressSpinner } from 'primereact/progressspinner';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import {
  getConversation,
  loadAllMessages,
  setConversationDocuments,
  suggestConversation,
  updateConversation,
} from '../api/conversations';
import { listDocuments } from '../api/documents';
import { ChatMessage } from '../components/ChatMessage';
import { TagInput } from '../components/TagInput';
import { useSse } from '../hooks/useSse';
import { useChatStore } from '../store/chat';
import type { ConversationDetail, ConversationSuggestion, DocumentItem } from '../types/api';
import { notifyError, notifySuccess } from '../utils/notify';

/** Chat con streaming, storico persistente, documenti allegati (RAG), tag e categoria. */
export function ChatPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [input, setInput] = useState('');
  const [docsOpen, setDocsOpen] = useState(false);
  const [available, setAvailable] = useState<DocumentItem[]>([]);
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const [suggestion, setSuggestion] = useState<ConversationSuggestion | null>(null);
  const [editingTitle, setEditingTitle] = useState(false);
  const [title, setTitle] = useState('');
  const bottomRef = useRef<HTMLDivElement>(null);

  const messages = useChatStore((s) => s.messages);
  const streaming = useChatStore((s) => s.streaming);
  const streamingText = useChatStore((s) => s.streamingText);

  const reload = useCallback(async () => {
    if (!id) return;
    const detail = await getConversation(id);
    setConv(detail);
    setTitle(detail.title);
    return detail;
  }, [id]);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setLoading(true);
    useChatStore.getState().reset(id);
    Promise.all([reload(), loadAllMessages(id)])
      .then(([, msgs]) => {
        if (!cancelled) useChatStore.getState().reset(id, msgs);
      })
      .catch((err) => {
        notifyError(err);
        navigate('/chat');
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [id, reload, navigate]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, streamingText]);

  const { send, stop } = useSse(id, {
    onError: (msg) => notifyError(new Error(msg), 'Risposta non disponibile'),
    onFirstExchange: async () => {
      // RF-12: dopo il primo scambio l'AI propone titolo e categoria
      if (!id) return;
      try {
        setSuggestion(await suggestConversation(id));
      } catch {
        /* suggerimento facoltativo */
      }
    },
  });

  const submit = async () => {
    const text = input.trim();
    if (!text || streaming) return;
    setInput('');
    await send(text);
    reload().catch(() => undefined);
  };

  const patch = async (p: Parameters<typeof updateConversation>[1]) => {
    if (!id) return;
    try {
      await updateConversation(id, p);
      await reload();
    } catch (err) {
      notifyError(err);
    }
  };

  const openDocs = async () => {
    setSelectedDocs(conv?.documents.filter((d) => !d.removed).map((d) => d.id) ?? []);
    setDocsOpen(true);
    try {
      const res = await listDocuments({ status: 'indexed', size: 100 });
      setAvailable(res.items);
    } catch (err) {
      notifyError(err);
    }
  };

  const saveDocs = async () => {
    if (!id) return;
    try {
      await setConversationDocuments(id, selectedDocs);
      setDocsOpen(false);
      await reload();
      notifySuccess('Documenti allegati aggiornati');
    } catch (err) {
      notifyError(err);
    }
  };

  const acceptSuggestion = async () => {
    if (!suggestion || !conv) return;
    const tags = Array.from(new Set([...conv.tags, ...suggestion.tags]));
    await patch({ title: suggestion.title, category: suggestion.category, tags });
    setSuggestion(null);
  };

  if (loading || !conv) {
    return (
      <div className="center">
        <ProgressSpinner />
      </div>
    );
  }

  return (
    <section className="chat-page">
      <header className="chat-header">
        <div className="chat-title-row">
          <Button icon="pi pi-arrow-left" text rounded aria-label="Torna all'elenco" onClick={() => navigate('/chat')} />
          {editingTitle ? (
            <InputText
              value={title}
              autoFocus
              onChange={(e) => setTitle(e.target.value)}
              onBlur={() => {
                setEditingTitle(false);
                if (title.trim() && title !== conv.title) patch({ title: title.trim() });
              }}
              onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
            />
          ) : (
            <h2 className="chat-title" onClick={() => setEditingTitle(true)} title="Clic per rinominare">
              {conv.title} <i className="pi pi-pencil muted small" />
            </h2>
          )}
          {conv.archived && <Chip label="Archiviata" icon="pi pi-inbox" />}
          <span className="spacer" />
          <Button
            label={conv.archived ? 'Ripristina' : 'Archivia'}
            icon={conv.archived ? 'pi pi-replay' : 'pi pi-inbox'}
            text
            onClick={() => patch({ archived: !conv.archived })}
          />
        </div>
        <div className="chat-meta-row">
          <div className="meta-field">
            <span className="field-label">Categoria</span>
            <InputText
              defaultValue={conv.category ?? ''}
              key={conv.category ?? ''}
              placeholder="nessuna"
              onBlur={(e) => {
                const v = e.target.value.trim();
                if (v !== (conv.category ?? '')) patch({ category: v || null });
              }}
            />
          </div>
          <div className="meta-field grow">
            <span className="field-label">Tag</span>
            <TagInput value={conv.tags} onChange={(tags) => patch({ tags })} />
          </div>
        </div>
        <div className="attached">
          <span className="field-label">Documenti allegati</span>
          {conv.documents.length === 0 && <span className="muted small">nessuno: la chat non usa il RAG</span>}
          {conv.documents.map((d) =>
            d.removed ? (
              <Chip key={d.id} label="Documento rimosso" icon="pi pi-ban" className="chip-removed" />
            ) : (
              <Link key={d.id} to={`/documenti/${d.id}`}>
                <Chip label={d.title} icon="pi pi-file" />
              </Link>
            ),
          )}
          <Button label="Gestisci" icon="pi pi-paperclip" size="small" text onClick={openDocs} />
        </div>
      </header>

      <div className="chat-messages" aria-live="polite">
        {messages.length === 0 && !streaming && (
          <div className="empty-chat muted">
            <i className="pi pi-comments" />
            <p>Scrivi il primo messaggio. Allega documenti per ricevere risposte con le fonti citate.</p>
          </div>
        )}
        {messages.map((m) => (
          <ChatMessage key={m.id} message={m} />
        ))}
        {streaming && (
          <ChatMessage
            streaming
            message={{
              id: 'streaming',
              conversation_id: conv.id,
              role: 'assistant',
              content: streamingText || '…',
              model: null,
              sources: [],
              created_at: new Date().toISOString(),
            }}
          />
        )}
        <div ref={bottomRef} />
      </div>

      <footer className="chat-input">
        <InputTextarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          autoResize
          rows={2}
          placeholder="Scrivi un messaggio (Invio per inviare, Maiusc+Invio per andare a capo)"
          className="w-full"
          aria-label="Messaggio"
        />
        {streaming ? (
          <Button icon="pi pi-stop" severity="secondary" aria-label="Interrompi" onClick={stop} />
        ) : (
          <Button icon="pi pi-send" aria-label="Invia" onClick={submit} disabled={!input.trim()} />
        )}
      </footer>

      <Dialog
        header="Documenti allegati alla chat"
        visible={docsOpen}
        onHide={() => setDocsOpen(false)}
        style={{ width: 560 }}
        footer={
          <>
            <Button label="Annulla" text onClick={() => setDocsOpen(false)} />
            <Button label="Salva" icon="pi pi-check" onClick={saveDocs} />
          </>
        }
      >
        <p className="muted small">
          Le risposte useranno i contenuti di questi documenti e ne citeranno i passaggi. Sono elencati solo i
          documenti già indicizzati.
        </p>
        <MultiSelect
          value={selectedDocs}
          options={available}
          optionLabel="title"
          optionValue="id"
          onChange={(e) => setSelectedDocs(e.value)}
          filter
          display="chip"
          placeholder="Seleziona documenti"
          className="w-full"
          emptyMessage="Nessun documento indicizzato"
        />
      </Dialog>

      <Dialog
        header="Proposta dell'AI"
        visible={suggestion !== null}
        onHide={() => setSuggestion(null)}
        style={{ width: 480 }}
        footer={
          <>
            <Button label="Ignora" text onClick={() => setSuggestion(null)} />
            <Button label="Applica" icon="pi pi-check" onClick={acceptSuggestion} />
          </>
        }
      >
        {suggestion && (
          <div className="form-grid">
            <label className="field-label" htmlFor="sugg-title">
              Titolo
            </label>
            <InputText
              id="sugg-title"
              value={suggestion.title}
              onChange={(e) => setSuggestion({ ...suggestion, title: e.target.value })}
            />
            <label className="field-label" htmlFor="sugg-cat">
              Categoria
            </label>
            <InputText
              id="sugg-cat"
              value={suggestion.category}
              onChange={(e) => setSuggestion({ ...suggestion, category: e.target.value })}
            />
            <span className="field-label">Tag proposti</span>
            <TagInput value={suggestion.tags} onChange={(tags) => setSuggestion({ ...suggestion, tags })} />
          </div>
        )}
      </Dialog>
    </section>
  );
}
