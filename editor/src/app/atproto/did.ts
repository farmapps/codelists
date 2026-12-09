const cache = new Map<string, Promise<string>>();

/** The PDS of a did:plc or did:web, from its DID document. */
export function resolvePds(did: string): Promise<string> {
  let p = cache.get(did);
  if (!p) {
    p = fetchPds(did);
    cache.set(did, p);
    p.catch(() => cache.delete(did));
  }
  return p;
}

async function fetchPds(did: string): Promise<string> {
  const url = did.startsWith('did:web:')
    ? `https://${did.slice(8)}/.well-known/did.json`
    : `https://plc.directory/${did}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`cannot resolve ${did}: ${res.status}`);
  const doc = await res.json();
  const svc = (doc.service ?? []).find((s: { id: string }) => s.id.endsWith('#atproto_pds'));
  if (!svc) throw new Error(`${did} has no PDS`);
  return svc.serviceEndpoint;
}

/** Splits at:space/<did>/<type>/<skey>[/<repo>] into the space URI and the optional repo. */
export function parseSpace(input: string): { space: string; did: string; type: string; skey: string; repo?: string } {
  const m = input.trim().match(/^at:space\/([^/]+)\/([^/]+)\/([^/]+)(?:\/([^/]+))?$/);
  if (!m) throw new Error(`not a space URI: ${input}`);
  const [, did, type, skey, repo] = m;
  return { space: `at:space/${did}/${type}/${skey}`, did, type, skey, repo };
}
