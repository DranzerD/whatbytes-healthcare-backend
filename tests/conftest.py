import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken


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
