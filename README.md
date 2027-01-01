# BloodSARIF

[![CI](https://github.com/Villgrim-Blood/blood-sarif/actions/workflows/ci.yml/badge.svg)](https://github.com/Villgrim-Blood/blood-sarif/actions/workflows/ci.yml)

**Turn Blood compiler diagnostics into portable SARIF 2.1.0 for CI.**

An experimental, dependency-free native Blood converter for the current
`blood --json check` and `blood --json lint` report formats. It consumes the
report on stdin and emits one SARIF document to stdout. It does not execute
compiler commands, source files, hooks, or downloaded packages.

[Upstream request #14545](https://github.com/anomalyco/blood/issues/14545)
asks for native SARIF output from check and lint. This tool is a stopgap while
that request is open, not a replacement for compiler-native support.
Unlike security scanners that produce their own findings, BloodSARIF converts
the compiler's existing diagnostics and lint findings without inventing new
rules.

**Status:** v0.1.0-rc.1 · experimental · Linux x86-64 tested on Blood 0.0.29
and 0.0.30. Blood is pre-alpha; older/newer report formats are not promised.

## Quick start

Install a tested Blood release and Clang 19 with LLD. On Ubuntu 24.04:

```sh
sudo apt-get update
sudo apt-get install -y clang-19 lld-19
git clone https://github.com/Villgrim-Blood/blood-sarif.git
cd blood-sarif
bash scripts/bootstrap-linux.sh 0.0.30
BLOOD_CC=/usr/bin/clang-19 bash scripts/build.sh
./build/blood-sarif --version
```

The bootstrap downloads the official Linux x86-64 release archive, checks the
pinned SHA-256, and extracts it inside `.toolchains/`. It does not run an
external installer or modify PATH. Alternatively, build using your existing
verified installation:

```sh
BLOOD_BIN=/path/to/blood BLOOD_CC=/path/to/clang bash scripts/build.sh
```

Run Blood from the **root of the repository being analyzed**, using relative
paths. Keep the compiler's status separately: lint warnings or check failures
may produce a valid report while returning nonzero.

```bash
# Paths are illustrative; point these variables at your installed binaries.
BLOOD=/path/to/verified/blood
BLOODSARIF=/path/to/blood-sarif/build/blood-sarif

set +e
"$BLOOD" --json lint > blood-lint.json
blood_status=$?
set -e

"$BLOODSARIF" < blood-lint.json > blood-lint.sarif.tmp
mv blood-lint.sarif.tmp blood-lint.sarif
# Retain the compiler's result for your CI gate:
exit "$blood_status"
```

Use `--json check` in the same way for type checking. A failed lint
prerequisite can produce a check-style rejection envelope and is converted
as a check diagnostic.

### What a result looks like

An actual Blood lint report for an unused local in `main.blood` becomes a
warning with a stable rule ID, a checkout-relative source location, and
original compiler-coordinate metadata (one result excerpt):

```json
{
  "ruleId": "blood.lint.unused_local",
  "level": "warning",
  "message": {"text": "local binding `y` is never read"},
  "locations": [{
    "physicalLocation": {
      "artifactLocation": {"uri": "main.blood", "uriBaseId": "%SRCROOT%"},
      "region": {"startLine": 2}
    }
  }],
  "properties": {
    "bloodSource": "lint",
    "bloodColumn": 25,
    "bloodTier": "correctness",
    "bloodByteStart": 39,
    "bloodByteEnd": 57
  }
}
```

The exact byte offsets depend on the source; the example illustrates the
shape. Reports are deterministic for the same input, not sorted by a
different tool's rule semantics.

## CI integration

Upload the resulting SARIF file as an artifact or use a SARIF-compatible
consumer. For GitHub Code Scanning, see the official
[upload guidance](https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/uploading-a-sarif-file-to-github).
Build BloodSARIF before the following example steps, set both binary paths,
and allow `security-events: write` only in an authorized upload workflow.
The checkout should be the same repository the compiler analyzed.

```yaml
# Steps after building the compiler adapter; install paths depend on your job.
- name: Capture Blood lint and convert
  id: blood
  shell: bash
  run: |
    set +e
    "$BLOOD" --json lint > blood-lint.json
    status=$?
    set -e
    "$BLOODSARIF" < blood-lint.json > blood-lint.sarif.tmp
    mv blood-lint.sarif.tmp blood-lint.sarif
    printf 'report=true\nstatus=%s\n' "$status" >> "$GITHUB_OUTPUT"
- name: Upload SARIF
  if: steps.blood.outputs.report == 'true'
  uses: github/codeql-action/upload-sarif@v4
  with:
    sarif_file: blood-lint.sarif
    category: blood-lint
- name: Preserve the compiler gate
  if: steps.blood.outputs.report == 'true'
  run: test "${{ steps.blood.outputs.status }}" = 0
```

This illustrates the integration, not a hosted scanning service. Pin the
reviewed upload action to its full commit SHA in your production CI, check
repository plan and permission requirements, and do not grant upload
permissions to untrusted fork jobs. GitHub's upload action can calculate
fingerprints when the SARIF locations resolve; BloodSARIF does not invent
fingerprints from incomplete diagnostic excerpts. **GitHub ingestion itself has
not been verified for this RC;** our CI independently validates output against
the official SARIF schema.

## Mapping and boundaries

| Input | Output |
| --- | --- |
| Structured lint finding, schema version 1 | `blood.lint.<rule>`; error → error, warning → warning, advice → note |
| Rejected query-v2 `check` or `load` diagnostic | `blood.check.<rule>`; error; rendered header and arrow location |
| Successful check or empty lint report | A valid SARIF report with an empty results array |
| Malformed, unsupported or inconsistent report | Nonzero exit; no SARIF emitted |

The converter deliberately does **not** infer an end line or a SARIF
UTF-16/code-point column from a Blood byte-oriented span. It emits
`startLine` and retains the reported column in `bloodColumn`. Structured
lint spans also preserve `bloodByteStart`, `bloodByteEnd` and `bloodTier`.
It strips the duplicate location suffix from check messages and omits
rendered source excerpts, lint snippets, and lint suggestions. No automatic
fixes are attempted. Severity, rule and location come from the input report.

Source references use segment-wise URI encoding and a symbolic
`%SRCROOT%` base. The root's absolute location is intentionally absent
(allowed by the [SARIF 2.1.0 specification](https://docs.oasis-open.org/sarif/sarif/v2.1.0/os/sarif-v2.1.0-os.html),
section 3.14.14) so the converter does not leak machine-specific root paths.
It rejects absolute paths, URL schemes, traversal, empty/dot components,
backslashes, control characters, missing locations, contradictory check
header/arrow locations and invalid positions rather than silently misplacing
findings. Run your compiler from the checkout root. **Diagnostic message
content and relative file names may still contain sensitive details: this is
not a general redactor. Review reports before sharing externally.**

The compiler's check diagnostic array contains rendered strings, not
structured objects. Conversion is intentionally restricted to the observed
`[check|load] rejected RULE: message at ...` plus arrow-location format.
A future compiler could change it. A report with a location-free or otherwise
unsupported diagnostic is rejected in full rather than quietly dropped.
Unknown nonessential JSON fields in accepted envelopes are ignored; required
fields, known counts and severity are checked.

Limits: 8 MiB UTF-8 input, JSON nesting depth of 64, 10,000 results, 4,096-byte
relative paths, 128-byte rule IDs, 64 KiB per message and positive 32-bit
coordinates. The only runtime capabilities are standard I/O and reading CLI
arguments; no filesystem or network capabilities are requested. It makes no
claim to sandbox untrusted Blood code or to verify that a diagnostic is
truthful. Do not run experimental compilers on untrusted projects outside
proper isolation.

### Exit status

- `0`: conversion succeeded (including reports containing errors or warnings).
- `2`: invalid/unsupported JSON, oversized input or invalid CLI arguments.
- Other nonzero: runtime or output I/O failure.

BloodSARIF's exit status reports **conversion**, not whether source passed
the compiler. No valid report is emitted for unsupported formats; CI should
treat that as a failure and retain the original report securely for debugging.

## Test locally

```sh
sudo apt-get install -y python3-jsonschema
bash scripts/fetch-schema.sh
python3 test/test.py \
  --compiler .toolchains/0.0.30/blood \
  --converter build/blood-sarif \
  --schema build/sarif-schema.json
```

The test runner uses temporary local fixture packages, invokes the actual
pinned Blood compiler, independently checks expected compiler paths, lines,
severity and byte metadata, and validates every generated document against
the official OASIS SARIF 2.1.0 Draft-04 JSON Schema (SHA-256 pinned).
It also tests synthetic malformed/adversarial inputs, counts, path traversal,
duplicate rule IDs and deterministic output. Test Python and schema
dependencies are not runtime dependencies.

The RC passed **46 test groups on each compiler (92 total)** on Linux x86-64
using Clang 19. This includes 8 genuine compiler-report groups per version,
not just manufactured JSON. macOS/Windows, GitHub SARIF ingestion, newer
compiler releases, and production hardening remain unverified.

## License & contributions

MIT — see [LICENSE](LICENSE). [CONTRIBUTING.md](CONTRIBUTING.md) describes
local tests and how to submit reproducible reports. See [SECURITY.md](SECURITY.md)
for private vulnerability reporting guidance. Independent community project;
not affiliated with Anomaly or the Blood maintainers.
