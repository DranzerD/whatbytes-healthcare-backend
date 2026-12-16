from django.db import IntegrityError, transaction
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from rest_framework import generics, mixins, serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from doctors.models import Doctor
from patients.models import Patient

from .models import PatientDoctorMapping
from .serializers import MappingInputSerializer, MappingSerializer

DUPLICATE_MAPPING = "This patient is already assigned to this doctor."


class MappingScope:
    queryset = PatientDoctorMapping.objects.select_related("doctor")
    serializer_class = MappingSerializer

    def get_queryset(self):
        return super().get_queryset().filter(patient__created_by=self.request.user)

    def get_patient(self, pk):
        return get_object_or_404(Patient, pk=pk, created_by=self.request.user)


class MappingListCreateView(MappingScope, generics.ListCreateAPIView):
    def get_serializer_class(self):
        if self.request.method == "POST":
            return MappingInputSerializer
        return super().get_serializer_class()

    @extend_schema(request=MappingInputSerializer, responses={201: MappingSerializer})
    def post(self, request, *args, **kwargs):
        data = self.get_serializer(data=request.data)
        data.is_valid(raise_exception=True)
        patient = self.get_patient(data.validated_data["patient"])
        doctor = get_object_or_404(Doctor, pk=data.validated_data["doctor"])
        pair = {"patient": patient, "doctor": doctor}
        if PatientDoctorMapping.objects.filter(**pair).exists():
            raise serializers.ValidationError({"non_field_errors": [DUPLICATE_MAPPING]})

        try:
            with transaction.atomic():
                mapping = PatientDoctorMapping.objects.create(**pair)
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                isinstance(cause, UniqueViolation)
                and cause.diag.constraint_name == "unique_patient_doctor_mapping"
            ):
                raise serializers.ValidationError({"non_field_errors": [DUPLICATE_MAPPING]}) from exc
            if isinstance(cause, ForeignKeyViolation):
                # The FK is checked at commit. Look again after rolling back.
                if not (
                    Patient.objects.filter(pk=patient.pk, created_by=request.user).exists()
                    and Doctor.objects.filter(pk=doctor.pk).exists()
                ):
                    raise NotFound() from exc
            raise

        return Response(MappingSerializer(mapping).data, status=status.HTTP_201_CREATED)


class MappingDetailView(MappingScope, mixins.DestroyModelMixin, generics.GenericAPIView):
    @extend_schema(
        operation_id="mappings_by_patient",
        parameters=[
            OpenApiParameter("id", OpenApiTypes.INT64, OpenApiParameter.PATH, description="Patient ID"),
        ],
        responses={200: MappingSerializer(many=True)},
    )
    def get(self, request, pk):
        patient = self.get_patient(pk)
        mappings = self.get_queryset().filter(patient=patient)
        return Response(self.get_serializer(mappings, many=True).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("id", OpenApiTypes.INT64, OpenApiParameter.PATH, description="Mapping ID"),
        ],
        responses={204: None},
    )
    def delete(self, request, pk):
        return self.destroy(request, pk=pk)
