import { Button } from 'primereact/button';
import { InputText } from 'primereact/inputtext';
import { useEffect, useState } from 'react';

import type { MetadataItem } from '../types/api';
import { formatDateTime } from '../utils/format';

interface Props {
  items: MetadataItem[];
  onAdd: (key: string, value: string) => Promise<void>;
  onUpdate: (key: string, value: string) => Promise<void>;
  onDelete: (key: string) => Promise<void>;
}

const KEY_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;

/** CRUD dei metadati personalizzati chiave-valore (RF-20). */
export function MetadataEditor({ items, onAdd, onUpdate, onDelete }: Props) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [newKey, setNewKey] = useState('');
  const [newValue, setNewValue] = useState('');
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    setDrafts(Object.fromEntries(items.map((m) => [m.key, m.value])));
  }, [items]);

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try {
      await fn();
    } finally {
      setBusy(null);
    }
  };

  const keyValid = KEY_RE.test(newKey);

  return (
    <div className="metadata-editor">
      <table className="meta-table">
        <thead>
          <tr>
            <th>Chiave</th>
            <th>Valore</th>
            <th>Ultima modifica</th>
            <th aria-label="Azioni" />
          </tr>
        </thead>
        <tbody>
          {items.length === 0 && (
            <tr>
              <td colSpan={4} className="muted">
                Nessun metadato personalizzato
              </td>
            </tr>
          )}
          {items.map((m) => {
            const changed = drafts[m.key] !== undefined && drafts[m.key] !== m.value;
            return (
              <tr key={m.key}>
                <td>
                  <code>{m.key}</code>
                </td>
                <td>
                  <InputText
                    value={drafts[m.key] ?? ''}
                    onChange={(e) => setDrafts((d) => ({ ...d, [m.key]: e.target.value }))}
                    className="w-full"
                    aria-label={`Valore di ${m.key}`}
                  />
                </td>
                <td className="muted small">{formatDateTime(m.updated_at)}</td>
                <td className="actions">
                  <Button
                    icon="pi pi-check"
                    rounded
                    text
                    disabled={!changed}
                    loading={busy === m.key}
                    aria-label="Salva"
                    tooltip="Salva"
                    onClick={() => run(m.key, () => onUpdate(m.key, drafts[m.key]))}
                  />
                  <Button
                    icon="pi pi-trash"
                    rounded
                    text
                    severity="danger"
                    aria-label="Elimina"
                    tooltip="Elimina"
                    onClick={() => run(m.key, () => onDelete(m.key))}
                  />
                </td>
              </tr>
            );
          })}
          <tr>
            <td>
              <InputText
                value={newKey}
                onChange={(e) => setNewKey(e.target.value)}
                placeholder="chiave"
                className={`w-full ${newKey && !keyValid ? 'p-invalid' : ''}`}
                aria-label="Nuova chiave"
              />
            </td>
            <td>
              <InputText
                value={newValue}
                onChange={(e) => setNewValue(e.target.value)}
                placeholder="valore"
                className="w-full"
                aria-label="Nuovo valore"
              />
            </td>
            <td />
            <td className="actions">
              <Button
                icon="pi pi-plus"
                rounded
                disabled={!keyValid}
                loading={busy === '__new__'}
                aria-label="Aggiungi metadato"
                tooltip="Aggiungi"
                onClick={() =>
                  run('__new__', async () => {
                    await onAdd(newKey, newValue);
                    setNewKey('');
                    setNewValue('');
                  })
                }
              />
            </td>
          </tr>
        </tbody>
      </table>
      <small className="muted">
        Chiavi: lettere, numeri, «_», «.», «-». I campi di sistema (autore, data di creazione) non sono modificabili.
      </small>
    </div>
  );
}
