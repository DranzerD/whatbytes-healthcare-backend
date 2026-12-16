import re

from django.utils import timezone
from rest_framework import serializers

from config.api import RejectProtectedFieldsMixin, TextField

from .models import Patient


class BirthDateField(serializers.DateField):
    def to_internal_value(self, data):
        if not isinstance(data, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", data):
            self.fail("invalid", format="YYYY-MM-DD")
        return super().to_internal_value(data)


class PatientSerializer(RejectProtectedFieldsMixin, serializers.ModelSerializer):
    name = TextField(max_length=150)
    date_of_birth = BirthDateField(allow_null=True, default=None)
    gender = serializers.ChoiceField(choices=Patient.Gender.choices, allow_blank=True, default="")

    class Meta:
        model = Patient
        fields = ("id", "name", "date_of_birth", "gender", "created_at", "updated_at")

    def validate_date_of_birth(self, date):
        if date is not None and date > timezone.localdate():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return date
