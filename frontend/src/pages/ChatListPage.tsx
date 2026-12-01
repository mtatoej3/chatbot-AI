import { Button } from 'primereact/button';
import { Calendar } from 'primereact/calendar';
import { confirmDialog } from 'primereact/confirmdialog';
import { Column } from 'primereact/column';
import { DataTable } from 'primereact/datatable';
import { Dialog } from 'primereact/dialog';
import { Dropdown } from 'primereact/dropdown';
import { InputText } from 'primereact/inputtext';
import { SelectButton } from 'primereact/selectbutton';
import { Tag } from 'primereact/tag';
import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import {
  createConversation,
  deleteConversation,
  listCategories,
  listConversations,
  updateConversation,
} from '../api/conversations';
import { TagInput } from '../components/TagInput';
import type { Conversation, Page } from '../types/api';
import { formatDateTime, toIsoDate } from '../utils/format';
import { notifyError, notifySuccess } from '../utils/notify';

type ArchiveFilter = 'attive' | 'archiviate' | 'tutte';
const ARCHIVE_OPTIONS = [
  { label: 'Attive', value: 'attive' },
  { label: 'Archiviate', value: 'archiviate' },
  { label: 'Tutte', value: 'tutte' },
];

/** Elenco e ricerca delle chat con filtri per tag, categoria e data (RF-08, RF-09). */
export function ChatListPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<Page<Conversation>>({ items: [], page: 1, size: 20, total: 0 });
  const [loading, setLoading] = useState(false);
  const [q, setQ] = useState('');
  const [tags, setTags] = useState<string[]>([]);
  const [category, setCategory] = useState<string | null>(null);
  const [categories, setCategories] = useState<string[]>([]);
  const [dates, setDates] = useState<(Date | null)[] | null>(null);
  const [archive, setArchive] = useState<ArchiveFilter>('attive');
  const [page, setPage] = useState(1);
  const [rename, setRename] = useState<Conversation | null>(null);
  const [newTitle, setNewTitle] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(
        await listConversations({
          q: q || undefined,
          tag: tags,
          categoria: category ?? undefined,
          da: toIsoDate(dates?.[0]),
          a: toIsoDate(dates?.[1] ?? dates?.[0]),
          archived: archive === 'tutte' ? undefined : archive === 'archiviate',
          page,
          size: 20,
        }),
      );
    } catch (err) {
      notifyError(err);
    } finally {
      setLoading(false);
    }
  }, [q, tags, category, dates, archive, page]);

  useEffect(() => {
    const t = setTimeout(load, 250);
    return () => clearTimeout(t);
  }, [load]);

  useEffect(() => {
    listCategories().then(setCategories).catch(() => setCategories([]));
  }, []);

  const newChat = async () => {
    try {
      const c = await createConversation();
      navigate(`/chat/${c.id}`);
    } catch (err) {
      notifyError(err);
    }
  };

  const toggleArchive = async (c: Conversation) => {
    try {
      await updateConversation(c.id, { archived: !c.archived });
      notifySuccess(c.archived ? 'Chat ripristinata' : 'Chat archiviata');
      load();
    } catch (err) {
      notifyError(err);
    }
  };

  const remove = (c: Conversation) =>
    confirmDialog({
      header: 'Eliminare la chat?',
      message: `«${c.title}» e tutti i suoi messaggi saranno eliminati definitivamente.`,
      icon: 'pi pi-exclamation-triangle',
      acceptLabel: 'Elimina',
      rejectLabel: 'Annulla',
      acceptClassName: 'p-button-danger',
      accept: async () => {
        try {
          await deleteConversation(c.id);
          notifySuccess('Chat eliminata');
          load();
        } catch (err) {
          notifyError(err);
        }
      },
    });

  const saveTitle = async () => {
    if (!rename || !newTitle.trim()) return;
    try {
      await updateConversation(rename.id, { title: newTitle.trim() });
      setRename(null);
      load();
    } catch (err) {
      notifyError(err);
    }
  };

  return (
    <section>
      <header className="page-header">
        <h2>Chat</h2>
        <Button label="Nuova chat" icon="pi pi-plus" onClick={newChat} />
      </header>

      <div className="filters">
        <span className="p-input-icon-left filter-grow">
          <i className="pi pi-search" />
          <InputText
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Cerca nel titolo e nei messaggi"
            className="w-full"
          />
        </span>
        <div className="filter-tags">
          <TagInput value={tags} onChange={(t) => (setTags(t), setPage(1))} placeholder="Filtra per tag" />
        </div>
        <Dropdown
          value={category}
          options={categories}
          onChange={(e) => (setCategory(e.value), setPage(1))}
          placeholder="Categoria"
          showClear
        />
        <Calendar
          value={dates}
          onChange={(e) => (setDates(e.value as (Date | null)[] | null), setPage(1))}
          selectionMode="range"
          readOnlyInput
          showButtonBar
          placeholder="Periodo"
          dateFormat="dd/mm/yy"
        />
        <SelectButton
          value={archive}
          options={ARCHIVE_OPTIONS}
          onChange={(e) => e.value && (setArchive(e.value), setPage(1))}
        />
      </div>

      <DataTable
        value={data.items}
        lazy
        paginator
        rows={20}
        first={(page - 1) * 20}
        totalRecords={data.total}
        onPage={(e) => setPage((e.page ?? 0) + 1)}
        loading={loading}
        dataKey="id"
        selectionMode="single"
        onRowClick={(e) => navigate(`/chat/${(e.data as Conversation).id}`)}
        rowClassName={() => 'clickable'}
        emptyMessage="Nessuna chat trovata"
      >
        <Column
          header="Titolo"
          body={(c: Conversation) => (
            <span>
              {c.archived && <i className="pi pi-inbox muted" title="Archiviata" />} {c.title}
            </span>
          )}
        />
        <Column header="Categoria" body={(c: Conversation) => c.category ?? <span className="muted">—</span>} />
        <Column
          header="Tag"
          body={(c: Conversation) => (
            <div className="chips">
              {c.tags.map((t) => (
                <Tag key={t} value={t} rounded />
              ))}
            </div>
          )}
        />
        <Column header="Aggiornata" body={(c: Conversation) => formatDateTime(c.updated_at)} style={{ width: 160 }} />
        <Column
          header=""
          style={{ width: 150 }}
          body={(c: Conversation) => (
            <div className="row-actions" onClick={(e) => e.stopPropagation()}>
              <Button
                icon="pi pi-pencil"
                text
                rounded
                tooltip="Rinomina"
                aria-label="Rinomina"
                onClick={() => (setRename(c), setNewTitle(c.title))}
              />
              <Button
                icon={c.archived ? 'pi pi-replay' : 'pi pi-inbox'}
                text
                rounded
                tooltip={c.archived ? 'Ripristina' : 'Archivia'}
                aria-label={c.archived ? 'Ripristina' : 'Archivia'}
                onClick={() => toggleArchive(c)}
              />
              <Button
                icon="pi pi-trash"
                text
                rounded
                severity="danger"
                tooltip="Elimina"
                aria-label="Elimina"
                onClick={() => remove(c)}
              />
            </div>
          )}
        />
      </DataTable>

      <Dialog
        header="Rinomina chat"
        visible={rename !== null}
        onHide={() => setRename(null)}
        style={{ width: 420 }}
        footer={
          <>
            <Button label="Annulla" text onClick={() => setRename(null)} />
            <Button label="Salva" icon="pi pi-check" onClick={saveTitle} disabled={!newTitle.trim()} />
          </>
        }
      >
        <InputText
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          className="w-full"
          autoFocus
          onKeyDown={(e) => e.key === 'Enter' && saveTitle()}
        />
      </Dialog>
    </section>
  );
}
