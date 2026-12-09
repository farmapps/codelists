import { JsonPipe } from '@angular/common';
import { Component, computed, input } from '@angular/core';
import { FormField, type FieldTree } from '@angular/forms/signals';
import { type DynField, fieldAt } from '../spec/dynamic';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { CODE_TYPE, type FieldSpec, SCALED_VALUE, SCALE_FACTOR } from '../spec/field-spec';
import { CodeField } from './code-field';
import { humanize } from './labels';

/**
 * Renders one field of a generated form, recursively, from its FieldSpec.
 */
@Component({
  selector: 'cl-field',
  imports: [FormField, MatFormFieldModule, MatInputModule, MatCheckboxModule, JsonPipe, CodeField],
  templateUrl: './field.html',
  styleUrl: './field.scss',
})
export class Field {
  readonly spec = input.required<FieldSpec>();
  readonly field = input.required<DynField>();
  /** Label override, e.g. "Composition 2" for an array item. */
  readonly label = input<string>();

  readonly title = computed(() => this.label() ?? humanize(this.spec().name));
  readonly widget = computed(() => {
    const s = this.spec();
    if (s.ref === CODE_TYPE && s.kind === 'object') return 'code';
    if (s.ref === SCALE_FACTOR) return 'hidden';
    if (s.ref === SCALED_VALUE) return 'decimal';
    if (s.kind === 'string' && (s.maxGraphemes ?? 0) > 100) return 'textarea';
    return s.kind;
  });
  readonly value = computed(() => this.field()().value());
  readonly errors = computed(() => this.field()().errors());
  readonly children = computed(() => {
    const s = this.spec();
    return s.kind === 'object' ? Object.entries(s.fields).map(([key, spec]) => ({ key, spec })) : [];
  });
  readonly items = computed(() => {
    const v = this.value();
    return Array.isArray(v) ? v.map((_, i) => i) : [];
  });
  readonly itemSpec = computed(() => {
    const s = this.spec();
    return s.kind === 'array' ? s.items : undefined;
  });
  readonly hint = computed(() => {
    const s = this.spec();
    const parts: string[] = [];
    if (s.kind === 'string') {
      if (s.knownValues) parts.push(`e.g. ${s.knownValues.join(', ')}`);
      if (s.enum) parts.push(`one of ${s.enum.join(', ')}`);
      if (s.format) parts.push(s.format);
    }
    return parts.join(' · ');
  });

  /** Typed views of the field, for the template type check of the native inputs. */
  readonly asString = computed(() => this.field() as unknown as FieldTree<string>);
  readonly asNumber = computed(() => this.field() as unknown as FieldTree<number | null>);
  readonly asBoolean = computed(() => this.field() as unknown as FieldTree<boolean>);

  child(key: string | number): DynField {
    return fieldAt(this.field(), key);
  }
}
