// Closed-schema checker for urn:z0:research-wires:v1 (zero deps, vendored byte-for-byte into JS consumers).
// Same keyword subset and same error semantics as wire_check.py; see that file for the list.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
export const CONTRACTS = ['stoa.query.v1', 'stoa.evidence.v1', 'limitless.labels.v1', 'metron.assignment.v1'];

export const loadSchema = (path) => JSON.parse(readFileSync(path ?? join(HERE, 'schema.json'), 'utf8'));

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const is = (v, t) => ({
  null: v === null, boolean: typeof v === 'boolean', integer: Number.isInteger(v), number: typeof v === 'number' && Number.isFinite(v),
  string: typeof v === 'string', object: isObj(v),
})[t] ?? false;
const same = (a, b) => a === b;

function check(v, s, root, at, out) {
  if (s.$ref) {
    let node = root;
    for (const part of s.$ref.slice(2).split('/')) node = node[part];
    return check(v, node, root, at, out);
  }
  if ('const' in s && !same(v, s.const)) out.push(`${at}: must be ${JSON.stringify(s.const)}`);
  if (s.enum && !s.enum.some((e) => same(v, e))) out.push(`${at}: ${JSON.stringify(v)} not in enum`);
  if (s.type && !is(v, s.type)) { out.push(`${at}: must be ${s.type}`); return undefined; }
  if (typeof v === 'string' && s.pattern && !new RegExp(s.pattern).test(v)) out.push(`${at}: does not match ${s.pattern}`);
  if (is(v, 'number')) {
    if ('minimum' in s && v < s.minimum) out.push(`${at}: below minimum ${s.minimum}`);
    if ('maximum' in s && v > s.maximum) out.push(`${at}: above maximum ${s.maximum}`);
  }
  if (isObj(v)) {
    for (const k of s.required ?? []) if (!(k in v)) out.push(`${at}: missing ${k}`);
    const props = s.properties ?? {};
    if (s.additionalProperties === false) for (const k of Object.keys(v)) if (!(k in props)) out.push(`${at}: unexpected field ${k}`);
    for (const [k, sub] of Object.entries(props)) if (k in v) check(v[k], sub, root, `${at}.${k}`, out);
  }
  for (const sub of s.allOf ?? []) check(v, sub, root, at, out);
  if (s.not && errs(v, s.not, root, at).length === 0) out.push(`${at}: matches a forbidden shape`);
  if (s.if) {
    const branch = errs(v, s.if, root, at).length === 0 ? 'then' : 'else';
    if (s[branch]) check(v, s[branch], root, at, out);
  }
  if (s.oneOf) {
    const ok = s.oneOf.filter((sub) => errs(v, sub, root, at).length === 0).length;
    if (ok !== 1) out.push(`${at}: must match exactly one contract, matched ${ok}`);
  }
  return undefined;
}

function errs(v, s, root, at) { const out = []; check(v, s, root, at, out); return out; }

export function errors(message, schema = loadSchema()) { return errs(message, schema, schema, '$'); }

export function contractErrors(message, contract) {
  if (!CONTRACTS.includes(contract)) return [`unknown contract ${JSON.stringify(contract)}`];
  const got = isObj(message) ? message.contract : undefined;
  return errors(message).concat(got === contract ? [] : [`$: contract is ${JSON.stringify(got)}, expected ${contract}`]);
}
