import { Component, computed, inject, input, resource } from '@angular/core';
import { FormField, type FieldTree } from '@angular/forms/signals';
import { type DynField, fieldAt } from '../spec/dynamic';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { RouterLink } from '@angular/router';
import { RecordService } from '../atproto/record.service';
import type { FieldSpec } from '../spec/field-spec';
import { entryName, humanize } from './labels';

/**
 * Widget for nl.agroconnect.codelist.defs#codeType: the code, with the name of the entry
 * looked up in the target list (listId).
 */
@Component({
  selector: 'cl-code-field',
  imports: [FormField, MatFormFieldModule, MatInputModule, RouterLink],
  template: `
    <mat-form-field class="code" subscriptSizing="dynamic">
      <mat-label>{{ label() }}</mat-label>
      <span matTextPrefix class="list">{{ listName() }}&nbsp;·&nbsp;</span>
      <input matInput [formField]="content()" />
      <mat-hint>
        @if (target.isLoading()) {
          loading {{ listName() }}…
        } @else if (target.hasValue() && target.value(); as entry) {
          <a [routerLink]="['/c', listId(), code()]">{{ entry }}</a>
        } @else if (code()) {
          <span class="warn">code {{ code() }} not found in {{ listName() }}</span>
        }
      </mat-hint>
    </mat-form-field>
  `,
  styles: `
    .code { width: 22rem; margin: 0 0.75rem 0.75rem 0; }
    :host { display: inline-block; vertical-align: top; }
    .list { color: var(--mat-sys-on-surface-variant); }
    .warn { color: var(--mat-sys-error); }
    a { color: var(--mat-sys-primary); }
  `,
})
export class CodeField {
  private records = inject(RecordService);
  readonly spec = input.required<FieldSpec>();
  readonly field = input.required<DynField>();
  readonly content = computed(() => fieldAt(this.field(), 'content') as unknown as FieldTree<string>);
  readonly label = computed(() => humanize(this.spec().name));
  readonly listId = computed<string>(() => (fieldAt(this.field(), 'listId')().value() as string) ?? '');
  readonly code = computed<string>(() => (this.content()().value() as string) ?? '');
  readonly listName = computed(() => this.listId().split('.').pop() ?? '');

  readonly target = resource({
    params: () => ({ listId: this.listId(), code: this.code() }),
    loader: async ({ params }) => {
      if (!params.listId || !params.code) return undefined;
      const rec = await this.records.get(params.listId, params.code);
      if (!rec) return undefined;
      const en = entryName(rec.value);
      const nl = entryName(rec.value, 'nl');
      return nl && nl !== en ? `${en} (${nl})` : en;
    },
  });
}
