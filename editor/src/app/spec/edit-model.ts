import { type FieldSpec, type ObjectSpec, SCALED_VALUE, SCALE_FACTOR, scaleFactorKey } from './field-spec';

/**
 * Record ↔ edit model.
 *
 * The edit model has every property of the spec, so each one has a form field:
 *   string → '' when absent, integer and boolean → null, array → [],
 *   optional object → null when absent, required object → filled in.
 * Scaled values (defs#scaledValue) become decimal numbers, using the scale factor of the
 * nearest enclosing object that has a defs#scaleFactor property. Properties that are not in
 * the lexicon are kept as they are.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Json = any;

export function toEditModel(spec: FieldSpec, value: Json, scale = 0): Json {
  switch (spec.kind) {
    case 'object': {
      const src = value && typeof value === 'object' ? value : {};
      const sfKey = scaleFactorKey(spec);
      const sf = sfKey ? (src[sfKey] ?? 0) : scale;
      const out: Json = { ...src };
      for (const [key, child] of Object.entries(spec.fields)) {
        if (child.kind === 'object' && src[key] == null && !spec.required.includes(key)) {
          out[key] = null;
        } else {
          out[key] = toEditModel(child, src[key], sf);
        }
      }
      return out;
    }
    case 'array':
      return Array.isArray(value) ? value.map((v) => toEditModel(spec.items, v, scale)) : [];
    case 'string':
      return value ?? '';
    case 'integer':
      if (value == null) return null;
      return spec.ref === SCALED_VALUE ? fromScaled(value, scale) : value;
    default:
      return value ?? null;
  }
}

/** The record for an edit model. `original` decides whether an empty optional value is omitted. */
export function fromEditModel(spec: FieldSpec, edit: Json, scale = 0): Json {
  switch (spec.kind) {
    case 'object': {
      if (edit == null) return undefined;
      const sfKey = scaleFactorKey(spec);
      let sf = scale;
      const out: Json = { ...edit };
      if (sfKey) {
        // Keep the published scale factor unless a value needs more decimals.
        const current: number = edit[sfKey] ?? 0;
        sf = Math.min(current, ...scaledValues(spec, edit).map((v) => -decimals(v)));
        if (sf === 0 && edit[sfKey] == null) delete out[sfKey];
        else out[sfKey] = sf;
      }
      for (const [key, child] of Object.entries(spec.fields)) {
        if (key === sfKey) continue;
        const v = fromEditModel(child, edit[key], sf);
        if (isEmpty(v) && !spec.required.includes(key)) delete out[key];
        else out[key] = v;
      }
      return out;
    }
    case 'array':
      return (edit ?? []).map((v: Json) => fromEditModel(spec.items, v, scale));
    case 'integer':
      if (edit == null || edit === '') return undefined;
      return spec.ref === SCALED_VALUE ? toScaled(Number(edit), scale) : Number(edit);
    case 'string':
      return edit ?? '';
    default:
      return edit ?? undefined;
  }
}

/** The decimal values in an object that share its scale factor (not those of nested objects with their own). */
export function scaledValues(spec: FieldSpec, edit: Json, top = true): number[] {
  if (edit == null) return [];
  switch (spec.kind) {
    case 'object':
      if (!top && scaleFactorKey(spec)) return [];
      return Object.entries(spec.fields).flatMap(([k, f]) => scaledValues(f, edit[k], false));
    case 'array':
      return (edit as Json[]).flatMap((v) => scaledValues(spec.items, v, false));
    case 'integer':
      return spec.ref === SCALED_VALUE && edit !== '' ? [Number(edit)] : [];
    default:
      return [];
  }
}

export function isScaleFactor(spec: FieldSpec): boolean {
  return spec.ref === SCALE_FACTOR;
}

function isEmpty(v: Json): boolean {
  return v === undefined || v === null || v === '' || (Array.isArray(v) && v.length === 0);
}

function fromScaled(value: number, sf: number): number {
  return sf >= 0 ? value * 10 ** sf : Number((value / 10 ** -sf).toFixed(-sf));
}

function toScaled(value: number, sf: number): number {
  return Math.round(sf >= 0 ? value / 10 ** sf : value * 10 ** -sf);
}

/** Number of decimals of a number as written, e.g. 20.45 → 2. */
export function decimals(v: number): number {
  if (!Number.isFinite(v) || Number.isInteger(v)) return 0;
  const s = String(v);
  const e = s.match(/e-(\d+)$/);
  if (e) return Number(e[1]) + (s.split('e')[0].split('.')[1]?.length ?? 0);
  return s.split('.')[1]?.length ?? 0;
}
