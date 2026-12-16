# Interview notes

## 60–90 second walkthrough

WhatBytes is a Django REST API for synthetic healthcare records. Users register with email and log in with JWT. Patients are private to their creators, doctors form a directory that any authenticated user can read, and a doctor creator controls updates and deletion. Assignments are explicit PostgreSQL rows between patients and doctors. A unique constraint makes a duplicate assignment impossible even when two requests submit it together.

The assignment uses the same detail URL for two resources. GET resolves the number as a patient ID and returns the assigned doctors with mapping IDs. DELETE resolves it as a mapping ID. Both operations enforce the patient's ownership. PostgreSQL tests and a two-account HTTP workflow cover these endpoints. I would demonstrate a private patient returning the same 404 to another account as a missing patient, then use that account to read a shared doctor.

## Trace these requests in the code

[Project settings](../config/settings.py) select PostgreSQL, the custom user, DRF's JWT authentication, and the authenticated default permission. Django middleware processes the request and the [root URL resolver](../config/urls.py) selects the app route. DRF authenticates, checks view permissions, then dispatches the HTTP method. The public auth views bypass bearer authentication so an expired header cannot block login.

The patient and doctor collections use `ListCreateAPIView`. For detail requests, [ResourceDetailView](../config/api.py) restricts `RetrieveUpdateDestroyAPIView` to GET, PUT and DELETE plus HEAD and OPTIONS. A detail lookup applies the scoped queryset and checks object permissions. A serializer validates writable input, the ORM persists the result, and DRF renders the response as JSON. DELETE returns 204 with an empty body. DRF maps validation failures to 400 and the shared handler replaces Django's model-specific lookup messages with a generic 404.

1. **Register.** [accounts/urls.py](../accounts/urls.py) routes to the public creation view. [AccountEmailField](../accounts/serializers.py) normalizes the address before length and format validation. The serializer checks the normalized address against the indexed lowercase expression and validates the password against a prospective user. [The manager](../accounts/managers.py) hashes the password before saving. A database uniqueness violation from a concurrent registration becomes a field error after rollback.
2. **Log in.** The login serializer normalizes the same email and preserves password characters. Django checks the password and active account. SimpleJWT signs the access and refresh tokens. JWT authentication subsequently verifies the bearer token and loads its user.
3. **Create a patient.** [patients/views.py](../patients/views.py) applies the authenticated user's identity to `serializer.save(created_by=request.user)`. [The serializer](../patients/serializers.py) validates demographics, with explicit defaults for a full PUT.
4. **Assign a shared doctor.** [mappings/views.py](../mappings/views.py) validates integer input, resolves an owned patient and a directory doctor, and writes the row in a transaction. It translates a known uniqueness race to 400 and a disappeared reference to 404. Unexpected integrity failures propagate.
5. **Try a foreign patient.** The patient detail query includes both the requested ID and requester ID. A foreign or missing row goes through the same [API error handler](../config/api.py). The [doctor object permission](../doctors/permissions.py) can return 403 because the shared directory already exposes the doctor.

## Practice questions

