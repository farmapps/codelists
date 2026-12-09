import { DatePipe } from '@angular/common';
import { Component, computed, effect, inject, input, resource, signal, viewChild } from '@angular/core';
import { MatChipsModule } from '@angular/material/chips';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatPaginator, MatPaginatorModule } from '@angular/material/paginator';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { MatSort, MatSortModule } from '@angular/material/sort';
import { MatTableDataSource, MatTableModule } from '@angular/material/table';
import { RouterLink } from '@angular/router';
import { LexiconService } from '../atproto/lexicon.service';
import { RecordService, errorText } from '../atproto/record.service';
import { entryName } from '../fields/labels';
import { codeListSpec } from '../spec/field-spec';

interface Row {
  code: string;
  name: string;
  nl: string;
  added: string;
  modified: string;
  deleted: string;
}

/** The records of one collection: code and names from listEntry, searchable in the browser. */
@Component({
  selector: 'cl-record-list',
  imports: [
    DatePipe, RouterLink, MatTableModule, MatPaginatorModule, MatSortModule, MatFormFieldModule,
    MatInputModule, MatSlideToggleModule, MatProgressBarModule, MatChipsModule,
  ],
  template: `
    <nav class="crumbs"><a routerLink="/">Code lists</a> › {{ shortName() }}</nav>
    <h1>{{ title() }}</h1>
    <p class="sub">{{ collection() }}</p>
    @if (state()?.loading) {
      <mat-progress-bar mode="indeterminate" />
      <p class="sub">{{ state()?.loaded }} records loaded…</p>
    }
    @if (rows.error(); as e) { <p class="error">{{ message(e) }}</p> }
    @if (description.error(); as e) { <p class="error">{{ message(e) }}</p> }

    <div class="bar">
      <mat-form-field subscriptSizing="dynamic" class="search">
        <mat-label>Search code or name</mat-label>
        <input matInput [value]="query()" (input)="query.set($any($event.target).value)" />
      </mat-form-field>
      <mat-slide-toggle [checked]="showDeleted()" (change)="showDeleted.set($event.checked)">
        Show deleted ({{ deletedCount() }})
      </mat-slide-toggle>
    </div>

    <table mat-table [dataSource]="table" matSort class="mat-elevation-z0">
      <ng-container matColumnDef="code">
        <th mat-header-cell *matHeaderCellDef mat-sort-header>Code</th>
        <td mat-cell *matCellDef="let r"><a [routerLink]="[r.code]">{{ r.code }}</a></td>
      </ng-container>
      <ng-container matColumnDef="name">
        <th mat-header-cell *matHeaderCellDef mat-sort-header>Name</th>
        <td mat-cell *matCellDef="let r">
          {{ r.name }}
          @if (r.deleted) { <span class="deleted">deleted {{ r.deleted | date }}</span> }
        </td>
      </ng-container>
      <ng-container matColumnDef="nl">
        <th mat-header-cell *matHeaderCellDef mat-sort-header>Dutch name</th>
        <td mat-cell *matCellDef="let r">{{ r.nl }}</td>
      </ng-container>
      <ng-container matColumnDef="added">
        <th mat-header-cell *matHeaderCellDef mat-sort-header>Added</th>
        <td mat-cell *matCellDef="let r">{{ r.added | date }}</td>
      </ng-container>
      <ng-container matColumnDef="modified">
        <th mat-header-cell *matHeaderCellDef mat-sort-header>Modified</th>
        <td mat-cell *matCellDef="let r">{{ r.modified | date }}</td>
      </ng-container>
      <tr mat-header-row *matHeaderRowDef="columns"></tr>
      <tr mat-row *matRowDef="let row; columns: columns" [class.is-deleted]="row.deleted"></tr>
    </table>
    <mat-paginator [pageSizeOptions]="[25, 100, 500]" showFirstLastButtons />
  `,
  styles: `
    .crumbs { font: var(--mat-sys-body-small); margin-bottom: 0.5rem; }
    .crumbs a, td a { color: var(--mat-sys-primary); }
    h1 { font: var(--mat-sys-headline-small); margin: 0; }
    .sub { color: var(--mat-sys-on-surface-variant); font: var(--mat-sys-body-small); margin: 0.25rem 0 1rem; }
    .bar { display: flex; gap: 1.5rem; align-items: center; margin-bottom: 0.5rem; }
    .search { width: 22rem; }
    table { width: 100%; }
    .deleted { margin-left: 0.5rem; font: var(--mat-sys-label-small); color: var(--mat-sys-error); }
    tr.is-deleted td { color: var(--mat-sys-on-surface-variant); }
    .error { color: var(--mat-sys-error); }
  `,
})
export class RecordList {
  private records = inject(RecordService);
  private lex = inject(LexiconService);
  /** Route parameter. */
  readonly collection = input.required<string>();
  readonly shortName = computed(() => this.collection().split('.').pop());
  readonly columns = ['code', 'name', 'nl', 'added', 'modified'];
  readonly query = signal('');
  readonly showDeleted = signal(false);
  readonly state = computed(() => this.records.state()[this.collection()]);
  readonly table = new MatTableDataSource<Row>([]);
  private paginator = viewChild(MatPaginator);
  private sort = viewChild(MatSort);

  readonly title = computed(() => {
    const d = (this.description.hasValue() ? this.description.value() : undefined) ?? '';
    return d.replace(/\s*\(AgroConnect code list (CL\d+)\)/, ' · $1') || this.shortName();
  });
  readonly description = resource({
    params: () => this.collection(),
    loader: async ({ params }) => {
      await this.lex.ensure(params);
      codeListSpec(this.lex.lexicons, params); // throws when the lexicon has no listEntry
      return (this.lex.lexicons.getDef(`${params}#main`) as { description?: string })?.description ?? '';
    },
  });

  readonly rows = resource({
    params: () => (this.description.hasValue() ? this.collection() : undefined),
    loader: async ({ params }) =>
      (await this.records.list(params))
        .map((r): Row => {
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const le: any = r.value['listEntry'] ?? {};
          return {
            code: r.rkey,
            name: entryName(r.value),
            nl: entryName(r.value, 'nl'),
            added: le.added ?? '',
            modified: le.modified ?? '',
            deleted: le.deleted ?? '',
          };
        })
        .sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true })),
  });
  readonly deletedCount = computed(() => ((this.rows.hasValue() ? this.rows.value() : undefined) ?? []).filter((r) => r.deleted).length);

  constructor() {
    this.table.filterPredicate = (r, q) =>
      !q || r.code.toLowerCase().includes(q) || r.name.toLowerCase().includes(q) || r.nl.toLowerCase().includes(q);
    this.table.sortingDataAccessor = (r, col) => {
      const v = r[col as keyof Row];
      return col === 'code' && /^\d+$/.test(v) ? Number(v) : v.toLowerCase();
    };
    effect(() => {
      const rows = (this.rows.hasValue() ? this.rows.value() : undefined) ?? [];
      this.table.data = this.showDeleted() ? rows : rows.filter((r) => !r.deleted);
    });
    effect(() => (this.table.filter = this.query().trim().toLowerCase()));
    effect(() => {
      this.table.paginator = this.paginator() ?? null;
      this.table.sort = this.sort() ?? null;
    });
  }

  message(e: unknown) {
    return errorText(e);
  }
}
