import { useState } from 'react';
import { Link } from 'react-router-dom';

import type { Message, Source } from '../types/api';
import { formatDateTime } from '../utils/format';

function SourceItem({ source }: { source: Source }) {
  const [open, setOpen] = useState(false);
  const label = `${source.document_title}${source.page ? ` · p. ${source.page}` : ''} · passaggio ${
    source.chunk_index + 1
  }`;
  return (
    <li className={`source ${source.removed ? 'source-removed' : ''}`}>
      <span className="source-ref">[{source.ref}]</span>{' '}
      {source.removed ? (
        <span title="Il documento è stato eliminato">
          <s>{label}</s> <em>(documento rimosso)</em>
        </span>
      ) : (
        <Link to={`/documenti/${source.document_id}`}>{label}</Link>
      )}{' '}
      <button type="button" className="link-button" onClick={() => setOpen((o) => !o)}>
        {open ? 'nascondi estratto' : 'mostra estratto'}
      </button>
      {open && <blockquote className="source-excerpt">{source.excerpt}</blockquote>}
    </li>
  );
}

interface Props {
  message: Message;
  streaming?: boolean;
}

/** Messaggio della chat con fonti citate (RF-06, RF-10, RF-19). */
export function ChatMessage({ message, streaming }: Props) {
  const isUser = message.role === 'user';
  return (
    <div className={`chat-message ${isUser ? 'from-user' : 'from-assistant'}`} data-testid={`msg-${message.role}`}>
      <div className="chat-bubble">
        <div className="chat-content">
          {message.content}
          {streaming && <span className="cursor" aria-hidden />}
        </div>
        {!isUser && message.sources.length > 0 && (
          <div className="chat-sources">
            <strong>Fonti</strong>
            <ul>
              {message.sources.map((s) => (
                <SourceItem key={`${s.chunk_id}-${s.ref}`} source={s} />
              ))}
            </ul>
          </div>
        )}
        <div className="chat-meta">
          {formatDateTime(message.created_at)}
          {message.model && <> · {message.model}</>}
        </div>
      </div>
    </div>
  );
}
