import { addLocale, locale } from 'primereact/api';

/** Interfaccia in italiano (RNF-17): calendari, filtri e messaggi dei componenti PrimeReact. */
export function setupItalianLocale() {
  addLocale('it', {
    firstDayOfWeek: 1,
    dayNames: ['domenica', 'lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato'],
    dayNamesShort: ['dom', 'lun', 'mar', 'mer', 'gio', 'ven', 'sab'],
    dayNamesMin: ['D', 'L', 'M', 'M', 'G', 'V', 'S'],
    monthNames: [
      'gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno',
      'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre',
    ],
    monthNamesShort: ['gen', 'feb', 'mar', 'apr', 'mag', 'giu', 'lug', 'ago', 'set', 'ott', 'nov', 'dic'],
    today: 'Oggi',
    clear: 'Cancella',
    accept: 'Sì',
    reject: 'No',
    choose: 'Scegli',
    upload: 'Carica',
    cancel: 'Annulla',
    emptyMessage: 'Nessun risultato',
    emptyFilterMessage: 'Nessun risultato',
    weak: 'Debole',
    medium: 'Media',
    strong: 'Forte',
    passwordPrompt: 'Inserisci una password',
  });
  locale('it');
}
