# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Website
- New `/insights/` index page listing all articles and free reference tools, added to the site navigation, home page
  ("Insights & resources" section and footer) and sitemap.
- New article: "Why a readable MCAP file isn't necessarily a valid recording", at
  `/insights/readable-mcap-valid-recording/`, linked from the Tracecheck page and listed in the sitemap.
- The Tracecheck page's version label shows the current version before JavaScript runs (it said v0.4.0); the version
  test now covers it.

## [0.5.0] - 2026-12-07

### Added
- C11 (bag folders) now also checks how a recording ends and whether its files belong together:
  - The first and last message times of each file, and of the whole bag, are compared with `starting_time` and
    `duration` in `metadata.yaml`. A difference warns (for example, messages missing at the end of a copy). Odd or
    missing time values only skip this comparison; they never make `metadata.yaml` unreadable.
  - A topic whose message encoding or schema changes between split files warns, as does a topic whose channel
    metadata (for example the recorded QoS profiles) changes. These are reported even without `metadata.yaml`.
  - Works in full and fast mode (fast mode uses each file's Statistics record), identically in Python and the
    browser. New examples `fleet-bag-short-tail` and `fleet-bag-channel-change`; the `fleet-bag` example's
    `metadata.yaml` now gives exact first/last message times, as rosbag2 writes them.

### Fixed
- Reports made in the browser named version 0.4.0 after the 0.4.1 release; a new test keeps the Python package,
  browser engine and website package versions in step.

## [0.4.1] - 2026-11-30

### Fixed
- Compressed chunks: the Python and browser engines now give the same result for every framing edge case. A zstd
  frame that holds all of its data but was never finished (no block marked last) used to pass in Python and fail in
  the browser; an LZ4 frame without its EndMark did the same. Both are now reported in both engines as an incomplete
  scan (C01 fail), as the standard zstd and LZ4 tools treat them. Prompted by rosbag2 PRs #2578 / #2579 (a zstd
  compressor that did not finish its frame for inputs of exactly 128 KiB, or empty ones).
- LZ4 chunks made of several frames, or starting with a skippable frame, are valid and now pass in Python too (they
  already passed in the browser).
- A cut-short zstd or LZ4 chunk now gives the same error text in both engines; a zstd frame whose checksum or a
  skippable frame that is cut short is reported as truncated in the browser too.
- New examples `zstd-128k.mcap`, `zstd-unfinished.mcap`, `zstd-truncated.mcap`, `zstd-empty-frame.mcap`,
  `lz4-128k-two-frames.mcap` and `lz4-unfinished.mcap` (one 128 KiB chunk each), checked in full and fast mode in
  both engines, and `examples/compression-cases.json`: 22 small compressed-chunk edge cases that both engines must
  answer identically.
- `tracecheck serve`: a recording whose file name starts with `-` (for example `-x.mcap`) could not be checked; the
  name is now passed as a single `--name=` argument.
- `tracecheck verify`: a deeply nested (malformed) manifest now gives a clear error and exit code 2 instead of a
  traceback and exit code 1.
- `tracecheck --help` no longer lists the internal `_worker` command.

