"""Writes examples/compression-cases.json: small compressed-chunk edge cases shared by the Python and browser tests.

Run from the repo root with the project venv. Each case is checked by tests/test_streaming.py (FramingTests) and
web/test/engine.test.js against the same expected result, so the two engines must agree on every one.
"""
import json
import sys
from pathlib import Path

import lz4.frame
import zstandard

sys.path.insert(0, "src")
from tracecheck.reader import ScanError, decompress  # noqa: E402

data = b"synthetic chunk records " * 8  # 192 bytes
z = zstandard.ZstdCompressor().compress(data)
zc = zstandard.ZstdCompressor(write_checksum=True).compress(data)
co = zstandard.ZstdCompressor().compressobj()
zu = co.compress(data) + co.flush(zstandard.COMPRESSOBJ_FLUSH_BLOCK)
skip = b"\x50\x2a\x4d\x18" + (3).to_bytes(4, "little") + b"abc"
l4 = lz4.frame.compress(data)
l4c = lz4.frame.compress(data, content_checksum=True)
n = len(data)
cases = [
    ("zstd finished frame", "zstd", z, n),
    ("zstd frame never finished", "zstd", zu, n),
    ("zstd frame cut short", "zstd", z[:-5], n),
    ("zstd no data", "zstd", b"", n),
    ("zstd no data, 0 bytes declared", "zstd", b"", 0),
    ("zstd frame header only, 0 bytes declared", "zstd", zstandard.ZstdCompressor().compress(b"")[:-3], 0),
    ("zstd two frames", "zstd", z + z, 2 * n),
    ("zstd trailing bytes", "zstd", z + b"xx", n),
    ("zstd checksum present", "zstd", zc, n),
    ("zstd checksum cut short", "zstd", zc[:-2], n),
    ("zstd skippable frame first", "zstd", skip + z, n),
    ("zstd skippable frame cut short", "zstd", z + skip[:-1], n),
    ("lz4 finished frame", "lz4", l4, n),
    ("lz4 no EndMark", "lz4", l4[:-4], n),
    ("lz4 block cut short", "lz4", l4[:-9], n),
    ("lz4 EndMark cut short", "lz4", l4[:-2], n),
    ("lz4 no data", "lz4", b"", n),
    ("lz4 two frames", "lz4", l4 + l4, 2 * n),
    ("lz4 trailing bytes", "lz4", l4 + b"xx", n),
    ("lz4 skippable frame first", "lz4", skip + l4, n),
    ("lz4 content checksum present", "lz4", l4c, n),
    ("lz4 content checksum cut short", "lz4", l4c[:-2], n),
]
out = []
for name, codec, blob, size in cases:
    try:
        result = f"ok {len(decompress(codec, blob, size))}"
    except ScanError as e:
        result = f"error: {e}"
    out.append({"name": name, "compression": codec, "size": size, "hex": blob.hex(), "result": result})
doc = {"description": "Compressed-chunk edge cases; both engines must give exactly `result`. "
       "Written by tests/make_compression_cases.py.", "cases": out}
Path("examples/compression-cases.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
for c in out:
    print(f"{c['name']:45} {c['result']}")
