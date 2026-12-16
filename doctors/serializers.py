from rest_framework import serializers

from config.api import RejectProtectedFieldsMixin, TextField

from .models import Doctor


class DoctorSerializer(RejectProtectedFieldsMixin, serializers.ModelSerializer):
    name = TextField(max_length=150)
    specialization = TextField(max_length=120)
    email = serializers.EmailField(max_length=254, allow_blank=True, default="")

    class Meta:
        model = Doctor
        fields = ("id", "name", "specialization", "email", "created_at", "updated_at")