### Security and maintenance
- Regression tests and examples for two reader problems reported upstream, which Tracecheck is not affected by:
  `indexless-attachment.mcap` / `indexless-badcrc.mcap` (no indexes, an attachment and metadata, and one wrong chunk
  CRC; compare MCAP PR #1932) and `shared-boundary.mcap` (neighbouring chunks sharing a boundary timestamp must pass;
  compare MCAP PR #1931). Checked in full and fast mode, in Python and in the browser engine.
- Feedback Worker: answers `503` JSON if the rate limiter fails instead of throwing; Workers observability is turned
  off entirely so no request or exception logs are collected. `docs/FEEDBACK.md` updated (spam control is best-effort).
- `.gitignore` covers `.env`, `.dev.vars`, key files and editor workspace files.
- GitHub Actions pinned to exact commits; the PyPI release workflow now runs the full CI suite before building and
  publishing; Dependabot opens weekly update pull requests (Actions, npm, pip).
- Ruff rules live in `pyproject.toml` (same locally and in CI, tests included); ruff pinned in the `dev` extra.
- Site guard-rail tests: no HTML-injection sinks, `eval` or service workers in site code; no inline or third-party
  scripts; strict CSP. These cover every page on the domain, including the planned `/pro/` sales page.

### Website
- Tracker: added SYNCROBOTIC (“Jeff” and “Adventure” quadruped platforms) and BLUEPATH ROBOTICS (O1000 PLATFORM AMR,
  OM1500 TUNNEL AMR), both from FCC DA 26-1243 (Nov 18, 2026). All 17 entries rechecked against that notice's
  appendix (Nov 23). Conditions quoted as that notice words them ("as applicable" vetting; no "superseded" clause).
- Tracker: added ABB Robotics (AMMR G0540, AMMR G1240, P204V) and Pantograph Industries (Pandroid Robot Hardware),
  both from FCC DA 26-1203 (Nov 6, 2026). All 15 entries rechecked against that notice's appendix (Nov 9).
- New article: plain-language summary of the FCC test-lab location rules (FCC 26-73) for robotics makers, at
  `/insights/fcc-test-lab-rules/`, linked from the Covered List tracker.
- `sitemap.xml` lists the article and has last-modified dates; a site test checks every page's title, description,
  canonical URL and sitemap entry.
- The Covered List tracker's entries, count and "last updated" date are written into the page HTML at build time
  (`web/src/tracker-static.js`), so crawlers that do not run JavaScript see the full list instead of "Loading…". The
  browser still loads the live data and replaces it with identical, filterable markup. Invalid data fails the build.
- `robots.txt` keeps search engines and AI search/answer crawlers allowed and now disallows AI training crawlers
  (GPTBot, ClaudeBot, Google-Extended, Applebot-Extended, CCBot and others). A site test checks both.
- Link-preview image (`/og-image.png`, 1200×630, source in `web/scripts/og-image.html`) on every page, with
  `summary_large_image` cards.
- Google Search Console ownership proofs: a `google-site-verification` meta tag on the home page and
  `/google3b619a281a7416fa.html`. A site test keeps both in place. The Worker serves the verification file at its exact
  `.html` address, because the clean-URL setting would otherwise redirect it and Google rejects redirects.
- Updated the `wrangler` dev tool to 4.157.0, which brings in `undici` 7.30.1 and clears the npm audit and Dependabot
  alerts (deploy/local-simulator tooling only; nothing from it ships in the website).
- Tracecheck page: a note by the download buttons that reports include the file name, topic names, metadata and the
  contract. Two hidden file inputs no longer appear as unlabelled keyboard stops.
- FCC test-lab article: the Sources section links the order (PDF on fcc.gov).
- `/.well-known/security.txt` (security contact). Landing page footer headings use the correct level.

## [0.4.0] - 2026-11-03

### Added
- **Summary index agreement (C01, full scan).** Many tools jump through an MCAP file's summary indexes instead of
  reading every record. C01 now checks that each Chunk, Attachment and Metadata index entry points to a record of that
  type and length (for chunks, also compression, sizes and time range), that an index covers every record of its type,
  and that the Statistics record matches the counts and times actually read. A disagreement **warns** and lists each
  wrong entry or statistic; the records themselves are read directly, so the other checks are unaffected. Prompted by
  MCAP TypeScript 2.4.0, which fixed attachment and metadata index offsets that could be wrong while messages were
  buffered. Files with no indexes and no Statistics get a *skipped* (no conclusion) finding.
- `bad-index.mcap` synthetic example (intact records, wrong attachment and metadata index entries) and
  `indexless-rosbag2.mcap` (no indexes, embedded `rosbag2` metadata; ROS 2's own reader has been reported to mis-read
  such files, rosbag2 issue #2530).
- CI also runs the Python tests with `mcap` 1.6.
- **C08 largest backwards jump.** When record-order timestamps go backwards, the finding also reports
  `largest_regression_ns` and the message pair where the largest jump happened, so small reordering jitter can be told
  apart from a likely clock reset. Pass/fail is unchanged.
- Web app: "Wrong summary index" demo recording.

### Changed
- **Fast mode** falls back to a full scan, with a `fast_mode_fallback` reason, when the summary's metadata index does
  not point to a Metadata record. Previously the scan stopped and the file was reported as unreadable.
- Web app: the result view shows the new C01 index facts and C08's largest backwards jump.

### Fixed
- Website: one small web font was embedded in the build as a `data:` URL, which the site's own security policy
  (`font-src 'self'`) blocked. Fonts are now always served as files.

### Website
- FCC Covered List robot tracker: added Vulcan (DA 26-1130), Haystack and T-Robotics (DA 26-1154) on 2026-10-28, and
  ARAPL, ATI Motors, Lightberry, SunScout, Swap Robotics and OMRON (DA 26-1181) on 2026-11-03. All 13 entries are checked
  against Appendix B of DA 26-1181, the FCC's full list of robotic-device conditional approvals.
- Tracker page: a note explaining that waivers (for example DA 26-1146 for Intel) are not Covered List exemptions and are
  not listed.

## [0.3.0] - 2026-10-20

### Added
- **Incomplete recordings.** A file that ends before its MCAP footer (for example, a recorder that stopped mid-write, or a file cut off while copying) now gets a specific C01 finding and a `recovered` report section: readable bytes, complete messages, log-time span, per-topic counts, and whether all message data was read. The other checks stay skipped; they are not evaluated on partial data. Shown in the CLI summary, the web app and the HTML report.
- `interrupted-zstd.mcap` synthetic example and web demo.
- **Gaps explained by recorder events.** When a recording contains rosbag2_dynamic_recorder (dynrec) `PauseEvent` or `SubscriptionChangeEvent` messages, C07 lists gaps covered by a recorded pause or topic unsubscribe as *explained* (with `explained_gap_count` and `explained_gaps`); they don't fail. Unexplained gaps still fail. The events are the recorder's own account and are not verified. Only their action and topic name are read; all other payloads stay opaque. Applies to the `log_time` basis only. A new top-level `recorder_events` section summarises the events found.
- `fleet-paused-zstd.mcap` synthetic example and "Paused recording (dynrec)" web demo.
- FCC Covered List robot tracker page on the website (`/tools/covered-list-robots/`).
- **ROS 2 bag folders.** `tracecheck check <folder>` and the web app (*Choose a bag folder*, or drop a folder) check a rosbag2 folder (`metadata.yaml` plus split `.mcap` files) as one recording. Channels are matched across files, so gaps, regressions and sequence breaks across file boundaries count. New check **C11 ROS 2 bag metadata agreement** compares the folder and the per-file, per-topic and total message counts with `metadata.yaml`; a listed file that is missing fails, and an unlisted `.mcap` warns and is not checked. A new `bag` report section lists each file with its size, SHA-256 and scan state; finding locations include a `file` key; `recovered` names the `incomplete_file`. Non-MCAP storage and rosbag2 file compression are refused (exit 2).
- `fleet-bag/` and `fleet-bag-interrupted/` synthetic examples and web demos.
- **`tracecheck manifest` and `tracecheck verify`.** Write a JSON manifest of an `.mcap` file or a ROS 2 bag folder (each file's size and SHA-256, plus the message count per topic), then check a copy against it after transfer. Each file is reported as match, changed, missing or extra; exit 0 when everything matches, 1 when something differs. A matching hash identifies the same bytes; it does not establish who made the recording or that its contents are true, and the manifest is not signed.

### Changed
- Fast mode falls back to a full scan when the file doesn't end with the MCAP magic bytes, so incomplete files get the recovered summary.
- Web demo list: the interrupted fleet recording replaces the small truncated demo; the dropout demo is correctly described as a lidar (`/scan`) outage.
- Tracecheck page and landing page Pro note: "folder-based processing" now reads "checking many recordings at once", since checking one bag folder is free.
- **C06 average rate leaves out recorded pauses.** When a recording contains dynrec pause or unsubscribe events, the rate bounds are applied to `active_hz`, which leaves out the time those events cover. The finding also reports `observed_hz` (whole span, as before), `excluded_ns` and `excluded_by`. Recordings without such events are unchanged.

## [0.2.0] - 2026-10-14

### Added
- **Compressed chunks.** zstd and lz4 chunks are decoded, with output strictly capped at the declared uncompressed size, so decompression bombs fail safely.
- **Streaming reader** (`tracecheck.reader`): a self-contained, bounded MCAP parser. SHA-256 and CRCs are computed in a single pass, and memory is bounded by explicit limits. The 64 MiB file-size cap is gone.
- **Fast mode** (`--fast`): reads only the summary section for an instant inventory, counts, schemas and metadata check. It falls back to a full scan when the summary is missing or incomplete.
- **`missing_crc` contract key** (`"warn"` or `"ignore"`) and the `--ignore-missing-crc` flag.
- Summary-section CRC verification.
- CLI flags: `--fail-on`, `--timeout`, `--max-chunk-mib`, `--max-record-mib`, `--max-tracked-messages`, `--quiet`, `--version`, and `samples --dest`.
- Report fields (`report_version` 2): `scan_mode`, `fast_mode_fallback`, `compression`, `scan_stats`, `checksum_coverage`.
- More synthetic examples: zstd, lz4, unchunked, no-CRC, unsupported-codec, malformed and truncated files, plus a 4-topic mobile-robot recording with and without a sensor dropout. `examples/expected.json` holds the golden results shared by the Python and browser test suites.
- **Web app** (`web/`): a browser-only static site for backplanerobotics.com with the Tracecheck app.
  - A JavaScript port of the engine running in a Web Worker. Files never leave the browser.
  - Handles multi-GB files and zstd/lz4 chunks.
  - Demo recordings, a contract editor, and JSON/HTML report downloads.
  - Reports are byte-identical to the Python CLI's, apart from timestamps and tool fields.
  - A strict Content-Security-Policy.

### Changed
- Renamed the project from "Recording Health Checker" to **Backplane Tracecheck**.
  - The Python package `rhc` is now `tracecheck`.
  - The PyPI distribution is `backplane-tracecheck`.
  - The CLI command is `tracecheck`.
- `tracecheck check` runs in-process, with no subprocess and no size cap. The local `serve` UI keeps its 64 MiB upload limit.
- **Missing-CRC rule.** C01 now warns only when some message data has no CRC coverage. Default ROS 2 files, which have chunk CRCs but no data-section CRC, now pass.
- Packaged with `pyproject.toml` (hatchling), replacing `requirements*.txt` and the Windows `.cmd` launchers.
- Relicensed as Apache-2.0 open source.

### Fixed
- The local server no longer returns stderr text or the user's home path in error responses.
- The local server now requires a matching `Origin` header on POST requests.

### Removed
- MVP governance, evidence, QA and marketing files were moved out of the repository into a local archive.

## [0.1.0] - 2026-10-13

### Added
- Initial MVP: CLI and local browser UI, 10 contract checks, JSON and HTML reports, and synthetic examples.