| # | Question | Answer |
| --- | --- | --- |
| 1 | What belongs in a Django project versus an app? | The project configures settings, the root URL resolver, and server entry points. Each app owns a domain's models, routes, serializers, and views. |
| 2 | How does this compare with FastAPI? | A Django URL include has a role similar to an included router. DRF serializers handle input and output validation like schema models. DRF permissions enforce authorization before the handler writes. |
| 3 | Why set the custom user model before the first migration? | The initial auth relationships point to the configured user model. Swapping it after data and foreign keys exist requires a data and schema migration. |
| 4 | How is the password stored? | Django's `set_password` stores an encoded salted hash through the configured default hasher. `check_password` verifies it. Registration responses omit the write-only field. |
| 5 | How is email uniqueness enforced? | Registration normalizes and prechecks email. PostgreSQL enforces both the email field's uniqueness and a unique index on `LOWER(email)`. |
| 6 | What does a JWT signature establish? | It detects changes made without the signing key. JWT claims are encoded and readable, so tokens carry the user ID and standard token metadata. |
| 7 | When do access and refresh tokens expire? | Access lasts 15 minutes and authenticates protected calls. Refresh lasts seven days and can obtain a new access token. Disabled or deleted accounts lose access and cannot refresh through this API. |
| 8 | Can you revoke a single refresh token? | The current app has no per-token revocation. The refresh endpoint checks the account, and a valid refresh token can be reused while that account remains active. |
| 9 | Authentication versus authorization? | JWT authentication identifies the caller. Owner filters and doctor permissions decide what the caller can read or modify. |
| 10 | How do you prevent object-level authorization bypass? | Apply owner scope to the detail and collection querysets, including when the mapping POST resolves its patient. A client-supplied ID never selects outside that authorized scope. |
| 11 | Why does a foreign patient give 404 and a foreign doctor write give 403? | Patients are private and both foreign and absent cases have the same status and body. Doctors are visible in the directory, and writes require their creator. |
| 12 | What cardinality do the models express? | Users have many created patients and doctors. The explicit mapping model creates a many-to-many relationship with two foreign keys and carries a mapping ID and creation time. |
| 13 | What happens when a doctor is deleted? | Django's CASCADE policy removes assignments across all accounts. The patient rows remain. The database's foreign keys support integrity at commit. |
| 14 | Why does a serializer precheck need a database constraint? | Two transactions can both see an absent pair. The unique constraint arbitrates the inserts. The API catches the known PostgreSQL violation after its atomic block rolls back. |
| 15 | What happens when a doctor disappears during assignment? | A failed FK check rolls back the mapping insert. The view resolves the references again and returns 404 for a missing reference. |
| 16 | Why lock patient and doctor rows during detail writes? | PUT and DELETE serialize against other changes to the same row. An API deletion locks the parent before Django collects assignments, so a racing FK check waits for the deletion outcome. |
| 17 | When does a queryset execute? | Construction and filtering are lazy. Iteration, existence checks, and object retrieval issue SQL. List views serialize evaluated, scoped querysets. |
| 18 | Why `select_related`? | Mapping rows each point to one doctor. A join avoids an extra query per result. `prefetch_related` uses separate batched queries and suits reverse or many-valued relations. |
| 19 | Which indexes matter here? | Django creates indexes for foreign keys, including the patient creator and mapping references. PostgreSQL also indexes the unique email and mapping pair constraints. |
| 20 | What does PUT replace? | The writable resource fields. Optional omissions reset to their documented defaults. PATCH is disabled and the owner and creation timestamp are read-only. |
| 21 | Are POST and DELETE idempotent here? | The assignment POST is a create operation and rejects duplicates with 400. DELETE can return 204 first and 404 later while leaving the same final state. |
| 22 | Why share the mapping detail URL? | The assignment gives both methods the same shape. One view dispatches by method. A new API could place the patient read at `/api/patients/<patient_id>/doctors/` and reserve mapping detail for mapping IDs. |
| 23 | How does the Compose startup work? | The web image installs pinned packages. Compose supplies environment variables and waits for the PostgreSQL health check. The web service then migrates and starts on a loopback-published port. |
| 24 | What do the tests verify? | DRF APIClient covers HTTP contracts and login-issued JWTs. Separate database connections exercise duplicate registrations, duplicate mappings, and doctor deletion during assignment. Newman runs the exported collection over HTTP. See [audit evidence](FINAL_AUDIT_REPORT.md). |
| 25 | How would you prove that nested doctor details avoid N+1 queries? | In [the query-count test](../tests/test_mappings.py), serialize two assignments with different doctors. The list uses two queries for JWT user lookup and the joined rows. The by-patient route uses a third query to check patient ownership. A per-row doctor fetch would exceed those budgets. |

## Demonstrate the migration sequence

The initial [user migration](../accounts/migrations/0001_initial.py) depends on Django auth. Patient and doctor migrations depend on the configured user. The [mapping migration](../mappings/migrations/0001_initial.py) depends on both parent tables. Run `python manage.py showmigrations` to inspect applied migrations. Use `migrate --check` for pending migrations and `makemigrations --check --dry-run` to catch model changes missing a migration.

Prepared references include [Django custom users](https://docs.djangoproject.com/en/5.2/topics/auth/customizing/), [DRF generic views](https://www.django-rest-framework.org/api-guide/generic-views/), [SimpleJWT settings](https://django-rest-framework-simplejwt.readthedocs.io/en/latest/settings.html), and [Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/).

The demo uses synthetic accounts and a shared directory. It has no patient portal, patient login identity, production deployment, pagination, or refresh revocation. The doctor deletion policy intentionally affects assignments across accounts.

## Live modification exercises for practice

1. **Filter doctors by specialization.** Add one opt-in query parameter with a validated textual value. Verify directory visibility and the existing default ordering.
2. **Paginate doctors.** Enable pagination on the doctor list view, define the response contract, and update the schema, client collection, and list tests.
3. **Add a patient field.** Add an optional synthetic field with an explicit default. Generate a migration, then test existing rows and omission during PUT.
4. **Extend the mapping response.** Add a derived doctor display label while retaining `doctor_details` and the current IDs. Verify both the old canonical fields and the additive schema.
5. **Change doctor permissions.** Introduce an explicit group for directory editors. Add tests for authenticated owners, authorized group members, and ordinary non-owners.
