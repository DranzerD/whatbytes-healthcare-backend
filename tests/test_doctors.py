import pytest
from django.urls import reverse

from doctors.models import Doctor
from mappings.models import PatientDoctorMapping
from patients.models import Patient

LIST = reverse("doctors:list")


def doctor_url(pk):
    return reverse("doctors:detail", args=[pk])


def test_directory_creation_and_shared_reads(clients, users):
    a, b = clients
    empty = b.get(LIST)
    assert empty.status_code == 200 and empty.json() == []
    payload = {"name": " Demo Doctor ", "specialization": " General ", "email": " doc@example.test "}
    first = a.post(LIST, payload, format="json")
    second = b.post(LIST, {"name": "Other", "specialization": "General"}, format="json")
    assert first.status_code == second.status_code == 201
    first_id, second_id = first.json()["id"], second.json()["id"]
    assert Doctor.objects.get(pk=first_id).created_by == users[0]
    assert Doctor.objects.get(pk=second_id).created_by == users[1]
    assert second.json()["email"] == ""
    directory = a.get(LIST)
    assert directory.status_code == 200
    assert [item["id"] for item in directory.json()] == [first_id, second_id]
    detail = b.get(doctor_url(first_id))
    assert detail.status_code == 200
    assert detail.json() == first.json()
    assert set(detail.json()) == {"id", "name", "specialization", "email", "created_at", "updated_at"}
    assert detail.json()["email"] == "doc@example.test"


@pytest.mark.parametrize("field", ["name", "specialization"])
def test_put_requires_fields_and_keeps_state(clients, doctors, field):
    doctor = doctors[0]
    fields = {"name": "Changed", "specialization": "Changed"}
    fields.pop(field)
    response = clients[0].put(doctor_url(doctor.pk), fields, format="json")
    assert response.status_code == 400
    assert field in response.json()
    assert Doctor.objects.get(pk=doctor.pk).name == doctor.name


def test_owner_update_resets_email_and_preserves_owner(clients, doctors, users):
    doctor = doctors[0]
    new = {"name": " Revised ", "specialization": " Research "}
    response = clients[0].put(doctor_url(doctor.pk), new, format="json")
    assert response.status_code == 200
    assert response.json()["email"] == ""
    changed = Doctor.objects.get(pk=doctor.pk)
    assert (changed.name, changed.specialization, changed.email) == ("Revised", "Research", "")
    assert changed.created_by == users[0]
    assert changed.created_at == doctor.created_at
    assert changed.updated_at > doctor.updated_at


@pytest.mark.parametrize(("field", "value"), [
    ("name", ""), ("specialization", " "), ("specialization", 8), ("email", "invalid"),
    ("email", None), ("created_by", 1), ("user_id", 1),
])
def test_invalid_doctor_creation(clients, field, value):
    response = clients[0].post(
        LIST, {"name": "Demo", "specialization": "General", field: value}, format="json"
    )
    assert response.status_code == 400 and field in response.json()
    assert not Doctor.objects.exists()


def test_owner_cannot_inject_new_owner(clients, users, doctors):
    doctor = doctors[0]
    response = clients[0].put(
        doctor_url(doctor.pk),
        {"name": "New", "specialization": "Research", "owner_id": users[1].pk},
        format="json",
    )
    assert response.status_code == 400 and "owner_id" in response.json()
    assert Doctor.objects.get(pk=doctor.pk).created_by == users[0]


@pytest.mark.parametrize("method", ["put", "delete"])
def test_nonowner_mutation_forbidden(clients, doctors, method):
    doctor = doctors[0]
    request = getattr(clients[1], method)
    assert request(doctor_url(doctor.pk)).status_code == 403
    assert Doctor.objects.get(pk=doctor.pk).name == doctor.name


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_missing_doctor(clients, method):
    assert getattr(clients[0], method)(doctor_url(2**63 - 1)).status_code == 404


def test_doctor_owner_delete_cascades_for_both_accounts(clients, patients, doctors):
    doctor, other = doctors
    for patient in patients:
        PatientDoctorMapping.objects.create(patient=patient, doctor=doctor)
    retained = PatientDoctorMapping.objects.create(patient=patients[0], doctor=other)
    url = doctor_url(doctor.pk)
    assert clients[0].patch(url, {"name": "Blocked"}, format="json").status_code == 405
    response = clients[0].delete(url)
    assert response.status_code == 204 and not response.content
    assert clients[1].get(url).status_code == 404
    assert Patient.objects.count() == 2
    assert list(PatientDoctorMapping.objects.values_list("pk", flat=True)) == [retained.pk]
