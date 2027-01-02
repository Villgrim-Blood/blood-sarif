# Changelog

## Unreleased — CI integration

- Reusable capture action using explicit trusted compiler and converter binaries.
- Checkout-relative nested project locations; preserve the compiler status gate.
- Genuine clean, lint and check fixtures, schema validation and manual trusted
  GitHub Code Scanning qualification workflow.
- Hosted qualification passed on main in [run 53348957924](https://github.com/Villgrim-Blood/blood-sarif/actions/runs/53348957924).
  GitHub showed the ordinary `blood.lint.unused_local` warning at
  `test/fixtures/code-scanning/main.blood:2`; this proves fixture ingestion
  and source mapping, not vulnerability detection.

## 0.1.0-rc.1 — 2027-01-01

- Native Blood stdin-to-SARIF converter for observed query-v2 check/load
  rejections and lint schema version 1.
- Stable compiler rule IDs, severity mapping, deduplicated rule descriptors,
  percent-encoded relative artifact paths, symbolic privacy-safe root and
  original compiler coordinate metadata.
- Input size/depth limits and strict refusal of inconsistent, unsupported,
  unsafe-location or malformed reports, without partially emitted SARIF.
- Pinned Linux x86-64 build and 46 black-box test groups per tested compiler
  (0.0.29 and 0.0.30), with authentic diagnostics and independent Draft-04
  validation against the OASIS SARIF 2.1.0 schema.
