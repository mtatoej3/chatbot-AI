import { Tag } from 'primereact/tag';
import { Tooltip } from 'primereact/tooltip';
import { useId } from 'react';

import type { DocumentStatus as Status } from '../types/api';
import { STATUS_LABELS } from '../utils/format';

const SEVERITY: Record<Status, 'info' | 'warning' | 'success' | 'danger'> = {
  uploaded: 'info',
  processing: 'warning',
  indexed: 'success',
  error: 'danger',
};

const ICON: Record<Status, string> = {
  uploaded: 'pi pi-cloud-upload',
  processing: 'pi pi-spin pi-spinner',
  indexed: 'pi pi-check',
  error: 'pi pi-exclamation-triangle',
};

/** Stato di indicizzazione visibile all'utente (RF-15). */
export function DocumentStatus({ status, reason }: { status: Status; reason?: string | null }) {
  const id = `status-${useId().replace(/:/g, '')}`;
  return (
    <>
      <Tag id={id} value={STATUS_LABELS[status] ?? status} severity={SEVERITY[status]} icon={ICON[status]} />
      {status === 'error' && reason && <Tooltip target={`#${id}`} content={reason} position="top" />}
    </>
  );
}
