# Security

This is an experimental pre-release for an experimental language. Do not
interpret a successful conversion as a security audit or a guarantee that
the compiler's findings are complete.

The supported release line is 0.1.0-rc.1. The converter reads only stdin and
CLI arguments, emits stdout/stderr, and requests no file or network capability.
Artifact URIs are restricted to relative checkout paths. Absolute base paths
and source snippets are not exported, but diagnostic content can still
contain proprietary information. Review output before uploading.

Report a suspected vulnerability privately through GitHub's repository
security advisory reporting feature, if enabled. Please avoid publishing
exploit details or real secrets in public issues. Share a minimal synthetic
reproducer, compiler/converter versions, impact and platform. There is no
guaranteed response SLA for this experimental community project.
