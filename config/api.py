from django.db import transaction
from django.http import Http404
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.generics import RetrieveUpdateDestroyAPIView
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = NotFound()
    return exception_handler(exc, context)


class ResourceDetailView(RetrieveUpdateDestroyAPIView):
    http_method_names = ("get", "put", "delete", "head", "options")

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method in {"PUT", "DELETE"}:
            return queryset.select_for_update()
        return queryset

    @transaction.atomic
    def put(self, request, *args, **kwargs):
        return super().put(request, *args, **kwargs)

    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        # Lock the parent before Django collects its mappings for cascade deletion.
        return super().delete(request, *args, **kwargs)


class RejectProtectedFieldsMixin:
    protected_fields = (
        "created_by", "created_by_id", "owner", "owner_id", "user", "user_id",
        "is_staff", "is_superuser", "is_active",
    )

    def to_internal_value(self, data):
        if isinstance(data, dict):
            errors = {
                field: ["This field cannot be set."] for field in self.protected_fields
                if field in data
            }
            if errors:
                raise serializers.ValidationError(errors)
        return super().to_internal_value(data)


class TextField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)
