from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from doctors.models import Doctor
from mappings.models import PatientDoctorMapping
from patients.models import Patient

LIST = reverse("patients:list")


def patient_url(pk):
    return reverse("patients:detail", args=[pk])


def test_create_patient_with_defaults_and_full_data(clients, users):
    a, _ = clients
    minimal = a.post(LIST, {"name": " Demo "}, format="json")
    assert minimal.status_code == 201
    assert minimal.json()["date_of_birth"] is None
    assert minimal.json()["gender"] == ""
    response = a.post(
        LIST, {"name": " Demo Full ", "date_of_birth": "1998-04-12", "gender": "other"}, format="json"
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "name", "date_of_birth", "gender", "created_at", "updated_at"}
    assert (body["name"], body["date_of_birth"], body["gender"]) == ("Demo Full", "1998-04-12", "other")
    assert Patient.objects.get(pk=body["id"]).created_by == users[0]


def test_empty_list_then_private_ordered_list_and_detail(clients, users):
    a, b = clients
    assert a.get(LIST).json() == []
    first = Patient.objects.create(created_by=users[0], name="First")
    other = Patient.objects.create(created_by=users[1], name="Other account")
    last = Patient.objects.create(created_by=users[0], name="Last")
    response = a.get(LIST, {"owner": users[1].pk})
    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [first.pk, last.pk]
    assert [row["id"] for row in b.get(LIST).json()] == [other.pk]
    detail = a.get(patient_url(first.pk))
    assert detail.status_code == 200
    assert detail.json() == response.json()[0]


def test_full_put_preserves_identity_and_resets_optional_fields(clients, patients):
    a, _ = clients
    patient = patients[0]
    original_owner = patient.created_by_id
    url = patient_url(patient.pk)
    original = a.get(url).json()
    full = {"name": " Full ", "date_of_birth": "2000-06-07", "gender": "male"}
    response = a.put(url, full, format="json")
    assert response.status_code == 200
    assert response.json()["date_of_birth"] == full["date_of_birth"]
    reset = a.put(
        url, {"name": " Updated ", "id": -1, "created_at": "ignored", "updated_at": "ignored"},
        format="json",
    )
    assert reset.status_code == 200
    assert reset.json()["id"] == original["id"]
    assert reset.json()["created_at"] == original["created_at"]
    assert reset.json()["updated_at"] > original["updated_at"]
    patient.refresh_from_db()
    assert (patient.name, patient.date_of_birth, patient.gender) == ("Updated", None, "")
    assert patient.created_by_id == original_owner


@pytest.mark.parametrize(("field", "value"), [
    ("name", ""), ("name", "x" * 151), ("name", None), ("name", 123),
    ("date_of_birth", "2020-02-30"), ("date_of_birth", "2020-1-01"),
    ("date_of_birth", "12/10/2000"), ("date_of_birth", "future"), ("gender", "unknown"),
    ("gender", None), ("owner", 1),
])
def test_invalid_patient_creation(clients, field, value):
    if value == "future":
        value = (timezone.localdate() + timedelta(days=1)).isoformat()
    response = clients[0].post(LIST, {"name": "Demo", field: value}, format="json")
    assert response.status_code == 400
    assert field in response.json()
    assert not Patient.objects.exists()


@pytest.mark.parametrize("payload", [
    {}, {"name": "Still invalid", "gender": "unknown"}, {"name": "New", "created_by_id": 2},
])
def test_invalid_update_preserves_patient(clients, patients, payload):
    patient = patients[0]
    original = (patient.name, patient.updated_at, patient.created_by_id)
    response = clients[0].put(patient_url(patient.pk), payload, format="json")
    assert response.status_code == 400
    patient.refresh_from_db()
    assert (patient.name, patient.updated_at, patient.created_by_id) == original


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_foreign_patient_matches_missing(clients, patients, method):
    request = getattr(clients[1], method)
    foreign = request(patient_url(patients[0].pk))
    missing = request(patient_url(2**63 - 1))
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json() == {"detail": "Not found."}
    assert Patient.objects.get(pk=patients[0].pk).name == patients[0].name


def test_patient_delete_cascades_only_assignments(clients, patients, doctors):
    a, _ = clients
    patient, other = patients
    doctor = doctors[0]
    PatientDoctorMapping.objects.create(patient=patient, doctor=doctor)
    retained = PatientDoctorMapping.objects.create(patient=other, doctor=doctor)
    url = patient_url(patient.pk)
    assert a.patch(url, {"name": "Blocked"}, format="json").status_code == 405
    response = a.delete(url)
    assert response.status_code == 204 and not response.content
    assert a.delete(url).status_code == 404
    assert not Patient.objects.filter(pk=patient.pk).exists()
    assert list(PatientDoctorMapping.objects.values_list("pk", flat=True)) == [retained.pk]
    assert Doctor.objects.filter(pk=doctor.pk).exists()
