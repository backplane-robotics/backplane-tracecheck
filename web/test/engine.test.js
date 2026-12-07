// Browser engine tests: golden parity with the Python implementation, plus unit tests.
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import zlib from 'node:zlib';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { BagError, parseInfo, parseYaml, plan } from '../src/engine/bag.js';
import { ContractError, loads } from '../src/engine/contract.js';
import { crc32 } from '../src/engine/crc32.js';
import { analyze, analyzeBag, reportJson } from '../src/engine/engine.js';
import { decode as decodeEvent, eventType, explainer, windows } from '../src/engine/events.js';
import { PyFloat, dumps, parse, pyFloatRepr } from '../src/engine/json.js';
import { lz4Decompress } from '../src/engine/lz4.js';
import { BAD_METADATA_INDEX, DEFAULT_LIMITS, checkIndex, decompress } from '../src/engine/reader.js';
import { esc, render } from '../src/engine/report.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const EX = join(ROOT, 'examples');
const expected = JSON.parse(readFileSync(join(EX, 'expected.json'), 'utf8'));
const blobOf = (name) => new Blob([readFileSync(join(EX, name))]);
const contractOf = (name) => loads(readFileSync(join(EX, name), 'utf8'));
/** A bag folder's own files as name -> Blob, like the app passes them. */
const bagOf = (folder) => new Map(readdirSync(join(EX, folder)).sort().map((n) => [n, new Blob([readFileSync(join(EX, folder, n))])]));
const run = (c) =>
  c.bag
    ? analyzeBag(c.file, bagOf(c.file), contractOf(c.contract), { fast: !!c.fast })
    : analyze(blobOf(c.file), contractOf(c.contract), { filename: c.file, fast: !!c.fast });

describe('golden cases (examples/expected.json)', () => {
  for (const c of expected.cases) {
    it(`${c.file} ${c.fast ? 'fast' : 'full'}`, async () => {
      const r = await run(c);
      expect(r.overall).toBe(c.overall);
      expect(r.scan_complete).toBe(c.scan_complete);
      expect(Object.fromEntries(r.checks.map((x) => [x.id, x.status]))).toEqual(c.checks);
      const html = render(r);
      expect(html.startsWith('<!doctype html>')).toBe(true);
      expect(JSON.parse(reportJson(r)).overall).toBe(c.overall);
    });
  }
});

