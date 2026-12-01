import { AutoComplete } from 'primereact/autocomplete';
import type { KeyboardEvent } from 'react';

import { useTags } from '../hooks/useTags';

interface Props {
  value: string[];
  onChange: (tags: string[]) => void;
  placeholder?: string;
  disabled?: boolean;
  id?: string;
}

const normalize = (t: string) => t.trim().toLowerCase().replace(/\s+/g, ' ');

/** Tag con autocompletamento dei tag esistenti (RF-11). Invio o virgola aggiungono il testo digitato. */
export function TagInput({ value, onChange, placeholder = 'Aggiungi tag…', disabled, id }: Props) {
  const { suggestions, search } = useTags();

  const add = (raw: string) => {
    const t = normalize(raw);
    if (t && t.length <= 64 && !value.includes(t)) onChange([...value, t]);
  };

  const onKeyUp = (e: KeyboardEvent<HTMLInputElement>) => {
    const input = e.target as HTMLInputElement;
    if (e.key === 'Enter' || e.key === ',') {
      add(input.value.replace(/,$/, ''));
      input.value = '';
    }
  };

  return (
    <AutoComplete
      inputId={id}
      multiple
      value={value}
      suggestions={suggestions}
      completeMethod={(e) => search(e.query, value)}
      onChange={(e) => onChange(((e.value as string[]) ?? []).map(normalize).filter(Boolean))}
      onKeyUp={onKeyUp}
      placeholder={value.length ? undefined : placeholder}
      disabled={disabled}
      className="w-full tag-input"
      pt={{ container: { className: 'w-full' } }}
      delay={200}
    />
  );
}
