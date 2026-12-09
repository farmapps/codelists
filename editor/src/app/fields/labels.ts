/** "fertilizerType" → "Fertilizer type" */
export function humanize(name: string): string {
  const words = name.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Name of a code list entry in a language, falling back to the English name. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function entryName(value: any, lang?: string): string {
  const le = value?.listEntry;
  if (!le) return '';
  if (lang) {
    const loc = (le.localized ?? []).find((l: { lang: string }) => l.lang === lang);
    if (loc) return loc.name;
  }
  return le.name ?? '';
}
