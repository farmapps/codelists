import { Injectable, inject, signal } from '@angular/core';
import { Agent } from '@atproto/api';
import { SettingsService } from '../settings';
import { SpaceCredentialService } from './space-credential.service';

export interface SpaceRecord {
  collection: string;
  rkey: string;
  cid: string;
  value: Record<string, unknown>;
}

export interface LoadState {
  loading: boolean;
  loaded: number;
  error?: string;
}

/**
 * Reads the records of one repo in the space: com.atproto.space.listRecords at the space
 * host, with a space credential (no login needed for a public-read space). With data
 * source "bundled", reads public/dev-records instead.
 *
 * A collection is loaded completely (1,000 per call) and kept for the session.
 */
@Injectable({ providedIn: 'root' })
export class RecordService {
  private credentials = inject(SpaceCredentialService);
  private settings = inject(SettingsService);
  private cache = new Map<string, Promise<SpaceRecord[]>>();
  readonly state = signal<Record<string, LoadState>>({});

  list(collection: string): Promise<SpaceRecord[]> {
    let p = this.cache.get(collection);
    if (!p) {
      p = this.load(collection);
      this.cache.set(collection, p);
      p.catch((e) => {
        this.cache.delete(collection);
        this.setState(collection, { loading: false, loaded: 0, error: errorText(e) });
      });
    }
    return p;
  }

  async get(collection: string, rkey: string): Promise<SpaceRecord | undefined> {
    return (await this.list(collection)).find((r) => r.rkey === rkey);
  }

  /** Forgets the loaded records, e.g. after changing settings or logging in. */
  clear() {
    this.cache.clear();
    this.state.set({});
  }

  /** Checks read access: a credential and one record. */
  async checkAccess(): Promise<string> {
    const { space, repo } = this.settings.settings();
    const host = await this.credentials.host(space);
    const headers = await this.credentials.headers(space, repo);
    const { data } = await new Agent(host).com.atproto.space.listRecords({ space, repo, limit: 1 }, { headers });
    return `Read access OK at ${host}: got a space credential${data.records.length ? `, first record ${data.records[0].collection}/${data.records[0].rkey}` : ', but the repo is empty'}.`;
  }

  private async load(collection: string): Promise<SpaceRecord[]> {
    this.setState(collection, { loading: true, loaded: 0 });
    const s = this.settings.settings();
    let records: SpaceRecord[];
    if (s.dataSource === 'bundled') {
      const res = await fetch(`dev-records/${collection}.json`);
      if (!res.ok) throw new Error(`no bundled records for ${collection} (run npm run dev-data)`);
      records = (await res.json()).records;
    } else {
      records = [];
      const agent = new Agent(await this.credentials.host(s.space));
      let cursor: string | undefined;
      do {
        const headers = await this.credentials.headers(s.space, s.repo);
        const { data } = await agent.com.atproto.space.listRecords(
          { space: s.space, repo: s.repo, collection, limit: 1000, cursor },
          { headers },
        );
        for (const r of data.records) {
          records.push({ collection: r.collection, rkey: r.rkey, cid: r.cid, value: r.value ?? {} });
        }
        cursor = data.records.length ? data.cursor : undefined;
        this.setState(collection, { loading: true, loaded: records.length });
      } while (cursor);
    }
    this.setState(collection, { loading: false, loaded: records.length });
    return records;
  }

  private setState(collection: string, st: LoadState) {
    this.state.update((all) => ({ ...all, [collection]: st }));
  }
}

export function errorText(e: unknown): string {
  if (e && typeof e === 'object' && 'error' in e && 'message' in e) {
    const { error, message } = e as { error: string; message: string };
    return `${error}: ${message}`;
  }
  return e instanceof Error ? e.message : String(e);
}
