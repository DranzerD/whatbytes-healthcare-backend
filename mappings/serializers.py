from rest_framework import serializers

from config.api import RejectProtectedFieldsMixin
from doctors.serializers import DoctorSerializer

from .models import PatientDoctorMapping


class MappingIDField(serializers.IntegerField):
    def __init__(self, **kwargs):
        super().__init__(min_value=1, max_value=2**63 - 1, **kwargs)

    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


class MappingInputSerializer(RejectProtectedFieldsMixin, serializers.Serializer):
    patient = MappingIDField()
    doctor = MappingIDField()


class MappingSerializer(serializers.ModelSerializer):
    patient = serializers.IntegerField(source="patient_id", read_only=True)
    doctor = serializers.IntegerField(source="doctor_id", read_only=True)
    doctor_details = DoctorSerializer(source="doctor", read_only=True)

    class Meta:
        model = PatientDoctorMapping
        fields = ("id", "patient", "doctor", "doctor_details", "created_at")
