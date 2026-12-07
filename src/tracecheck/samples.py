"""Deterministic invented recordings; no robot data, imported assets, or fault execution."""

import json
import struct
import zlib
from pathlib import Path

from mcap.writer import CompressionType, IndexType, Writer

DYNREC = 'rosbag2_dynamic_recorder_interfaces/msg/'

CONTRACT = {'version': 1, 'name': 'Synthetic 10 Hz demo (edit for your recording)', 'profile': '',
            'metadata': {'session': {'software_version': 'demo-1'}}, 'topics': {
                '/demo/position': {'required': True, 'message_encoding': 'json', 'schema_name': 'DemoPosition',
                 'schema_encoding': 'jsonschema', 'min_count': 11, 'max_count': 11,
                 'clock_confirmed': True, 'time_basis': 'log_time', 'min_rate_hz': 10, 'max_rate_hz': 10,
                 'max_gap_ns': 100000000, 'check_regression': True, 'sequence': 'increment_mod32',
                 'interval_ns': [0, 1000000000], 'boundary_tolerance_ns': 0}}}

# Contract for the larger multi-topic demo written by write_fleet_sample().
FLEET_CONTRACT = {
    'version': 1, 'name': 'Synthetic mobile-robot demo', 'missing_crc': 'warn',
    'metadata': {'session': {'robot_id': None, 'software_version': None}},
    'topics': {
        '/imu': {'message_encoding': 'cdr', 'schema_name': 'sensor_msgs/msg/Imu', 'clock_confirmed': True,
                 'min_rate_hz': 190, 'max_rate_hz': 210, 'max_gap_ns': 20000000, 'check_regression': True},
        '/odom': {'message_encoding': 'cdr', 'schema_name': 'nav_msgs/msg/Odometry', 'clock_confirmed': True,
                  'min_rate_hz': 45, 'max_rate_hz': 55, 'max_gap_ns': 50000000, 'check_regression': True},
        '/scan': {'message_encoding': 'cdr', 'schema_name': 'sensor_msgs/msg/LaserScan', 'clock_confirmed': True,
                  'min_rate_hz': 9, 'max_rate_hz': 11, 'max_gap_ns': 200000000},
        '/camera/image/compressed': {'message_encoding': 'cdr', 'schema_name': 'sensor_msgs/msg/CompressedImage',
                                     'clock_confirmed': True, 'min_rate_hz': 14, 'max_rate_hz': 16,
                                     'max_gap_ns': 150000000},
    },
}


def write_sample(path, fault=False, chunked=True, compression=CompressionType.NONE, crc=True,
                 times=None, seq=None, metadata=True, schema=True, encoding='json'):
    with Path(path).open('wb') as f:
        w = Writer(f, use_chunking=chunked, compression=compression, enable_crcs=crc, enable_data_crcs=crc)
        w.start(profile='', library='backplane-tracecheck synthetic generator')
        sid = w.register_schema('DemoPosition', 'jsonschema', b'{"type":"object"}') if schema else 0
        cid = w.register_channel('/demo/position', encoding, sid)
        if metadata and not fault:
            w.add_metadata('session', {'software_version': 'demo-1'})
        ts = times if times is not None else ([0,100000000,200000000,800000000,700000000,1000000000] if fault else [i*100000000 for i in range(11)])
        for i,t in enumerate(ts):
            sequence = seq[i] if seq is not None else (i+2 if fault and i>=3 else i)
            w.add_message(cid, t, b'{"x":1,"synthetic":true}', t, sequence=sequence)
        w.finish()


