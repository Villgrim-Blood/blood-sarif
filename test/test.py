"""Black-box CLI tests, with an independent OASIS Draft-04 schema validator.

Native compiler fixtures are generated locally; no fixture endorses or runs
third-party source. Synthetic edge cases exercise intentionally rejected shapes.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import quote

import jsonschema

SCHEMA_SHA256 = "c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e"
parser = argparse.ArgumentParser()
parser.add_argument("--compiler", type=Path, required=True)
parser.add_argument("--converter", type=Path, required=True)
parser.add_argument("--schema", type=Path, required=True)
args = parser.parse_args()
compiler, converter = args.compiler.resolve(), args.converter.resolve()
schema_bytes = args.schema.read_bytes()
assert hashlib.sha256(schema_bytes).hexdigest() == SCHEMA_SHA256
schema = json.loads(schema_bytes)
jsonschema.Draft4Validator.check_schema(schema)
validator = jsonschema.Draft4Validator(
    schema, format_checker=jsonschema.Draft4Validator.FORMAT_CHECKER)
version = subprocess.check_output([compiler, "--version"], text=True).strip()
assert version.startswith(("blood 0.0.29 ", "blood 0.0.30 ")), version
passed = 0


def record(name):
    global passed
    passed += 1
    print(f"PASS {name}")


def invoke(raw, *cli_args):
    if isinstance(raw, dict):
        raw = json.dumps(raw, ensure_ascii=False).encode()
    return subprocess.run([converter, *cli_args], input=raw,
                          capture_output=True, timeout=20)


def valid(raw, name):
    p = invoke(raw)
    assert p.returncode == 0 and not p.stderr, (name, p.returncode, p.stderr)
    doc = json.loads(p.stdout)
    validator.validate(doc)
    assert doc["version"] == "2.1.0" and len(doc["runs"]) == 1
    run = doc["runs"][0]
    assert run["tool"]["driver"]["name"] == "BloodSARIF"
    assert run["tool"]["driver"]["semanticVersion"] == "0.1.0-rc.1"
    assert run["originalUriBaseIds"]["%SRCROOT%"].keys() == {"description"}
    rules = [rule["id"] for rule in run["tool"]["driver"]["rules"]]
    assert len(rules) == len(set(rules))
    assert rules == list(dict.fromkeys(r["ruleId"] for r in run["results"]))
    for result in run["results"]:
        loc = result["locations"][0]["physicalLocation"]
        art = loc["artifactLocation"]
        assert art["uriBaseId"] == "%SRCROOT%"
        assert not art["uri"].startswith(("/", "\\"))
        assert loc["region"].keys() == {"startLine"}
        assert loc["region"]["startLine"] > 0
        assert result["properties"]["bloodColumn"] > 0
    return run


def reject(raw, name):
    p = invoke(raw)
    assert p.returncode == 2 and not p.stdout and p.stderr, (name, p)
    record(name)


def assert_result(result, rule, level, path, line, column):
    assert result["ruleId"] == rule, result
    assert result["level"] == level, result
    loc = result["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"]["uri"] == quote(path, safe="/-._~"), loc
    assert loc["region"]["startLine"] == line, loc
    assert result["properties"]["bloodColumn"] == column, result


def native_fixture(root, name, content, verb, expected_exit, expected_rule=None,
                   expected_level=None, source="main.blood"):
    directory = root / name
    directory.mkdir()
    (directory / "package.blood").write_text('Package { name: "example" }\n')
    file = directory / source
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8")
    p = subprocess.run([compiler, "--db", directory / "store", "--json",
                        verb, source], cwd=directory, capture_output=True, timeout=90)
    assert p.returncode == expected_exit, (name, p.returncode, p.stdout, p.stderr)
    input_report = json.loads(p.stdout)
    run = valid(p.stdout, name)
    if expected_rule is None:
        assert run["results"] == [], run
    else:
        assert len(run["results"]) == 1, run
        r = run["results"][0]
        if "findings" in input_report:
            finding = input_report["findings"][0]
            span = finding["span"]
            assert_result(r, expected_rule, expected_level, span["file"], span["line"], span["col"])
            assert r["message"]["text"] == finding["message"]
            assert r["properties"]["bloodByteStart"] == span["byte_lo"]
            assert r["properties"]["bloodByteEnd"] == span["byte_hi"]
            assert r["properties"]["bloodTier"] == finding["tier"]
            assert "snippet" not in r["properties"]
        else:
            # Independent extraction of the real compiler's location line.
            loc = input_report["diagnostics"][0].splitlines()[1].strip()
            assert loc.startswith("--> ")
            path, line, column = loc[4:].rsplit(":", 2)
            assert path == source
            assert_result(r, expected_rule, expected_level, path, int(line), int(column))
            assert " --> " not in r["message"]["text"]
            assert "bloodByteStart" not in r["properties"]
        assert str(directory) not in json.dumps(run)
    record(name)


with tempfile.TemporaryDirectory(prefix="bloodsarif-") as tmp:
    root = Path(tmp)
    clean = "namespace main\npub fn add(x: u32, y: u32) -> u32 { x + y }\n"
    native_fixture(root, "authentic clean check", clean, "check", 0)
    native_fixture(root, "authentic clean lint", clean, "lint", 0)
    wrong = 'namespace main\npub fn bad() -> u32 { "text" }\n'
    native_fixture(root, "authentic type mismatch", wrong, "check", 1,
                   "blood.check.type_mismatch", "error")
    native_fixture(root, "authentic lint prerequisite rejection", wrong, "lint", 1,
                   "blood.check.type_mismatch", "error")
    syntax = "namespace main\n" + "\n" * 12 + "pub fn bad( -> u32 { 1 }\n"
    native_fixture(root, "authentic syntax error at two-digit line", syntax, "check", 1,
                   "blood.check.syntax_error", "error")
    lint = "namespace main\npub fn named() -> u32 { let y: u32 = 2; 3 }\n"
    native_fixture(root, "authentic unused local warning", lint, "lint", 1,
                   "blood.lint.unused_local", "warning")
    unbound = "namespace main\npub fn bad() -> u32 { unknown_value }\n"
    native_fixture(root, "authentic spaced file path", unbound, "check", 1,
                   "blood.check.unbound_name", "error", "file place/main.blood")
    native_fixture(root, "authentic spaced lint path", lint, "lint", 1,
                   "blood.lint.unused_local", "warning", "file place/main.blood")

# Synthetic input is not a claim about what these releases emit.
def finding(rule="example", severity="warning", file="src/main.blood",
            line=1, col=1, message='quote " and backslash \\ and unicode á 😀\nnext'):
    return {
        "rule": rule, "tier": "style", "severity": severity, "def_name": "f",
        "span": {"file": file, "byte_lo": 0, "byte_hi": 3, "line": line,
                 "col": col, "snippet": "PRIVATE_SOURCE_EXCERPT"},
        "message": message, "suggestion": "PRIVATE_SUGGESTION", "fixable": False,
    }


def lint_report(*findings):
    return {"schema_version": 1, "count": len(findings),
            "errors": sum(f["severity"] == "error" for f in findings),
            "warnings": sum(f["severity"] == "warning" for f in findings),
            "advice": sum(f["severity"] == "advice" for f in findings),
            "findings": list(findings)}


f1 = finding(severity="error", file="src/café #?.blood", col=15)
f2 = finding(severity="warning")
f3 = finding(rule="style_note", severity="advice")
sample = lint_report(f1, f2, f3)
run = valid(sample, "severities")
assert len(run["results"]) == 3
for f, result, level in zip((f1, f2, f3), run["results"], ("error", "warning", "note")):
    assert_result(result, "blood.lint." + f["rule"], level,
                  f["span"]["file"], f["span"]["line"], f["span"]["col"])
    assert result["message"]["text"] == f["message"]
    assert result["properties"]["bloodByteStart"] == 0
    assert result["properties"]["bloodByteEnd"] == 3
assert "PRIVATE_SOURCE_EXCERPT" not in json.dumps(run)
assert "PRIVATE_SUGGESTION" not in json.dumps(run)
record("all severities, escaping, UTF-8 path, rule deduplication and no source snippets")
assert invoke(sample).stdout == invoke(sample).stdout
record("byte-for-byte deterministic report")
empty = lint_report()
cases = {
    "empty input": b"",
    "invalid JSON": b"{",
    "trailing document": json.dumps(empty).encode() + b"{}",
    "unknown envelope": {},
    "mixed envelope": {**empty, "route": "query-v2"},
    "future lint schema": {**empty, "schema_version": 2},
    "inconsistent count": {**empty, "count": 1},
    "inconsistent severity count": {**sample, "warnings": 99},
    "unknown severity": lint_report(finding(severity="fatal")),
    "empty message": lint_report(finding(message="")),
    "invalid rule ID": lint_report(finding(rule="x/y")),
    "zero line": lint_report(finding(line=0)),
    "negative line": lint_report(finding(line=-1)),
    "zero column": lint_report(finding(col=0)),
    "oversized coordinate": lint_report(finding(line=2**32)),
    "absolute path": lint_report(finding(file="/home/someone/private/x.blood")),
    "drive path": lint_report(finding(file="C:\\Users\\private\\main.blood")),
    "relative traversal": lint_report(finding(file="src/../main.blood")),
    "URL path": lint_report(finding(file="https://example.invalid/main.blood")),
    "path control character": lint_report(finding(file="a\nmain.blood")),
    "missing location": {"route": "query-v2", "stage": "check", "ok": False,
                         "diagnostics": ["[check] rejected type_mismatch: no location"]},
    "unsupported check route": {"route": "new-route", "stage": "check", "ok": True, "diagnostics": []},
    "unsupported check stage": {"route": "query-v2", "stage": "build", "ok": True, "diagnostics": []},
    "failed check with no diagnoses": {"route": "query-v2", "stage": "check", "ok": False, "diagnostics": []},
    "unexpected diagnostic type": {"route": "query-v2", "stage": "check", "ok": False, "diagnostics": [{"message":"x"}]},
    "success with check error": {"route": "query-v2", "stage": "check", "ok": True, "diagnostics": ["unexpected"]},
    "duplicate used JSON field": b'{"schema_version":1,"count":4,"count":0,"errors":0,"warnings":0,"advice":0,"findings":[]}',
    "JSON nesting beyond cap": json.dumps(empty)[:-1].encode() + b',"extra":' + b"[" * 70 + b"0" + b"]" * 70 + b"}",
    "oversized input": json.dumps(empty).encode() + b" " * (9 * 1024 * 1024),
    "invalid UTF-8": b"\xff",
    "valid prefix followed by garbage beyond limit": json.dumps(empty).encode() + b" " * (8 * 1024 * 1024) + b"junk",
}

backwards = finding()
backwards["span"]["byte_lo"], backwards["span"]["byte_hi"] = 7, 1
cases["inverted byte range"] = lint_report(backwards)

missing = copy.deepcopy(empty)
del missing["findings"]
cases["missing required findings"] = missing

# Reject check diagnostics with a mismatched rendered header/arrow location.
cases["contradictory check location"] = {
    "route": "query-v2", "stage": "check", "ok": False,
    "diagnostics": ["[check] rejected bad: message at a.blood:1:1\n --> b.blood:1:1"]}
for name, raw in cases.items():
    reject(raw, name)

for flag in ("--help", "-h", "--version"):
    p = invoke(b"", flag)
    assert p.returncode == 0 and b"BloodSARIF 0.1.0-rc.1" in p.stdout and not p.stderr
record("CLI help and version")
for bad_args in (("--wrong",), ("--help", "extra")):
    p = invoke(b"", *bad_args)
    assert p.returncode == 2 and not p.stdout and p.stderr
record("CLI unknown and surplus arguments")
print(f"{passed} test groups passed with {version}; all successful outputs validated against pinned OASIS SARIF 2.1.0 JSON Schema.")
