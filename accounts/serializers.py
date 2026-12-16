from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.functions import Lower
from psycopg.errors import UniqueViolation
from rest_framework import exceptions, serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer

from config.api import RejectProtectedFieldsMixin, TextField

from .models import User

DUPLICATE_EMAIL = "An account with this email already exists."


class AccountEmailField(serializers.EmailField):
    def to_internal_value(self, data):
        # Validate the length and format of the exact value stored in PostgreSQL.
        return User.objects.normalize_email(super().to_internal_value(data))


class RegistrationSerializer(RejectProtectedFieldsMixin, serializers.ModelSerializer):
    name = TextField(max_length=150)
    email = AccountEmailField(max_length=254)
    password = TextField(max_length=128, write_only=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ("id", "name", "email", "password")

    def validate_email(self, email):
        users = User.objects.alias(normalized_email=Lower("email"))
        if users.filter(normalized_email=email).exists():
            raise serializers.ValidationError(DUPLICATE_EMAIL)
        return email

    def validate(self, attrs):
        user = User(name=attrs["name"], email=attrs["email"])
        if not attrs["password"].strip():
            raise serializers.ValidationError({"password": ["This field may not be blank."]})
        try:
            password_validation.validate_password(attrs["password"], user=user)
        except ValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError as exc:
            cause = exc.__cause__
            if isinstance(cause, UniqueViolation) and cause.diag.constraint_name in {
                "accounts_user_email_key", "accounts_user_email_ci_uniq",
            }:
                raise serializers.ValidationError({"email": [DUPLICATE_EMAIL]}) from exc
            raise


class LoginSerializer(TokenObtainPairSerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"] = AccountEmailField(max_length=254, write_only=True)
        self.fields["password"] = TextField(
            max_length=128, write_only=True, trim_whitespace=False
        )


class RefreshSerializer(TokenRefreshSerializer):
    refresh = TextField(write_only=True)

    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except User.DoesNotExist as exc:
            raise exceptions.AuthenticationFailed(
                self.error_messages["no_active_account"], code="no_active_account"
            ) from exc


class TokenPairResponse(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class AccessTokenResponse(serializers.Serializer):
    access = serializers.CharField()