def write_bad_index_sample(path):
    """A valid recording whose summary indexes point to the wrong places, as a buggy writer could produce.

    Every record is intact; only the summary is wrong: the Metadata index entry points 20 bytes past the start of
    its record, and the Attachment index entry points at the Metadata record. The summary CRC is recomputed, so
    the file is otherwise well formed. Readers that trust the index would show wrong metadata and attachments.
    """
    with Path(path).open('wb') as f:
        w = Writer(f, compression=CompressionType.NONE, enable_crcs=True, enable_data_crcs=True)
        w.start(profile='', library='backplane-tracecheck synthetic generator')
        sid = w.register_schema('DemoPosition', 'jsonschema', b'{"type":"object"}')
        cid = w.register_channel('/demo/position', 'json', sid)
        w.add_metadata('session', {'software_version': 'demo-1'})
        for i in range(11):
            t = i * 100000000
            w.add_message(cid, t, b'{"x":1,"synthetic":true}', t, sequence=i)
        w.add_attachment(create_time=0, log_time=500000000, name='calibration.yaml', media_type='application/yaml',
                         data=b'synthetic: true\n')
        w.finish()
    data = bytearray(Path(path).read_bytes())
    footer_at = len(data) - 8 - 29
    summary_start = struct.unpack_from('<Q', data, footer_at + 9)[0]
    meta_at = None
    pos = summary_start
    while pos < footer_at:
        op, length = data[pos], struct.unpack_from('<Q', data, pos + 1)[0]
        if op == 0x0D:  # MetadataIndex: remember the true offset, then point 20 bytes past it
            meta_at = struct.unpack_from('<Q', data, pos + 9)[0]
            struct.pack_into('<Q', data, pos + 9, meta_at + 20)
        pos += 9 + length
    pos = summary_start
    while pos < footer_at:
        op, length = data[pos], struct.unpack_from('<Q', data, pos + 1)[0]
        if op == 0x0A:  # AttachmentIndex: point at the Metadata record instead
            struct.pack_into('<Q', data, pos + 9, meta_at)
        pos += 9 + length
    struct.pack_into('<I', data, footer_at + 25, zlib.crc32(bytes(data[summary_start:footer_at + 25])))
    Path(path).write_bytes(bytes(data))


def write_indexless_rosbag2_sample(path):
    """No chunk, message, attachment or metadata indexes, with an embedded ``rosbag2`` Metadata record.

    ROS 2's own MCAP reader has been reported to mis-read message 2 of such files (rosbag2 issue #2530); a full
    scan reads the records directly and is not affected.
    """
    with Path(path).open('wb') as f:
        w = Writer(f, compression=CompressionType.ZSTD, index_types=IndexType.NONE, enable_crcs=True)
        w.start(profile='', library='backplane-tracecheck synthetic generator')
        sid = w.register_schema('DemoPosition', 'jsonschema', b'{"type":"object"}')
        cid = w.register_channel('/demo/position', 'json', sid)
        w.add_metadata('session', {'software_version': 'demo-1'})
        w.add_metadata('rosbag2', {'serialized_metadata': 'rosbag2_bagfile_information:\n  version: 9\n'
                                   '  storage_identifier: mcap\n  message_count: 11\n'})
        for i in range(11):
            t = i * 100000000
            w.add_message(cid, t, b'{"x":1,"synthetic":true}', t, sequence=i)
        w.finish()


def write_indexless_attachment_sample(path, bad_crc=False):
    """No indexes, plus an attachment and a metadata record; with ``bad_crc``, one chunk's stored CRC is wrong.

    Readers that rely on indexes can miss unindexed attachments and metadata, and some skip CRC checks when they fall
    back to reading records directly (MCAP PR #1932, Python SeekingReader). Tracecheck reads every record: it must
    find the metadata and count the attachment, and in fast mode fall back to a full scan that still checks every
    chunk CRC. Uncompressed chunks, one message each; for ``bad_crc`` the third chunk's CRC is changed after writing.
    """
    with Path(path).open('wb') as f:
        w = Writer(f, chunk_size=1, compression=CompressionType.NONE, index_types=IndexType.NONE, enable_crcs=True)
        w.start(profile='', library='backplane-tracecheck synthetic generator')
        sid = w.register_schema('DemoPosition', 'jsonschema', b'{"type":"object"}')
        cid = w.register_channel('/demo/position', 'json', sid)
        w.add_metadata('session', {'software_version': 'demo-1'})
        for i in range(11):
            t = i * 100000000
            w.add_message(cid, t, b'{"x":1,"synthetic":true}', t, sequence=i)
        w.add_attachment(create_time=0, log_time=500000000, name='calibration.yaml', media_type='application/yaml',
                         data=b'synthetic: true\n')
        w.finish()
    if not bad_crc:
        return
    data = bytearray(Path(path).read_bytes())
    pos, chunks = 8, 0
    while pos + 9 <= len(data):
        op, length = data[pos], struct.unpack_from('<Q', data, pos + 1)[0]
        if op == 0x06:  # Chunk: start, end, uncompressed size (u64 each), then the uncompressed CRC (u32)
            chunks += 1
            if chunks == 3:
                crc_at = pos + 9 + 24
                struct.pack_into('<I', data, crc_at, struct.unpack_from('<I', data, crc_at)[0] ^ 0xFFFFFFFF)
                break
        if op == 0x02:  # Footer
            break
        pos += 9 + length
    Path(path).write_bytes(bytes(data))


