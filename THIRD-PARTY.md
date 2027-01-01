# Third-party materials

- [Blood](https://github.com/anomalyco/blood), MIT-licensed compiler and
  standard library. Official binary releases 0.0.29 and 0.0.30 are downloaded
  by the optional bootstrap and SHA-256 checked. Compiler archives and the
  compiler's third-party notices are not redistributed in this repository;
  consult the extracted official release's LICENSE and THIRD-PARTY-NOTICES.
- [OASIS SARIF 2.1.0](https://docs.oasis-open.org/sarif/sarif/v2.1.0/os/),
  an open interchange standard. The JSON schema is fetched by the test-only
  script from its official source with a pinned SHA-256. Its text is not
  vendored. See the OASIS specification's applicable notices.
- Tests use Python 3, the Python jsonschema package, Clang/LLD and the official
  Blood compiler. None is a dynamically downloaded runtime dependency of the
  converter. The implementation does not include other tools' source code.
