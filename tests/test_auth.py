from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

pytestmark = pytest.mark.django_db
REGISTER = reverse("accounts:register")
LOGIN = reverse("accounts:login")
REFRESH = reverse("accounts:refresh")
User = get_user_model()


@pytest.fixture
def registration(password):
    return {"name": "  Demo Person  ", "email": "  DEMO.New@Example.TEST ", "password": password}


def test_register_normalizes_and_hashes(client, registration, password):
    client.credentials(HTTP_AUTHORIZATION="Bearer stale-token")
    response = client.post(REGISTER, registration, format="json")
    assert response.status_code == 201
    user = User.objects.get()
    assert response.json() == {"id": user.pk, "name": "Demo Person", "email": "demo.new@example.test"}
    assert user.password != password
    assert user.check_password(password)
    assert not user.is_staff and not user.is_superuser


@pytest.mark.parametrize(("field", "value"), [
    ("name", None), ("name", " "), ("name", 42), ("email", None), ("email", ""),
    ("email", "bad-email"), ("password", None), ("password", ""), ("password", " " * 12),
    ("password", "password"),
    ("password", "23459872124"), ("password", "zz"), ("password", "x" * 129),
    ("password", "Demo Person"), ("is_staff", True), ("is_superuser", True), ("is_active", False),
])
def test_invalid_registration(client, registration, field, value):
    if value is None:
        registration.pop(field)
    else:
        registration[field] = value
    response = client.post(REGISTER, registration, format="json")
    assert response.status_code == 400
    assert field in response.json()
    assert not User.objects.exists()


@pytest.mark.parametrize("email", ["demo.a@example.test", "DEMO.A@EXAMPLE.TEST"])
def test_duplicate_email(client, users, password, email):
    response = client.post(REGISTER, {"name": "Another", "email": email, "password": password}, format="json")
    assert response.status_code == 400
    assert "email" in response.json()
    assert User.objects.count() == 2


def test_email_length_checked_after_lowercasing(client, registration):
    # Each uppercase dotted I expands to two code points when lowercased.
    email = "a" * 63 + "@" + ("b" * 60 + ".") * 2 + "c" * 58 + "." + "\u0130" * 4 + ".test"
    assert len(email) == 254 and len(email.lower()) > 254
    response = client.post(REGISTER, {**registration, "email": email}, format="json")
    assert response.status_code == 400 and "email" in response.json()
    assert not User.objects.exists()


def test_auth_rejects_invalid_input_before_credential_checks(client, password):
    for email in (123, "invalid", "x" * 255 + "@example.test"):
        response = client.post(LOGIN, {"email": email, "password": password}, format="json")
        assert response.status_code == 400 and "email" in response.json()
    response = client.post(REFRESH, {"refresh": 123}, format="json")
    assert response.status_code == 400 and "refresh" in response.json()


def test_login_normalizes_email_and_preserves_password(client, registration, password):
    assert client.post(REGISTER, registration, format="json").status_code == 201
    client.credentials(HTTP_AUTHORIZATION="Bearer stale-token")
    credentials = {"email": " DEMO.NEW@EXAMPLE.TEST ", "password": password}
    response = client.post(LOGIN, credentials, format="json")
    assert response.status_code == 200
    tokens = response.json()
    assert set(tokens) == {"access", "refresh"}
    access = AccessToken(tokens["access"])
    refresh = RefreshToken(tokens["refresh"])
    # SimpleJWT anchors both expirations to creation of the refresh token.
    issued = refresh["iat"]
    assert access["token_type"] == "access" and access["exp"] - issued == 15 * 60
    assert refresh["token_type"] == "refresh" and refresh["exp"] - issued == 7 * 86400
    for token in (access, refresh):
        assert set(token.payload) == {"user_id", "jti", "iat", "exp", "token_type"}
    credentials["password"] = password.strip()
    assert client.post(LOGIN, credentials, format="json").status_code == 401


def test_invalid_credentials_are_indistinguishable(client, users, password):
    user = users[0]
    wrong = client.post(LOGIN, {"email": user.email, "password": "wrong"}, format="json")
    missing = client.post(LOGIN, {"email": "absent@example.test", "password": password}, format="json")
    user.is_active = False
    user.save(update_fields=["is_active"])
    inactive = client.post(LOGIN, {"email": user.email, "password": password}, format="json")
    assert wrong.status_code == missing.status_code == inactive.status_code == 401
    assert wrong.json() == missing.json() == inactive.json()
    assert set(wrong.json()) == {"detail"}


@pytest.mark.parametrize("field", ["email", "password"])
def test_login_requires_fields(client, users, password, field):
    data = {"email": users[0].email, "password": password}
    data.pop(field)
    response = client.post(LOGIN, data, format="json")
    assert response.status_code == 400
    assert field in response.json()


def test_refresh_issues_access_token(client, users, password):
    response = client.post(LOGIN, {"email": users[0].email, "password": password}, format="json")
    assert response.status_code == 200
    client.credentials(HTTP_AUTHORIZATION="Bearer stale-token")
    refreshed = client.post(REFRESH, {"refresh": response.json()["refresh"]}, format="json")
    assert refreshed.status_code == 200
    assert set(refreshed.json()) == {"access"}
    assert AccessToken(refreshed.json()["access"])["user_id"] == str(users[0].pk)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refreshed.json()['access']}")
    assert client.get(reverse("patients:list")).status_code == 200


@pytest.mark.parametrize("kind", ["absent", "malformed", "expired", "wrong-type", "tampered"])
def test_invalid_refresh(client, users, kind):
    user = users[0]
    refresh = RefreshToken.for_user(user)
    expired = RefreshToken.for_user(user)
    expired.set_exp(lifetime=timedelta(seconds=-1))
    valid = str(refresh)
    tampered = valid.rsplit(".", 1)[0] + "." + ("A" * 43)
    tokens = {
        "malformed": "wrong-format", "expired": str(expired),
        "wrong-type": str(refresh.access_token), "tampered": tampered,
    }
    data = {} if kind == "absent" else {"refresh": tokens[kind]}
    response = client.post(REFRESH, data, format="json")
    assert response.status_code == (400 if kind == "absent" else 401)
    assert "access" not in response.json()


@pytest.mark.parametrize("state", ["inactive", "deleted"])
def test_refresh_rejects_unusable_account(client, users, state):
    user = users[0]
    refresh = str(RefreshToken.for_user(user))
    if state == "inactive":
        user.is_active = False
        user.save(update_fields=["is_active"])
    else:
        user.delete()
    response = client.post(REFRESH, {"refresh": refresh}, format="json")
    assert response.status_code == 401
    assert "access" not in response.json()