def write_shared_boundary_sample(path):
    """Two topics with identical timestamps, one message per chunk, so neighbouring chunks share a boundary time.

    Chunk N ends at time t (``/demo/position``) and chunk N+1 starts at the same t (``/demo/velocity``). That is
    contact, not overlap or time going backwards, and must not be reported as a problem (compare MCAP PR #1931).
    """
    with Path(path).open('wb') as f:
        w = Writer(f, chunk_size=1, compression=CompressionType.NONE, enable_crcs=True, enable_data_crcs=True)
        w.start(profile='', library='backplane-tracecheck synthetic generator')
        sid = w.register_schema('DemoPosition', 'jsonschema', b'{"type":"object"}')
        pos = w.register_channel('/demo/position', 'json', sid)
        vel = w.register_channel('/demo/velocity', 'json', sid)
        w.add_metadata('session', {'software_version': 'demo-1'})
        for i in range(11):
            t = i * 100000000
            w.add_message(pos, t, b'{"x":1,"synthetic":true}', t, sequence=i)
            w.add_message(vel, t, b'{"v":0,"synthetic":true}', t, sequence=i)
        w.finish()


def _rec(op, body):
    return bytes([op]) + struct.pack('<Q', len(body)) + body


def _s(text):
    b = text.encode()
    return struct.pack('<I', len(b)) + b


def write_compressed_frame_sample(path, codec, defect=None):
    """The demo recording hand-written as one compressed chunk of exactly 128 KiB, optionally with a framing defect.

    Compressors work in 128 KiB pieces, so input sizes that are exact multiples of 128 KiB are a classic edge case
    (compare rosbag2 PRs #2578 / #2579: a zstd compressor that never finished its frame for such inputs, or for empty
    ones). Every record and CRC is valid; only the compressed bytes differ. ``defect``:

    * ``None``: a correct frame (must pass). For ``lz4``, ``'two-frames'`` splits the data over two valid frames.
    * ``'unfinished'``: all the data is there but the frame is never finished (zstd: no block marked last; lz4: no
      EndMark). Must fail the same way in Python and in the browser.
    * ``'truncated'``: the frame is cut short.
    * ``'empty'``: an extra chunk declaring 0 bytes whose zstd frame has a header and nothing else.
    """
    import lz4.frame
    import zstandard

    def zstd_unfinished(raw):
        co = zstandard.ZstdCompressor().compressobj()
        return co.compress(raw) + co.flush(zstandard.COMPRESSOBJ_FLUSH_BLOCK)

    schema = _rec(0x03, struct.pack('<H', 1) + _s('DemoPosition') + _s('jsonschema') + _s('{"type":"object"}'))
    channel = _rec(0x04, struct.pack('<HH', 1, 1) + _s('/demo/position') + _s('json') + struct.pack('<I', 0))

    def messages(pad):
        out = b''
        for i in range(11):
            t = i * 100000000
            payload = b'{"x":1,"synthetic":true' + (b',"pad":"' + b'.' * pad + b'"' if i == 0 and pad else b'') + b'}'
            out += _rec(0x05, struct.pack('<HIQQ', 1, i, t, t) + payload)
        return out

    base = len(schema + channel + messages(0))
    raw = schema + channel + messages(128 * 1024 - base - len(b',"pad":""'))
    assert len(raw) == 128 * 1024

    def chunk(raw, name, data, t0=0, t1=1000000000):
        return _rec(0x06, struct.pack('<QQQI', t0, t1, len(raw), zlib.crc32(raw)) + _s(name)
                    + struct.pack('<Q', len(data)) + data)

    if codec == 'zstd':
        data = {None: zstandard.ZstdCompressor().compress, 'unfinished': zstd_unfinished,
                'truncated': lambda r: zstandard.ZstdCompressor().compress(r)[:-5],
                'empty': zstandard.ZstdCompressor().compress}[defect](raw)
    else:
        half = len(raw) // 2
        data = {None: lambda r: lz4.frame.compress(r),
                'two-frames': lambda r: lz4.frame.compress(r[:half]) + lz4.frame.compress(r[half:]),
                'unfinished': lambda r: lz4.frame.compress(r)[:-4],  # drop the EndMark
                'truncated': lambda r: lz4.frame.compress(r)[:-9]}[defect](raw)
    body = MAGIC_BYTES + _rec(0x01, _s('') + _s('backplane-tracecheck synthetic generator'))
    body += chunk(raw, codec, data)
    if defect == 'empty':  # frame header only: the finished empty frame without its one (last, empty) block
        body += chunk(b'', 'zstd', zstandard.ZstdCompressor().compress(b'')[:-3], 1000000000, 1000000000)
    body += _rec(0x0C, _s('session') + struct.pack('<I', len(_s('software_version') + _s('demo-1')))
                 + _s('software_version') + _s('demo-1'))
    body += _rec(0x0F, struct.pack('<I', zlib.crc32(body)))
    body += _rec(0x02, struct.pack('<QQI', 0, 0, 0)) + MAGIC_BYTES
    Path(path).write_bytes(body)


