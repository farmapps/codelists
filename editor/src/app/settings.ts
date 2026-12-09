import { Injectable, effect, signal } from '@angular/core';

export type DataSource = 'space' | 'bundled';
export type LexiconSource = 'published' | 'bundled';

export interface Settings {
  /** Where the records come from: the PDS space, or the copies in public/dev-records. */
  dataSource: DataSource;
  /** at:space/<did>/<spaceType>/<skey>. The space host is the PDS of <did>. */
  space: string;
  /** Repo inside the space whose records are shown: the space authority. */
  repo: string;
  /** Lexicons from the schema records of the lexicon authority, or the bundled copies. */
  lexiconSource: LexiconSource;
  lexiconAuthority: string;
}

export const SPACE_TYPE = 'nl.agroconnect.codelist.space';
export const PERMISSION_SET = 'nl.agroconnect.codelist.authManage';

/** Publishes the lexicons (ecrop.agroconnect.nl). */
const LEXICON_AUTHORITY = 'did:plc:nx3sjjz4dgur3lroujerlh3r';
/** Authority of the public-read member space with the code list records. */
const SPACE_AUTHORITY = 'did:plc:q3enoeuha5b2zx4p4atxtb7x';
const DEFAULTS: Settings = {
  dataSource: 'space',
  space: `at:space/${SPACE_AUTHORITY}/${SPACE_TYPE}/min`,
  repo: SPACE_AUTHORITY,
  lexiconSource: 'bundled',
  lexiconAuthority: LEXICON_AUTHORITY,
};
const KEY = 'codelist-editor.settings.v2';

@Injectable({ providedIn: 'root' })
export class SettingsService {
  readonly settings = signal<Settings>({ ...DEFAULTS, ...load() });

  constructor() {
    effect(() => localStorage.setItem(KEY, JSON.stringify(this.settings())));
  }

  update(patch: Partial<Settings>) {
    this.settings.update((s) => ({ ...s, ...patch }));
  }

  reset() {
    this.settings.set({ ...DEFAULTS });
  }
}

function load(): Partial<Settings> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}');
  } catch {
    return {};
  }
}
