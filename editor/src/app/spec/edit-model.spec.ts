import { readFileSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { Lexicons } from '@atproto/lexicon';
import { describe, expect, it } from 'vitest';
import { fromEditModel, toEditModel, decimals } from './edit-model';
import { recordSpec } from './field-spec';

// public/ is filled by scripts/dev-data.mjs (npm run dev-data).
const pub = resolve(process.cwd(), 'public');
const lexicons = new Lexicons();
for (const f of readdirSync(join(pub, 'lexicons'))) {
  lexicons.add(JSON.parse(readFileSync(join(pub, 'lexicons', f), 'utf8')));
}
const collections = Object.keys(JSON.parse(readFileSync(join(pub, 'dev-records/index.json'), 'utf8')));

function records(nsid: string): { rkey: string; value: Record<string, unknown> }[] {
  return JSON.parse(readFileSync(join(pub, 'dev-records', `${nsid}.json`), 'utf8')).records;
}

describe('edit model', () => {
  it('round-trips and validates every record of every collection', () => {
    let count = 0;
    const failures: string[] = [];
    for (const nsid of collections) {
      const spec = recordSpec(lexicons, nsid);
      for (const { rkey, value } of records(nsid)) {
        const edit = toEditModel(spec, value);
        const back = fromEditModel(spec, edit);
        try {
          expect(back).toEqual(value);
          lexicons.assertValidRecord(nsid, back);
        } catch (e) {
          if (failures.length < 10) failures.push(`${nsid}/${rkey}: ${(e as Error).message.slice(0, 300)}`);
        }
        count++;
      }
    }
    expect(failures).toEqual([]);
    expect(count).toBeGreaterThan(1000);
  });

  it('turns fertilizer composition into decimals', () => {
    const spec = recordSpec(lexicons, 'nl.agroconnect.codelist.fertilizer');
    const value = {
      $type: 'nl.agroconnect.codelist.fertilizer',
      listEntry: { entryId: '7605', name: 'Calcium chloride 21%', added: '2021-02-17T00:00:00Z' },
      scaleFactor: -1,
      composition: [{ nutrient: { listId: 'nl.agroconnect.codelist.nutrient', content: '17' }, value: 165 }],
      density: { value: 1330 },
    };
    const edit = toEditModel(spec, value);
    expect(edit.composition[0].value).toBe(16.5);
    expect(edit.density.value).toBe(1330);
    expect(edit.fertilizerType).toBe('');

    // Adding chlorine 21 keeps scale factor -1; a value with two decimals lowers it to -2.
    edit.composition.push({ nutrient: { listId: 'nl.agroconnect.codelist.nutrient', content: '28' }, value: 21 });
    let back = fromEditModel(spec, edit);
    expect(back.scaleFactor).toBe(-1);
    expect(back.composition.map((c: { value: number }) => c.value)).toEqual([165, 210]);
    edit.density.value = 1330.25;
    edit.composition[1].value = 21.05;
    back = fromEditModel(spec, edit);
    expect(back.scaleFactor).toBe(-2);
    expect(back.composition.map((c: { value: number }) => c.value)).toEqual([1650, 2105]);
    expect(back.density).toEqual({ value: 133025, scaleFactor: -2 });
    lexicons.assertValidRecord('nl.agroconnect.codelist.fertilizer', back);
  });

  it('counts decimals', () => {
    expect([decimals(1), decimals(16.5), decimals(0.125), decimals(1e-7)]).toEqual([0, 1, 3, 7]);
  });
});

describe('code lists', () => {
  it('requires a listEntry', async () => {
    const { codeListSpec } = await import('./field-spec');
    expect(codeListSpec(lexicons, 'nl.agroconnect.codelist.fertilizer').entryKey).toBe('listEntry');
    for (const nsid of collections) expect(() => codeListSpec(lexicons, nsid)).not.toThrow();
    expect(() => codeListSpec(lexicons, 'nl.agroconnect.codelist.space')).toThrow(/not a code list: its main definition is a space/);
    const lex = new Lexicons([...lexicons]);
    lex.add({ lexicon: 1, id: 'com.example.thing', defs: { main: { type: 'record', key: 'any', record: { type: 'object', properties: { name: { type: 'string' } } } } } });
    expect(() => codeListSpec(lex, 'com.example.thing')).toThrow(/no listEntry/);
  });
});
