import { Injectable, inject } from '@angular/core';
import { Lexicons, type LexiconDoc } from '@atproto/lexicon';
import { SettingsService } from '../settings';
import { resolvePds } from './did';

export interface LoadedLexicon {
  nsid: string;
  from: 'published' | 'bundled';
}

/**
 * Loads lexicon documents into one @atproto/lexicon `Lexicons` instance, following the
 * references to other lexicons.
 *
 * @atproto/lexicon-resolver needs node:dns, so it isn't used. The lexicon authority is
 * known, so a published lexicon is read as the schema record
 * at://<authority>/com.atproto.lexicon.schema/<nsid>. The copies in public/lexicons (from
 * scripts/dev-data.mjs) are the fallback.
 */
@Injectable({ providedIn: 'root' })
export class LexiconService {
  private settings = inject(SettingsService);
  readonly lexicons = new Lexicons();
  readonly loaded = new Map<string, LoadedLexicon>();
  private pending = new Map<string, Promise<void>>();
  private pds?: Promise<string>;

  /** Loads a lexicon and every lexicon it refers to. */
  ensure(nsid: string): Promise<void> {
    let p = this.pending.get(nsid);
    if (!p) {
      p = this.load(nsid);
      this.pending.set(nsid, p);
      p.catch(() => this.pending.delete(nsid));
    }
    return p;
  }

  private async load(nsid: string): Promise<void> {
    const { doc, from } = await this.fetchDoc(nsid);
    // Read the refs first: Lexicons.add() rewrites them in place to lex: URIs.
    const refs = [...externalRefs(doc)].filter((n) => n !== nsid);
    if (!this.lexicons.get(nsid)) this.lexicons.add(doc);
    this.loaded.set(nsid, { nsid, from });
    await Promise.all(refs.map((n) => this.ensure(n)));
  }

  private async fetchDoc(nsid: string): Promise<{ doc: LexiconDoc; from: LoadedLexicon['from'] }> {
    if (this.settings.settings().lexiconSource === 'published') {
      try {
        return { doc: await this.fetchPublished(nsid), from: 'published' };
      } catch (e) {
        console.warn(`lexicon ${nsid}: not published or not reachable, using the bundled copy`, e);
      }
    }
    const res = await fetch(`lexicons/${nsid}.json`);
    if (!res.ok) throw new Error(`lexicon ${nsid} not found`);
    return { doc: await res.json(), from: 'bundled' };
  }

  private async fetchPublished(nsid: string): Promise<LexiconDoc> {
    const authority = this.settings.settings().lexiconAuthority;
    const pds = await (this.pds ??= resolvePds(authority));
    const url = new URL('/xrpc/com.atproto.repo.getRecord', pds);
    url.search = new URLSearchParams({
      repo: authority,
      collection: 'com.atproto.lexicon.schema',
      rkey: nsid,
    }).toString();
    const res = await fetch(url);
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
    const { value } = await res.json();
    const { $type, ...doc } = value;
    return doc as LexiconDoc;
  }
}

/** The NSIDs referred to by `ref` and `refs` in a lexicon document. */
export function externalRefs(doc: unknown): Set<string> {
  const out = new Set<string>();
  const walk = (v: unknown) => {
    if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === 'object') {
      for (const [k, x] of Object.entries(v)) {
        if (k === 'ref' && typeof x === 'string') add(x);
        else if (k === 'refs' && Array.isArray(x)) x.forEach((r) => typeof r === 'string' && add(r));
        else walk(x);
      }
    }
  };
  const add = (ref: string) => {
    const nsid = ref.replace(/^lex:/, '').split('#')[0];
    if (nsid) out.add(nsid);
  };
  walk(doc);
  return out;
}
