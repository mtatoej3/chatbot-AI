import { Button } from 'primereact/button';
import { confirmDialog } from 'primereact/confirmdialog';
import { InputText } from 'primereact/inputtext';
import { InputTextarea } from 'primereact/inputtextarea';
import { Panel } from 'primereact/panel';
import { ProgressSpinner } from 'primereact/progressspinner';
import { Tag } from 'primereact/tag';
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { listConversations } from '../api/conversations';
import {
  addMetadata,
  deleteDocument,
  deleteMetadata,
  downloadDocument,
  fetchDocumentBlob,
  getDocument,
  putMetadata,
  reindexDocument,
  suggestDocumentTags,
  updateDocument,
} from '../api/documents';
import { DocumentStatus } from '../components/DocumentStatus';
import { MetadataEditor } from '../components/MetadataEditor';
import { TagInput } from '../components/TagInput';
import type { Conversation, DocumentDetail } from '../types/api';
import { formatBytes, formatDateTime } from '../utils/format';
import { notifyError, notifySuccess } from '../utils/notify';

/** Dettaglio documento: anteprima, metadati di sistema e personalizzati, tag, chat collegate (RF-17..RF-23). */
export function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [tags, setTags] = useState<string[]>([]);
  const [suggested, setSuggested] = useState<string[]>([]);
  const [chats, setChats] = useState<Conversation[]>([]);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    const d = await getDocument(id);
    setDoc(d);
    setTitle(d.title);
    setDescription(d.description ?? '');
    setTags(d.tags);
    return d;
  }, [id]);

  useEffect(() => {
    if (!id) return;
    load().catch((err) => {
      notifyError(err);
      navigate('/documenti');
    });
    listConversations({ document_id: id, size: 50 })
      .then((r) => setChats(r.items))
      .catch(() => setChats([]));
  }, [id, load, navigate]);

  // Anteprima PDF nel browser
  useEffect(() => {
    if (!doc || doc.extension !== 'pdf') return;
    let url: string | null = null;
    fetchDocumentBlob(doc.id, false)
      .then((blob) => {
        url = URL.createObjectURL(blob);
        setPdfUrl(url);
      })
      .catch(() => setPdfUrl(null));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [doc?.id, doc?.extension]); // eslint-disable-line react-hooks/exhaustive-deps

  // Aggiorna lo stato durante l'indicizzazione
  useEffect(() => {
    if (!doc || (doc.status !== 'uploaded' && doc.status !== 'processing')) return;
    const t = setInterval(() => load().catch(() => undefined), 3000);
    return () => clearInterval(t);
  }, [doc, load]);

  if (!doc) {
    return (
      <div className="center">
        <ProgressSpinner />
      </div>
    );
  }

  const dirty =
    title !== doc.title || description !== (doc.description ?? '') || tags.join('|') !== doc.tags.join('|');

  const save = async () => {
    setSaving(true);
    try {
      await updateDocument(doc.id, { title: title.trim(), description: description || null, tags });
      await load();
      notifySuccess('Documento aggiornato');
    } catch (err) {
      notifyError(err);
    } finally {
      setSaving(false);
    }
  };

  const askTags = async () => {
    try {
      const r = await suggestDocumentTags(doc.id);
      setSuggested(r.tags.filter((t) => !tags.includes(t)));
      if (!r.tags.length) notifySuccess('Nessun nuovo tag suggerito');
    } catch (err) {
      notifyError(err);
    }
  };

  const metaAction = (fn: () => Promise<unknown>, ok: string) => async () => {
    try {
      await fn();
      await load();
      notifySuccess(ok);
    } catch (err) {
      notifyError(err);
      throw err;
    }
  };

  const remove = () =>
    confirmDialog({
      header: 'Eliminare il documento?',
      message: 'File, chunk ed embedding saranno rimossi definitivamente.',
      icon: 'pi pi-exclamation-triangle',
      acceptLabel: 'Elimina',
      rejectLabel: 'Annulla',
      acceptClassName: 'p-button-danger',
      accept: async () => {
        try {
          await deleteDocument(doc.id);
          notifySuccess('Documento eliminato');
          navigate('/documenti');
        } catch (err) {
          notifyError(err);
        }
      },
    });

  return (
    <section className="doc-detail">
      <header className="page-header">
        <div className="chat-title-row">
          <Button icon="pi pi-arrow-left" text rounded aria-label="Indietro" onClick={() => navigate('/documenti')} />
          <h2>{doc.title}</h2>
          <DocumentStatus status={doc.status} reason={doc.error_reason} />
        </div>
        <div className="row-actions">
          {doc.status === 'error' && (
            <Button
              label="Riprova indicizzazione"
              icon="pi pi-refresh"
              severity="warning"
              text
              onClick={() => reindexDocument(doc.id).then(load).catch(notifyError)}
            />
          )}
          <Button label="Scarica" icon="pi pi-download" text onClick={() => downloadDocument(doc).catch(notifyError)} />
          <Button label="Elimina" icon="pi pi-trash" severity="danger" text onClick={remove} />
        </div>
      </header>

      {doc.status === 'error' && doc.error_reason && (
        <div className="error-box">
          <i className="pi pi-exclamation-triangle" /> {doc.error_reason}
        </div>
      )}

      <div className="detail-grid">
        <div className="detail-main">
          <Panel header="Campi descrittivi">
            <div className="form-grid">
              <label className="field-label" htmlFor="doc-title">
                Titolo
              </label>
              <InputText id="doc-title" value={title} onChange={(e) => setTitle(e.target.value)} />
              <label className="field-label" htmlFor="doc-desc">
                Descrizione
              </label>
              <InputTextarea
                id="doc-desc"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                autoResize
                rows={3}
              />
              <label className="field-label" htmlFor="doc-tags">
                Tag
              </label>
              <div>
                <TagInput id="doc-tags" value={tags} onChange={setTags} />
                <div className="suggested">
                  <Button
                    label="Suggerisci tag con l'AI"
                    icon="pi pi-bolt"
                    size="small"
                    text
                    disabled={doc.status !== 'indexed'}
                    onClick={askTags}
                  />
                  {suggested.map((t) => (
                    <Tag
                      key={t}
                      value={`+ ${t}`}
                      severity="info"
                      className="clickable"
                      title="Aggiungi (poi salva per confermare)"
                      onClick={() => {
                        setTags((cur) => (cur.includes(t) ? cur : [...cur, t]));
                        setSuggested((s) => s.filter((x) => x !== t));
                      }}
                    />
                  ))}
                </div>
              </div>
            </div>
            <div className="form-actions">
              <Button label="Salva" icon="pi pi-check" onClick={save} disabled={!dirty || !title.trim()} loading={saving} />
            </div>
          </Panel>

          <Panel header="Metadati personalizzati" className="mt-3">
            <MetadataEditor
              items={doc.metadata}
              onAdd={(k, v) => metaAction(() => addMetadata(doc.id, k, v), 'Metadato aggiunto')()}
              onUpdate={(k, v) => metaAction(() => putMetadata(doc.id, k, v), 'Metadato aggiornato')()}
              onDelete={(k) => metaAction(() => deleteMetadata(doc.id, k), 'Metadato eliminato')()}
            />
          </Panel>

          <Panel header="Anteprima" className="mt-3">
            {pdfUrl ? (
              <iframe title="Anteprima PDF" src={pdfUrl} className="pdf-preview" />
            ) : doc.preview ? (
              <pre className="text-preview">{doc.preview}</pre>
            ) : (
              <p className="muted">Anteprima disponibile al termine dell'indicizzazione.</p>
            )}
          </Panel>
        </div>

        <aside className="detail-side">
          <Panel header="Metadati di sistema">
            <p className="muted small">Impostati dal sistema, in sola lettura.</p>
            <dl className="sys-meta">
              <dt>Caricato da</dt>
              <dd>
                <code>{doc.uploaded_by}</code>
              </dd>
              <dt>Data di creazione</dt>
              <dd>{formatDateTime(doc.created_at)}</dd>
              <dt>Ultima modifica</dt>
              <dd>
                {formatDateTime(doc.updated_at)}
                {doc.updated_by && (
                  <div className="muted small">
                    da <code>{doc.updated_by}</code>
                  </div>
                )}
              </dd>
              <dt>File</dt>
              <dd>{doc.filename}</dd>
              <dt>Tipo</dt>
              <dd>{doc.mime_type}</dd>
              <dt>Dimensione</dt>
              <dd>{formatBytes(doc.size_bytes)}</dd>
              <dt>SHA-256</dt>
              <dd>
                <code className="small break">{doc.sha256}</code>
              </dd>
              <dt>Chunk indicizzati</dt>
              <dd>{doc.chunk_count}</dd>
              <dt>Indicizzato il</dt>
              <dd>{formatDateTime(doc.indexed_at)}</dd>
            </dl>
          </Panel>
          <Panel header="Chat collegate" className="mt-3">
            {chats.length === 0 ? (
              <p className="muted small">Nessuna chat usa questo documento.</p>
            ) : (
              <ul className="plain-list">
                {chats.map((c) => (
                  <li key={c.id}>
                    <Link to={`/chat/${c.id}`}>
                      <i className="pi pi-comments" /> {c.title}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </aside>
      </div>
    </section>
  );
}
