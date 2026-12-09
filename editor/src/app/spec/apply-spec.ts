import { applyEach, maxLength, max, min, minLength, required, validate, type SchemaPath } from '@angular/forms/signals';
import { ensureValidRecordKey, ensureValidNsid, ensureValidDatetime, isValidLanguage } from '@atproto/syntax';
import { type DynPath, pathAt } from './dynamic';
import { type FieldSpec, SCALED_VALUE } from './field-spec';

/**
 * Adds signal forms rules for a FieldSpec, by property key at runtime. These rules give
 * feedback per field; Lexicons.validate() stays the authoritative check before saving.
 */
export function applySpec(path: DynPath, spec: FieldSpec): void {
  switch (spec.kind) {
    case 'object':
      for (const [key, child] of Object.entries(spec.fields)) {
        const p = pathAt(path, key);
        if (spec.required.includes(key) && child.kind !== 'object' && child.kind !== 'array') required(p);
        applySpec(p, child);
      }
      break;
    case 'array':
      {
        const arr = path as unknown as SchemaPath<unknown[]>;
        if (spec.maxLength != null) maxLength(arr, spec.maxLength);
        if (spec.minLength != null) minLength(arr, spec.minLength);
        applyEach(arr, (item) => applySpec(item as unknown as DynPath, spec.items));
      }
      break;
    case 'string': {
      const str = path as unknown as SchemaPath<string>;
      if (spec.maxLength != null) maxLength(str, spec.maxLength);
      if (spec.minLength) minLength(str, spec.minLength);
      if (spec.maxGraphemes != null) {
        const limit = spec.maxGraphemes;
        validate(str, ({ value }) =>
          graphemes(value() ?? '') > limit
            ? { kind: 'maxGraphemes', message: `At most ${limit} characters` }
            : undefined,
        );
      }
      if (spec.format) {
        const check = FORMATS[spec.format];
        if (check) {
          validate(str, ({ value }) => {
            const v = value();
            if (!v) return undefined;
            try {
              check(v);
              return undefined;
            } catch (e) {
              return { kind: 'format', message: `Not a valid ${spec.format}: ${(e as Error).message}` };
            }
          });
        }
      }
      break;
    }
    case 'integer': {
      const num = path as unknown as SchemaPath<number | null>;
      if (spec.minimum != null) min(num, spec.minimum);
      if (spec.maximum != null) max(num, spec.maximum);
      if (spec.ref !== SCALED_VALUE) {
        validate(num, ({ value }) =>
          value() != null && !Number.isInteger(Number(value())) ? { kind: 'integer', message: 'Whole number' } : undefined,
        );
      }
      break;
    }
  }
}

const FORMATS: Record<string, (v: string) => void> = {
  'record-key': ensureValidRecordKey,
  nsid: ensureValidNsid,
  datetime: ensureValidDatetime,
  language: (v) => {
    if (!isValidLanguage(v)) throw new Error('BCP 47 language tag expected');
  },
};

const segmenter = new Intl.Segmenter();
export function graphemes(s: string): number {
  let n = 0;
  for (const _ of segmenter.segment(s)) n++;
  return n;
}
