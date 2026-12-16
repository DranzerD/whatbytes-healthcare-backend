# Final audit report

**Verdict — READY FOR SUBMISSION.** All 16 mandatory operations passed on PostgreSQL. The audit resolved the registration error and the authentication and Compose configuration gaps described below. No P0 or P1 issues remain in the local assignment scope.

Audit completed on 17 December 2026. The original implementation was reviewed at `144c3e6`. The final application and tests were verified at `f938f18`.

## Requirements compliance matrix

| Requirement | Result | Evidence |
| --- | --- | --- |
| Django, Django REST Framework, and Django ORM | Pass | Django 5.2.20 and DRF 3.18.3. App URL configurations dispatch to DRF views, which use serializers, permissions, and ORM models. |
| PostgreSQL and committed migrations | Pass | PostgreSQL 16.11 on Windows and 16.16 in Compose. All four initial app migrations applied on a fresh Compose volume. PostgreSQL catalogs confirmed the foreign keys and indexes. |
| Name, email, and password registration | Pass | `POST /api/auth/register/` returns 201 with ID, name, and normalized email. Invalid inputs and duplicate email return 400. Django hashes the password. |
| Email login with SimpleJWT | Pass | `POST /api/auth/login/` returns 200 with an access and refresh pair. Malformed fields return 400 and validly shaped but incorrect credentials return 401. |
| JWT refresh | Pass | `POST /api/auth/token/refresh/` returns 200 with a usable access token. Invalid, expired, tampered, and wrong-type tokens are rejected. |
| Patient CRUD | Pass | `POST /api/patients/` returns 201 and `GET /api/patients/` returns 200. `GET` and `PUT /api/patients/<id>/` return 200 and `DELETE` returns 204. All five operations apply requester ownership. |
| Doctor CRUD | Pass | `POST /api/doctors/` returns 201 and `GET /api/doctors/` returns 200. `GET` and `PUT /api/doctors/<id>/` return 200 and `DELETE` returns 204. Authenticated users share reads, and only the creator can update or delete. |
| Patient–doctor mappings | Pass | `POST /api/mappings/` returns 201 and `GET /api/mappings/` returns 200. `GET /api/mappings/<patient_id>/` returns 200, including an empty list for an owned patient with no assignments. `DELETE /api/mappings/<mapping_id>/` returns 204. Both detail methods enforce patient ownership even when patient and mapping IDs coincide. |
| Authentication and authorization | Pass | All 14 protected operations returned 401 without a token. Two accounts exercised ownership boundaries. Unauthorized patient and mapping operations returned 404. Unauthorized doctor writes returned 403. |
| Input validation and error handling | Pass | Tests cover malformed JSON, missing fields, wrong types, invalid dates and foreign references, duplicate rows, ownership and privilege fields, unsupported methods, and unsupported media types. |
| Environment-based sensitive configuration | Pass | The ignored `.env` supplies secrets. Missing values, placeholders, wildcard hosts, and malformed debug values were checked. Compose supplies matching database settings to both services. |
| API clients and documentation | Pass | OpenAPI validation passed with warnings treated as errors. The Postman collection passed its v2.1 schema, and Newman ran it over HTTP. The README lists the full API and setup. Interview notes include 25 questions and five exercises. |

## Findings and changes

| Severity | Initial finding | Resolution |
| --- | --- | --- |
| P1 | Registration checked email length before lowercasing. Some Unicode addresses expanded beyond PostgreSQL's 254-character limit and raised a database error instead of returning a field error. | Registration and login now normalize the value before checking its length and format. The regression changed from a database error to HTTP 400. |
| P1 | Malformed login emails and numeric refresh input could be treated as failed authentication and return 401. | Login validates the normalized email and refresh requires a string. Invalid field types and formats return 400. Invalid token strings still return 401. |
| P1 | The database service used Compose interpolation while the web service read credentials directly from `.env`. A shell override could give the two services different database settings. | Both services use the same interpolated values. A configuration check verified that a shell override reaches both containers. |
| P2 | There was no concurrent registration regression or query-count assertion for nested doctor details. The initial implementation had database uniqueness and joined mapping reads. | Added a two-connection race for mixed-case registrations and query-count assertions for both mapping GET routes. Registration's duplicate precheck now uses the same lowercase expression as the unique index. |
| P2 | Local key files and an alternate virtual environment name needed better exclusions from Git or the Docker build context. | Expanded ignore rules for PEM/key files and excluded `venv` from the build context. |

The audit found no ownership bypass or credential exposure in the paths exercised. Tests confirmed that API requests cannot assign ownership or grant privilege, auth responses omit password hashes, token claims omit account email and clinical details, and the ORM stores SQL-like text as data. The scanned source history contained no matches for the generated local secrets or searched token and key patterns. The live Compose logs contained no matches for the generated credentials, JWTs, synthetic email addresses, or tracebacks. Existing Git author metadata remains in commit history.

