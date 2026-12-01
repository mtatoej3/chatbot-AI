import { Button } from 'primereact/button';
import { Calendar } from 'primereact/calendar';
import { confirmDialog } from 'primereact/confirmdialog';
import { Column } from 'primereact/column';
import { DataTable } from 'primereact/datatable';
import { Dropdown } from 'primereact/dropdown';
import { InputText } from 'primereact/inputtext';
import { Panel } from 'primereact/panel';
import { Tag } from 'primereact/tag';
import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { deleteDocument, downloadDocument, listDocuments } from '../api/documents';
import { DocumentStatus } from '../components/DocumentStatus';
import { DocumentUpload } from '../components/DocumentUpload';
import { TagInput } from '../components/TagInput';
import type { DocumentItem, DocumentStatus as Status, Page } from '../types/api';
import { FILE_TYPES, STATUS_LABELS, formatBytes, formatDateTime, toIsoDate } from '../utils/format';
import { notifyError, notifySuccess } from '../utils/notify';

const STATUS_OPTIONS = Object.entries(STATUS_LABELS).map(([value, label]) => ({ value, label }));

/** Elenco documenti con filtri per tag, tipo, stato e data; upload (RF-14, RF-15, RF-16). */
export function DocumentsPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<Page<DocumentItem>>({ items: [], page: 1, size: 20, total: 0 });
  const [loading, setLoading] = useState(false);
  const [q, setQ] = useState('');
  const [tags, setTags] = useState<string[]>([]);
  const [type, setType] = useState<string | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [dates, setDates] = useState<(Date | null)[] | null>(null);
  const [page, setPage] = useState(1);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        setData(
          await listDocuments({
            q: q || undefined,
            tag: tags,
            type: type ?? undefined,
            status: status ?? undefined,
            date_from: toIsoDate(dates?.[0]),
            date_to: toIsoDate(dates?.[1] ?? dates?.[0]),
            page,
            size: 20,
          }),
        );
      } catch (err) {
        if (!silent) notifyError(err);
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [q, tags, type, status, dates, page],
  );

  useEffect(() => {
    const t = setTimeout(() => load(), 250);
    return () => clearTimeout(t);
  }, [load]);

  // Aggiorna lo stato mentre ci sono documenti in indicizzazione
  const pending = data.items.some((d) => d.status === 'uploaded' || d.status === 'processing');
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => load(true), 3000);
    return () => clearInterval(t);
  }, [pending, load]);

  const remove = (d: DocumentItem) =>
    confirmDialog({
      header: 'Eliminare il documento?',
      message: `«${d.title}» sarà eliminato con i suoi chunk ed embedding. Le chat che lo citano lo mostreranno come "documento rimosso".`,
      icon: 'pi pi-exclamation-triangle',
      acceptLabel: 'Elimina',
      rejectLabel: 'Annulla',
      acceptClassName: 'p-button-danger',
      accept: async () => {
        try {
          await deleteDocument(d.id);
          notifySuccess('Documento eliminato');
          load();
        } catch (err) {
          notifyError(err);
        }
      },
    });

  return (
    <section>
      <header className="page-header">
        <h2>Documenti</h2>
      </header>

      <Panel header="Carica documenti" toggleable collapsed={false} className="mb-3">
        <DocumentUpload onUploaded={() => (setPage(1), load())} />
      </Panel>

      <div className="filters">
        <span className="p-input-icon-left filter-grow">
          <i className="pi pi-search" />
          <InputText
            value={q}
            onChange={(e) => (setQ(e.target.value), setPage(1))}
            placeholder="Cerca per titolo o nome file"
            className="w-full"
          />
        </span>
        <div className="filter-tags">
          <TagInput value={tags} onChange={(t) => (setTags(t), setPage(1))} placeholder="Filtra per tag" />
        </div>
        <Dropdown
          value={type}
          options={FILE_TYPES.map((t) => ({ label: t.toUpperCase(), value: t }))}
          onChange={(e) => (setType(e.value), setPage(1))}
          placeholder="Tipo"
          showClear
        />
        <Dropdown
          value={status}
          options={STATUS_OPTIONS}
          onChange={(e) => (setStatus(e.value), setPage(1))}
          placeholder="Stato"
          showClear
        />
        <Calendar
          value={dates}
          onChange={(e) => (setDates(e.value as (Date | null)[] | null), setPage(1))}
          selectionMode="range"
          readOnlyInput
          showButtonBar
          placeholder="Caricati nel periodo"
          dateFormat="dd/mm/yy"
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
        onRowClick={(e) => navigate(`/documenti/${(e.data as DocumentItem).id}`)}
        rowClassName={() => 'clickable'}
        emptyMessage="Nessun documento"
      >
        <Column
          header="Titolo"
          body={(d: DocumentItem) => (
            <div>
              <div>{d.title}</div>
              <div className="muted small">{d.filename}</div>
            </div>
          )}
        />
        <Column header="Tipo" body={(d: DocumentItem) => d.extension.toUpperCase()} style={{ width: 80 }} />
        <Column header="Dimensione" body={(d: DocumentItem) => formatBytes(d.size_bytes)} style={{ width: 110 }} />
        <Column
          header="Stato"
          body={(d: DocumentItem) => <DocumentStatus status={d.status} reason={d.error_reason} />}
          style={{ width: 170 }}
        />
        <Column
          header="Tag"
          body={(d: DocumentItem) => (
            <div className="chips">
              {d.tags.map((t) => (
                <Tag key={t} value={t} rounded />
              ))}
            </div>
          )}
        />
        <Column header="Caricato" body={(d: DocumentItem) => formatDateTime(d.created_at)} style={{ width: 150 }} />
        <Column
          header=""
          style={{ width: 110 }}
          body={(d: DocumentItem) => (
            <div className="row-actions" onClick={(e) => e.stopPropagation()}>
              <Button
                icon="pi pi-download"
                text
                rounded
                tooltip="Scarica"
                aria-label="Scarica"
                onClick={() => downloadDocument(d).catch(notifyError)}
              />
              <Button
                icon="pi pi-trash"
                text
                rounded
                severity="danger"
                tooltip="Elimina"
                aria-label="Elimina"
                onClick={() => remove(d)}
              />
            </div>
          )}
        />
      </DataTable>
    </section>
  );
}
