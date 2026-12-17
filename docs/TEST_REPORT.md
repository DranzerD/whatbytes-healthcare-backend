# Verification report

## Current assignment verification

On December 17, 2026, the application at `1d151d6` passed all 16 required API operations in a fresh Docker Compose project with its own PostgreSQL volume. The run used Docker Engine 29.9.2, Compose 5.6.1, Python 3.12.16, Django 5.2.20, DRF 3.18.3, PostgreSQL 16.16, SimpleJWT 5.5.1, and Newman 6.2.3.

| Assignment requirement | Verified behavior |
| --- | --- |
| Django, DRF, Django ORM, and PostgreSQL | The stack started from an empty database, applied all four application migrations, and passed the PostgreSQL backend and constraint tests. |
| Registration and JWT authentication | Registration requires name, email, and password. Passwords are hashed and email is normalized. Login returns access and refresh tokens. All 14 protected operations reject missing credentials. |
| Patients, doctors, and mappings | Patients and mappings are scoped to the patient creator. Doctor reads are shared among authenticated users and writes require the doctor creator. Assignment pairs are unique and related records are cleaned up on deletion. |
| Validation and errors | Tests cover malformed input, duplicate email and assignments, rejected ownership and privilege fields, missing records, and cross-account requests. |
| Environment-based configuration | The fresh stack started with its own generated signing key and database password. The local environment file is excluded from Git. |
| API-client testing | Newman ran all five Postman folders against the live stack using two synthetic accounts. All 45 requests and 45 assertions passed. |

### Required API operations

Every operation below passed the PostgreSQL suite and was exercised by Newman over HTTP. The OpenAPI schema also covers the additional token refresh endpoint.

| Method | Path | Success | Automated evidence |
| --- | --- | --- | --- |
| POST | `/api/auth/register/` | 201 | [Authentication tests](../tests/test_auth.py) |
| POST | `/api/auth/login/` | 200 | [Authentication tests](../tests/test_auth.py) |
| POST | `/api/patients/` | 201 | [Patient tests](../tests/test_patients.py) |
| GET | `/api/patients/` | 200 | [Patient tests](../tests/test_patients.py) |
| GET | `/api/patients/<id>/` | 200 | [Patient tests](../tests/test_patients.py) |
| PUT | `/api/patients/<id>/` | 200 | [Patient tests](../tests/test_patients.py) |
| DELETE | `/api/patients/<id>/` | 204 | [Patient tests](../tests/test_patients.py) |
| POST | `/api/doctors/` | 201 | [Doctor tests](../tests/test_doctors.py) |
| GET | `/api/doctors/` | 200 | [Doctor tests](../tests/test_doctors.py) |
| GET | `/api/doctors/<id>/` | 200 | [Doctor tests](../tests/test_doctors.py) |
| PUT | `/api/doctors/<id>/` | 200 | [Doctor tests](../tests/test_doctors.py) |
| DELETE | `/api/doctors/<id>/` | 204 | [Doctor tests](../tests/test_doctors.py) |
| POST | `/api/mappings/` | 201 | [Mapping tests](../tests/test_mappings.py) |
| GET | `/api/mappings/` | 200 | [Mapping tests](../tests/test_mappings.py) |
| GET | `/api/mappings/<patient_id>/` | 200 | [Mapping tests](../tests/test_mappings.py) |
| DELETE | `/api/mappings/<mapping_id>/` | 204 | [Mapping tests](../tests/test_mappings.py) |

### Checks executed

| Check | Result |
| --- | --- |
| `docker compose config --quiet`, `up --build -d --wait`, and `ps` | Configuration and startup passed. PostgreSQL was healthy and only the API port was published to loopback. |
| `manage.py check`, `showmigrations`, `migrate --check`, and `makemigrations --check --dry-run` | No system issues, all migrations applied, and no model drift. |
| `python -m pip check` | No broken requirements. |
| `docker compose run --rm -T web pytest -q` | **135 passed, 0 failed, 0 skipped** in 8.18 seconds on PostgreSQL. |
| `.venv\Scripts\python.exe -m pytest -q` | **135 passed, 0 failed, 0 skipped** in 25.55 seconds on Windows with a separate PostgreSQL 16.11 instance. |
| `manage.py spectacular --validate --fail-on-warn` | OpenAPI validation passed. Swagger, its bundled JavaScript, and the live schema each returned 200. |
| Postman Collection v2.1 schema and Newman 6.2.3 | Collection validated and **45 assertions passed across 45 HTTP requests**. The collection export contains no populated token or password values. |
| Persistence after `docker compose restart db` | A separate HTTP workflow retrieved the same patient ID and name after PostgreSQL restarted, then deleted the record with 204. |

The verification project used port 18081 to keep it separate from the default local stack. The [README](../README.md) documents the default setup on port 8000. The API-client run used Newman.

## Initial implementation run

See the [independent audit](FINAL_AUDIT_REPORT.md) for the intervening regression fixes and checks.

Executed December 16, 2026 on Windows x64 with Python 3.12.16, native PostgreSQL 16.11, Node.js 22.14.0, and Newman 6.2.3. The Python environment was checked against the [runtime](../requirements.txt) and [development](../requirements-dev.txt) pins. Tests used PostgreSQL in a temporary Django test database.

### Native and client results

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

### Compose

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

Source review included tracked and untracked project files. Untracked environment files, local PostgreSQL data, and the virtual environment were excluded from Git. The source scan found none of the generated local secrets, JWTs, or private keys.
