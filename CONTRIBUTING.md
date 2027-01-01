# Contributing

Small, reproducible changes are welcome. Start with a report shape that a
specific Blood release actually produces, or a clearly labeled synthetic edge
case.

1. Build with one of the pinned compilers using the README commands.
2. For conversion changes, add a regression fixture to `test/test.py` and
   verify the output with the independent schema validator.
3. Run the test suite on both 0.0.29 and 0.0.30. Record compiler versions,
   platform and the actual command/result in the PR.
4. Keep the runtime native Blood and dependency-free. Do not add implicit
   compiler execution, filesystem access, network access or silent fallbacks
   that could conceal a failed diagnostic conversion.

For a bug report, share the Blood version, platform, converter version and a
minimal **synthetic** JSON document that reproduces the problem. Do not include
proprietary source snippets, tokens, or private paths. Label proposed support
for an untested compiler or platform as experimental until tested.

When a new Blood version changes a report schema, update the pinned compatibility
matrix only after real compiler fixtures and schema validation pass. Do not
text-parse generic terminal output as if it were a structured report.
