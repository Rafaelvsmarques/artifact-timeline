# Security / Segurança

Use exclusively synthetic data. Input/output can contain arbitrary text; do not run with real evidence, customer records, secrets, or personal data.

## Implemented controls

- Read-only SQLite URI with immutable mode, query-only and trusted-schema disabled, fixed SQL against an ordinary table, and rejection of journal/WAL sidecar paths.
- Explicit timestamp and offset validation; no implicit local timezone.
- File/row/field limits; no user-provided SQL or network requests.
- Exact-key deduplication with source observations retained.
- Common spreadsheet formula-prefix neutralization in CSV exports.
- CLI validation errors return exit code 1 before an output report is generated.

## Limitations

Read-only mode is only valid for a consistent, closed, static snapshot. Concurrent source mutation is not detected; SQLite immutable mode does not lock the file. There is no write blocker, acquisition tool, validated forensic parser, chain of custody or independently signed source provenance. The row ordinal and filename label identify an import observation, not a signed proof of its origin. Event SHA-256 is a reproducible identity digest, not authentication or source integrity verification.

CSV neutralization reduces common formula risks, not all spreadsheet behavior. Report JSON preserves original untrusted fields and must be handled as data, not code. No GUI, authentication, encryption, source hashing at runtime, malicious file sandbox, hardened SQLite parser, or privacy controls are supplied. Never publish local generated reports or snapshots. Avoid opening untrusted database files; this app does not make arbitrary inputs safe.

Contact the repository owner privately with a minimal synthetic reproduction of a security issue; do not post database snapshots or real records.
