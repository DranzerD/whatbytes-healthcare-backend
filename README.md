# WhatBytes Healthcare API

A Django REST API for synthetic patient records, a shared doctor directory, and patient–doctor assignments. PostgreSQL stores the records and enforces relational constraints. SimpleJWT provides access and refresh tokens for local API clients.

## Quick start

Install Docker Desktop with the Linux engine and Docker Compose. From a clone of this repository, copy the example environment file.

```bash
git clone "YOUR_REPOSITORY_URL" whatbytes-healthcare-backend
cd whatbytes-healthcare-backend
cp .env.example .env
```

In PowerShell, use `Copy-Item .env.example .env`. Before the first start, run `python -c "import secrets; print(secrets.token_urlsafe(64))"` twice. Replace the two placeholders in `.env` with separate values.

| Setting | Local configuration |
| --- | --- |
| `DJANGO_SECRET_KEY` | First generated value. Django and SimpleJWT use this signing key. |
| `POSTGRES_PASSWORD` | Second generated value. PostgreSQL initializes the role when it creates the volume. |
| `POSTGRES_DB`, `POSTGRES_USER` | Use the example names for a new Compose database. |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Compose connects to `db:5432`. These variables select the server for a native run. |
| `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS` | Keep `false` and `localhost,127.0.0.1` for the local demo. |

Shell variables take precedence over the corresponding file values. Keep the generated credentials in the ignored `.env` file.

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs --tail=50 web
```

Open [Swagger UI](http://localhost:8000/api/docs/) or [download the OpenAPI schema](http://localhost:8000/api/schema/). Compose applies migrations after PostgreSQL reports readiness. It publishes only the API on loopback. The development image includes test dependencies and uses Django's development server to serve the local Swagger assets. Stop services with `docker compose down` to retain the named PostgreSQL volume.

Python 3.12.16 was verified with PostgreSQL 16.16 in Compose and PostgreSQL 16.11 on Windows. Runtime pins include Django 5.2.20, DRF 3.18.3, SimpleJWT 5.5.1, psycopg 3.3.10, and drf-spectacular 0.30.0. See [runtime pins](requirements.txt), [test pins](requirements-dev.txt), and the [test report](docs/TEST_REPORT.md).

### Native PostgreSQL setup

With Python 3.12 and PostgreSQL 16 installed, create a dedicated local database and a role that can create a separate test database. Set `POSTGRES_HOST=127.0.0.1`, `POSTGRES_PORT` to the server's port, and `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` to that database's settings. Keep `DJANGO_DEBUG=false`.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe manage.py migrate --noinput
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --insecure
```

On Linux, use `.venv/bin/python` in place of `.venv\Scripts\python.exe`.

## Architecture

```text
HTTP + JWT → Django URLs → DRF views, permissions, serializers → Django ORM → PostgreSQL

User 1 ── * Patient 1 ── * PatientDoctorMapping * ── 1 Doctor * ── 1 User
```

| Entity | Stored fields besides the primary key |
| --- | --- |
| User | Display name, unique email, Django password hash, account flags and login metadata |
| Patient | Creator, name, optional date of birth and gender, creation and update times |
| Doctor | Creator, name, specialization, optional contact email, creation and update times |
| Mapping | Patient, doctor, creation time. The patient–doctor pair is unique. |

Each patient and doctor has one creator. Mappings inherit visibility from the patient. Every authenticated user can read the doctor directory and assign any directory doctor to their own patients. Doctor updates and deletions require the doctor creator. Foreign patients and mappings return the same 404 as missing rows. A denied write to a visible doctor returns 403.

Methods share the mapping detail URL. GET reads assignments for the **patient ID**, including an empty array for an unassigned owned patient. DELETE removes one assignment by **mapping ID**. Deleting a patient removes its assignments. Deleting a doctor removes assignments across all accounts while preserving patients.

## Endpoints

| Method | Path | Success | Auth |
| --- | --- | --- | --- |
| POST | `/api/auth/register/` | 201 | Public |
| POST | `/api/auth/login/` | 200 | Public |
| POST | `/api/auth/token/refresh/` | 200 | Refresh token in body |
| POST | `/api/patients/` | 201 | Bearer |
| GET | `/api/patients/` | 200 | Bearer |
| GET | `/api/patients/<id>/` | 200 | Bearer |
| PUT | `/api/patients/<id>/` | 200 | Bearer |
| DELETE | `/api/patients/<id>/` | 204 | Bearer |
| POST | `/api/doctors/` | 201 | Bearer |
| GET | `/api/doctors/` | 200 | Bearer |
| GET | `/api/doctors/<id>/` | 200 | Bearer |
| PUT | `/api/doctors/<id>/` | 200 | Bearer |
| DELETE | `/api/doctors/<id>/` | 204 | Bearer |
| POST | `/api/mappings/` | 201 | Bearer |
| GET | `/api/mappings/` | 200 | Bearer |
| GET | `/api/mappings/<patient_id>/` | 200 | Bearer |
| DELETE | `/api/mappings/<mapping_id>/` | 204 | Bearer |