### Database and concurrency

- The custom user migration precedes the user foreign keys. The patient and doctor creator indexes and both mapping foreign-key indexes exist in PostgreSQL.
- The account table enforces exact and lowercase email uniqueness. The mapping table enforces unique patient–doctor pairs. Separate connections verified one 201 and one 400 for duplicate registration and duplicate assignment, with one row persisted in each case.
- Django cascade deletion removes dependent assignments when a patient or doctor is deleted. PostgreSQL rejects dangling references. Deleting a mapping preserves both parents. A doctor deleted during assignment produces 404 after the failed insert is rolled back.
- Mapping list serialization uses two queries, including the JWT user lookup. The patient-specific list adds one ownership lookup. Both routes join doctor details without per-row queries. Model timestamps use UTC and PUT preserves creation time.

## Executed checks and results

| Command or check | Observed result |
| --- | --- |
| `.venv\Scripts\python.exe -m pytest -q` on the baseline | 131 passed in 47.05 s. |
| Targeted auth, constraints, and mapping pytest selection | Two new cases failed on the baseline and passed after the fixes. The final focused run had six passes. |
| `.venv\Scripts\python.exe -m pytest -q` on the final checkpoint | 135 passed in 15.07 s on Windows and PostgreSQL 16.11. |
| `git clone --no-local . .local/audit-clean`, `docker compose config --quiet`, `docker compose up --build -d`, and `docker compose ps` | Clean checkout with fresh generated secrets and a new PostgreSQL volume started on the documented port 8000. The app installed pinned packages and applied migrations. Only the API was published to loopback. |
| `docker compose run --rm -T web pytest -q` | 135 passed in 10.75 s on Python 3.12.16 and PostgreSQL 16.16. |
| `python manage.py check`, `showmigrations`, `migrate --check`, and `makemigrations --check --dry-run` in Compose | No system check issues, all migrations applied, and no model drift. |
| `python -m pip check` in Compose and native | No broken requirements. |
| `docker compose run --rm -T web python manage.py spectacular --file /tmp/schema.yml --validate --fail-on-warn` | Passed. HTTP GET for Swagger HTML, its bundled JavaScript, and the schema returned 200. |
| `python manage.py check --deploy` with local settings | Four warnings for HSTS, HTTPS redirect, and secure session and CSRF cookies in the loopback HTTP configuration. |
| `npx --yes newman@6.2.3 run .local/audit-clean/postman/healthcare.postman_collection.json` | 45 requests and 45 assertions passed. Schema validation confirmed collection format and the export has no populated token or credential values. |
| Python `urllib.request` against the live API, followed by `psql` counts | 40 requests passed. PostgreSQL had four synthetic accounts and zero patients, doctors, or mappings after both workflows. |
| `git diff --check` and tracked history scan | No whitespace errors or secret-pattern matches in the reviewed project content. |

The first expanded native run caught a timing-sensitive assertion in the new JWT test. SimpleJWT anchors both token expirations to refresh-token creation, while the access token's own issued-at claim can land in the next second. The corrected test checks both lifetimes against the refresh issue time. Both full suites then passed with zero failures or skips.

### Independent HTTP workflow

Python registered and logged in two new synthetic users, refreshed both tokens, created separate patient records and two shared doctors, and exercised read, create, update, and delete operations. The checks also covered case-insensitive duplicate email, malformed auth fields, a rejected cross-user assignment, duplicate mapping, rejected ownership injection, and ownership failures on patient, doctor, and mapping records. The client checked that permitted changes persisted, nested doctor details reflected an update, and deletion removed the test records. The 40 responses were 13×200, 7×201, 5×204, 7×400, 2×403, and 6×404. Newman separately exercised the documented collection, including cascade and bearer-token checks.

## Assumptions and remaining limitations

| Priority | Status |
| --- | --- |
| P0 | No submission blockers found. |
| P1 | No unresolved correctness or security issues found within the assignment scope. |
| P2 | The Compose stack is a loopback HTTP demo for synthetic records. A public deployment would require production serving and HTTPS settings, including secure cookies. [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/). |
| P3 | Rate limits, pagination, and a refresh-token revocation policy are optional extensions. Refresh tokens can be reused within their seven-day lifetime while their account is active. |

Patient and mapping reads are private. Doctor reads form a shared directory. Doctor deletion can remove assignments from multiple users, and each patient remains owned by its creator. PUT replaces writable fields and resets omitted optional fields. The mapping detail route interprets its integer according to the HTTP method. These documented choices preserve the specified endpoints.
