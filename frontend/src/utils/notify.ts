import { createRef } from 'react';
import type { Toast } from 'primereact/toast';

import { errorMessage } from '../api/client';

export const toastRef = createRef<Toast>();

export function notifySuccess(summary: string, detail?: string) {
  toastRef.current?.show({ severity: 'success', summary, detail, life: 3000 });
}

export function notifyInfo(summary: string, detail?: string) {
  toastRef.current?.show({ severity: 'info', summary, detail, life: 4000 });
}

export function notifyError(err: unknown, summary = 'Errore') {
  toastRef.current?.show({ severity: 'error', summary, detail: errorMessage(err), life: 6000 });
}