### Example workflow

These Bash commands require `curl` and `jq`. They use a new synthetic email each time and keep the access token in a shell variable. On Windows, use Git Bash for the full snippet, or use `curl.exe` from PowerShell to make individual requests.

```bash
base=http://localhost:8000
email="demo.$(date +%s)@example.test"
password="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
credentials="$(jq -n --arg email "$email" --arg password "$password" '{email:$email,password:$password}')"

jq '. + {name:"Demo User"}' <<< "$credentials" |
  curl -fsS "$base/api/auth/register/" -H 'Content-Type: application/json' -d @-
access="$(curl -fsS "$base/api/auth/login/" -H 'Content-Type: application/json' -d "$credentials" | jq -er .access)"
auth="Authorization: Bearer $access"

patient="$(curl -fsS "$base/api/patients/" -H "$auth" -H 'Content-Type: application/json' \
  -d '{"name":"Demo Patient","date_of_birth":"2000-04-12"}' | jq -er .id)"
doctor="$(curl -fsS "$base/api/doctors/" -H "$auth" -H 'Content-Type: application/json' \
  -d '{"name":"Demo Doctor","specialization":"General Medicine"}' | jq -er .id)"
mapping="$(jq -n --argjson p "$patient" --argjson d "$doctor" '{patient:$p,doctor:$d}' |
  curl -fsS "$base/api/mappings/" -H "$auth" -H 'Content-Type: application/json' -d @- | jq -er .id)"
curl -fsS "$base/api/mappings/$patient/" -H "$auth"
curl -fsS -X DELETE "$base/api/mappings/$mapping/" -H "$auth"
```

Use the 15-minute access token in the Bearer header. Send `{"refresh":"<refresh-token>"}` to the refresh endpoint for a new access token. Refresh tokens expire after seven days and remain reusable until expiry while the account is active.

## Validation and assumptions

- Email identifies an account. Registration and login validate the normalized lowercase address, up to 254 characters. Passwords preserve whitespace and have a 128-character limit. Registration applies Django's password validators. PostgreSQL enforces case-insensitive uniqueness.
- Dates of birth use UTC as the reference date and accept `YYYY-MM-DD` or null. Output timestamps are UTC ISO 8601. Patient gender accepts `female`, `male`, `other`, `prefer_not_to_say`, and the empty string.
- PUT replaces writable fields. Omitted optional patient fields reset to null or empty, and omitted doctor email resets to empty. Lists are plain arrays ordered by ID.
- Mapping IDs in JSON must be positive integers within the signed 64-bit range. Foreign keys protect both references. A repeated pair returns 400, including when concurrent inserts race.
- Registration and record writes reject ownership and privilege fields with 400. Ordinary unknown and read-only fields are ignored. Invalid fields return 400. Incorrect credentials or an invalid bearer token return 401. Unsupported methods return 405 and non-JSON writes return 415.

The demo uses synthetic data. Endpoint lists are unpaginated and refresh revocation is outside the current scope. A remote deployment would need HTTPS and a production application server.

## Verification

Import [the Postman collection](postman/healthcare.postman_collection.json) and run all five folders in order with the default `base_url`. Turn off **Keep variable values** in the Collection Runner. Each run generates two accounts, checks the API with both, and removes its patient, doctor, and mapping records. The synthetic accounts remain in the demo database.

```bash
docker compose exec web python manage.py check
docker compose exec web python manage.py showmigrations
docker compose exec web python manage.py migrate --check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python -m pip check
docker compose run --rm web pytest -q
docker compose run --rm web python manage.py spectacular --file /tmp/schema.yml --validate --fail-on-warn
npx --yes newman@6.2.3 run postman/healthcare.postman_collection.json
```

The Newman command requires Node.js and npm. Run `python -m pytest -q` in the native virtual environment for the same PostgreSQL suite. See the [final audit and verification results](docs/FINAL_AUDIT_REPORT.md) and [interview notes](docs/INTERVIEW_NOTES.md).
