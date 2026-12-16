from datetime import timedelta

import pytest
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from mappings.models import PatientDoctorMapping
from patients.models import Patient

PATIENTS = reverse("patients:list")


@pytest.fixture
def logged_in(users, password):
    credentials = {}
    for user in users:
        api = APIClient()
        response = api.post(
            reverse("accounts:login"), {"email": user.email, "password": password}, format="json"
        )
        assert response.status_code == 200
        tokens = response.json()
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        credentials[user.pk] = (api, tokens)
    return credentials


@pytest.mark.parametrize(("method", "route", "has_id"), [
    ("post", "patients:list", False), ("get", "patients:list", False),
    ("get", "patients:detail", True), ("put", "patients:detail", True), ("delete", "patients:detail", True),
    ("post", "doctors:list", False), ("get", "doctors:list", False),
    ("get", "doctors:detail", True), ("put", "doctors:detail", True), ("delete", "doctors:detail", True),
    ("post", "mappings:list", False), ("get", "mappings:list", False),
    ("get", "mappings:detail", True), ("delete", "mappings:detail", True),
])
def test_every_protected_operation_requires_access_token(client, method, route, has_id):
    url = reverse(route, args=[1] if has_id else [])
    response = getattr(client, method)(url)
    assert response.status_code == 401
    assert response["WWW-Authenticate"].startswith("Bearer")


def test_issued_jwt_and_invalid_tokens(client, logged_in, users):
    api, tokens = logged_in[users[0].pk]
    valid = api.get(PATIENTS)
    assert valid.status_code == 200 and valid.json() == []

    expired = RefreshToken(tokens["refresh"]).access_token
    expired.set_exp(lifetime=timedelta(seconds=-1))
    tampered = tokens["access"].rsplit(".", 1)[0] + "." + ("A" * 43)
    for token in ("invalid.jwt", tokens["refresh"], str(expired), tampered):
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = client.get(PATIENTS)
        assert response.status_code == 401
        assert response.json()["code"] == "token_not_valid"


@pytest.mark.parametrize("state", ["deleted", "inactive"])
def test_issued_token_cannot_access_after_account_disabled(logged_in, users, state):
    user = users[0]
    api, _ = logged_in[user.pk]
    if state == "deleted":
        user.delete()
    else:
        user.is_active = False
        user.save(update_fields=["is_active"])
    assert api.get(PATIENTS).status_code == 401


def test_real_jwt_preserves_patient_and_mapping_isolation_for_staff(
    logged_in, patients, doctors, users,
):
    owner, staff = users
    other = logged_in[staff.pk][0]
    staff.is_staff = staff.is_superuser = True
    staff.save(update_fields=["is_staff", "is_superuser"])
    patient = patients[0]
    mapping = PatientDoctorMapping.objects.create(patient=patient, doctor=doctors[0])
    patient_detail = reverse("patients:detail", args=[patient.pk])
    mapping_detail = reverse("mappings:detail", args=[mapping.pk])
    own_client, _ = logged_in[owner.pk]
    assert own_client.get(patient_detail).status_code == 200
    assert other.get(PATIENTS).json()[0]["id"] == patients[1].pk
    assert other.get(reverse("mappings:list")).json() == []
    responses = [
        other.get(patient_detail),
        other.put(patient_detail, {"name": "Unexpected"}, format="json"),
        other.delete(patient_detail),
        other.get(reverse("mappings:detail", args=[patient.pk])),
        other.delete(mapping_detail),
        other.post(reverse("mappings:list"), {"patient": patient.pk, "doctor": doctors[0].pk}, format="json"),
    ]
    for response in responses:
        assert response.status_code == 404
        assert response.json() == {"detail": "Not found."}
    assert Patient.objects.get(pk=patient.pk).name == patient.name
    assert PatientDoctorMapping.objects.count() == 1


@pytest.mark.parametrize("body", ["{broken", "[]", "true", "null", '"plain"'])
def test_malformed_or_nonobject_write_rejected(clients, body):
    response = clients[0].post(PATIENTS, body, content_type="application/json")
    assert response.status_code == 400
    assert not Patient.objects.exists()


def test_unsupported_media_type(clients):
    response = clients[0].post(PATIENTS, "name=Demo", content_type="text/plain")
    assert response.status_code == 415
    assert not Patient.objects.exists()


def test_name_is_stored_as_literal_data(clients):
    label = "Demo 'quoted'; -- example"
    response = clients[0].post(PATIENTS, {"name": label}, format="json")
    assert response.status_code == 201
    assert Patient.objects.get(pk=response.json()["id"]).name == label