MAGIC_BYTES = b'\x89MCAP0\r\n'


def _cdr_event(stamp_ns, *fields):
    """Little-endian plain CDR for a dynrec event: Time stamp, then uint8 (int) and string (str) fields."""
    out = bytearray(b'\x00\x01\x00\x00')

    def align(n):
        out.extend(b'\x00' * ((-(len(out) - 4)) % n))

    align(4)
    out += struct.pack('<iI', stamp_ns // 1_000_000_000, stamp_ns % 1_000_000_000)
    for f in fields:
        if isinstance(f, int):
            out.append(f)
        else:
            b = f.encode()
            align(4)
            out += struct.pack('<I', len(b) + 1) + b + b'\x00'
    return bytes(out)


FLEET_RATES = {'/imu': 200, '/odom': 50, '/scan': 10, '/camera/image/compressed': 15}
FLEET_START = 1_760_000_000_000_000_000  # fixed epoch, 2025-10-09
FLEET_QOS = '- history: 3\n  depth: 0\n'


def fleet_span(seconds, span=None):
    """(first, last) log_time written by write_fleet_sample() with these arguments (no dropouts or pauses)."""
    times = []
    for hz in FLEET_RATES.values():
        period = 1_000_000_000 // hz
        kept = [i * period for i in range(seconds * hz) if not span or span[0] * 1e9 <= i * period < span[1] * 1e9]
        if kept:
            times += [kept[0], kept[-1]]
    return FLEET_START + min(times), FLEET_START + max(times)


def write_fleet_sample(path, seconds=60, compression=CompressionType.ZSTD, dropout=None, payload_scale=1,
                       chunk_size=1024 * 1024, pauses=(), unsubscribed=(), span=None, qos=None, schema_text=None):
    """A multi-topic, ROS 2-shaped synthetic recording (payloads are filler bytes, not real CDR).

    ``dropout`` = (topic, start_s, end_s) removes that topic's messages in the window to create a gap.
    ``payload_scale`` multiplies payload sizes, to produce large files for streaming tests.
    ``pauses`` = [(start_s, end_s)] and ``unsubscribed`` = [(topic, start_s, end_s)] remove messages
    like a dynrec recorder would, and write its PauseEvent / SubscriptionChangeEvent messages
    (real CDR, following the rosbag2_dynamic_recorder 0.2.0 message definitions).
    ``span`` = (start_s, end_s) keeps only that slice of the recording, as one split file of a bag.
    ``qos`` / ``schema_text`` = {topic: text} replace a topic's recorded QoS profile / schema definition.
    Returns the message count per topic.
    """
    start = FLEET_START
    rates = FLEET_RATES
    sizes = {'/imu': 300, '/odom': 700, '/scan': 4400, '/camera/image/compressed': 60000}
    types = [('/imu', 'sensor_msgs/msg/Imu'), ('/odom', 'nav_msgs/msg/Odometry'),
             ('/scan', 'sensor_msgs/msg/LaserScan'), ('/camera/image/compressed', 'sensor_msgs/msg/CompressedImage')]
    recorder = bool(pauses or unsubscribed)
    with Path(path).open('wb') as f:
        w = Writer(f, compression=compression, chunk_size=chunk_size)
        w.start(profile='ros2', library='backplane-tracecheck synthetic generator')
        cids = {}
        for topic, schema in types:
            text = (schema_text or {}).get(topic, f'# synthetic placeholder for {schema}')
            sid = w.register_schema(schema, 'ros2msg', text.encode())
            cids[topic] = w.register_channel(topic, 'cdr', sid,
                                             {'offered_qos_profiles': (qos or {}).get(topic, FLEET_QOS)})
        if recorder:
            for name, short in [('pause', 'PauseEvent'), ('subscription_change', 'SubscriptionChangeEvent')]:
                sid = w.register_schema(DYNREC + short, 'ros2msg', f'# synthetic placeholder for {short}'.encode())
                cids[name] = w.register_channel(f'/dynamic_recorder/events/{name}', 'cdr', sid)
        w.add_metadata('session', {'robot_id': 'demo-amr-01', 'software_version': 'demo-2.3.1', 'synthetic': 'true'})
        events = []
        for topic, hz in rates.items():
            period = 1_000_000_000 // hz
            for i in range(seconds * hz):
                t = start + i * period
                if dropout and dropout[0] == topic and dropout[1] * 1e9 <= i * period < dropout[2] * 1e9:
                    continue
                if any(a * 1e9 <= i * period < b * 1e9 for a, b in pauses):
                    continue
                if any(u == topic and a * 1e9 <= i * period < b * 1e9 for u, a, b in unsubscribed):
                    continue
                if span and not span[0] * 1e9 <= i * period < span[1] * 1e9:
                    continue
                events.append((t, topic, i, None))
        node = '/dynamic_recorder'
        if recorder:
            for topic, schema in types:
                events.append((start, 'subscription_change', 0, _cdr_event(start, topic, schema, 0, 'startup', node)))
            for a, b in pauses:
                ta, tb = start + int(a * 1e9), start + int(b * 1e9)
                events.append((ta, 'pause', 0, _cdr_event(ta, 0, 'service:pause', node)))
                events.append((tb, 'pause', 0, _cdr_event(tb, 1, 'service:resume', node)))
            for topic, a, b in unsubscribed:
                schema = dict(types)[topic]
                ta, tb = start + int(a * 1e9), start + int(b * 1e9)
                events.append((ta, 'subscription_change', 0,
                               _cdr_event(ta, topic, schema, 1, 'service:unsubscribe_topics', node)))
                events.append((tb, 'subscription_change', 0,
                               _cdr_event(tb, topic, schema, 0, 'service:subscribe_topics', node)))
        events.sort(key=lambda e: (e[0], e[1], e[2]))
        blobs = {topic: bytes((i * 31 + 7) & 0xFF for i in range(n * payload_scale)) for topic, n in sizes.items()}
        for seq, (t, topic, i, payload) in enumerate(events):
            if payload is None:
                w.add_message(cids[topic], t, blobs[topic], t, sequence=i)
            else:
                w.add_message(cids[topic], t, payload, t, sequence=seq)
        w.finish()
    counts = {topic: 0 for topic, _ in types}
    for _t, topic, _i, payload in events:
        if payload is None:
            counts[topic] += 1
    return counts


def write_bag_sample(folder, name, seconds=20, splits=(7, 14), metadata=True, tail_claim_ns=0, channel_changes=False):
    """A rosbag2-style bag folder: the fleet recording split by time into ``{name}_N.mcap`` files.

    Each file registers its own schemas and channels, as rosbag2 does. ``metadata.yaml`` follows the
    ROS 2 Humble layout (QoS profiles as one quoted string); its starting times and durations are the first and last
    message times, as rosbag2 writes them. ``tail_claim_ns`` makes metadata.yaml claim that the recording (and its
    last file) ran that much longer than the messages show. ``channel_changes`` changes the /imu QoS profile in the
    second file and the /scan schema definition in the third, as when files of different recordings are mixed.
    Returns the file names in order.
    """
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    bounds = [0, *splits, seconds]
    files, totals = [], {}
    for n, (a, b) in enumerate(zip(bounds, bounds[1:], strict=False)):
        fname = f'{name}_{n}.mcap'
        qos = {'/imu': '- history: 1\n  depth: 10\n'} if channel_changes and n == 1 else None
        text = {'/scan': '# synthetic placeholder for sensor_msgs/msg/LaserScan (revised)'} \
            if channel_changes and n == 2 else None
        counts = write_fleet_sample(folder/fname, seconds=seconds, span=(a, b), qos=qos, schema_text=text)
        first, last = fleet_span(seconds, (a, b))
        files.append((fname, first, last - first, sum(counts.values())))
        for topic, k in counts.items():
            totals[topic] = totals.get(topic, 0) + k
    if not metadata:
        return [f[0] for f in files]
    if tail_claim_ns:
        fname, first, duration, k = files[-1]
        files[-1] = (fname, first, duration + tail_claim_ns, k)
    start, end = fleet_span(seconds)
    types = {'/imu': 'sensor_msgs/msg/Imu', '/odom': 'nav_msgs/msg/Odometry', '/scan': 'sensor_msgs/msg/LaserScan',
             '/camera/image/compressed': 'sensor_msgs/msg/CompressedImage'}
    qos = '"- history: 3\\n  depth: 0\\n  reliability: 1\\n  durability: 2\\n  avoid_ros_namespace_conventions: false\\n"'
    lines = ['rosbag2_bagfile_information:', '  version: 5', '  storage_identifier: mcap',
             '  duration:', f'    nanoseconds: {end - start + tail_claim_ns}',
             '  starting_time:', f'    nanoseconds_since_epoch: {start}',
             f'  message_count: {sum(totals.values())}', '  topics_with_message_count:']
    for topic, kind in types.items():
        lines += ['    - topic_metadata:', f'        name: {topic}', f'        type: {kind}',
                  '        serialization_format: cdr', f'        offered_qos_profiles: {qos}',
                  f'      message_count: {totals[topic]}']
    lines += ['  compression_format: ""', '  compression_mode: ""', '  relative_file_paths:']
    lines += [f'    - {f[0]}' for f in files]
    lines += ['  files:']
    for fname, first, duration, k in files:
        lines += [f'    - path: {fname}', '      starting_time:',
                  f'        nanoseconds_since_epoch: {first}',
                  '      duration:', f'        nanoseconds: {duration}', f'      message_count: {k}']
    lines += ['  custom_data: ~', '  ros_distro: humble', '']
    (folder/'metadata.yaml').write_bytes('\n'.join(lines).encode('utf-8'))
    return [f[0] for f in files]


def generate(dest):
    dest = Path(dest)
    dest.mkdir(exist_ok=True)
    (dest/'demo-contract.json').write_text(json.dumps(CONTRACT, indent=2), encoding='utf-8')
    (dest/'fleet-contract.json').write_text(json.dumps(FLEET_CONTRACT, indent=2), encoding='utf-8')
    write_sample(dest/'clean.mcap')
    write_sample(dest/'clean-zstd.mcap', compression=CompressionType.ZSTD)
    write_sample(dest/'clean-lz4.mcap', compression=CompressionType.LZ4)
    write_sample(dest/'faults.mcap', fault=True)
    write_sample(dest/'unchunked.mcap', chunked=False)
    write_sample(dest/'no-crc.mcap', compression=CompressionType.ZSTD, crc=False)
    write_sample(dest/'unsupported-codec.mcap', compression=CompressionType.ZSTD, crc=False)
    p = dest/'unsupported-codec.mcap'
    p.write_bytes(p.read_bytes().replace(b'zstd', b'brot'))
    (dest/'malformed.mcap').write_bytes(b'not an MCAP recording\x00')
    (dest/'truncated.mcap').write_bytes((dest/'clean.mcap').read_bytes()[:-12])
    # Intact records, wrong summary indexes (a writer bug of the kind fixed in MCAP TypeScript 2.4.0).
    write_bad_index_sample(dest/'bad-index.mcap')
    # No indexes at all, with embedded rosbag2 metadata: must read cleanly.
    write_indexless_rosbag2_sample(dest/'indexless-rosbag2.mcap')
    # No indexes, with an attachment and metadata: every record must still be found (fast mode falls back to full).
    write_indexless_attachment_sample(dest/'indexless-attachment.mcap')
    # The same with one wrong chunk CRC: the fallback full scan must still check CRCs and stop with no conclusions.
    write_indexless_attachment_sample(dest/'indexless-badcrc.mcap', bad_crc=True)
    # Neighbouring chunks that share a boundary timestamp: contact, not overlap; must pass.
    write_shared_boundary_sample(dest/'shared-boundary.mcap')
    # One compressed chunk of exactly 128 KiB: correct frames pass; unfinished, cut-short or header-only frames fail,
    # identically in Python and in the browser (compare rosbag2 PRs #2578 / #2579).
    write_compressed_frame_sample(dest/'zstd-128k.mcap', 'zstd')
    write_compressed_frame_sample(dest/'zstd-unfinished.mcap', 'zstd', 'unfinished')
    write_compressed_frame_sample(dest/'zstd-truncated.mcap', 'zstd', 'truncated')
    write_compressed_frame_sample(dest/'zstd-empty-frame.mcap', 'zstd', 'empty')
    write_compressed_frame_sample(dest/'lz4-128k-two-frames.mcap', 'lz4', 'two-frames')
    write_compressed_frame_sample(dest/'lz4-unfinished.mcap', 'lz4', 'unfinished')
    write_fleet_sample(dest/'fleet-zstd.mcap', seconds=20)
    # Cut part-way through the message data, like a recorder that stopped mid-write: no summary, no footer.
    fleet = (dest/'fleet-zstd.mcap').read_bytes()
    (dest/'interrupted-zstd.mcap').write_bytes(fleet[:len(fleet) * 55 // 100])
    write_fleet_sample(dest/'fleet-dropout-lz4.mcap', seconds=20, compression=CompressionType.LZ4,
                       dropout=('/scan', 8, 9.5))
    # A dynrec-style recording: paused for 1 s, and the camera topic unsubscribed for 0.8 s.
    write_fleet_sample(dest/'fleet-paused-zstd.mcap', seconds=30, pauses=[(8, 9)],
                       unsubscribed=[('/camera/image/compressed', 20, 20.8)])
    # A ROS 2 bag folder: metadata.yaml plus three split files, checked as one recording.
    write_bag_sample(dest/'fleet-bag', 'fleet-bag')
    # metadata.yaml says the recording ran 1.5 s longer than its messages show (C11 warns about the time span).
    write_bag_sample(dest/'fleet-bag-short-tail', 'fleet-bag-short-tail', tail_claim_ns=1_500_000_000)
    # Files whose channels change between splits: /imu QoS in file 2, /scan schema in file 3 (C11 warns).
    write_bag_sample(dest/'fleet-bag-channel-change', 'fleet-bag-channel-change', channel_changes=True)
    # The same bag after a recorder stopped unexpectedly: no metadata.yaml, last file cut off.
    names = write_bag_sample(dest/'fleet-bag-interrupted', 'fleet-bag-interrupted', metadata=False)
    last = dest/'fleet-bag-interrupted'/names[-1]
    data = last.read_bytes()
    last.write_bytes(data[:len(data) * 60 // 100])
