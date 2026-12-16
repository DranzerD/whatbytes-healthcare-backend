import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from doctors.models import Doctor
from patients.models import Patient


@pytest.fixture(scope="session")
def password():
    return "Synthetic! Waffle-Desk-172 "


@pytest.fixture(scope="session")
def hashed_password(password):
    return make_password(password)


@pytest.fixture
def users(db, hashed_password):
    manager = get_user_model().objects
    return tuple(
        manager.create(name=f"Demo {label}", email=f"demo.{label}@example.test", password=hashed_password)
        for label in ("a", "b")
    )


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def clients(users):
    authenticated = [APIClient() for _ in users]
    for api, user in zip(authenticated, users):
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    return authenticated


@pytest.fixture
def patients(users):
    return [Patient.objects.create(created_by=user, name="Demo patient") for user in users]


@pytest.fixture
def doctors(users):
    return [
        Doctor.objects.create(
            created_by=user, name="Demo doctor", specialization="General", email="doc@example.test"
        )
        for user in users
    ]
