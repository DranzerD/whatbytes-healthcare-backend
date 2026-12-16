# Implementation progress

| Phase | Status |
| --- | --- |
| Inspect | Empty Windows workspace, local Git initialized. Compose CLI available. Docker Linux engine initially unavailable. |
| Foundation | `05d6fca` supplies exact pins, environment validation, Compose, and four initial migrations. |
| Authentication | `1d9181a` implements registration and JWT login/refresh. 32 auth tests passed. |
| Patients and doctors | `2314cc9` implements private patient CRUD and the shared doctor directory with owner-only writes. 39 targeted tests passed. |
| Mappings | `cb6281f` adds assignment, GET by patient ID, DELETE by mapping ID, and database conflict handling. 33 targeted tests passed, including duplicate insertion and reference deletion races. |
| Security and API docs | `77c795e` adds security tests, OpenAPI and Postman. 27 targeted tests passed, and schema and collection validation passed. |
| Full native verification | 131 tests and 45 Newman requests passed. Django, dependencies and migrations passed on Python 3.12.16 with PostgreSQL 16.11. |
| Full Compose verification | Fresh PostgreSQL 16.16 stack passed all 131 tests and 45 Newman requests. Schema and dependency checks passed. A patient persisted across a database restart. |
| Independent audit | Baseline 131 passed. New tests reproduced a normalized email overflow and invalid credential status mismatch. Corrected validation, added concurrent registration and mapping query tests. |
| Targeted rerun | Six focused tests passed, including normalized email length, concurrent registration, JWT claims and query counts. Compose now supplies matching database settings to both services. |
| Clean setup | Fresh clone of `0219098` started on the documented port. 45 Newman and 40 independent HTTP requests passed. SQL counts after cleanup were 4 accounts and 0 patients, doctors, or mappings. |
| Final suites | At `f938f18`, 135 passed on native PostgreSQL and 135 passed in Compose. Django, migration, dependency, and OpenAPI checks passed. The JWT test now uses the refresh issue time for both expiration checks. |
| Final audit | Report complete. Ready for submission with no P0 or P1 issues in assignment scope. |

The ignored workspace-local database uses PostgreSQL on port 55432. Start it with `.local\pgsql\bin\postgres.exe -D .local\pgdata -p 55432 -h 127.0.0.1` in a dedicated terminal for a native session. The ignored `.env` configures the native workflow. Docker Desktop required access outside the sandbox to reach its Linux engine pipe. The temporary Compose verification project used port 8001 and was stopped with its volume preserved.

See [README.md](README.md) for setup and [docs/FINAL_AUDIT_REPORT.md](docs/FINAL_AUDIT_REPORT.md) for the compliance matrix and independent verification.
