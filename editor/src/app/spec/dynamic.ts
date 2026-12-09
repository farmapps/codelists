import type { FieldTree, SchemaPath } from '@angular/forms/signals';

/**
 * Signal forms are typed by the model. A generated form has no static model type, and
 * `any` doesn't work: the conditional types of SchemaPathTree resolve both ways for `any`.
 * So the generated code uses `unknown` paths and fields, and steps to a child by key here.
 */
export type DynPath = SchemaPath<unknown>;
export type DynField = FieldTree<unknown>;

export function pathAt(path: DynPath, key: string): DynPath {
  return (path as unknown as Record<string, DynPath>)[key];
}

export function fieldAt(field: DynField, key: string | number): DynField {
  return (field as unknown as Record<string, DynField>)[String(key)];
}
