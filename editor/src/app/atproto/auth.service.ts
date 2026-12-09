import { Injectable, computed, inject, signal } from '@angular/core';
import { Agent } from '@atproto/api';
import { BrowserOAuthClient, type OAuthSession, buildLoopbackClientId } from '@atproto/oauth-client-browser';
import { PERMISSION_SET, SettingsService } from '../settings';
import { parseSpace, resolvePds } from './did';

export const SCOPE = `atproto include:${PERMISSION_SET}`;

/**
 * OAuth login with @atproto/oauth-client-browser. Needed to write (phase 2), not to read:
 * reading uses a space credential (SpaceCredentialService).
 *
 * On 127.0.0.1 the app is a loopback client (no client metadata to host). Elsewhere the
 * client id is the URL of public/client-metadata.json.
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private settings = inject(SettingsService);
  private client?: Promise<BrowserOAuthClient>;

  readonly session = signal<OAuthSession | undefined>(undefined);
  readonly did = computed(() => this.session()?.did);
  readonly agent = computed(() => {
    const s = this.session();
    return s ? new Agent(s) : undefined;
  });
  readonly error = signal<string | undefined>(undefined);

  /** Restores a session or finishes a login redirect. Called once at startup. */
  async init(): Promise<void> {
    try {
      const result = await (await this.oauth()).init();
      this.session.set(result?.session);
    } catch (e) {
      this.error.set(String(e));
    }
  }

  async signIn(handle: string): Promise<void> {
    this.error.set(undefined);
    await (await this.oauth()).signInRedirect(handle, { scope: SCOPE });
  }

  async signOut(): Promise<void> {
    const s = this.session();
    if (s) await (await this.oauth()).revoke(s.did);
    this.session.set(undefined);
  }

  private oauth(): Promise<BrowserOAuthClient> {
    // Handles are resolved by the space host, a PDS like any other.
    this.client ??= resolvePds(parseSpace(this.settings.settings().space).did).then((handleResolver) =>
      BrowserOAuthClient.load({ clientId: clientId(), handleResolver }),
    );
    return this.client;
  }
}

function clientId(): string {
  if (['127.0.0.1', '[::1]', 'localhost'].includes(location.hostname)) {
    // Loopback client for development: the scope travels in the client id.
    return `${buildLoopbackClientId(location)}&scope=${encodeURIComponent(SCOPE)}`;
  }
  return new URL('client-metadata.json', document.baseURI).href;
}
