import { Button } from 'primereact/button';
import { FileUpload, type FileUploadHandlerEvent } from 'primereact/fileupload';
import { InputText } from 'primereact/inputtext';
import { useRef, useState } from 'react';

import { uploadDocuments } from '../api/documents';
import type { UploadResult } from '../types/api';
import { notifyError, notifyInfo, notifySuccess } from '../utils/notify';
import { TagInput } from './TagInput';

const MAX_MB = 20;

interface MetaRow {
  key: string;
  value: string;
}

/** Caricamento di uno o più file con tag e metadati iniziali (RF-14). */
export function DocumentUpload({ onUploaded }: { onUploaded: (r: UploadResult) => void }) {
  const uploader = useRef<FileUpload>(null);
  const [tags, setTags] = useState<string[]>([]);
  const [meta, setMeta] = useState<MetaRow[]>([]);
  const [busy, setBusy] = useState(false);

  const handler = async (e: FileUploadHandlerEvent) => {
    setBusy(true);
    try {
      const metadata = Object.fromEntries(meta.filter((m) => m.key.trim()).map((m) => [m.key.trim(), m.value]));
      const result = await uploadDocuments(e.files, { tags, metadata });
      if (result.documents.length) {
        notifySuccess(
          `${result.documents.length} file caricati`,
          "L'indicizzazione prosegue in background",
        );
      }
      result.rejected.forEach((r) => notifyInfo(`Scartato: ${r.filename}`, r.detail));
      uploader.current?.clear();
      onUploaded(result);
    } catch (err) {
      notifyError(err, 'Caricamento non riuscito');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="upload-panel">
      <div className="upload-options">
        <label className="field-label" htmlFor="upload-tags">
          Tag iniziali
        </label>
        <TagInput id="upload-tags" value={tags} onChange={setTags} />
        <div className="field-label">Metadati iniziali</div>
        {meta.map((row, i) => (
          <div className="meta-row" key={i}>
            <InputText
              placeholder="chiave"
              value={row.key}
              onChange={(e) => setMeta((m) => m.map((r, j) => (j === i ? { ...r, key: e.target.value } : r)))}
            />
            <InputText
              placeholder="valore"
              value={row.value}
              onChange={(e) => setMeta((m) => m.map((r, j) => (j === i ? { ...r, value: e.target.value } : r)))}
            />
            <Button
              icon="pi pi-times"
              text
              rounded
              aria-label="Rimuovi"
              onClick={() => setMeta((m) => m.filter((_, j) => j !== i))}
            />
          </div>
        ))}
        <Button
          label="Aggiungi metadato"
          icon="pi pi-plus"
          text
          size="small"
          onClick={() => setMeta((m) => [...m, { key: '', value: '' }])}
        />
      </div>
      <FileUpload
        ref={uploader}
        name="files"
        multiple
        customUpload
        uploadHandler={handler}
        accept=".pdf,.docx,.txt,.md,.csv"
        maxFileSize={MAX_MB * 1024 * 1024}
        disabled={busy}
        chooseLabel="Scegli file"
        uploadLabel="Carica"
        cancelLabel="Annulla"
        invalidFileSizeMessageSummary="{0}: dimensione non valida, "
        invalidFileSizeMessageDetail={`massimo ${MAX_MB} MB.`}
        emptyTemplate={
          <p className="muted m-0">
            Trascina qui i file oppure usa «Scegli file». Formati: PDF, DOCX, TXT, MD, CSV — max {MAX_MB} MB.
          </p>
        }
      />
    </div>
  );
}
