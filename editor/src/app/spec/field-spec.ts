import type { Lexicons } from '@atproto/lexicon';

/** Lexicon types that get a special widget or special handling. */
export const DEFS = 'nl.agroconnect.codelist.defs';
export const CODE_TYPE = `${DEFS}#codeType`;
export const LIST_ENTRY = `${DEFS}#listEntry`;
export const ID_TYPE = `${DEFS}#idType`;
export const SCALED_VALUE = `${DEFS}#scaledValue`;
export const SCALE_FACTOR = `${DEFS}#scaleFactor`;

interface Base {
  /** Property name, or the def name for a root. */
  name: string;
  description?: string;
  /** The lexicon def this field came from, when it was a ref: e.g. nl.agroconnect.codelist.defs#codeType */
  ref?: string;
}

export type FieldSpec =
  | (Base & { kind: 'object'; required: string[]; fields: Record<string, FieldSpec> })
  | (Base & { kind: 'array'; items: FieldSpec; minLength?: number; maxLength?: number })
  | (Base & {
      kind: 'string';
      format?: string;
      enum?: string[];
      knownValues?: string[];
      minLength?: number;
      maxLength?: number;
      maxGraphemes?: number;
      const?: string;
    })
  | (Base & { kind: 'integer'; minimum?: number; maximum?: number; enum?: number[] })
  | (Base & { kind: 'boolean' })
  | (Base & { kind: 'union'; refs: string[]; closed: boolean })
  | (Base & { kind: 'unknown'; type: string });

export type ObjectSpec = Extract<FieldSpec, { kind: 'object' }>;

/** The FieldSpec of a record collection: the `record` object of its main def. */
export function recordSpec(lexicons: Lexicons, nsid: string): ObjectSpec {
  const def = lexicons.getDefOrThrow(`${nsid}#main`, ['record']);
  const spec = build(lexicons, def.record, nsid, 'record', 0);
  if (spec.kind !== 'object') throw new Error(`${nsid}: record is not an object`);
  spec.description ??= def.description;
  return spec;
}

/** Normalizes a ref as written in a lexicon to nsid#def. */
export function resolveRef(ref: string, nsid: string): string {
  let r = ref.startsWith('lex:') ? ref.slice(4) : ref;
  if (r.startsWith('#')) r = nsid + r;
  if (!r.includes('#')) r += '#main';
  return r;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function build(lexicons: Lexicons, def: any, nsid: string, name: string, depth: number): FieldSpec {
  if (depth > 20) return { kind: 'unknown', type: 'recursion', name };
  const description: string | undefined = def.description || undefined;
  switch (def.type) {
    case 'ref': {
      const ref = resolveRef(def.ref, nsid);
      const target = lexicons.getDef(ref);
      if (!target) return { kind: 'unknown', type: `missing ${ref}`, name, description };
      const spec = build(lexicons, target, ref.split('#')[0], name, depth + 1);
      // The description on the property is more specific than the one on the def.
      return { ...spec, ref, description: description ?? spec.description };
    }
    case 'object': {
      const fields: Record<string, FieldSpec> = {};
      for (const [key, prop] of Object.entries(def.properties ?? {})) {
        fields[key] = build(lexicons, prop, nsid, key, depth + 1);
      }
      return { kind: 'object', name, description, required: def.required ?? [], fields };
    }
    case 'array':
      return {
        kind: 'array',
        name,
        description,
        items: build(lexicons, def.items, nsid, name, depth + 1),
        minLength: def.minLength,
        maxLength: def.maxLength,
      };
    case 'string':
      return {
        kind: 'string',
        name,
        description,
        format: def.format,
        enum: def.enum,
        knownValues: def.knownValues,
        minLength: def.minLength,
        maxLength: def.maxLength,
        maxGraphemes: def.maxGraphemes,
        const: def.const,
      };
    case 'integer':
      return { kind: 'integer', name, description, minimum: def.minimum, maximum: def.maximum, enum: def.enum };
    case 'boolean':
      return { kind: 'boolean', name, description };
    case 'union':
      return {
        kind: 'union',
        name,
        description,
        refs: (def.refs ?? []).map((r: string) => resolveRef(r, nsid)),
        closed: !!def.closed,
      };
    default:
      return { kind: 'unknown', type: def.type, name, description };
  }
}

/** The key of the property that holds the scale factor for the scaled values of this object. */
export function scaleFactorKey(spec: ObjectSpec): string | undefined {
  return Object.keys(spec.fields).find((k) => spec.fields[k].ref === SCALE_FACTOR);
}

/**
 * The property that holds the listEntry (defs#listEntry). It is shared by all code list
 * lexicons; a lexicon without one is not a code list and can't be edited here.
 */
export function listEntryKey(spec: ObjectSpec): string | undefined {
  return Object.keys(spec.fields).find((k) => spec.fields[k].ref === LIST_ENTRY);
}

export class NotACodeListError extends Error {
  constructor(nsid: string, reason = `its record has no listEntry (${LIST_ENTRY})`) {
    super(`${nsid} is not a code list: ${reason}, so it can't be edited here.`);
  }
}

/** The record spec of a code list collection; throws NotACodeListError when it has no listEntry. */
export function codeListSpec(lexicons: Lexicons, nsid: string): ObjectSpec & { entryKey: string } {
  const main = lexicons.getDef(`${nsid}#main`);
  if (main?.type !== 'record') throw new NotACodeListError(nsid, `its main definition is ${main ? `a ${main.type}` : 'missing'}, not a record`);
  const spec = recordSpec(lexicons, nsid);
  const entryKey = listEntryKey(spec);
  if (!entryKey) throw new NotACodeListError(nsid);
  return { ...spec, entryKey };
}
