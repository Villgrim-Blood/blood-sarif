"""Validate the CI wrapper with genuine Blood diagnostics and the OASIS schema."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import sys
import jsonschema

p = argparse.ArgumentParser()
for name in ("compiler", "converter", "schema"):
    p.add_argument("--" + name, required=True, type=Path)
a = p.parse_args()
compiler, converter = a.compiler.resolve(), a.converter.resolve()
schema = a.schema.read_bytes()
assert hashlib.sha256(schema).hexdigest() == "c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e"
validator = jsonschema.Draft4Validator(json.loads(schema))
wrapper = Path(__file__).resolve().parents[1] / "scripts" / "scan-ci.py"
passed = 0

with tempfile.TemporaryDirectory(prefix="bloodsarif-ci-") as tmp:
    root = Path(tmp)
    checkout = root / "checkout"
    project = checkout / "examples" / "nested"
    project.mkdir(parents=True)
    output = root / "out"
    (project / "package.blood").write_text('Package { name: "example" }\n')
    cases = [
        ("clean", "clean.blood", "check", "namespace main\npub fn add(x: u32, y: u32) -> u32 { x + y }\n", 0, None),
        ("warning", "file place/main.blood", "lint", "namespace main\npub fn named() -> u32 { let y: u32 = 2; 3 }\n", 1, "blood.lint.unused_local"),
        ("error", "error.blood", "check", 'namespace main\npub fn bad() -> u32 { "text" }\n', 1, "blood.check.type_mismatch")
    ]
    def invoke(project_dir, source, mode, exe=compiler):
        output.write_text("")
        return subprocess.run([sys.executable, wrapper, "--compiler", exe, "--converter", converter,
                               "--checkout", checkout, "--runner-temp", root, "--project-dir", project_dir,
                               "--source", source, "--mode", mode, "--github-output", output],
                              capture_output=True, timeout=180)

    for label, source, mode, code, status, rule in cases:
        target = project / source
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code)
        result = invoke("examples/nested", source, mode)
        assert result.returncode == 0, (label, result)
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert outputs["compiler_status"] == str(status) and outputs["report_ready"] == "true"
        report = json.loads(Path(outputs["sarif_file"]).read_text())
        validator.validate(report)
        findings = report["runs"][0]["results"]
        assert str(root) not in json.dumps(report)
        if rule:
            assert len(findings) == 1 and findings[0]["ruleId"] == rule
            loc = findings[0]["locations"][0]["physicalLocation"]
            from urllib.parse import quote
            assert loc["artifactLocation"] == {"uri": quote("examples/nested/" + source, safe="/-._~")}
            assert loc["region"]["startLine"] == 2
        else:
            assert findings == []
        passed += 1
        print("PASS", label)
    outside = root / "outside.blood"
    outside.write_text("namespace main\n")
    (project / "linked.blood").symlink_to(outside)
    for project_dir, src, exe in [
        ("../", "outside.blood", compiler),
        ("examples/nested", "../missing.blood", compiler),
        ("examples/nested", "missing.blood", compiler),
        ("examples/nested", "linked.blood", compiler),
        ("examples/nested", "clean.blood", Path("/bin/false")),
    ]:
        result = invoke(project_dir, src, "check", exe)
        assert result.returncode == 2 and not output.read_text(), (src, result)
        passed += 1
        print("PASS refused capture", src)
print(f"{passed} CI wrapper test groups passed")
