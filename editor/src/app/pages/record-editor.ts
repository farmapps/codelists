import { DatePipe, JsonPipe } from '@angular/common';
import { Component, Injector, computed, inject, input, resource, signal, untracked } from '@angular/core';
import { form, readonly } from '@angular/forms/signals';
import { MatChipsModule } from '@angular/material/chips';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatTabsModule } from '@angular/material/tabs';
import { RouterLink } from '@angular/router';
import { LexiconService } from '../atproto/lexicon.service';
import { RecordService, errorText } from '../atproto/record.service';
import { Field } from '../fields/field';
import { entryName } from '../fields/labels';
import { applySpec } from '../spec/apply-spec';
import { type DynField, type DynPath, fieldAt } from '../spec/dynamic';
import { type Json, fromEditModel, toEditModel } from '../spec/edit-model';
import { type ObjectSpec, codeListSpec } from '../spec/field-spec';

/**
 * One record in the generated form, read-only (phase 1).
 *
 * The side panel shows the published record, the round trip through the edit model (what a
 * save would write, which must equal the published record) and the result of
 * Lexicons.validate().
 */
@Component({
  selector: 'cl-record-editor',
  imports: [Field, JsonPipe, DatePipe, RouterLink, MatTabsModule, MatProgressBarModule, MatChipsModule],
  templateUrl: './record-editor.html',
  styleUrl: './record-editor.scss',
})
export class RecordEditor {
  private records = inject(RecordService);
  private lex = inject(LexiconService);
  private injector = inject(Injector);
  readonly collection = input.required<string>();
  readonly rkey = input.required<string>();
  readonly shortName = computed(() => this.collection().split('.').pop());

  readonly loaded = resource({
    params: () => ({ collection: this.collection(), rkey: this.rkey() }),
    loader: async ({ params }) => {
      await this.lex.ensure(params.collection);
      const spec = codeListSpec(this.lex.lexicons, params.collection);
      const rec = await this.records.get(params.collection, params.rkey);
      if (!rec) throw new Error(`${params.rkey} not found in ${params.collection}`);
      return { spec, rec, from: this.lex.loaded.get(params.collection)?.from };
    },
  });

  /** The edit model and its form; rebuilt per record because the spec differs per collection. */
  readonly editor = computed(() => {
    const l = (this.loaded.hasValue() ? this.loaded.value() : undefined);
    if (!l) return undefined;
    const model = signal<unknown>(toEditModel(l.spec, l.rec.value));
    // form() creates an effect, which a computed may not do directly.
    const tree = untracked(() =>
      form(model, (p) => {
        applySpec(p as DynPath, l.spec);
        readonly(p as DynPath);
      }, { injector: this.injector }),
    );
    // The listEntry is shared by all code lists and shown first; the rest is specific to the list.
    const entryKey = l.spec.entryKey;
    const fields = Object.entries(l.spec.fields).filter(([k]) => k !== entryKey);
    const entrySpec = l.spec.fields[entryKey];
    const entryFields = entrySpec.kind === 'object' ? Object.entries(entrySpec.fields).sort(byEntryOrder) : [];
    return { model, tree, spec: l.spec as ObjectSpec, fields, entryKey, entryFields };
  });

  readonly listEntry = computed<Json>(() => (this.loaded.hasValue() ? this.loaded.value() : undefined)?.rec.value['listEntry'] ?? {});
  readonly name = computed(() => entryName((this.loaded.hasValue() ? this.loaded.value() : undefined)?.rec.value));
  readonly nlName = computed(() => entryName((this.loaded.hasValue() ? this.loaded.value() : undefined)?.rec.value, 'nl'));

  /** What a save would write. */
  readonly roundTrip = computed(() => {
    const e = this.editor();
    return e ? fromEditModel(e.spec, e.model()) : undefined;
  });
  readonly roundTripEqual = computed(
    () => JSON.stringify(sortKeys(this.roundTrip())) === JSON.stringify(sortKeys((this.loaded.hasValue() ? this.loaded.value() : undefined)?.rec.value)),
  );
  readonly validation = computed(() => {
    const v = this.roundTrip();
    if (!v) return undefined;
    const r = this.lex.lexicons.validate(this.collection(), v);
    return r.success ? { ok: true, message: 'Valid according to the lexicon' } : { ok: false, message: r.error.message };
  });
  readonly formValid = computed(() => this.editor()?.tree().valid());

  entryField(key: string): DynField {
    const ed = this.editor()!;
    return fieldAt(fieldAt(ed.tree, ed.entryKey), key);
  }

  field(key: string): DynField {
    return fieldAt(this.editor()!.tree, key);
  }

  message(e: unknown) {
    return errorText(e);
  }
}

/** Reading order of the listEntry fields; fields not named here follow in lexicon order. */
const ENTRY_ORDER = ['entryId', 'name', 'localized', 'description', 'added', 'modified', 'deleted', 'thirdPartyIds'];
function byEntryOrder([a]: [string, unknown], [b]: [string, unknown]): number {
  const i = (k: string) => (ENTRY_ORDER.includes(k) ? ENTRY_ORDER.indexOf(k) : ENTRY_ORDER.length);
  return i(a) - i(b);
}

function sortKeys(v: Json): Json {
  if (Array.isArray(v)) return v.map(sortKeys);
  if (v && typeof v === 'object') {
    return Object.fromEntries(Object.keys(v).sort().map((k) => [k, sortKeys(v[k])]));
  }
  return v;
}
