import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import type { Message } from '../types/api';
import { ChatMessage } from './ChatMessage';
import { DocumentStatus } from './DocumentStatus';

describe('DocumentStatus (RF-15)', () => {
  it.each([
    ['uploaded', 'Caricato'],
    ['processing', 'In elaborazione'],
    ['indexed', 'Indicizzato'],
    ['error', 'Errore'],
  ] as const)('mostra lo stato %s in italiano', (status, label) => {
    render(<DocumentStatus status={status} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });
});

describe('ChatMessage (RF-10, RF-19)', () => {
  const base: Message = {
    id: 'm1',
    conversation_id: 'c1',
    role: 'assistant',
    content: 'La penale è del 2% [Fonte 1].',
    model: 'llama3.1:8b',
    created_at: '2026-12-01T10:00:00Z',
    sources: [
      {
        ref: 1,
        document_id: 'd1',
        document_title: 'Contratto quadro',
        filename: 'contratto.pdf',
        chunk_id: 'k1',
        chunk_index: 3,
        page: 2,
        score: 0.82,
        excerpt: 'penale pari al 2%',
      },
    ],
  };

  it('cita documento e passaggio', () => {
    render(
      <MemoryRouter>
        <ChatMessage message={base} />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Contratto quadro · p\. 2 · passaggio 4/)).toBeInTheDocument();
    expect(screen.getByRole('link')).toHaveAttribute('href', '/documenti/d1');
  });

  it('mostra "documento rimosso" se il documento è stato eliminato', () => {
    const removed = { ...base, sources: [{ ...base.sources[0], removed: true }] };
    render(
      <MemoryRouter>
        <ChatMessage message={removed} />
      </MemoryRouter>,
    );
    expect(screen.getByText('(documento rimosso)')).toBeInTheDocument();
    expect(screen.queryByRole('link')).toBeNull();
  });
});
