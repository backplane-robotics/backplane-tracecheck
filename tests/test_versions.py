"""The Python package, the browser engine and the website package must report the same version."""

import json
import re
from pathlib import Path

from tracecheck import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_versions_match():
    engine = (ROOT / "web" / "src" / "engine" / "engine.js").read_text(encoding="utf-8")
    js = re.search(r"export const VERSION = '([^']+)';", engine).group(1)
    package = json.loads((ROOT / "web" / "package.json").read_text(encoding="utf-8"))["version"]
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))
    assert {__version__, js, package, lock["version"], lock["packages"][""]["version"]} == {__version__}
