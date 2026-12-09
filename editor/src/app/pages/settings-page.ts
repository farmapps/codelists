import { Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatRadioModule } from '@angular/material/radio';
import { AuthService, SCOPE } from '../atproto/auth.service';
import { RecordService, errorText } from '../atproto/record.service';
import { type Settings, SettingsService } from '../settings';
import { parseSpace } from '../atproto/did';

/** Login and data source. Plain inputs: this page edits app settings, not records. */
@Component({
  selector: 'cl-settings',
  imports: [MatButtonModule, MatFormFieldModule, MatInputModule, MatRadioModule],
  template: `
    <h1>Login and data source</h1>

    <section>
      <h2>Login</h2>
      @if (auth.did(); as did) {
        <p>Logged in as <code>{{ did }}</code>, with scope <code>{{ scope }}</code>.</p>
        <button mat-stroked-button (click)="signOut()">Log out</button>
      } @else {
        <p class="muted">Only needed to edit (phase 2). Reading uses a space credential, which a public-read space gives without login. Uses OAuth at your PDS, requesting <code>{{ scope }}</code>.</p>
        <div class="row">
          <mat-form-field subscriptSizing="dynamic">
            <mat-label>Handle</mat-label>
            <input matInput [value]="handle()" (input)="handle.set($any($event.target).value)" placeholder="ecrop.agroconnect.nl" />
          </mat-form-field>
          <button mat-flat-button [disabled]="!handle()" (click)="signIn()">Log in</button>
        </div>
      }
      @if (auth.error(); as e) { <p class="error">{{ e }}</p> }
    </section>

    <section>
      <h2>Records</h2>
      <mat-radio-group [value]="s().dataSource" (change)="set({ dataSource: $event.value })">
        <mat-radio-button value="bundled">Bundled copies (public/dev-records, no PDS needed)</mat-radio-button>
        <mat-radio-button value="space">Space (com.atproto.space.listRecords with a space credential)</mat-radio-button>
      </mat-radio-group>
      <div class="fields">
        <mat-form-field class="wide"><mat-label>Space</mat-label>
          <input matInput [value]="s().space" (change)="setSpace($any($event.target).value)" />
          <mat-hint>at:space/&lt;did&gt;/&lt;type&gt;/&lt;key&gt;, optionally followed by /&lt;repo did&gt;</mat-hint></mat-form-field>
        <mat-form-field class="wide"><mat-label>Repo (space authority)</mat-label>
          <input matInput [value]="s().repo" (change)="set({ repo: $any($event.target).value })" /></mat-form-field>
      </div>
      <button mat-stroked-button (click)="checkSpace()">Check read access</button>
      @if (spaceInfo(); as info) { <p class="ok">{{ info }}</p> }
      @if (spaceError(); as e) { <p class="error">{{ e }}</p> }
    </section>

    <section>
      <h2>Lexicons</h2>
      <mat-radio-group [value]="s().lexiconSource" (change)="set({ lexiconSource: $event.value })">
        <mat-radio-button value="bundled">Bundled (this repository, fertilizer from the proposal)</mat-radio-button>
        <mat-radio-button value="published">Published schema records, bundled as fallback</mat-radio-button>
      </mat-radio-group>
      <mat-form-field class="wide"><mat-label>Lexicon authority</mat-label>
        <input matInput [value]="s().lexiconAuthority" (change)="set({ lexiconAuthority: $any($event.target).value })" /></mat-form-field>
      <p class="muted">Changing the lexicon source reloads the page.</p>
    </section>
    <button mat-button (click)="reset()">Reset to defaults</button>
  `,
  styles: `
    h1 { font: var(--mat-sys-headline-small); }
    h2 { font: var(--mat-sys-title-medium); margin: 0 0 0.5rem; }
    section { margin-bottom: 1.5rem; max-width: 50rem; }
    mat-radio-group { display: flex; flex-direction: column; margin-bottom: 0.75rem; }
    .fields, .row { display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; }
    .wide { width: 34rem; max-width: 100%; }
    .muted { color: var(--mat-sys-on-surface-variant); }
    .error { color: var(--mat-sys-error); }
    .ok { color: #1b6e3a; }
    pre { font-size: 12px; background: var(--mat-sys-surface-container); padding: 0.5rem; border-radius: 8px; }
  `,
})
export class SettingsPage {
  readonly auth = inject(AuthService);
  private settings = inject(SettingsService);
  private records = inject(RecordService);
  readonly s = this.settings.settings;
  readonly scope = SCOPE;
  readonly handle = signal('');
  readonly spaceInfo = signal<string | undefined>(undefined);
  readonly spaceError = signal<string | undefined>(undefined);

  set(patch: Partial<Settings>) {
    const lexChanged = patch.lexiconSource || patch.lexiconAuthority;
    this.settings.update(patch);
    this.records.clear();
    // Lexicons are cached in one Lexicons instance; reload to start clean.
    if (lexChanged) setTimeout(() => location.reload(), 50);
  }

  /** Accepts the space URI with the repo appended: at:space/<did>/<type>/<key>/<repo>. */
  setSpace(input: string) {
    try {
      const { space, repo, did } = parseSpace(input);
      this.set({ space, repo: repo ?? did });
      this.spaceError.set(undefined);
      // The OAuth client resolves handles with the space host.
      setTimeout(() => location.reload(), 50);
    } catch (e) {
      this.spaceError.set(errorText(e));
    }
  }

  reset() {
    this.settings.reset();
    setTimeout(() => location.reload(), 50);
  }

  async signIn() {
    try {
      await this.auth.signIn(this.handle().trim());
    } catch (e) {
      this.auth.error.set(errorText(e));
    }
  }

  async signOut() {
    await this.auth.signOut();
    this.records.clear();
  }

  async checkSpace() {
    this.spaceInfo.set(undefined);
    this.spaceError.set(undefined);
    try {
      this.spaceInfo.set(await this.records.checkAccess());
    } catch (e) {
      this.spaceError.set(errorText(e));
    }
  }
}
