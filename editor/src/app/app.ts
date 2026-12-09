import { Component, inject } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatToolbarModule } from '@angular/material/toolbar';
import { RouterLink, RouterOutlet } from '@angular/router';
import { AuthService } from './atproto/auth.service';
import { SettingsService } from './settings';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, MatToolbarModule, MatButtonModule],
  template: `
    <mat-toolbar>
      <a routerLink="/" class="brand">Code list editor</a>
      <span class="spacer"></span>
      <span class="source">
        {{ settings.settings().dataSource === 'bundled' ? 'bundled records' : 'space' }} ·
        {{ settings.settings().lexiconSource }} lexicons ·
        {{ auth.did() ?? 'not logged in' }}
      </span>
      <a mat-button routerLink="/settings">Login and source</a>
    </mat-toolbar>
    <main><router-outlet /></main>
  `,
  styles: `
    mat-toolbar { background: var(--mat-sys-surface-container); }
    .brand { color: inherit; text-decoration: none; font: var(--mat-sys-title-large); }
    .spacer { flex: 1; }
    .source { font: var(--mat-sys-body-small); color: var(--mat-sys-on-surface-variant); margin-right: 1rem; }
    main { padding: 1.25rem 1.5rem 3rem; max-width: 1400px; margin: 0 auto; }
  `,
})
export class App {
  readonly auth = inject(AuthService);
  readonly settings = inject(SettingsService);
}
