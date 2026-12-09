import { Injectable } from '@angular/core';
import { Agent } from '@atproto/api';
import { P256Keypair } from '@atproto/crypto';
import { createSpaceSigHeaders } from '@atproto/space';
import { parseSpace, resolvePds } from './did';

interface Credential {
  headers: Record<string, string>;
  /** Seconds since the epoch. */
  exp: number;
}

/**
 * Read access to a space without login, with a space credential.
 *
 * 1. The app makes a P-256 key pair (kept in memory for the session).
 * 2. com.atproto.space.authorizeSpaceSync at the space host (the authority's PDS) returns a
 *    credential bound to that key. Without a delegation token, the space policy decides:
 *    a public-read member space gives one to anyone.
 * 3. Each read sends `Authorization: Atproto-Space-Credential <jwt>`, the audience (the DID
 *    of the repo being read) and an HTTP message signature (RFC 9421) over both, made with
 *    @atproto/space. The signature covers only those two values, so the same headers are
 *    reused until the credential expires (10 minutes).
 *
 * An OAuth session doesn't help for reading: the PDS lets an account read only its own
 * repo in a space, so the records of the space authority are read with a credential.
 */
@Injectable({ providedIn: 'root' })
export class SpaceCredentialService {
  private keypair?: Promise<P256Keypair>;
  private credentials = new Map<string, Promise<Credential>>();

  /** Headers for a read of `repo` in `space`. */
  async headers(space: string, repo: string): Promise<Record<string, string>> {
    const key = `${space} ${repo}`;
    let c = this.credentials.get(key);
    if (c) {
      const cred = await c.catch(() => undefined);
      if (!cred || cred.exp - 60 < Date.now() / 1000) c = undefined;
    }
    if (!c) {
      c = this.authorize(space, repo);
      this.credentials.set(key, c);
      c.catch(() => this.credentials.delete(key));
    }
    return (await c).headers;
  }

  /** The space host: the PDS of the space authority. */
  host(space: string): Promise<string> {
    return resolvePds(parseSpace(space).did);
  }

  private async authorize(space: string, repo: string): Promise<Credential> {
    const keypair = await (this.keypair ??= P256Keypair.create());
    const agent = new Agent(await this.host(space));
    const { data } = await agent.com.atproto.space.authorizeSpaceSync({ space, credentialKey: keypair.did() });
    const { headers } = await createSpaceSigHeaders({
      authorization: `Atproto-Space-Credential ${data.credential}`,
      audience: repo as `did:${string}:${string}`,
      keypair,
    });
    return { headers, exp: jwtExp(data.credential) };
  }
}

function jwtExp(jwt: string): number {
  const payload = jwt.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
  return JSON.parse(atob(payload)).exp ?? 0;
}
