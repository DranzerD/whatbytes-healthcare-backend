import pytest
from django.urls import reverse

from doctors.models import Doctor
from mappings.models import PatientDoctorMapping
from patients.models import Patient

LIST = reverse("mappings:list")


def mapping_url(pk):
    return reverse("mappings:detail", args=[pk])


def test_nested_doctors_have_constant_query_count(clients, patients, doctors, django_assert_num_queries):
    for doctor in doctors:
        PatientDoctorMapping.objects.create(patient=patients[0], doctor=doctor)

    # A JWT user lookup and one joined mapping query. Detail also checks patient ownership.
    for url, count in [(LIST, 2), (mapping_url(patients[0].pk), 3)]:
        with django_assert_num_queries(count):
            response = clients[0].get(url)
        assert response.status_code == 200
        assert [item["doctor_details"]["id"] for item in response.json()] == [d.pk for d in doctors]


def test_mapping_creates_many_to_many_and_scopes_lists(clients, patients, doctors):
    a, b = clients
    pa, pb = patients
    da, db = doctors
    for api in (a, b):
        response = api.get(LIST)
        assert response.status_code == 200 and response.json() == []
    empty = a.get(mapping_url(pa.pk))
    assert empty.status_code == 200 and empty.json() == []

    assignments = [(a, pa, da), (a, pa, db), (b, pb, da)]
    results = []
    for api, patient, doctor in assignments:
        data = {"patient": patient.pk, "doctor": doctor.pk}
        response = api.post(LIST, data, format="json")
        assert response.status_code == 201
        body = response.json()
        assert set(body) == {"id", "patient", "doctor", "doctor_details", "created_at"}
        assert body["patient"] == patient.pk and body["doctor"] == doctor.pk
        assert body["doctor_details"] == a.get(reverse("doctors:detail", args=[doctor.pk])).json()
        assert PatientDoctorMapping.objects.filter(pk=body["id"], **data).exists()
        results.append(body)

    for api, url, expected in [(a, LIST, results[:2]), (a, mapping_url(pa.pk), results[:2]), (b, LIST, results[2:])]:
        response = api.get(url)
        assert response.status_code == 200 and response.json() == expected
    duplicate = a.post(LIST, {"patient": pa.pk, "doctor": da.pk}, format="json")
    assert duplicate.status_code == 400 and "non_field_errors" in duplicate.json()
    assert PatientDoctorMapping.objects.count() == 3


@pytest.mark.parametrize("invalid", [None, 0, -1, 1.5, 1.0, True, "1", "invalid", 2**63, [], {}])
@pytest.mark.parametrize("field", ["patient", "doctor"])
def test_invalid_id_never_creates_row(clients, patients, doctors, invalid, field):
    data = {"patient": patients[0].pk, "doctor": doctors[0].pk}
    if invalid is None:
        data.pop(field)
    else:
        data[field] = invalid
    response = clients[0].post(LIST, data, format="json")
    assert response.status_code == 400 and field in response.json()
    assert not PatientDoctorMapping.objects.exists()


def test_foreign_and_missing_references_have_same_error(clients, patients, doctors):
    a, b = clients
    patient = patients[0]
    doctor = doctors[0]
    missing = 2**63 - 1
    mapping = PatientDoctorMapping.objects.create(patient=patient, doctor=doctor)
    responses = [
        b.post(LIST, {"patient": patient.pk, "doctor": doctor.pk}, format="json"),
        b.post(LIST, {"patient": missing, "doctor": doctor.pk}, format="json"),
        a.post(LIST, {"patient": patient.pk, "doctor": missing}, format="json"),
        b.get(mapping_url(patient.pk)),
        b.get(mapping_url(missing)),
        b.delete(mapping_url(mapping.pk)),
        b.delete(mapping_url(missing)),
    ]
    for response in responses:
        assert response.status_code == 404
        assert response.json() == {"detail": "Not found."}
    assert list(PatientDoctorMapping.objects.values_list("pk", flat=True)) == [mapping.pk]


def test_mapping_route_distinguishes_ids_even_when_they_collide(clients, patients, doctors):
    a, b = clients
    mine, theirs = patients
    doctor = doctors[0]
    my_mapping = PatientDoctorMapping.objects.create(pk=2**62, patient=mine, doctor=doctor)
    their_mapping = PatientDoctorMapping.objects.create(pk=mine.pk, patient=theirs, doctor=doctor)

    patient_url = mapping_url(mine.pk)
    mapping_url_actual = mapping_url(my_mapping.pk)
    assert [item["id"] for item in a.get(patient_url).json()] == [my_mapping.pk]
    assert a.get(mapping_url_actual).status_code == 404
    assert a.delete(patient_url).status_code == 404
    assert b.get(patient_url).status_code == 404
    deleted = b.delete(patient_url)
    assert deleted.status_code == 204 and not deleted.content
    assert not PatientDoctorMapping.objects.filter(pk=their_mapping.pk).exists()

    deleted = a.delete(mapping_url_actual)
    assert deleted.status_code == 204 and not deleted.content
    assert not PatientDoctorMapping.objects.filter(pk=my_mapping.pk).exists()
    assert a.delete(mapping_url_actual).status_code == 404
    assert a.get(patient_url).json() == []
    assert Patient.objects.filter(pk=mine.pk).exists()
    assert Doctor.objects.filter(pk=doctor.pk).exists()


def test_mapping_rejects_privilege_fields_and_ignores_output_fields(clients, patients, doctors):
    patient, doctor = patients[0], doctors[0]
    payload = {"patient": patient.pk, "doctor": doctor.pk, "id": -1, "doctor_details": {"id": -2}}
    response = clients[0].post(LIST, {**payload, "is_staff": True}, format="json")
    assert response.status_code == 400 and "is_staff" in response.json()
    assert not PatientDoctorMapping.objects.exists()
    response = clients[0].post(LIST, payload, format="json")
    assert response.status_code == 201
    assert response.json()["id"] > 0 and response.json()["doctor_details"]["id"] == doctor.pk
