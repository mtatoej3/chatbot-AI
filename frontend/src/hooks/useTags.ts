import { useCallback, useState } from 'react';

import { fetchTags } from '../api/tags';

/** Suggerimenti per l'autocompletamento dei tag (RF-11). */
export function useTags() {
  const [suggestions, setSuggestions] = useState<string[]>([]);

  const search = useCallback(async (query: string, exclude: string[] = []) => {
    try {
      const rows = await fetchTags(query.trim().toLowerCase() || undefined, 15);
      const tags = rows.map((r) => r.tag).filter((t) => !exclude.includes(t));
      const typed = query.trim().toLowerCase();
      // Il testo digitato è sempre proponibile come nuovo tag
      if (typed && !tags.includes(typed) && !exclude.includes(typed)) tags.unshift(typed);
      setSuggestions(tags);
    } catch {
      setSuggestions(query.trim() ? [query.trim().toLowerCase()] : []);
    }
  }, []);

  return { suggestions, search };
}
