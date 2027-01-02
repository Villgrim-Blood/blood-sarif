#!/usr/bin/env python3
"""Capture real compiler diagnostics, convert, and map locations to checkout root."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import quote, unquote, urlsplit

RAW_MAX = 8 * 1024 * 1024
SARIF_MAX = 32 * 1024 * 1024


def local_path(root, value, *, directory=False):
    p = Path(value)
    if p.is_absolute() or ".." in p.parts or "\\" in value or any(ord(c) < 32 for c in value):
        raise ValueError("expected a local relative path")
    target = root
    for part in p.parts:
        target /= part
        if target.is_symlink():
            raise ValueError("symbolic links are not supported")
    target = target.resolve(strict=True)
    if not target.is_relative_to(root) or not (target.is_dir() if directory else target.is_file()):
        raise ValueError("path must identify an existing local checkout entry")
    return target


def map_report(raw, project, checkout):
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("version") != "2.1.0":
        raise ValueError("unsupported SARIF version")
    if not isinstance(doc.get("runs"), list) or len(doc["runs"]) != 1:
        raise ValueError("expected one SARIF run")
    run = doc["runs"][0]
    if run["tool"]["driver"]["name"] != "BloodSARIF":
        raise ValueError("unexpected converter tool")
    items = run["results"]
    if not isinstance(items, list) or len(items) > 10000:
        raise ValueError("invalid result count")
    for item in items:
        locations = item["locations"]
        if not isinstance(locations, list) or len(locations) != 1:
            raise ValueError("expected one compiler location")
        loc = locations[0]["physicalLocation"]
        artifact = loc["artifactLocation"]
        uri = artifact["uri"]
        parsed = urlsplit(uri)
        if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or parsed.path.startswith("/"):
            raise ValueError("expected relative artifact URI")
        if artifact.get("uriBaseId") != "%SRCROOT%":
            raise ValueError("unexpected artifact base")
        path = local_path(project, unquote(parsed.path, errors="strict"))
        line = loc["region"]["startLine"]
        if type(line) is not int or line < 1:
            raise ValueError("invalid source line")
        artifact["uri"] = quote(path.relative_to(checkout).as_posix(), safe="/-._~")
        artifact.pop("uriBaseId")
    doc["runs"][0].pop("originalUriBaseIds", None)
    return doc


def capture(args):
    checkout = args.checkout.resolve(strict=True)
    runner = args.runner_temp.resolve(strict=True)
    if not checkout.is_dir() or not runner.is_dir():
        raise ValueError("invalid checkout or runner directory")
    project = local_path(checkout, args.project_dir, directory=True)
    source = local_path(project, args.source)
    compiler, converter = (x.resolve(strict=True) for x in (args.compiler, args.converter))
    for exe in (compiler, converter):
        if not exe.is_file() or not os.access(exe, os.X_OK):
            raise ValueError("expected trusted executable files")
    # Store compiler database outside the project; never execute a source program.
    with tempfile.TemporaryDirectory(prefix="blood-sarif-db-", dir=runner) as tmp:
        result = subprocess.run([str(compiler), "--db", tmp + "/store", "--json",
                                 args.mode, source.relative_to(project).as_posix()],
                                cwd=project, capture_output=True, timeout=120)
    if result.returncode not in (0, 1) or not 0 < len(result.stdout) <= RAW_MAX:
        raise ValueError("compiler failed to produce a supported report")
    converted = subprocess.run([str(converter)], input=result.stdout,
                               capture_output=True, timeout=30, cwd=project)
    if converted.returncode or not 0 < len(converted.stdout) <= SARIF_MAX:
        raise ValueError("BloodSARIF conversion failed")
    doc = map_report(converted.stdout, project, checkout)
    findings = doc["runs"][0]["results"]
    if (result.returncode == 1 and not findings) or (result.returncode == 0 and any(f.get("level") == "error" for f in findings)):
        raise ValueError("compiler result and diagnostics disagree")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=runner,
                                     prefix="blood-sarif-", suffix=".sarif",
                                     delete=False) as report:
        json.dump(doc, report, ensure_ascii=False, separators=(",", ":"))
        report.write("\n")
        report_path = Path(report.name)
    if "\n" in str(report_path) or "\r" in str(report_path):
        report_path.unlink()
        raise ValueError("invalid report path")
    try:
        with args.github_output.open("a", encoding="utf-8") as out:
            out.write(f"sarif_file={report_path}\ncompiler_status={result.returncode}\nreport_ready=true\n")
    except OSError:
        report_path.unlink()
        raise
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for n in ("compiler", "converter", "checkout", "runner-temp", "github-output"):
        p.add_argument("--" + n, type=Path, required=True)
    p.add_argument("--project-dir", default=".")
    p.add_argument("--source", required=True)
    p.add_argument("--mode", choices=("check", "lint"), default="lint")
    try:
        return capture(p.parse_args())
    except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError):
        print("BloodSARIF capture failed: invalid paths, compiler report or converter output", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