// Full-report parity: run the Python engine on the same inputs and compare JSON byte-for-byte,
// after removing fields that legitimately differ (time, implementation, wording about the device).
const PY = join(ROOT, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const VOLATILE = ['generated_utc', 'tool', 'provenance'];
function normalize(text) {
  const m = parse(text);
  for (const k of VOLATILE) m.delete(k);
  if (m.has('scan_stats')) m.get('scan_stats').delete('seconds');
  return dumps(m, { indent: 2, ensureAscii: false });
}

describe.skipIf(!existsSync(PY))('full report parity with Python', () => {
  const script = `
import json, sys
from pathlib import Path
from tracecheck.engine import analyze_bag, analyze_file
ex = Path(sys.argv[1]); out = []
for case in json.loads((ex / 'expected.json').read_text(encoding='utf-8'))['cases']:
    c = json.loads((ex / case['contract']).read_text(encoding='utf-8'))
    analyze = analyze_bag if case.get('bag') else analyze_file
    out.append(json.dumps(analyze(ex / case['file'], c, fast=case.get('fast', False)), indent=2, ensure_ascii=False))
sys.stdout.buffer.write(json.dumps(out).encode('utf-8'))
`;
  const py = spawnSync(PY, ['-c', script, EX], { encoding: 'utf8', maxBuffer: 64 << 20 });
  const reports = py.status === 0 ? JSON.parse(py.stdout) : null;
  it('python ran', () => expect(py.stderr || '').toBe(''));
  expected.cases.forEach((c, i) => {
    it(`${c.file} ${c.fast ? 'fast' : 'full'}`, async () => {
      const r = await run(c);
      expect(normalize(reportJson(r))).toBe(normalize(reports[i]));
    });
  });
});

describe('json', () => {
  it('formats floats like Python repr', () => {
    expect(pyFloatRepr(1)).toBe('1.0');
    expect(pyFloatRepr(0.1)).toBe('0.1');
    expect(pyFloatRepr(1e16)).toBe('1e+16');
    expect(pyFloatRepr(1.5e-7)).toBe('1.5e-07');
    expect(pyFloatRepr(123456789012345.6)).toBe('123456789012345.6');
    expect(pyFloatRepr(0.0001)).toBe('0.0001');
    expect(pyFloatRepr(0.00001)).toBe('1e-05');
  });
  it('preserves ints, floats and key order', () => {
    const v = parse('{"b": 1, "a": 2.0, "c": 18446744073709551615}');
    expect(v.get('b')).toBe(1n);
    expect(v.get('a')).toBeInstanceOf(PyFloat);
    expect(dumps(v)).toBe('{"b": 1, "a": 2.0, "c": 18446744073709551615}');
    expect(dumps(v, { sortKeys: true, separators: [',', ':'] })).toBe('{"a":2.0,"b":1,"c":18446744073709551615}');
  });
  it('escapes non-ASCII like Python by default', () => {
    expect(dumps('é😀')).toBe('"\\u00e9\\ud83d\\ude00"');
    expect(dumps('é', { ensureAscii: false })).toBe('"é"');
  });
  it('rejects duplicate keys and NaN', () => {
    expect(() => parse('{"a":1,"a":2}')).toThrow();
    expect(() => parse('NaN')).toThrow();
  });
});

describe('contract', () => {
  it('rejects unknown keys and bad missing_crc', () => {
    expect(() => loads('{"version":1,"name":"x","topics":{"/a":{}},"bogus":1}')).toThrow(ContractError);
    expect(() => loads('{"version":1,"name":"x","topics":{"/a":{}},"missing_crc":"off"}')).toThrow(ContractError);
    expect(loads('{"version":1,"name":"x","topics":{"/a":{}},"missing_crc":"ignore"}').get('missing_crc')).toBe('ignore');
  });
});

describe('codecs and limits', () => {
  it('crc32 matches the standard check value', () => {
    expect(crc32(new TextEncoder().encode('123456789'))).toBe(0xcbf43926);
  });
  it('lz4 rejects output larger than declared', () => {
    // Frame: magic, FLG (version 01, block independence), BD (64 KiB), HC; one uncompressed block "hello"; end mark.
    const frame = new Uint8Array([0x04, 0x22, 0x4d, 0x18, 0x60, 0x40, 0x82, 5, 0, 0, 0x80, 104, 101, 108, 108, 111, 0, 0, 0, 0]);
    expect(new TextDecoder().decode(lz4Decompress(frame, 5))).toBe('hello');
    expect(() => lz4Decompress(frame, 4)).toThrow();
  });
  it('rejects unsupported compression and oversize declarations', () => {
    expect(() => decompress('brotli', new Uint8Array(4), 4)).toThrow();
    expect(DEFAULT_LIMITS.max_chunk_uncompressed_bytes).toBe(256 * 1024 * 1024);
  });
  it.skipIf(!zlib.zstdCompressSync)('zstd output is capped at the declared size', () => {
    const bomb = zlib.zstdCompressSync(new Uint8Array(8 << 20)); // 8 MiB of zeros, a few hundred bytes compressed
    expect(bomb.length).toBeLessThan(4096);
    expect(() => decompress('zstd', new Uint8Array(bomb), 1024)).toThrow();
    expect(() => decompress('zstd', new Uint8Array(bomb), (8 << 20) + 1)).toThrow();
    expect(decompress('zstd', new Uint8Array(bomb), 8 << 20).length).toBe(8 << 20);
  });
  it('reports a truncated file as an incomplete scan', async () => {
    const r = await analyze(blobOf('truncated.mcap'), contractOf('demo-contract.json'));
    expect(r.scan_complete).toBe(false);
    expect(r.checks[0].status).toBe('fail');
    expect(r.recovered.data_section_complete).toBe(true);
  });
  it('reports what was recovered from an interrupted recording', async () => {
    const bytes = readFileSync(join(EX, 'fleet-zstd.mcap'));
    const counts = [];
    for (const pct of [30, 50, 70, 90]) {
      const cut = new Blob([bytes.subarray(0, Math.floor((bytes.length * pct) / 100))]);
      const r = await analyze(cut, contractOf('fleet-contract.json'));
      expect(r.checks[0].findings[0].truncated).toBe(true);
      expect(r.recovered.data_section_complete).toBe(false);
      expect(r.recovered.topics.reduce((a, t) => a + t.message_count, 0)).toBe(r.recovered.messages);
      expect(r.checks.slice(1).every((c) => c.status === 'skipped')).toBe(true);
      counts.push(r.recovered.messages);
    }
    expect(counts).toEqual([...counts].sort((a, b) => a - b));
    const html = render(await analyze(blobOf('interrupted-zstd.mcap'), contractOf('fleet-contract.json')));
    expect(html).toContain('Recovered before the cut-off');
  });
  it('keeps the generic finding for files that are not MCAP', async () => {
    const r = await analyze(blobOf('malformed.mcap'), contractOf('demo-contract.json'));
    expect(r.recovered).toBeUndefined();
    expect(r.checks[0].findings[0].detail).toContain('bad magic');
  });
  it('escapes HTML', () => {
    expect(esc(`<a href="x">'&`)).toBe('&lt;a href=&quot;x&quot;&gt;&#x27;&amp;');
  });
});

// Shared with tests/test_streaming.py (FramingTests): both engines must give exactly the same result.
describe('compressed-chunk framing (examples/compression-cases.json)', () => {
  const doc = JSON.parse(readFileSync(join(EX, 'compression-cases.json'), 'utf8'));
  it('has the cases', () => expect(doc.cases.length).toBeGreaterThanOrEqual(20));
  for (const c of doc.cases) {
    it(c.name, () => {
      let got;
      try {
        got = `ok ${decompress(c.compression, new Uint8Array(Buffer.from(c.hex, 'hex')), c.size).length}`;
      } catch (e) {
        got = `error: ${e.message}`;
      }
      expect(got).toBe(c.result);
    });
  }
});

// Little-endian plain CDR, like samples._cdr_event: Time stamp, then uint8 (number) and string fields.
function cdrEvent(...fields) {
  const out = [0, 1, 0, 0, 5, 0, 0, 0, 0, 0, 0, 0];
  for (const f of fields) {
    if (typeof f === 'number') out.push(f);
    else {
      while ((out.length - 4) % 4) out.push(0);
      const b = [...new TextEncoder().encode(f), 0];
      out.push(b.length, 0, 0, 0, ...b);
    }
  }
  return new Uint8Array(out);
}

describe('recorder events', () => {
  it('decodes dynrec pause and subscription events', () => {
    expect(decodeEvent('PauseEvent', cdrEvent(0, 'service:pause', '/n'))).toEqual(['pause', 0, null]);
    expect(decodeEvent('SubscriptionChangeEvent', cdrEvent('/scan', 'sensor_msgs/msg/LaserScan', 1, 'r', '/n'))).toEqual(['subscription', 1, '/scan']);
    expect(decodeEvent('PauseEvent', cdrEvent(7, 'r', '/n'))).toBeNull();
    expect(decodeEvent('PauseEvent', new Uint8Array([0, 1, 0, 0, 1, 2]))).toBeNull();
    expect(decodeEvent('LowDiskEvent', cdrEvent(0))).toBeNull();
    expect(eventType('rosbag2_dynamic_recorder_interfaces/msg/PauseEvent', 'cdr')).toBe('PauseEvent');
    expect(eventType('rosbag2_dynamic_recorder_interfaces/msg/PauseEvent', 'json')).toBeNull();
  });
  it('explains only gaps covered within the threshold', () => {
    const wins = windows([[100n, 1, 'pause', 0, null], [200n, 2, 'pause', 1, null]]);
    const explain = explainer(wins, '/imu', 10n);
    expect(explain(95n, 205n)).toEqual(['recorder_paused']);
    expect(explain(80n, 205n)).toBeNull();
    expect(explainer(windows([[1n, 1, 'subscription', 1, '/cam']]), '/imu', 10n)).toBeNull();
  });
  it('lists explained gaps in the paused demo and passes', async () => {
    const r = await analyze(blobOf('fleet-paused-zstd.mcap'), contractOf('fleet-contract.json'));
    expect(r.overall).toBe('pass');
    const cam = r.checks[6].findings.find((f) => f.topic === '/camera/image/compressed');
    expect(cam.explained_gaps.map((g) => g.explained_by)).toEqual([['recorder_paused'], ['topic_unsubscribed']]);
    expect(render(r)).toContain('explained_gaps');
  });
  it('leaves recorded pauses out of the average rate', async () => {
    const c = contractOf('fleet-contract.json');
    c.get('topics').get('/imu').set('min_rate_hz', 198n);
    const r = await analyze(blobOf('fleet-paused-zstd.mcap'), c);
    const imu = r.checks[5].findings.find((f) => f.topic === '/imu');
    expect(imu.status).toBe('pass');
    expect(imu.observed_hz.v).toBeLessThan(198);
    expect(imu.active_hz.v).toBeGreaterThan(199);
    expect([imu.excluded_ns, imu.excluded_by]).toEqual([1000000000n, ['recorder_paused']]);
  });
});

describe('ROS 2 bag folders', () => {
  const meta = readFileSync(join(EX, 'fleet-bag', 'metadata.yaml'), 'utf8');
  const contract = () => contractOf('fleet-contract.json');
  const statusOf = (r) => Object.fromEntries(r.checks.map((x) => [x.id, x.status]));

  it('parses Humble metadata, including quoted QoS strings', () => {
    const info = parseInfo(meta);
    expect(info.storage_identifier).toBe('mcap');
    expect(info.files.map((f) => f.name)).toEqual(['fleet-bag_0.mcap', 'fleet-bag_1.mcap', 'fleet-bag_2.mcap']);
    expect(info.message_count).toBe(5500n);
    const q = parseYaml(meta).get('rosbag2_bagfile_information').get('topics_with_message_count')[0].get('topic_metadata').get('offered_qos_profiles');
    expect(q.startsWith('- history: 3\n  depth: 0\n')).toBe(true);
  });
  it('parses Jazzy-style nested QoS lists and rejects what it does not support', () => {
    const doc = parseYaml('a:\n  - x: 1\n    y:\n      - z: "q\\u00e9"\nb: {}\n');
    expect(doc.get('a')[0].get('y')[0].get('z')).toBe('qé');
    expect(doc.get('b').size).toBe(0);
    for (const bad of ['a: b\n  c: d', '\ta: 1', 'a: 1\na: 2', 'x: "open', 'x: [1, 2]', 'x: "\\ud800"']) expect(() => parseYaml(bad)).toThrow();
  });
  it('orders split files naturally and refuses non-MCAP bags', () => {
    expect(plan('b', ['b_10.mcap', 'b_2.mcap', 'notes.txt'], null).files.map((f) => f.name)).toEqual(['b_2.mcap', 'b_10.mcap']);
    const sqlite = meta.replace('storage_identifier: mcap', 'storage_identifier: sqlite3');
    expect(() => plan('b', ['fleet-bag_0.mcap'], sqlite)).toThrow(BagError);
  });
  it('matches the single-file recording it was split from', async () => {
    const single = await analyze(blobOf('fleet-zstd.mcap'), contract());
    const bag = await analyzeBag('fleet-bag', bagOf('fleet-bag'), contract());
    expect(bag.inventory.map((x) => [x.topic, x.message_count])).toEqual(single.inventory.map((x) => [x.topic, x.message_count]));
    expect(bag.checks[5].findings.map((f) => f.observed_hz.v)).toEqual(single.checks[5].findings.map((f) => f.observed_hz.v));
    expect(bag.inventory[0].location.file).toBe('fleet-bag_0.mcap');
    expect(render(bag)).toContain('ROS 2 bag folder');
  });
  it('fails a listed file that is missing and skips the partial checks', async () => {
    const files = bagOf('fleet-bag');
    files.delete('fleet-bag_1.mcap');
    const r = await analyzeBag('fleet-bag', files, contract());
    expect(r.scan_complete).toBe(false);
    expect(statusOf(r).C11).toBe('fail');
    expect(['C02', 'C07', 'C10'].map((k) => statusOf(r)[k])).toEqual(['skipped', 'skipped', 'skipped']);
    expect(r.bag.files[1].scan).toBe('missing');
  });
  it('fails a count that differs from metadata.yaml', async () => {
    const files = bagOf('fleet-bag');
    files.set('metadata.yaml', new Blob([meta.replace('message_count: 5500', 'message_count: 5501')]));
    const r = await analyzeBag('fleet-bag', files, contract());
    const bad = r.checks[10].findings.filter((f) => f.status === 'fail');
    expect(bad.map((f) => [f.scope, f.claimed, f.observed])).toEqual([['bag', 5501n, 5500]]);
  });
  it('catches a gap across a file boundary when a middle file is gone and there is no metadata', async () => {
    const files = bagOf('fleet-bag');
    files.delete('metadata.yaml');
    files.delete('fleet-bag_1.mcap');
    const r = await analyzeBag('fleet-bag', files, contract());
    expect(statusOf(r).C11).toBe('warn');
    const imu = r.checks[6].findings.find((f) => f.topic === '/imu');
    expect(imu.status).toBe('fail');
    expect([imu.evidence[0].previous.file, imu.evidence[0].current.file]).toEqual(['fleet-bag_0.mcap', 'fleet-bag_2.mcap']);
  });
  it('reports the cut-off file of an interrupted bag', async () => {
    const r = await analyzeBag('fleet-bag-interrupted', bagOf('fleet-bag-interrupted'), contract());
    expect(r.recovered.incomplete_file).toBe('fleet-bag-interrupted_2.mcap');
    expect(r.recovered.topics.reduce((a, t) => a + t.message_count, 0)).toBe(r.recovered.messages);
    expect(r.bag.files.map((f) => f.scan)).toEqual(['complete', 'complete', 'incomplete']);
  });
  it('warns about an unlisted .mcap file and does not scan it', async () => {
    const files = bagOf('fleet-bag');
    files.set('stray.mcap', blobOf('clean.mcap'));
    const r = await analyzeBag('fleet-bag', files, contract());
    expect(r.overall).toBe('warn');
    expect(r.bag.files.at(-1)).toMatchObject({ name: 'stray.mcap', listed: false, scan: 'not listed' });
  });
  it('compares first and last message times with metadata.yaml', async () => {
    for (const fast of [false, true]) {
      const ok = await analyzeBag('fleet-bag', bagOf('fleet-bag'), contract(), { fast });
      const spans = ok.checks[10].findings.filter((f) => 'claimed_start_ns' in f);
      expect(spans.map((f) => f.status)).toEqual(['pass', 'pass', 'pass', 'pass']);
      const r = await analyzeBag('fleet-bag-short-tail', bagOf('fleet-bag-short-tail'), contract(), { fast });
      const warn = r.checks[10].findings.filter((f) => f.status === 'warn');
      expect(warn.map((f) => f.file ?? f.scope)).toEqual(['fleet-bag-short-tail_2.mcap', 'bag']);
      expect(warn.map((f) => BigInt(f.claimed_end_ns) - BigInt(f.observed_last_ns))).toEqual([1500000000n, 1500000000n]);
    }
  });
  it('warns when a topic changes its channel between files, even without metadata.yaml', async () => {
    const files = bagOf('fleet-bag-channel-change');
    for (const f of [files, new Map([...files].filter(([n]) => n !== 'metadata.yaml'))]) {
      const r = await analyzeBag('fleet-bag-channel-change', f, contract());
      const changes = r.checks[10].findings.filter((x) => 'earlier_file' in x).map((x) => [x.topic, x.file, x.earlier_file]);
      expect(changes).toEqual([['/imu', 'fleet-bag-channel-change_1.mcap', 'fleet-bag-channel-change_0.mcap'],
        ['/scan', 'fleet-bag-channel-change_2.mcap', 'fleet-bag-channel-change_0.mcap']]);
    }
  });
  it('reads odd time values in metadata.yaml as unknown, not as unreadable metadata', () => {
    const info = parseInfo(meta.replaceAll('nanoseconds: ', 'nanoseconds: -'));
    expect(info.time).toBeNull();
    expect(info.files.map((f) => f.time)).toEqual([null, null, null]);
    expect(info.message_count).toBe(5500n);
  });
});

describe('summary index agreement (C01)', () => {
  const indexFinding = (r) => r.checks[0].findings.find((f) => 'summary_index' in f);
  it('passes a clean file', async () => {
    const f = indexFinding(await analyze(blobOf('clean.mcap'), contractOf('demo-contract.json'), { filename: 'clean.mcap' }));
    expect(f).toMatchObject({ status: 'pass', summary_index: 'present', summary_statistics: 'agrees', index_entries_checked: 2 });
  });
  it('warns about each wrong index entry, and fast mode falls back to a full scan', async () => {
    for (const fast of [false, true]) {
      const r = await analyze(blobOf('bad-index.mcap'), contractOf('demo-contract.json'), { filename: 'bad-index.mcap', fast });
      expect(r.overall).toBe('warn');
      expect(r.scan_mode).toBe('full');
      if (fast) expect(r.fast_mode_fallback).toBe(BAD_METADATA_INDEX);
      expect(indexFinding(r).evidence.map((e) => [e.index, e.problem])).toEqual([
        ['attachment', 'points to a Metadata record, not an Attachment record'],
        ['metadata', 'does not point to the start of a Metadata record'],
      ]);
    }
  });
  it('reads an index-less file with rosbag2 metadata cleanly', async () => {
    const r = await analyze(blobOf('indexless-rosbag2.mcap'), contractOf('demo-contract.json'), { filename: 'indexless-rosbag2.mcap' });
    expect(r.overall).toBe('pass');
    expect(indexFinding(r)).toMatchObject({ status: 'pass', summary_index: 'absent', summary_statistics: 'agrees' });
  });
  it('checkIndex reports wrong lengths, partial indexes and differing statistics in a fixed order', () => {
    const observed = { message_count: 3, schema_count: 1, channel_count: 1, attachment_count: 0, metadata_count: 0, chunk_count: 2,
      message_start_time: 10n, message_end_time: 30n, channel_message_counts: new Map([[1, 3]]) };
    const targets = new Map([[100, ['chunk', 50, 'zstd|40|90|0|9']], [200, ['chunk', 60, 'zstd|50|99|10|19']]]);
    const stats = { ...observed, message_count: 4, message_end_time: 31n, channel_message_counts: new Map([[1, 3], [2, 1]]) };
    const ix = checkIndex(targets, { chunk: [[100, 51, 'zstd|40|90|0|9']], attachment: [], metadata: [] }, stats, observed);
    expect(ix.issues.map((i) => i.problem ?? `${i.field}${i.channel_id ? `:${i.channel_id}` : ''}`)).toEqual([
      'gives a length of 51 bytes; the Chunk record there is 50 bytes', 'indexes 1 of the 2 Chunk records',
      'message_count', 'message_end_time', 'channel_message_counts:2']);
    expect(ix.statistics).toBe('differs');
    expect(checkIndex(null, { chunk: [], attachment: [], metadata: [] }, null, observed).limit_reached).toBe(true);
  });
});

describe('C08 largest backwards jump', () => {
  it('reports the largest regression and where it happened', async () => {
    const r = await analyze(blobOf('faults.mcap'), contractOf('demo-contract.json'), { filename: 'faults.mcap' });
    const f = r.checks[7].findings[0];
    expect(f.status).toBe('fail');
    expect(f.largest_regression_ns).toBe(100_000_000n);
    expect([f.largest_regression.previous.log_time, f.largest_regression.current.log_time]).toEqual([800_000_000n, 700_000_000n]);
    const clean = (await analyze(blobOf('clean.mcap'), contractOf('demo-contract.json'), { filename: 'clean.mcap' })).checks[7].findings[0];
    expect(clean.largest_regression_ns).toBeUndefined();
  });
});
