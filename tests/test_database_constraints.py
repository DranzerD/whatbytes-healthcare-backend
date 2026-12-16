from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, connections, transaction
from django.urls import reverse
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from doctors.models import Doctor
from mappings.models import PatientDoctorMapping

User = get_user_model()
LIST = reverse("mappings:list")


@pytest.mark.django_db
def test_database_is_postgresql():
    assert connection.vendor == "postgresql"


def test_database_rejects_duplicate_mapping(patients, doctors):
    fields = {"patient": patients[0], "doctor": doctors[0]}
    first = PatientDoctorMapping.objects.create(**fields)
    with pytest.raises(IntegrityError) as error, transaction.atomic():
        PatientDoctorMapping.objects.create(**fields)
    assert isinstance(error.value.__cause__, UniqueViolation)
    assert error.value.__cause__.diag.constraint_name == "unique_patient_doctor_mapping"
    assert list(PatientDoctorMapping.objects.values_list("pk", flat=True)) == [first.pk]


@pytest.mark.parametrize("email", ["demo.a@example.test", "DEMO.A@EXAMPLE.TEST"])
def test_database_rejects_duplicate_email(users, email):
    with pytest.raises(IntegrityError) as error, transaction.atomic():
        User.objects.create(name="Duplicate", email=email)
    assert isinstance(error.value.__cause__, UniqueViolation)
    assert User.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_database_rejects_dangling_foreign_key(patients):
    with pytest.raises(IntegrityError) as error, transaction.atomic():
        PatientDoctorMapping.objects.create(patient=patients[0], doctor_id=2**63 - 1)
    assert isinstance(error.value.__cause__, ForeignKeyViolation)
    assert not PatientDoctorMapping.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_registration_handles_case_insensitive_conflict(monkeypatch, password):
    barrier = Barrier(2, timeout=15)
    create_user = User.objects.create_user

    def simultaneous_create(**fields):
        barrier.wait()
        return create_user(**fields)

    monkeypatch.setattr(User.objects, "create_user", simultaneous_create)

    def register(email):
        try:
            return APIClient().post(
                reverse("accounts:register"),
                {"name": "Demo", "email": email, "password": password},
                format="json",
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(register, ["Demo@Example.test", "demo@example.test"]))

    assert sorted(result.status_code for result in results) == [201, 400]
    assert "email" in next(result for result in results if result.status_code == 400).json()
    assert User.objects.get().email == "demo@example.test"


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_mapping_is_one_success_and_one_validation_error(
    users, patients, doctors, monkeypatch,
):
    barrier = Barrier(2, timeout=10)
    original_create = PatientDoctorMapping.objects.create

    def simultaneous_create(**fields):
        barrier.wait()
        return original_create(**fields)

    monkeypatch.setattr(PatientDoctorMapping.objects, "create", simultaneous_create)
    token = str(AccessToken.for_user(users[0]))
    payload = {"patient": patients[0].pk, "doctor": doctors[0].pk}

    def post():
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        try:
            return api.post(LIST, payload, format="json")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(post), pool.submit(post)]
        responses = sorted((task.result(timeout=15) for task in results), key=lambda item: item.status_code)

    assert [response.status_code for response in responses] == [201, 400]
    assert "non_field_errors" in responses[1].json()
    assert PatientDoctorMapping.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_mapping_returns_404_if_doctor_disappears_before_insert(clients, patients, doctors, monkeypatch):
    doctor = doctors[0]
    original_create = PatientDoctorMapping.objects.create

    def delete_doctor():
        try:
            Doctor.objects.filter(pk=doctor.pk).delete()
        finally:
            connections.close_all()

    def create_after_delete(**fields):
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(delete_doctor).result(timeout=10)
        return original_create(**fields)

    monkeypatch.setattr(PatientDoctorMapping.objects, "create", create_after_delete)
    response = clients[0].post(LIST, {"patient": patients[0].pk, "doctor": doctor.pk}, format="json")
    assert response.status_code == 404 and response.json() == {"detail": "Not found."}
    assert not PatientDoctorMapping.objects.exists()
