import { Component, computed, inject, resource } from '@angular/core';
import { MatCardModule } from '@angular/material/card';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { RouterLink } from '@angular/router';
import { LexiconService } from '../atproto/lexicon.service';
import { RecordService, errorText } from '../atproto/record.service';
import { SettingsService } from '../settings';
import { humanize } from '../fields/labels';
import { listEntryKey, recordSpec } from '../spec/field-spec';

interface CollectionInfo {
  nsid: string;
  name: string;
  title: string;
  cl?: string;
  /** Why the collection can't be opened: no lexicon, or no listEntry. */
  problem?: string;
}

/** The collections declared in the space lexicon, with title and CL number from each lexicon. */
@Component({
  selector: 'cl-collections',
  imports: [MatCardModule, MatProgressBarModule, RouterLink],
  template: `
    <h1>{{ spaceTitle() }}</h1>
    <p class="sub">{{ settings.settings().space }}</p>
    @if (collections.isLoading()) { <mat-progress-bar mode="indeterminate" /> }
    @if (collections.error(); as e) { <p class="error">{{ message(e) }}</p> }
    <div class="grid">
      @for (c of collections.hasValue() ? collections.value().items : []; track c.nsid) {
        <mat-card appearance="outlined" class="card" [class.disabled]="c.problem"
                  [routerLink]="c.problem ? null : ['/c', c.nsid]" [title]="c.problem ?? ''">
          <mat-card-header>
            <mat-card-title>{{ c.title }}</mat-card-title>
            <mat-card-subtitle>{{ c.name }}@if (c.cl) { · {{ c.cl }} }</mat-card-subtitle>
          </mat-card-header>
          <mat-card-content class="count">
            @if (c.problem) { <span class="problem">{{ c.problem }}</span> }
            @else if (counts()[c.nsid]; as n) { {{ n }} records }
          </mat-card-content>
        </mat-card>
      }
    </div>
  `,
  styles: `
    h1 { font: var(--mat-sys-headline-small); margin: 0; }
    .sub { color: var(--mat-sys-on-surface-variant); font: var(--mat-sys-body-small); margin: 0.25rem 0 1rem; }
    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); gap: 0.75rem; }
    .card { cursor: pointer; padding-bottom: 0.5rem; }
    mat-card-title { font: var(--mat-sys-title-medium); }
    .card.disabled { cursor: default; opacity: 0.6; }
    .card.disabled:hover { background: none; }
    .problem { color: var(--mat-sys-error); }
    .card:hover { background: var(--mat-sys-surface-container-low); }
    .count { color: var(--mat-sys-on-surface-variant); font: var(--mat-sys-body-small); min-height: 1rem; }
    .error { color: var(--mat-sys-error); }
  `,
})
export class Collections {
  readonly settings = inject(SettingsService);
  private lex = inject(LexiconService);
  private records = inject(RecordService);
  readonly spaceType = computed(() => this.settings.settings().space.split('/')[2] ?? '');

  readonly collections = resource({
    params: () => ({ spaceType: this.spaceType(), source: this.settings.settings().lexiconSource }),
    loader: async ({ params }) => {
      await this.lex.ensure(params.spaceType);
      const def = this.lex.lexicons.getDefOrThrow(`${params.spaceType}#main`) as unknown as {
        title?: string;
        collections: string[];
      };
      const items: CollectionInfo[] = [];
      for (const nsid of def.collections) {
        let description = '';
        let problem: string | undefined;
        try {
          await this.lex.ensure(nsid);
          description = (this.lex.lexicons.getDef(`${nsid}#main`) as { description?: string })?.description ?? '';
          if (!listEntryKey(recordSpec(this.lex.lexicons, nsid))) problem = 'Not a code list: no listEntry';
        } catch {
          problem = 'Lexicon not found';
        }
        const m = description.match(/^(.*?)\s*\(AgroConnect code list (CL\d+)\)/);
        const name = nsid.split('.').pop()!;
        items.push({ nsid, name, title: m?.[1] || description || humanize(name), cl: m?.[2], problem });
      }
      items.sort((a, b) => a.title.localeCompare(b.title));
      return { title: def.title, items };
    },
  });

  readonly spaceTitle = computed(() => (this.collections.hasValue() ? this.collections.value() : undefined)?.title ?? 'Code lists');

  /** Record counts: from the bundled index, or for the collections loaded so far. */
  private bundledIndex = resource({
    params: () => this.settings.settings().dataSource,
    loader: async ({ params }) =>
      params === 'bundled' ? ((await (await fetch('dev-records/index.json')).json()) as Record<string, number>) : {},
  });
  readonly counts = computed(() => {
    const out: Record<string, number> = { ...((this.bundledIndex.hasValue() ? this.bundledIndex.value() : undefined) ?? {}) };
    for (const [nsid, st] of Object.entries(this.records.state())) if (!st.loading && !st.error) out[nsid] = st.loaded;
    return out;
  });

  message(e: unknown) {
    return errorText(e);
  }
}
