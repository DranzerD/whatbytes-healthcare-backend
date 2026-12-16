# Verification report

This records the initial implementation run. See the [independent audit](FINAL_AUDIT_REPORT.md) for the current test counts and regression results.

Executed December 16, 2026 on Windows x64 with Python 3.12.16, native PostgreSQL 16.11, Node.js 22.14.0, and Newman 6.2.3. The Python environment was checked against the [runtime](../requirements.txt) and [development](../requirements-dev.txt) pins. Tests used PostgreSQL in a temporary Django test database.

## Native and client results

| Command or check | Observed result |
| --- | --- |
| `python manage.py migrate --noinput` and `python manage.py showmigrations` | All four app migrations plus Django's built-in migrations applied to an empty database. |
| `python -m pytest -q tests/test_auth.py` | 32 passed. |
| `python -m pytest -q tests/test_patients.py tests/test_doctors.py` | 39 passed. |
| `python -m pytest -q tests/test_mappings.py tests/test_database_constraints.py` | 33 passed. Separate connections exercised a duplicate race and deletion of a referenced doctor before insert. |
| `python -m pytest -q tests/test_security.py tests/test_schema.py` | 27 passed. |
| `python -m pytest -q` | **131 passed, 0 failed, 0 skipped** in 9.39 seconds. |
| `python manage.py check` | 0 issues. |
| `python manage.py migrate --check` and `python manage.py makemigrations --check --dry-run` | All migrations applied and no model drift. |
| `python -m pip check` | No broken requirements. |
| `python manage.py spectacular --file .local/schema.yml --validate --fail-on-warn` | Valid OpenAPI. No warnings or errors. |
| HTTP checks for Swagger HTML, bundled JavaScript, and `/api/schema/` | HTTP 200 for all three. |
| Postman Collection v2.1 JSON Schema validation | Passed against the [published collection schema](https://schema.getpostman.com/json/collection/v2.1.0/collection.json). |
| Newman against `http://localhost:8000` | **45 HTTP requests and 45 assertions passed**, using two synthetic accounts. The run covered refresh, private patients, the shared doctor directory, mapping ownership, duplicate rejection, deletion cascades, and missing or invalid credentials. |

The Postman GUI was not used. Newman imported and ran the exported collection. The test database and HTTP demo database were separate.

## Compose

Docker Engine 29.9.2 and Compose v5.6.1 ran an isolated project with Python 3.12.16 and PostgreSQL 16.16. The verification project changed only the host port to 8001 so it could run alongside the native server.

| Compose check | Observed result |
| --- | --- |
| `docker compose config --quiet` and `docker compose up --build -d` | Configuration passed. A fresh named volume was created, PostgreSQL became healthy, and the web service started and applied all migrations. |
| `docker compose ps` | Both services running. The database was healthy and only the web port was published. |
| `docker compose exec web python manage.py check`, `showmigrations`, `migrate --check`, and `makemigrations --check --dry-run` | 0 issues, all migrations applied, and no drift. |
| `docker compose exec web python -m pip check` | No broken requirements. |
| `docker compose run --rm web pytest -q` | **131 passed, 0 failed, 0 skipped** in 5.73 seconds. |
| `docker compose run --rm web python manage.py spectacular --file /tmp/schema.yml --validate --fail-on-warn` | Valid OpenAPI. No warnings or errors. |
| Live Newman and documentation checks on port 8001 | **45 HTTP requests and 45 assertions passed**. Swagger HTML, bundled JavaScript, and the schema each returned HTTP 200. |
| Non-destructive database restart | A synthetic patient was retrieved with the same ID and name after restarting PostgreSQL. The record was then deleted with 204, and `docker compose down` stopped the project while preserving the volume. |

## Required operation traceability

Each group below passed the PostgreSQL suite and was exercised by the live Newman run.

| Required operations | Automated evidence |
| --- | --- |
| 1–2. POST register and login | [Authentication tests](../tests/test_auth.py) verify normalized identity, password hashing, duplicate rejection, and real access/refresh tokens. |
| 3–7. Patient POST, list GET, detail GET, PUT, DELETE | [Patient tests](../tests/test_patients.py) verify ownership, validation, full update, and assignment cleanup. |
| 8–12. Doctor POST, list GET, detail GET, PUT, DELETE | [Doctor tests](../tests/test_doctors.py) verify global reads, creator-only writes, and cross-account assignment cleanup. |
| 13–16. Mapping POST, list GET, patient assignments GET, mapping DELETE | [Mapping tests](../tests/test_mappings.py) verify nested responses, scoping, conflicts, and deliberate patient/mapping ID collisions. |
| All 14 protected operations | [Security tests](../tests/test_security.py) verify 401 without credentials and account isolation with login-issued JWTs. |
| All 16 operations and refresh | [Schema tests](../tests/test_schema.py) verify methods, paths, response shapes, and bearer requirements. |

Source review included tracked and untracked project files. Untracked environment files, local PostgreSQL data, and the virtual environment were excluded from Git. The source scan found none of the generated local secrets, JWTs, or private keys.
