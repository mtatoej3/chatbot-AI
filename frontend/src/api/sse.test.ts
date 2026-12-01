import { describe, expect, it } from 'vitest';

import { parseSse, readSse } from './sse';

describe('parseSse (RF-05)', () => {
  it('estrae eventi completi e conserva il resto', () => {
    const { events, rest } = parseSse('event: token\ndata: {"content":"Ciao"}\n\nevent: tok');
    expect(events).toEqual([{ event: 'token', data: '{"content":"Ciao"}' }]);
    expect(rest).toBe('event: tok');
  });

  it('unisce più righe data e gestisce CRLF', () => {
    const { events } = parseSse('event: done\r\ndata: riga1\r\ndata: riga2\r\n\r\n');
    expect(events[0]).toEqual({ event: 'done', data: 'riga1\nriga2' });
  });

  it('legge uno stream suddiviso in frammenti arbitrari', async () => {
    const enc = new TextEncoder();
    const parts = ['event: token\nda', 'ta: {"content":"A"}\n', '\nevent: done\ndata: {}\n\n'];
    const stream = new ReadableStream<Uint8Array>({
      start(c) {
        parts.forEach((p) => c.enqueue(enc.encode(p)));
        c.close();
      },
    });
    const got = [];
    for await (const e of readSse(stream)) got.push(e.event);
    expect(got).toEqual(['token', 'done']);
  });
});
